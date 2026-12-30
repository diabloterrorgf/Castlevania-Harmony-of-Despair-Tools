"""The game's program, made on the device from the player's own files (docs/research/ANDROID_BUILD_ON_PHONE_PLAN.md, way B).

  Code(folder, kit, lib, programs, ...).run()     translate, compile, link -> FOLDER/code/<name>/lib*.so and FOLDER/code/code.json

folder: the app's folder, with assets/ (the game with title update 2) and OpenHoD/ (installed DLC). kit: the folder
recompfork/phone_kit.py made: headers, our own part as ready objects, recipe.json. lib: the folder of the app's own libraries. programs: {"rexglue", "clang", "ld"}: lists, each
the start of a command. Only what this device needs is made: the main program, and the DLLs of the game and of the DLC that is there.

It can be stopped, or break off, at any time: an object is written under another name first and kept under a key of everything it
is made from, so the next run makes only what is missing. The same holds after new DLC or an update of the app. A finished set of
libraries is put in place in one step.

An update of the app: the recipe names each file the translator writes from the known game files, and the object it needs. The PC
worked that out when the kit was made (recompfork/phone_objects.py) and gives an object its old name when compiling proved that
the new headers change nothing in it. A file the recipe doesn't know gets a key of its source and everything in the kit. When
every object is there and the game's files are the known ones, nothing is translated either.

Time: every translated file begins with the same headers, which took more than half of all the work (measured on the PC: 1826 s of
processor time for the 600 files, 889 s with the headers read once, every object the same to the byte). So they are read once (_headers)."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

try:
    import resource
except ImportError:   # (Windows: the tests)
    resource = None

try:
    from hodlib import buildtarget
except ImportError:   # (run by itself)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from hodlib import buildtarget

SPARE = 200 << 20
PER_COMPILER = 500 << 20   # (memory one compiler may need: the largest file took 468 MB on a phone, most take half of it)
LEAVE = 1 << 30            # (memory that stays for the rest of the device)
SHORT = 700 << 20          # (with less than this left, no third compiler starts)
MOST = 8
CONTENT = os.path.join(buildtarget.FOLDER, "0000000000000000", "58410A7A", "00000002")
PACKAGE = re.compile(r"package(\d\d)\.dat$", re.I)


class CodeError(ValueError):
    """Said to the player as it is; .log has the program's own words."""

    def __init__(self, text, log=""):
        super().__init__(text)
        self.log = log


class Full(CodeError):
    """A program of ours stopped because the storage ran out: run() says so, and how much is missing."""


class Stopped(Exception):
    pass


NEARLY_NONE = 16 << 20   # (less than this is left when a step fails: that is why)
NO_ROOM = re.compile(r"no space (left )?on device|not enough space on the disk|quota exceeded", re.I)   # (as the compiler and the linker pass it on; without "left": theirs for Windows)


# The game asks for its DLLs' libraries by a bare name, which the SDK looks up beside itself: in the app's own folder. The ones made
# here lie beside the main library, so the list of them, which the translator writes, gives the full name.
BESIDE = """#include <dlfcn.h>
#include <string>
void RegisterRecompiledModules(rex::kernel::IModuleRegistry& modules);
static std::string Beside(const char* name) {
  Dl_info own{};
  const std::string path = dladdr(reinterpret_cast<const void*>(&RegisterRecompiledModules), &own) && own.dli_fname ? own.dli_fname : "";
  return path.substr(0, path.rfind('/') + 1) + name;
}
"""


def beside(text, modules):
    """The translator's module_registry.cpp with every library looked for beside the main one."""
    out, n = re.subn(r'(RegisterRecompiledModule\(\s*"[^"]+",\s*"[^"]+",\s*)("[^"]+")\)', r"\1Beside(\2).c_str())", text)
    if n != modules or text.count("#include <rex/kernel/module.h>\n") != 1:
        raise CodeError("making the program failed at the list of its parts", "%d of %d modules in\n%s" % (n, modules, text[:3000]))
    return out.replace("#include <rex/kernel/module.h>\n", "#include <rex/kernel/module.h>\n" + BESIDE)


def _digest(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(hashlib.sha256(p if isinstance(p, bytes) else p.encode()).digest())
    return h.hexdigest()[:20]


INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include\b[ \t]*(?:"([^"\n]+)"|(<)|)', re.M)
PCH, REGISTRY = "harmonyrecomp_pch.h", "module_registry.cpp"


def source(folder, name, files):
    """Stands for one translated file and the translated headers it includes. files: {name: bytes} of its folder."""
    seen, todo = {}, [name, PCH]
    while todo:
        n = todo.pop()
        if n in seen or n not in files:
            continue
        seen[n] = files[n]
        for quoted, angle in INCLUDE.findall(files[n]):
            if not quoted and not angle:   # (a name made by a macro: any header can be meant)
                todo += [h for h in files if h.endswith(".h")]
            elif quoted:
                todo.append(quoted.decode("utf-8", "replace").split("/")[-1])
    return _digest(folder, name, *(part for n in sorted(seen) for part in (n, seen[n])))


def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _drop(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _there(path):
    return bool(path) and os.path.exists(path) and os.path.getsize(path) > 0


def _keep(path, name):
    """The finished file under its name, written to the storage first: a dead battery must not leave an empty one."""
    with open(path, "rb+") as f:
        os.fsync(f.fileno())
    os.replace(path, name)


def _peak(pid):
    """The most memory a program had so far, in bytes; 0 when it isn't known."""
    try:
        with open("/proc/%d/status" % pid, encoding="ascii", errors="replace") as f:
            return int(re.search(r"VmHWM:\s+(\d+) kB", f.read())[1]) << 10
    except (OSError, TypeError):
        return 0


def _where(pid):
    """The core a program ran on last, None when it isn't known."""
    try:
        with open("/proc/%d/stat" % pid, encoding="ascii", errors="replace") as f:
            return int(f.read().rsplit(")", 1)[1].split()[36])
    except (OSError, ValueError, IndexError):
        return None


def cores():
    """How many cores this process may use: Android gives an app in the background fewer."""
    try:
        return len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        return os.cpu_count() or 2


def clocks():
    """[(MHz a core may run at now, MHz it could)], [] when it isn't known. A hot device lowers the first."""
    out = []
    for n in range(os.cpu_count() or 0):
        try:
            one = []
            for name in ("scaling_max_freq", "cpuinfo_max_freq"):
                with open("/sys/devices/system/cpu/cpu%d/cpufreq/%s" % (n, name), encoding="ascii") as f:
                    one.append(int(f.read()) // 1000)
            out.append(tuple(one))
        except (OSError, ValueError):
            return []
    return out


def worked():
    """Seconds of processor time of all programs this process started and that are over; None when it isn't known."""
    if not resource:
        return None
    used = resource.getrusage(resource.RUSAGE_CHILDREN)
    return used.ru_utime + used.ru_stime


class Device:
    """What the app says of the device while it builds (DeviceState.java): heat, battery, power saving, whether somebody looks."""
    FILE, OLD = ".build_device", 60

    def __init__(self, folder):
        self.path, self.heat, self.battery, self.saving, self.hidden, self.last = os.path.join(folder, self.FILE), None, [], False, 0.0, None

    def look(self, now):
        """now: seconds; the time since the look before counts as out of view when nobody looks."""
        gap, self.last = now - self.last if self.last is not None else 0.0, now
        try:
            if time.time() - os.path.getmtime(self.path) > self.OLD:
                return
            with open(self.path, encoding="utf-8") as f:
                said = json.load(f)
            self.heat = max(self.heat or 0, int(said["heat"]))
            if "battery" in said:
                self.battery = (self.battery or [int(said["battery"])])[:1] + [int(said["battery"]), bool(said.get("charging"))]
            self.saving = self.saving or bool(said.get("saving"))
            self.hidden += 0 if said.get("seen") else gap
        except (OSError, ValueError, KeyError, TypeError, AttributeError):   # (a build never fails for it)
            return

    def text(self):
        if self.heat is None:
            return ""
        return "; heat %d at most%s%s; %d s out of view" % (
            self.heat, "; battery %d %% to %d %%, charger %s" % (self.battery[0], self.battery[1], "in" if self.battery[2] else "out")
            if self.battery else "", "; power saving on" if self.saving else "", self.hidden)


def jobs_for(memory, count):
    """How many compilers side by side: one core stays free for the device. memory: free bytes, None when it isn't known."""
    fit = 4 if memory is None else (memory - LEAVE) // PER_COMPILER
    return max(1, min(count - 1, MOST, fit))


class Left:
    """How long a step still takes, by what it did in the last minutes: a device gets slower when it gets hot."""
    SURE, WINDOW = 120, 420   # (seconds)

    def __init__(self, whole):
        self.whole, self.seen = whole, [(0.0, 0)]

    def add(self, now, done):
        self.seen.append((now, done))
        while len(self.seen) > 2 and now - self.seen[1][0] >= self.WINDOW:
            self.seen.pop(0)

    def text(self):
        """Words for behind the step's name, "" while nothing can be said yet."""
        (start, before), (now, done) = self.seen[0], self.seen[-1]
        if now < self.SURE or done <= before or done >= self.whole:
            return ""
        minutes = (self.whole - done) * (now - start) / (done - before) / 60
        if minutes < 1.5:
            return ", about a minute left"
        return ", about %d minutes left" % (round(minutes / 5) * 5 if minutes >= 22.5 else round(minutes))


def free_memory():
    """Bytes other programs can still get, None when it isn't known."""
    if os.name == "nt":
        return _windows_memory()
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            return int(re.search(r"MemAvailable:\s+(\d+) kB", f.read())[1]) << 10
    except (OSError, TypeError):
        return None


def _windows_memory():
    """What is free of the memory and of what Windows may still promise, the smaller of both: a compiler ends when either is used up."""
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in (
            "all", "free", "all_promised", "free_promised", "all_own", "free_own", "more")]
    now = Status(length=ctypes.sizeof(Status))
    return min(now.free, now.free_promised) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(now)) else None


class Code:
    ENDED = "Android ended the build: close other apps, keep this screen open and go on"
    HERE, FULL = "on this device", "the device is full"
    LISTED = True    # (the list of the parts is compiled with them; a PC's finished program has it: pc_code.py)
    MODE = 0o500     # (Android 17 loads only libraries nobody can write to)

    def __init__(self, folder, kit, lib, programs, progress=lambda done, whole, what: None, stop=lambda: False, jobs=None, free=None):
        self.folder, self.kit, self.lib, self.programs, self.progress, self.stop = folder, kit, lib, programs, progress, stop
        with open(os.path.join(kit, "recipe.json"), encoding="utf-8") as f:
            self.recipe = json.load(f)
        self.top, self.assets = os.path.join(folder, "code"), os.path.join(folder, "assets")
        self.work, self.objects = os.path.join(self.top, "work"), os.path.join(self.top, "objects")
        self.free = free or (lambda: shutil.disk_usage(folder).free)
        self.jobs = jobs or jobs_for(free_memory(), os.cpu_count() or 2)

    def short(self):
        """The bytes that are missing for the build. The finished pictures of imported enemies (hodlib/enemy_made.py) go before it fails."""
        from hodlib import enemy_made
        short = self.needs() + SPARE - self.free()
        return short - enemy_made.make_room(short, os.path.join(self.folder, "modloader", enemy_made.FOLDER))

    # ---------------------------------------------------------------- what this device has
    def dlc(self):
        """{DLC number: [folders]} of the installed packages; their folders may have any name, and a mod's package any number."""
        out, top = {}, os.path.join(self.folder, CONTENT)
        for name in sorted(os.listdir(top)) if os.path.isdir(top) else []:
            info = os.path.join(top, name, "000info")
            for n in os.listdir(info) if os.path.isdir(info) else []:
                m = PACKAGE.match(n)
                if m:
                    out.setdefault(int(m[1]), []).append(os.path.join(top, name))
        return out

    def modules(self):
        """[(the recipe's module, its DLL on this device)] of those whose DLL is here."""
        dlc, out = self.dlc(), []
        for one in self.recipe["modules"]:
            tops = [os.path.join(self.folder, "assets")] if one["dlc"] is None else dlc.get(one["dlc"], [])
            path = next((p for p in (os.path.join(top, *one["path"].split("/")) for top in tops) if os.path.isfile(p)), None)
            if path:
                out.append((one, path))
        return out

    def _inputs(self, modules):
        """{path in the work folder: file} the translator reads."""
        out = {"assets/" + n: os.path.join(self.assets, n) for n in ("default.xex", "default.xexp")}
        for one, path in modules:
            out[one["file"]] = path
            if os.path.isfile(path + "p"):   # (its patch from the title update)
                out[one["file"] + "p"] = path + "p"
        return out

    def key(self, modules):
        """Stands for everything the libraries are made from."""
        files = self._inputs(modules)
        return _digest(self.recipe["stamp"], BESIDE, *(part for n in sorted(files) for part in (n, _read(files[n]))))

    def done(self):
        """What is in place: {"key", "stamp" (the kit's; OwnProgram.java asks for it), "folder", "libraries": {name: size}}, or None."""
        try:
            with open(os.path.join(self.top, "code.json"), encoding="utf-8") as f:
                state = json.load(f)
            lib = os.path.join(self.top, state["folder"])
            return state if state["libraries"] and all(
                os.path.getsize(os.path.join(lib, n)) == size for n, size in state["libraries"].items()) else None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def ready(self):
        """The program for exactly these files is there."""
        state = self.done()
        return bool(state) and state["key"] == self.key(self.modules())

    def _registry(self, modules):
        """Stands for the text of the list of the parts, but for what the translator wrote it with."""
        return _digest(self.recipe["registry"][0], *(part for one, _ in modules for part in (one["library"], one["manifest"])))

    def plan(self, modules=None):
        """{generated folder: {file: its object}}, known without translating anything; None when the game's files aren't those the
        kit was made with. The object is None where only a translation can tell it."""
        modules = self.modules() if modules is None else modules
        known, inputs = self.recipe.get("objects"), self.recipe.get("inputs", {})
        folders = [self.recipe["main"]["folder"]] + [one["folder"] for one, _ in modules]
        if not known or any(f not in known for f in folders):
            return None
        here = {n: _digest(_read(path)) for n, path in self._inputs(modules).items()}
        if here != {n: d for n, d in inputs.items() if n in here or n[:-1] in here}:   # (also when a patch, "...p", is missing here)
            return None
        out = {f: {n: os.path.join(self.objects, key + ".o") for n, (_, key) in known[f].items()} for f in folders}
        if not self.LISTED:
            return out
        last = (self.done() or {}).get("registry")
        out[folders[0]][REGISTRY] = self._listed(last[1]) if last and last[0] == self._registry(modules) else None
        return out

    def _listed(self, what):
        return os.path.join(self.objects, _digest(self.recipe["registry"][1], what) + ".o")

    def missing(self):
        """(parts to make, all parts) when this is an update of a program made here before, else None."""
        plan = self.plan() if self.done() else None
        return plan and (sum(not _there(o) for files in plan.values() for o in files.values()), sum(map(len, plan.values())))

    # ---------------------------------------------------------------- the programs
    def _report(self, text):
        """Adds to the report. A build never fails for it."""
        try:
            with open(os.path.join(self.top, "report.txt"), "a", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            pass

    def _note(self, what, start, files, most, before, device):
        """One line for the report the player can share (FilesActivity.java): how long a step took, how many files, the most memory
        one program had. Nothing about the player or their files."""
        used = "" if before is None else "; %d s of processor time" % (worked() - before)
        self._report("%s: %d s, %d files, %d side by side, %d MB at most in one%s%s\n" % (
            what, time.monotonic() - start, files, self.jobs, most >> 20, used, device.text()))

    def _how(self, start, done, whole, ran):
        """One line now and then: how far, on which cores, how fast they may run. It tells a hot device from one that keeps the build
        on its slow cores. ran: {core: how often a compiler was seen on it}."""
        said, speed = sum(ran.values()), clocks()
        self._report("  after %d s: %d %%, %d cores allowed%s%s\n" % (
            time.monotonic() - start, 100 * done // whole, cores(),
            "".join("; core %d %d %%" % (n, 100 * ran[n] // said) for n in sorted(ran)),
            "; MHz allowed %s" % " ".join("%d/%d" % one for one in speed) if speed else ""))

    def _all(self, tasks, what, base, share):
        """Runs [(name, args, weight, when done)] side by side. base, share: their part of the whole's 1000 steps."""
        environment = dict(os.environ, TMPDIR=self.work, HOME=self.work)
        whole, done, running, tasks = sum(t[2] for t in tasks) or 1, 0, [], list(reversed(tasks))
        self.progress(base, 1000, what)
        start, files, most, looked, ended = time.monotonic(), len(tasks), 0, 0.0, " (stopped or failed)"
        left, ran, told, before, device, asked, begun = Left(whole), {}, 60, worked(), Device(self.folder), 0.0, 0
        device.look(start)
        try:
            while tasks or running:
                if self.stop():
                    raise Stopped()
                while tasks and len(running) < self.jobs and (len(running) < 2 or (free_memory() or SHORT) >= SHORT):
                    task = tasks.pop()
                    begun += 1
                    path = os.path.join(self.work, "said_%d.txt" % begun)   # (a file, not a pipe: a full pipe would hold it up)
                    with open(path, "wb") as f:
                        running.append((subprocess.Popen(task[1], cwd=self.work, stdin=subprocess.DEVNULL, stdout=f,
                                                         stderr=subprocess.STDOUT, env=environment), task, path))
                for one in [r for r in running if r[0].poll() is not None]:
                    running.remove(one)
                    process, (name, args, weight, then), path = one
                    said = _read(path).decode("utf-8", "replace")
                    os.remove(path)
                    if process.returncode:
                        killed = process.returncode in (-9, 137)
                        if "-include-pch" in args and not killed:   # (once more, and it reads the headers itself)
                            at = args.index("-include-pch")
                            tasks.append((name, args[:at] + args[at + 2:], weight, then))
                            self._report("%s: again without the shared headers\n" % name)
                            continue
                        full = NO_ROOM.search(said) or self.free() < NEARLY_NONE   # (now: what the others write is taken away after this)
                        raise (Full if full and not killed else CodeError)(self.ENDED if killed else "making the program failed at %s" % name,
                                        "%s\nended with %s\n%s" % (" ".join(args)[:3000], process.returncode, said[-6000:]))
                    then()
                    done += weight
                    left.add(time.monotonic() - start, done)
                    self.progress(base + share * done // whole, 1000, what + left.text())
                if time.monotonic() - looked > 0.5:
                    looked = time.monotonic()
                    most = max([most] + [_peak(r[0].pid) for r in running])
                    for core in (_where(r[0].pid) for r in running):
                        if core is not None:
                            ran[core] = ran.get(core, 0) + 1
                    if looked - asked > 10:
                        asked = looked
                        device.look(looked)
                    if looked - start >= told:
                        told += 300
                        self._how(start, done, whole, ran)
                        ran = {}
                time.sleep(0.02)
            ended = ""
        finally:
            for process, _, _ in running:
                process.kill()
            for process, _, path in running:
                process.wait()
                _drop(path)
            device.look(time.monotonic())
            self._note(what + ended, start, files, most, before, device)

    # ---------------------------------------------------------------- the steps
    def _translate(self, modules):
        for name in ("assets", "generated"):
            shutil.rmtree(os.path.join(self.work, name), ignore_errors=True)
        for n, source in self._inputs(modules).items():
            path = os.path.join(self.work, *n.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            shutil.copyfile(source, path)
        for n in os.listdir(os.path.join(self.kit, "config")):
            shutil.copyfile(os.path.join(self.kit, "config", n), os.path.join(self.work, n))
        for one in [self.recipe["main"]] + [one for one, _ in modules]:   # (which function goes to which file: as before the update)
            kept = os.path.join(self.kit, "partition", one["folder"] + ".json")
            if os.path.isfile(kept):
                os.makedirs(os.path.join(self.work, "generated", one["folder"]))
                shutil.copyfile(kept, os.path.join(self.work, "generated", one["folder"], "codegen.partition.json"))
        with open(os.path.join(self.work, "manifest.toml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(self.recipe["manifest"] + "".join(one["manifest"] for one, _ in modules))
        self._all([("the translation", self.programs["rexglue"] + ["codegen", "--threads", str(min(self.jobs, 4)), "manifest.toml"], 1, lambda: None)],
                  "Translating the game's program", 0, 100)
        path = os.path.join(self.work, "generated", self.recipe["main"]["folder"], REGISTRY)
        if modules and self.LISTED:
            text = beside(_read(path).decode("utf-8"), len(modules))
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

    def _fill(self, args, **more):
        out = []
        for a in args:
            if a in ("{objects}", "{ours}"):
                out += more[a[1:-1]]
            else:
                out.append(a.replace("{kit}", self.kit).replace("{lib}", self.lib))
        return out

    def folders(self, modules):
        """[(generated folder, the options its files have of their own)]"""
        return [(self.recipe["main"]["folder"], [])] + [(m["folder"], self.recipe["module_flags"]) for m, _ in modules]

    def sources(self, folder):
        """[(translated file, what stands for it, its size)]"""
        top = os.path.join(self.work, "generated", folder)
        files = {n: _read(os.path.join(top, n)) for n in sorted(os.listdir(top)) if n.endswith((".h", ".cpp"))}
        return [(n, source(folder, n, files), len(files[n])) for n in files if n.endswith(".cpp") and (self.LISTED or n != REGISTRY)]

    def command(self, folder, flags, name, what, to, ready=None):
        """what: ["-c"], or what else the compiler shall do with the file. An option that isn't about includes belongs in the recipe:
        phone_objects.py wouldn't see it here, and old objects would stay. ready: what _headers made."""
        return self.programs["clang"] + self._fill(self.recipe["compile"] + flags) + [
            "-I.", "-Igenerated/" + folder] + (["-include-pch", ready] if ready else []) + [
            "-include", "generated/%s/%s" % (folder, PCH)] + what + ["generated/%s/%s" % (folder, name), "-o", to]

    def _shared(self, folders):
        """The includes every translated file begins with, "" when they can't be read before the rest: when two parts of the game have
        different ones, or when a header of the SDK's asks for a value that each part defines before them."""
        texts, names = set(), set()
        for folder, _ in folders:
            text = _read(os.path.join(self.work, "generated", folder, PCH)).decode("utf-8", "replace")
            top = re.split(r"(?m)^[ \t]*#[ \t]*(?:el)?if", text)[0].splitlines()
            texts.add("".join(line + "\n" for line in top if re.match(r"#include <[^>]+>$", line)))
            if any(line.startswith("#") and not re.match(r"#(?:include <[^>]+>|pragma once|define \w+(?: .*)?)$", line) for line in top):
                return ""
            names.update(re.findall(r"(?m)^#define (\w+)", "\n".join(top)))
        if len(texts) != 1:
            return ""
        asks = re.compile(rb"\b(?:%s)\b" % b"|".join(sorted(n.encode() for n in names))) if names else None
        for d, _, files in os.walk(os.path.join(self.kit, "headers", "rex")) if asks else ():
            if any(asks.search(_read(os.path.join(d, n))) for n in files):
                return ""
        return texts.pop()

    def _headers(self, folders):
        """Reads the shared headers once for each set of options. -> {options: the file for command()}, {} when it can't be done: then
        every file reads them itself."""
        shared = self._shared(folders)
        if not shared:
            self._report("Every file reads the headers itself\n")
            return {}
        out = {tuple(flags): os.path.join(self.work, "headers%d.pch" % n) for n, flags in enumerate(sorted({tuple(f) for _, f in folders}))}
        with open(os.path.join(self.work, "headers.h"), "w", encoding="utf-8", newline="\n") as f:
            f.write("#pragma once\n" + shared)
        try:   # (instantiate: what the headers themselves use of templates is made once too, a third of the gain)
            self._all([("the headers", self.programs["clang"] + self._fill(self.recipe["compile"] + list(flags)) + [
                "-fpch-instantiate-templates", "-x", "c++-header", "headers.h", "-o", path], 1, lambda: None) for flags, path in out.items()],
                "Reading the program's headers", 100, 0)
        except CodeError as e:
            self._report("%s\nEvery file reads the headers itself\n" % e.log[-1000:].replace(self.folder, "."))
            return {}
        return out

    def _compile(self, folders, update):
        """-> ({generated folder: [its objects]}, what stands for the list of the parts). Largest first: the last ones then end
        together. update: there was a program before."""
        out, tasks, registry = {}, [], None
        os.makedirs(self.objects, exist_ok=True)
        for folder, flags in folders:
            out[folder], known = [], self.recipe.get("objects", {}).get(folder, {})
            for n, what, size in self.sources(folder):
                if n == REGISTRY and "registry" in self.recipe:
                    registry, path = what, self._listed(what)
                else:
                    was, key = known.get(n, (None, None))
                    path = os.path.join(self.objects, (key if was == what else _digest(self.recipe["compiler"], what)) + ".o")
                out[folder].append(path)
                if not _there(path):
                    tasks.append((folder, flags, n, path, size))
        ready = self._headers(folders) if len(tasks) > 3 else {}
        tasks = [("%s/%s" % (folder, n), self.command(folder, flags, n, ["-c"], path + ".part", ready.get(tuple(flags))), size + (40000 if ready else 650000),
                  lambda path=path: _keep(path + ".part", path)) for folder, flags, n, path, size in tasks]   # (the weight: measured)
        tasks.sort(key=lambda t: -t[2])
        self._all(tasks, "Updating the game's program: %d of %d parts" % (len(tasks), sum(map(len, out.values()))) if update
                  else "Compiling the game's program", 100, 870)
        return out, registry

    def _link(self, modules, objects, to):
        tasks = []
        for one in [self.recipe["main"]] + [m for m, _ in modules]:
            args = self.programs["ld"] + self._fill(
                self.recipe["link"] + one["link"], objects=objects[one["folder"]], ours=[os.path.join(self.kit, "ours", n) for n in one["ours"]])
            listed = os.path.join(self.work, "link_%s.txt" % one["folder"])
            with open(listed, "w", encoding="utf-8") as f:
                f.write("\n".join('"%s"' % a.replace("\\", "/") for a in args[len(self.programs["ld"]):]
                                  + ["-o", os.path.join(to, one["library"])]))
            tasks.append((one["library"], self.programs["ld"] + ["@" + listed], 1, lambda: None))
        self._all(tasks, "Putting the program together", 970, 30)

    def needs(self):
        """Bytes a run writes at most, beside what is there. Takes the leftovers of a broken-off run away first: they are no use
        and would count as used space, here and on the app's page."""
        self._tidy(self.done())
        there = sum(os.path.getsize(os.path.join(self.objects, n)) for n in os.listdir(self.objects)) if os.path.isdir(self.objects) else 0
        return max(self.recipe["space"] - there, self.recipe["space"] // 2)

    def _tidy(self, state):
        """Takes away what a run that broke off left, but for the objects: it is made anew and would only count as used space."""
        shutil.rmtree(self.work, ignore_errors=True)
        for n in os.listdir(self.top) if os.path.isdir(self.top) else []:
            if n.startswith("lib-") and not (state and n == state["folder"]):
                shutil.rmtree(os.path.join(self.top, n), ignore_errors=True)
        for n in os.listdir(self.objects) if os.path.isdir(self.objects) else []:
            if n.endswith((".part", ".tmp")):   # (.tmp: the compiler's own, while it writes)
                _drop(os.path.join(self.objects, n))

    def run(self):
        """-> what was done, in words. Raises CodeError with words for the player, or Stopped. Not while the game runs: it loads
        its DLLs from the finished folder when it needs them, and an older one goes when a new one is in place."""
        try:
            return self._run()
        except Full as e:
            raise CodeError(self._full(), e.log) from e
        except OSError as e:
            if e.errno == 28:
                raise CodeError(self._full()) from e
            raise CodeError("a file can't be read or written (%s): try again" % (e.strerror or "unknown reason"), repr(e)) from e

    def _full(self):
        """The storage ran out in the middle. What is compiled stays and counts, so less is missing than at the beginning."""
        try:
            short = self.short()
        except OSError:
            short = 0
        return "%s: free %s, then go on. What is made already stays" % (self.FULL, "%d MB more" % ((short >> 20) + 1) if short > 0 else "some space")

    def _run(self):
        modules = self.modules()
        key = self.key(modules)
        state = self.done()
        if state and state["key"] == key:
            self._tidy(state)
            return "The game's program is in place."
        short = self.short()
        if short > 0:
            raise CodeError("there isn't enough space %s: %d MB more are needed" % (self.HERE, (short >> 20) + 1))
        os.makedirs(self.work, exist_ok=True)
        self._report("\nStart: %d of %d parts of the game are here, %s MB of memory free, %d MB of storage free\n" % (
            len(modules) + 1, len(self.recipe["modules"]) + 1, "?" if free_memory() is None else free_memory() >> 20, self.free() >> 20))
        fresh = os.path.join(self.top, "lib-" + key)
        plan = self.plan(modules)
        if plan and all(_there(o) for files in plan.values() for o in files.values()):
            self._report("Nothing to translate or compile: all %d files are here\n" % sum(map(len, plan.values())))
            objects, registry = {folder: [files[n] for n in sorted(files)] for folder, files in plan.items()}, (state or {}).get("registry")
        else:
            self._translate(modules)
            objects, what = self._compile(self.folders(modules), bool(state))
            registry = [self._registry(modules), what] if what else None
        os.makedirs(fresh)
        self._link(modules, objects, fresh)
        libraries = {}
        for n in sorted(os.listdir(fresh)):
            with open(os.path.join(fresh, n), "rb+") as f:
                os.fsync(f.fileno())
                libraries[n] = os.fstat(f.fileno()).st_size
            os.chmod(os.path.join(fresh, n), self.MODE)
        path = os.path.join(self.top, "code.json")
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump({"key": key, "stamp": self.recipe["stamp"], "folder": os.path.basename(fresh), "libraries": libraries,
                       "registry": registry}, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".new", path)   # (from here on the new set counts)
        keep = {p for all_of in objects.values() for p in all_of}
        for n in os.listdir(self.objects):   # (objects of an older game program or compiler)
            if os.path.join(self.objects, n) not in keep:
                os.remove(os.path.join(self.objects, n))
        self._tidy({"folder": os.path.basename(fresh)})
        return "The game's program is made: %d parts." % len(libraries)
