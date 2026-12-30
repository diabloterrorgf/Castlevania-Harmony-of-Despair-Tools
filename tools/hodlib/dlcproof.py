"""The proof for copies of DLC enemies on the official module (T-em-script-enemies step 10): tools/enemyrun/dlc_run.cpp, built and run.

  compare([Copy, ...])   each in a made-up game, the old engine (tools/enemyai/hodai_engine.cpp, as it was built into the copy's
                         own module) on the bytecode beside the new one (hodai_dlc.h) on the Lua: [(name, same?, text)]

It needs what the runner needs (hodlib/enemyrun.py), this PC's DLC files (their code is unpacked, read only) and the game's code with
its title update as a flat image: HOD_GAME_IMAGE, else work/re/default_image.bin. missing() says what is not there."""
import glob
import hashlib
import os
import struct
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

from . import enemyai, enemyclone, enemylua, enemymodule, enemyrun, library, soundnames

HERE = enemyrun.HERE
SRC = os.path.join(enemyrun.TOOLS, "enemyrun")
AI = os.path.join(enemyrun.TOOLS, "enemyai")
JOBS = 4
AREA = 0x8A000000   # (where dlc_run.cpp puts the old module's AI area)
SCALED, SCALE = ("DLL_FCbat", "DLL_FCzombi", "DLL_FCdeath"), 1.4   # (built a second time, as a copy of another size)
MODES = {"original": 0, "extend": 1, "replace": 2}


def game_image():
    return os.environ.get("HOD_GAME_IMAGE") or os.path.join(enemyrun.ROOT, "work", "re", "default_image.bin")


def official():
    """{module name in lower case: its file in this PC's DLC}."""
    out = {}
    for f in library.official_folders():
        for p in glob.glob(os.path.join(glob.escape(f), "dll", "enemy", "*.dll")):
            out[os.path.splitext(os.path.basename(p))[0].lower()] = p
    return out


def missing():
    if not os.path.isfile(game_image()):
        return "the game's code (%s)" % game_image()
    have = official()
    lost = [b for b in enemyclone.THINK if b.lower() not in have]
    return "the DLC enemies' files (%s)" % ", ".join(lost[:4]) if lost else ""


def _tool():
    top = os.environ.get("HOD_TOOLCHAIN") or os.path.join(enemyrun.ROOT, "toolchain")
    return os.path.join(top, "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin")


def old_builds():
    """[(base, what is added to its name, size, made a boss)]: every way the old engine is built here."""
    out = []
    for b in sorted(enemyclone.THINK):
        out.append((b, "", 1.0, False))
        if b not in enemymodule._boss_bases():
            out.append((b, "_boss", 1.0, True))
        if b in SCALED:
            out.append((b, "_scaled", SCALE, False))
    return out


def old_defines(base, scale=1.0, boss=False):
    """The defines the old engine was built with for a copy of `base` (hodlib/enemymodule.build), its image where the official one is."""
    ec, image = enemyclone, (enemyclone.THINK[base] & 0xFFFF0000) - 0x10000
    out = " -DHODAI_AI_AREA=0x%08Xu -DHODAI_BASE_BOX=%d -DHODAI_BOX_IN_THINK=%d" % (
        AREA, ec.COLLISION.get(base, 0), int(base in ec.COLLISION_IN_THINK))
    out += enemymodule.box_defines(base, scale) + " -DHODAI_FLIP_LEFT=%d -DHODAI_FLIP_RIGHT=%d" % ec.flip_of(base)
    out += " -DHODAI_NO_FLIP=%d" % int(base in ec.NO_FLIP)
    if base in ec.FUMA_TRIO:
        out += " -DHODAI_FUMA=%d" % ec.FUMA_TRIO[base]
    if base in ec.ROOM_X:
        out += " -DHODAI_ROOM_X=%d -DHODAI_ROOM_X_IMAGE=0x%08Xu" % (ec.ROOM_X[base], image)
    if base in ec.START_HIDDEN:
        out += " -DHODAI_START_HIDDEN=1"
    if base in ec.OWN_STATE:
        out += " -DHODAI_OWN_STATE=%d" % ec.OWN_STATE[base]
    if base in ec.OWN_TRIPS:
        out += " -DHODAI_OWN_TRIPS=%d" % ec.OWN_TRIPS[base][0]
    out += " -DHODAI_MADE_BOSS=1" if boss else ""   # (hodlib/enemymodule.build)
    out += enemymodule.hit_record_defines(base) + enemymodule.touch_flags_define(base)
    own = enemymodule.own_function_defines(base, image, image, None, None, has=lambda a: True)
    # (its code that unpacks an online host's point is mended for the official module already: src/hod/wideplace)
    return (out + own).split(" -DHODAI_WIDE_")[0].split()


def _run(cmd, env):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", env=env, creationflags=enemyrun._NO_WINDOW)
    if r.returncode:
        raise enemyrun.RunError("%s\n%s" % (" ".join(cmd)[-300:], (r.stdout + r.stderr)[:3000]))


def _env():
    r = subprocess.run('cmd /c ""%s" >nul 2>nul && set"' % os.path.join(enemyrun.TOOLS, "vsenv.cmd"), capture_output=True, text=True, errors="replace",
                       creationflags=enemyrun._NO_WINDOW)
    return dict(ln.split("=", 1) for ln in r.stdout.splitlines() if "=" in ln)


def exe(fork=None, old=None):
    """The proof's program, built when its sources changed (objects kept in %TEMP%/hod_dlcproof). old: with the old engines (None:
    when their source is there); without them it can only replay what they did (hodlib/aitraces.py)."""
    old = os.path.isfile(os.path.join(AI, "hodai_engine.cpp")) if old is None else old
    fork = fork or os.environ.get("HOD_FORK_TREE") or enemyrun.FORK_TREE
    bh = os.path.join(enemyrun.TOOLS, "hodproxy", "behaviour")
    top = os.path.join(tempfile.gettempdir(), "hod_dlcproof")
    os.makedirs(top, exist_ok=True)
    clang = os.path.join(_tool(), "clang++.exe")
    base_flags = ["-O2", "-w", "-D_CRT_SECURE_NO_WARNINGS", "-fms-runtime-lib=static"]
    w3 = open(os.path.join(bh, "vendor", "flags.txt"), encoding="ascii").read().split()

    def sha(paths, more=""):
        h = hashlib.sha256(more.encode())
        for p in paths:
            h.update(open(p, "rb").read())
        return h.hexdigest()[:20]

    guest = os.path.join(SRC, "dlc_guest.h")
    engine = [os.path.join(AI, n) for n in ("hodai_engine.cpp", "hodai_game.h", "hodai_sound.h", "hodai_vm.h")]
    names, jobs, objs = [], [], []
    for base, tail, scale, boss in old_builds() if old else ():
        names.append(base + tail)
        d = old_defines(base, scale, boss) + ["-DHODAI_THINK=dlc_old_" + base + tail, "-Dstart_parts=start_parts_" + base + tail,   # (its one name that would clash)
                                        "-DHODAI_THINK_IMP=dlc_own_think", '-DHODAI_HEADER="dlc_guest.h"']
        o = os.path.join(top, "%s_%s.o" % (base + tail, sha(engine + [guest], " ".join(d))))
        jobs.append((o, [clang, "-c", *base_flags, "-std=c++20", "-I", SRC, *d, engine[0]]))
    for sub in ("lua", "wasm3"):
        for p in sorted(glob.glob(os.path.join(glob.escape(os.path.join(bh, sub)), "*.c"))):
            f = ["-std=c99"] + (w3 if sub == "wasm3" else [])
            heads = glob.glob(os.path.join(glob.escape(os.path.join(bh, sub)), "*.h"))
            o = os.path.join(top, "%s_%s_%s.o" % (sub, os.path.basename(p)[:-2], sha([p] + sorted(heads), " ".join(f))))
            jobs.append((o, [os.path.join(_tool(), "clang.exe"), "-c", *base_flags, *f, p]))
    inc = os.path.join(top, "dlc_old.inc")   # (of the build with the old ones only)
    text = "".join("HOD_DLC_OLD(%s)\n" % n for n in names)
    if old and (not os.path.isfile(inc) or open(inc, encoding="ascii").read() != text):
        open(inc, "w", encoding="ascii", newline="\n").write(text)
    items = os.path.join(fork, "src", "hod", "items", "items.cpp")
    heads = [p for d in (bh, SRC, AI, os.path.join(enemyrun.TOOLS, "hodproxy"), os.path.join(fork, "src", "hod", "behaviour"), os.path.dirname(items))
             for p in sorted(glob.glob(os.path.join(glob.escape(d), "*"))) if p.endswith((".h", ".inc", ".cpp")) and os.path.isfile(p)]
    f = ["-std=c++20", *w3, "-DHOD_FORK_HOST=1", "-DHOD_WASM_AOT=0", "-DHOD_OLD_AI=%d" % old, "-Wno-undefined-internal", "-I", os.path.join(fork, "src", "hod", "behaviour", "proxy", "hodproxy", "behaviour"),
         "-I", os.path.join(fork, "src", "hod", "behaviour"), "-I", SRC, "-I", top]
    key = sha(heads, text + " ".join(f))
    for p, n in ((os.path.join(SRC, "dlc_run.cpp"), "run"), (items, "items")):
        jobs.append((os.path.join(top, "%s_%s.o" % (n, key)), [clang, "-c", *base_flags, *f, p]))
    objs = [o for o, _ in jobs]
    out = os.path.join(top, "hodenemy_dlc_%s.exe" % hashlib.sha256("".join(objs).encode()).hexdigest()[:20])
    if os.path.isfile(out):
        return out
    env, todo = _env(), [(o, c) for o, c in jobs if not os.path.isfile(o)]

    def one(job):
        o, c = job
        _run(c + ["-o", o + ".tmp"], env)
        os.replace(o + ".tmp", o)
    with ThreadPoolExecutor(JOBS) as ex:
        list(ex.map(one, todo))
    _run([clang, "-fuse-ld=lld", "-fms-runtime-lib=static", *objs, "-o", out + ".tmp.exe", "-lkernel32", "-lshell32"], env)
    os.replace(out + ".tmp.exe", out)
    for p in glob.glob(os.path.join(glob.escape(top), "*")) if old else ():   # (what no build uses any more)
        if p not in objs + [out, inc] and not p.endswith(".img"):
            try:
                os.remove(p)
            except OSError:
                pass
    return out


def images(moved=0):
    """[(name, address, path)] of the flat images: each DLC enemy's module and the game's code; with `moved`, also each module as it is
    when it was loaded that far from its own base ("<name>+moved")."""
    top, have, out = os.path.join(tempfile.gettempdir(), "hod_dlcproof"), official(), [("exe", 0x82000000, game_image())]
    os.makedirs(top, exist_ok=True)

    def one(base):
        src = have[base.lower()]
        p = os.path.join(top, "%s_%s.img" % (base, hashlib.sha256(open(src, "rb").read()).hexdigest()[:16]))
        if not os.path.isfile(p):
            img = enemyclone.unpack(src)
            with open(p + ".tmp", "wb") as f:
                f.write(img)
            os.replace(p + ".tmp", p)
        return base, (enemyclone.THINK[base] & 0xFFFF0000) - 0x10000, p

    def elsewhere(it):
        base, at, p = it
        q = p[:-4] + "_%X.img" % moved
        if not os.path.isfile(q):
            with open(p, "rb") as f:
                img = f.read()
            with open(have[base.lower()], "rb") as f:
                plain, _rep = enemyclone.clone(f.read(), img, at + moved, {})
            with open(q + ".tmp", "wb") as f:
                f.write(plain[len(plain) - max(len(img), enemyclone.AI_OFFSET + enemyclone.AI_SIZE):][:len(img)])
            os.replace(q + ".tmp", q)
        return base + "+moved", at + moved, q
    with ThreadPoolExecutor(JOBS) as ex:
        mods = list(ex.map(one, sorted(enemyclone.THINK)))
        return out + mods + (list(ex.map(elsewhere, mods)) if moved else [])


class Copy:
    """One copy: its base, how its script runs ("original": it has none), and what is its own besides. bank_at: the frame its sound bank is loaded."""
    def __init__(self, case, base, mode, gravity=None, sounds=(), boss=None, scale=1.0, bank_at=200):
        self.case, self.base, self.mode, self.gravity, self.sounds, self.boss, self.scale, self.bank_at = case, base, mode, gravity, sounds, boss, scale, bank_at

    def area(self):
        """The 64 KB beside the old module's image (enemyclone.write_ai, write_gravity, write_sounds)."""
        x = b"XEX2" + bytes(4) + struct.pack(">I", 16) + bytes(4 + enemyclone.AI_OFFSET + enemyclone.AI_SIZE)
        x = enemyclone.write_ai(x, self.mode, self.case.hai if self.mode != "original" else None)
        x = enemyclone.write_gravity(x, self.gravity)
        x = enemyclone.write_sounds(x, "TAG1" if self.sounds else None, len(self.sounds))
        return x[16 + enemyclone.AI_OFFSET:][:enemyclone.AI_SIZE]

    def made_boss(self):
        return self.boss is True and self.base not in enemymodule._boss_bases()

    def old(self):
        """Which build of the old engine it runs on (old_builds)."""
        return self.base + ("_boss" if self.made_boss() else "") + ("" if self.scale == 1.0 else "_scaled")


def compare(copies, seeds=6, frames=1800, timeout=1800, judge=None, moved=0, tapes=None):
    """judge: instead of the comparison, what dlc_run.cpp looks at: "trips" (its script leaves its enemy's own leaps and flights alone),
    "paces" / "stays" (its script's patrol / chase at the end of a leash of 60). tapes: as enemyrun.compare's. moved: the new engine's module lies that far from its own base."""
    program, imgs = exe(), images(moved)
    # (a module's variables stay from one object to the next, as in the game: each module runs one case in a process)
    lots, turn = [], {}
    for i, c in enumerate(copies):
        n = turn[c.old()] = turn.get(c.old(), -1) + 1
        while len(lots) <= n:
            lots.append([])
        lots[n].append(i)
    lots = [x[k:k + 12] for x in lots for k in range(0, len(x), 12)]

    def one(numbers):
        lot = [copies[i] for i in numbers]
        with tempfile.TemporaryDirectory(prefix="hodenemy_") as tmp:
            rows = [["soundnames", soundnames.names_file(tmp)]] + [["image", n, "%X" % a, p] for n, a, p in imgs]
            for n, c in enumerate(lot):
                path = os.path.join(tmp, "%d.area" % n)
                with open(path, "wb") as f:
                    f.write(c.area())
                box, walk = enemyclone.fly_box(c.base, c.scale), enemyclone.walk_box(c.base, c.scale) or (0, 0, 0, 0)
                got = c.case.rows(tmp, n, seeds, frames, 0)
                if tapes:
                    got.insert(-1, ["tape", tapes[numbers[n]]])
                rows += got[:-1] + [["dlc", c.base, MODES[c.mode], path, c.gravity or 0, "TAG1" if c.sounds else "-", len(c.sounds), 1 if c.made_boss() else -1, c.old(), *box, *walk, c.bank_at], [judge] + got[-1][1:] if judge else got[-1]]
            path = os.path.join(tmp, "cases.txt")
            enemyrun._write(path, rows)
            r = subprocess.run([program, path], cwd=tmp, capture_output=True, stdin=subprocess.DEVNULL, creationflags=enemyrun._NO_WINDOW, timeout=timeout,
                               env=dict(os.environ, HOD_DLC_MOVED="%X" % moved))
        out = []
        for ln in r.stdout.decode("utf-8", "replace").split("\n"):
            w = ln.split("\t", 2)
            if w[0] in ("same", "DIFFERENT"):
                out.append((w[1], w[0] == "same", w[2]))
            elif out and ln:
                out[-1] = (out[-1][0], out[-1][1], out[-1][2] + "\n" + ln)
        if len(out) != len(lot):
            raise enemyrun.RunError("the comparison stopped after %d of %d (code %s): %s" % (len(out), len(lot), r.returncode, r.stderr.decode("utf-8", "replace")[-300:]))
        return out
    with ThreadPoolExecutor(JOBS) as ex:
        got = list(ex.map(one, lots))
    out = [None] * len(copies)
    for lot, res in zip(lots, got):
        for k, x in enumerate(res):
            out[lot[k]] = x
    return out
