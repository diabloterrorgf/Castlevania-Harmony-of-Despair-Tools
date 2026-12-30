"""Modules built on a phone: OpenHoD's Android app brings a translator, a compiler and a linker with their recipe
(recompfork/phone_kit.py), from which it also makes the game's program (modloader/phone_code.py). use() makes them the
"hodfork" profile's builder, so that playerhost and playermodule build a character's template module there as on a PC.

A profile with a "recipe" (use) has no build tree: where the PC reads build.ninja, reference() and link_command() read the
recipe. Every program runs through Runner, which can be stopped and says what went wrong in words for the player."""
import glob
import json
import os
import shutil
import signal
import subprocess
import threading
import time

from . import enemyclone, enemymodule, moduletarget, playerhost
from .pckit import fill, line

PROFILE = "hodfork"
SPARE = 150 << 20          # (one module's sources, objects and library take about 60 MB)
PER_COMPILER = 900 << 20   # (memory one compiler may need, with room)


class KitError(enemymodule.ModuleBuildError):
    """Said to the player as it is."""


class Stopped(KitError):
    pass


def free_memory():
    """Bytes other programs can still get, None when it isn't known (not Linux)."""
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            return next(int(line.split()[1]) << 10 for line in f if line.startswith("MemAvailable:"))
    except (OSError, StopIteration, ValueError, IndexError):
        return None


def use(assets, kit, lib, store, programs, stop=lambda: False):
    """Builds modules with the app's kit from now on (this process). assets: the game with title update 2; kit: phone_kit's
    folder; lib: the app's libraries; store: where built modules are kept, over updates of the app too; programs:
    {"rexglue", "clang", "ld", "hodxex"}: lists, each the start of a command."""
    with open(os.path.join(kit, "recipe.json"), encoding="utf-8") as f:
        recipe = json.load(f)
    memory = free_memory()
    enemymodule.PROFILES[PROFILE] = dict(
        enemymodule.HODFORK, codegen=programs["rexglue"][0], recipe=recipe, kit_dir=kit, lib_dir=lib, programs=programs,
        build_dir=kit, entrypoint=os.path.join(assets, "default.xex"), entry_patch=os.path.join(assets, "default.xexp"),
        entry_config=os.path.join(kit, "config", "harmonyrecomp_config_tu2.toml"),
        sdk_include=os.path.join(kit, "headers", "rex"), ref_extra_sources=False,   # (the kit has them compiled: "ours")
        jobs=max(1, min((os.cpu_count() or 2) - 1, 4, 4 if memory is None else memory // PER_COMPILER)))
    enemyclone.HODXEX = programs["hodxex"][0]
    playerhost.STORE = store
    playerhost.CACHE, playerhost.WORK = os.path.join(store, "built"), os.path.join(store, "loader_work")
    playerhost.HEADERS = os.path.join(store, "headers")
    shutil.rmtree(playerhost.WORK, ignore_errors=True)   # (what a build that broke off left; one process builds at a time)
    for n in os.listdir(playerhost.CACHE) if os.path.isdir(playerhost.CACHE) else []:
        path = os.path.join(playerhost.CACHE, n)
        if ".tmp-" in n:
            shutil.rmtree(path, ignore_errors=True) if os.path.isdir(path) else os.remove(path)
    moduletarget.RUN = Runner(store, stop)


def missing(p):
    """'' when the kit has what a build needs, else what isn't there."""
    for path in [p["entry_config"], os.path.join(p["sdk_include"], "rex", "ppc", "image.h")] + [c[0] for c in p["programs"].values()]:
        if not os.path.isfile(path):
            return "the app's %s is missing: install the app again" % os.path.basename(path)
    return ""


class Runner:
    """subprocess.run for a build on the phone: stops when the player wants it, and at a full device."""

    def __init__(self, folder, stop):
        self.folder, self.stop = folder, stop
        self.builds = self.done = self.whole = 0   # (modules begun; the last one's files compiled, of how many: 0 while not known)
        self._lock = threading.Lock()

    def _begin(self, cmd):
        """Counts for the player's bar. -> whether cmd compiles one of a module's files"""
        if not isinstance(cmd, str) and "codegen" in cmd:
            self.done = self.whole = 0
            self.builds += 1
            return False
        # (a list, or on Windows, for the tests, a line with every path in quotes)
        source = cmd[cmd.index("-c") + 1] if not isinstance(cmd, str) and "-c" in cmd else cmd.rpartition(' -c "')[2].rstrip('"') \
            if isinstance(cmd, str) and ' -c "' in cmd else ""
        if source:
            with self._lock:
                if not self.whole:   # (the translator is through; beside the module's own folder it leaves one of the game's)
                    self.whole = len(glob.glob(os.path.join(glob.escape(os.path.dirname(source)), "*.cpp")))
            return True
        return False

    def __call__(self, cmd, env=None, cwd=None, **_kw):
        if self.stop():
            raise Stopped("stopped")
        os.makedirs(self.folder, exist_ok=True)
        from . import enemy_made
        short = SPARE - shutil.disk_usage(self.folder).free
        if short - enemy_made.make_room(short) > 0:   # (kept finished pictures go first)
            raise KitError("there isn't enough space on this device: %d MB have to be free" % (SPARE >> 20))
        compiles = self._begin(cmd)
        log = os.path.join(cwd or self.folder, "said_%d_%d.txt" % (os.getpid(), time.monotonic_ns()))
        try:
            with open(log, "wb") as f:   # (a file, not a pipe: a full pipe would hold the program up)
                process = subprocess.Popen(cmd, cwd=cwd, env=dict(env or os.environ, HOME=self.folder), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT)
            try:
                while process.poll() is None:
                    if self.stop():
                        raise Stopped("stopped")
                    time.sleep(0.05)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
            with open(log, encoding="utf-8", errors="replace") as f:
                said = f.read()
        finally:
            if os.path.exists(log):
                os.remove(log)
        if process.returncode in (-getattr(signal, "SIGKILL", 9), 137):
            raise KitError("Android ended the build: close other apps, keep this screen open and try again")
        if compiles:
            with self._lock:
                self.done += 1
        return subprocess.CompletedProcess(cmd, process.returncode, said, "")


# ------------------------------------------------------------------------------------------------ the recipe
def reference(p):
    """enemymodule.reference_commands of the kit: a DLL of the base game stands for every module."""
    r = p["recipe"]
    one = next(m for m in r["modules"] if m["dlc"] is None)
    return {"compiler": line(p["programs"]["clang"]), "module": one["library"][3:-3], "gen_dir": one["folder"],
            "comp": {"DEFINES": "", "INCLUDES": '-I"./generated/%s"' % one["folder"],
                     "FLAGS": line(fill(p, r["compile"] + r["module_flags"]))},
            "link": one, "link_rule": "", "compile_rule": "", "extra_sources": []}


def link_command(p, one, out, objs):
    """The command that links a module's objects, as phone_code links the game's own DLLs. one: reference()'s "link"."""
    ours = [os.path.join(p["kit_dir"], "ours", n) for n in one["ours"]]
    own = [os.path.basename(out) if a == one["library"] else a for a in one["link"]]   # (after -soname)
    args = []
    for a in p["recipe"]["link"] + own:
        args += {"{ours}": ours, "{objects}": objs}.get(a, [a])
    return line(p["programs"]["ld"] + fill(p, args + ["-o", out]))


def library_folders(p):
    """Where the libraries a module names are: the SDK's and the C++ library in the app, Android's in the kit."""
    return [p["lib_dir"], os.path.join(p["kit_dir"], "link")]
