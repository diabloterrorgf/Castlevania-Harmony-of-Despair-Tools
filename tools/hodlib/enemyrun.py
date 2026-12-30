"""An enemy's script outside the game: hodenemy_run.exe (tools/enemyrun/runner.cpp), the engine OpenHoD is built from.

  Script(lua, "snort", anims=[...])      what an enemy brings
  simulate(script, seconds, every, detail, **world)
                                         the Enemy Maker's preview: enemyai.simulate for a Lua or WebAssembly script. The
                                         room is enemyai.SimHost, as before; the script runs in the game's own engine
  compare([Case, ...])                   the converter's proof (hodlib/enemylua.py): old and new side by side, frame by frame

The exe: tools/bin/enemyrun/hodenemy_run.exe. A release ships it (tools/build_exe.py); in a checkout tools/enemyrun/build.cmd
builds it, with an OpenHoD checkout, when it is missing or older than the engine."""
import os
import subprocess
import sys
import tempfile
import threading

from . import enemyai, enemylua, helperprog, soundnames

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
EXE = os.path.join(TOOLS, "bin", "enemyrun", "hodenemy_run.exe")
BUILD = os.path.join(TOOLS, "enemyrun", "build.cmd")
FORK_TREE = os.environ.get("HOD_FORK_TREE") or os.path.join(ROOT, "recomps", "hodfork", "HarmonyRecomp-sdk")   # (as hodlib/modtest.py's)
START_TIMEOUT, STEP_TIMEOUT = 20, 10   # (seconds; a think of its own ends after 20 ms)
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class RunError(Exception):
    """The runner is missing or stopped."""


class ScriptProblem(Exception):
    """The script does not load; the text says why, with its line."""


def sources(fork):
    """What tools/enemyrun/build.cmd compiles."""
    return (helperprog.engine() + helperprog.below(os.path.join(TOOLS, "enemyrun")) + helperprog.below(os.path.join(TOOLS, "enemyai"), (".h",)) +
            helperprog.fork(fork) + [os.path.join(TOOLS, "hodproxy", "tests", "harness", "fork_stubs.inc")])


def available():
    return os.path.isfile(EXE)


def build(folder=None, fork=None, old=True):
    """Builds the runner into a folder (None: its place). old: with the old AI engine, for the proofs. -> its path."""
    fork = fork or os.environ.get("HOD_FORK_TREE") or FORK_TREE
    r = subprocess.run(["cmd", "/c", "call", BUILD, fork] + ([folder] if folder else []), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                       creationflags=_NO_WINDOW, env=dict(os.environ, HOD_OLD_AI="1" if old else "0"))
    if r.returncode:   # (never the older one: it would answer for an engine that is not there any more)
        raise RunError("the script runner could not be built: " + (r.stdout + r.stderr).strip()[-400:])
    return os.path.join(folder, os.path.basename(EXE)) if folder else EXE


def exe(build=True, fork=None):
    """The runner's path, built first in a checkout that can. RunError without one."""
    fork = fork or os.environ.get("HOD_FORK_TREE") or FORK_TREE
    have = os.path.isfile(EXE)
    if build and os.path.isfile(BUILD) and os.path.isfile(os.path.join(fork, "src", "hod", "behaviour", "bh_itemext.h")):
        try:
            helperprog.ensure(EXE, sources(fork), ["cmd", "/c", "call", BUILD, fork])
        except helperprog.BuildError as e:   # (never the older one: it would answer for an engine that is not there any more)
            raise RunError("the script runner could not be built: %s" % e)
        have = os.path.isfile(EXE)
    if not have:
        raise RunError("no script runner (tools/bin/enemyrun/hodenemy_run.exe): a release ships it; in a checkout "
                       "tools/enemyrun/build.cmd builds it from an OpenHoD checkout")
    return EXE


class Script:
    """What one kind of enemy brings, as the engine's EnemyScriptDef. code: Lua text, or a module's bytes."""
    def __init__(self, code, id, anims=(), sounds=(), shots=(), settings=(), limits=None, lets_go=(), parts=()):
        self.lets_go = list(lets_go or ())
        self.parts = list(parts or ())   # (as its data has them)
        self.code, self.id = code, id
        self.anims, self.sounds, self.shots, self.settings, self.limits = list(anims or ()), list(sounds or ()), list(shots or ()), list(settings), dict(limits or {})

    def rows(self, folder, name):
        wasm = isinstance(self.code, (bytes, bytearray))
        path = os.path.join(folder, name + (".wasm" if wasm else ".lua"))
        with open(path, "wb") as f:
            f.write(self.code if wasm else self.code.encode("utf-8"))
        out = [["wasm" if wasm else "lua", path], ["id", self.id]]
        out += [[k] + v for k, v in (("anims", self.anims), ("sounds", self.sounds), ("shots", self.shots), ("lets_go", self.lets_go)) if v]
        out += [["part", p["name"], str(p["count"])] for p in self.parts]
        out += [["setting", n, x] for n, x in self.settings] + [["limit", k, str(int(v))] for k, v in self.limits.items()]
        return out


def _write(path, rows):
    for r in rows:
        if any(c in str(x) for x in r for c in "\t\r\n"):
            raise RunError("a name has a tab or a line break in it: %r" % (r,))
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join("\t".join(str(x) for x in r) + "\n" for r in rows))


# ------------------------------------------------------------------------------------------------ the preview
class Session:
    """One script that runs. step(host): one frame of an enemy, the host an enemyai.SimHost (or alike)."""
    def __init__(self, script):
        self.log, self.state, self.steps, self.end = [], "", 0, ""
        self.tmp = tempfile.TemporaryDirectory(prefix="hodenemy_")
        self.p = None
        try:
            path = os.path.join(self.tmp.name, "script.txt")
            _write(path, [["soundnames", soundnames.names_file(self.tmp.name)]] + script.rows(self.tmp.name, "script"))
            self.p = subprocess.Popen([exe(), "serve", path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                      cwd=self.tmp.name, creationflags=_NO_WINDOW)
            with self.guard(START_TIMEOUT):
                while True:
                    ln = self.line()
                    if ln == "ready":
                        break
                    if ln.startswith("error "):
                        raise ScriptProblem(ln[6:])
                    self.other(ln)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def guard(self, seconds):
        """Ends the runner when it hangs: the read then gets its end."""
        session = self

        class Guard:
            def __enter__(self):
                self.t = threading.Timer(seconds, session.p.kill)
                self.t.daemon = True
                self.t.start()

            def __exit__(self, *_):
                self.t.cancel()
        return Guard()

    def close(self):
        p, self.p = self.p, None
        if p is not None:
            for f in (p.stdin, p.stdout):
                try:
                    f.close()
                except OSError:
                    pass
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        self.tmp.cleanup()

    def line(self):
        ln = self.p.stdout.readline()
        if not ln:
            raise RunError("the script runner stopped")
        return ln.decode("utf-8", "replace").rstrip("\r\n")

    def tell(self, text):
        try:
            self.p.stdin.write(text.encode("ascii") + b"\n")
            self.p.stdin.flush()
        except OSError:
            raise RunError("the script runner stopped") from None

    def other(self, ln):
        if ln.startswith("log "):
            self.log.append(ln[4:])

    def step(self, host, instance=1, dt=1.0 / enemyai.FPS):
        """One frame -> "RAN", "WAITED", "SKIPPED" or "DEAD" (the script is off: the log says why)."""
        with self.guard(STEP_TIMEOUT):
            self.tell("think %d %.17g" % (instance, dt))
            while True:
                ln = self.line()
                if ln.startswith("? "):
                    w = ln[2:].split(" ")
                    if w[0] == "sensor":
                        v = host.sensor(int(w[1]))
                    elif w[0] == "random":
                        v = host.random01()
                    else:
                        v = host.ext(int(w[1]), [float(x) for x in w[2:]])
                    self.tell("%.17g" % float(v or 0))
                elif ln.startswith("! "):
                    self.act(host, ln[2:])
                elif ln.startswith("done "):
                    _, self.end, steps, self.state = ln.split(" ", 3)
                    self.steps = int(steps)
                    for p in getattr(host, "_parts", ()):   # (the script has heard of the blows)
                        p["hit"] = p["broken"] = False
                    return self.end
                else:
                    self.other(ln)

    @staticmethod
    def act(host, ln):
        what, _, rest = ln.partition(" ")
        a = rest.split(" ")
        if what == "say":
            host.say(rest)
        elif what == "shoot":
            speed, angle, key = rest.split(" ", 2)
            host.shoot(key, float(speed), float(angle))
        elif what == "ext":
            host.ext(int(a[0]), [float(x) for x in a[1:]])
        elif what == "time":
            host.time_in_state = float(a[0])
        elif what == "move":
            host.move(int(a[0]), float(a[1]))
        elif what == "turn":
            host.turn()
        elif what == "own_attack":
            if hasattr(host, "attack_own"):
                host.attack_own(int(a[0]))
        elif what in ("leash", "jump"):
            getattr(host, what)(float(a[0]))
        else:   # gravity, walls, face, anim, attack
            getattr(host, what)(int(a[0]))

    def hurt(self, instance=1):
        self.tell("hurt %d" % instance)

    def gone(self, instance=1):
        self.tell("gone %d" % instance)


def simulate(script, seconds=10.0, every=6, detail=False, **world):
    """enemyai.simulate for a script: {"rows": the same rows, the state by its name; "log": what it wrote; "steps": the most
    instructions a think took; "stopped": seconds until the script was turned off, or None}. ScriptProblem: it does not load."""
    host = enemyai.SimHost(**world)
    host.part_rows = script.parts
    out, every, most, stopped = [], max(1, int(every)), 0, None
    with Session(script) as s:
        for f in range(int(seconds * enemyai.FPS)):
            end = s.step(host)
            most = max(most, s.steps)
            if end == "DEAD":
                stopped = round(f / enemyai.FPS, 2)
                break
            host.physics()
            if f % every == 0 or host.events:
                row = (round((f + 1) / enemyai.FPS, 2), round(host.x, 1), round(host.y, 1), s.state, host.events)
                out.append(row + (host.row(),) if detail else row)
                host.events = []
        return {"rows": out, "log": s.log, "steps": most, "stopped": stopped}


# ------------------------------------------------------------------------------------------------ the converter's proof
class Case:
    """One AI in the old language and its Lua. converted: hodlib/enemylua.Converted (made here when None)."""
    def __init__(self, name, src, id="enemy", base=None, sounds=None, own_shots=None, anims=None, converted=None):
        self.name, self.id, self.sounds, self.own_shots, self.src, self.base = name, id, sounds, own_shots, src, base
        self.anims = anims
        self.hai, self.meta = enemyai.compile_script(src, base=base, sounds=sounds, own_shots=own_shots)
        self.new = converted or enemylua.convert(src, id, anims=anims, base=base, sounds=sounds, own_shots=own_shots)
        self.settings = enemylua.base_settings(base)

    def rows(self, folder, n, seeds, frames, each=None):
        path = os.path.join(folder, "%d.hai" % n)
        with open(path, "wb") as f:
            f.write(self.hai)
        out = [["case", self.name], ["hai", path]]
        out += Script(self.new.lua, self.id, self.anims, self.sounds, (), self.settings).rows(folder, str(n))
        at = {s: i for i, s in enumerate(self.meta["states"])}
        out += [["state", at[old], new, int(enter)] for old, new, enter in self.new.states]
        out += [["value", self.meta["variables"].index(old), new, kind] for old, new, kind in self.new.values]
        out += [["ownshot", s] for s in self.own_shots or ()]
        return out + [["run", seeds, frames, seeds if each is None else each]]


def compare(cases, seeds=6, frames=400, timeout=900, from_states=True, copies=None, tapes=None):
    """[(name, same?, text)] of each case: both sides in the same made-up world, from the start and (from_states) from every
    state with random values. copies: [(base-game class, 1 beside its own AI | 2 instead of it)] of the cases: the whole
    engine of such a copy in a made-up game, its memory compared after every frame (tools/enemyrun/copies.h). tapes: a path for
    each case, what the old engine did is written there when both are the same (hodlib/aitraces.py)."""
    with tempfile.TemporaryDirectory(prefix="hodenemy_") as tmp:
        path = os.path.join(tmp, "cases.txt")
        rows = [["soundnames", soundnames.names_file(tmp)]]
        for n, c in enumerate(cases):
            one = c.rows(tmp, n, seeds, frames, None if from_states else 0)
            rows += one[:-1] + ([] if copies is None else [["copy", *copies[n]]]) + ([] if tapes is None else [["tape", tapes[n]]]) + one[-1:]
        _write(path, rows)
        try:
            r = subprocess.run([exe(), "compare" if copies is None else "copies", path], cwd=tmp, capture_output=True, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RunError("the comparison took over %d s" % timeout) from None
        text = r.stdout.decode("utf-8", "replace")
    out = []
    for ln in text.split("\n"):
        w = ln.split("\t", 2)
        if w[0] in ("same", "DIFFERENT"):
            out.append((w[1], w[0] == "same", w[2]))
        elif out and ln:
            out[-1] = (out[-1][0], out[-1][1], out[-1][2] + "\n" + ln)
    if len(out) != len(cases):
        raise RunError("the comparison stopped after %d of %d scripts (code %s): %s" % (len(out), len(cases), r.returncode, r.stderr.decode("utf-8", "replace")[-300:]))
    return out


def main(argv):
    """python -m hodlib.enemyrun FILE.lua ID [seconds]: the script in the preview's room, one line a row."""
    with open(argv[0], encoding="utf-8") as f:
        r = simulate(Script(f.read(), argv[1]), float(argv[2]) if len(argv) > 2 else 10.0)
    for row in r["rows"]:
        print(*row)
    print("\n".join(r["log"]))
    print("most instructions in one think: %d%s" % (r["steps"], "" if r["stopped"] is None else "; turned off after %s s" % r["stopped"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
