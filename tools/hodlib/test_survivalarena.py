"""Survival arena outside the game: the built-in .hodmod parses and checks, players can't add one like it, the watcher
swaps the arena into a fake game's stage list only in Survival and only between stages, and puts the game's own order
back after; installed packages are read for arenas and one is picked. Nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_survivalarena.py"""
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, survivalarena as sa  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib.library import BASE_DEFS  # noqa: E402
from hodlib.stage import SetFile, StageDef  # noqa: E402
from modloader import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

out = []
MOD = os.path.join(TOOLS, "modloader", "mods", "survival-arena.hodmod")


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def raises(fn, text=""):
    try:
        fn()
    except (hodmod.PatchError, ValueError) as e:
        return text in str(e)
    return False


# ---------------------------------------------------------------- the mod and the format
m = make_hodmods.stamp_uuids(make_hodmods.survival_arena())
p = hodmod.parse_manifest(m)
ok("the mod parses with a survival_arena block and no groups", p["survival_arena"] == {"families": ["harmonyrecomp"]}
   and not p["groups"] and p["stage_time"] is None)
ok("its built file matches the maker", hodmod.Patch(MOD).m["survival_arena"] == p["survival_arena"])
ok("survival_arena without the capability is refused",
   raises(lambda: hodmod.parse_manifest(dict(m, needs=["memory-patch"])), "without naming it in needs"))
ok("the capability without the block is refused",
   raises(lambda: hodmod.parse_manifest({k: v for k, v in m.items() if k != "survival_arena"}), "no survival_arena block"))
ok("bad families are refused", raises(lambda: hodmod.parse_manifest(dict(m, survival_arena={"families": ["xbox"]})),
                                      "survival_arena"))
ok("extra keys are refused", raises(lambda: hodmod.parse_manifest(dict(m, survival_arena={"families": ["harmonyrecomp"],
                                                                                          "x": 1})), "survival_arena"))
mods = hodmods.Mods(os.path.join(TOOLS, "modloader", "mods"), tempfile.mkdtemp(), lambda *a: {}, lambda *a: None, lambda c: None)
ok("a player's own mod may not use survival-arena", "survival-arena" not in mods.allowed({}, builtin=False)
   and "survival-arena" in mods.allowed({}, builtin=True))
exe = gamefiles.OLD_EXE   # (what the loader says about the stock v0.6.0 build)
if os.path.isfile(exe):
    res = hodmod.check(hodmod.Patch(MOD), exe, None, None, set(hodmod.CAPABILITIES))
    ok("compatible with the older game, with survival_arena in its plan, not yet tested",
       res["status"] == "compatible" and res["plan"]["survival_arena"] and not res["plan"]["stage_time"]
       and not res["plan"]["early"] and res.get("tested") is False, res.get("reason"))
    ok("the loader describes it", any("Survival plays" in s for s in hodmods.Mods.describe(hodmod.Patch(MOD), res["plan"])))
else:
    ok("(no older PC build here: check skipped)", True)
img = os.path.join(ROOT, "work", "re", "default_image.bin")
if os.path.isfile(img):
    with open(img, "rb") as f:
        f.seek(sa.SET_PATH - 0x82000000)
        ok("the build check reads the game's own Survival path", f.read(len(sa.SET_PATH_TEXT)) == sa.SET_PATH_TEXT)


# ---------------------------------------------------------------- the watcher, on a fake game
class FakeGame:
    """Guest memory of a game with a stage manager and a stage list."""

    def __init__(self, stages, index=sa.IDLE, mode=1, path=sa.SET_PATH_TEXT):
        self.mem = {}
        self.mgr, self.lst, names = 0x40B19910, 0x40C00000, 0x40D00000
        self.put32(sa.STAGE_MANAGER, self.mgr)
        self.put32(self.mgr + sa.OFF_INDEX, index)
        self.put32(self.mgr + sa.OFF_LIST, self.lst)
        self.put32(self.mgr + sa.OFF_LIST_END, self.lst + 4 * len(stages))
        self.entry = {}
        for i, s in enumerate(stages):
            e = 0x40E00000 + 0x40 * i
            self.entry[s] = e
            self.put32(self.lst + 4 * i, e)
            self.put32(e + sa.ENTRY_NAME, names + 0x20 * i)
            for k, ch in enumerate(s.encode() + b"\0"):
                self.mem[names + 0x20 * i + k] = ch
        self.put32(sa.GAME_MODE, mode)
        for k, b in enumerate(path):
            self.mem[sa.SET_PATH + k] = b
        self.writes, self.fail, self.live = [], False, True

    def put32(self, a, v):
        for k, b in enumerate(struct.pack(">I", v)):
            self.mem[a + k] = b

    def order(self):
        n = (struct.unpack(">I", self.guest(self.mgr + sa.OFF_LIST_END, 4))[0] - self.lst) // 4
        inv = {v: k for k, v in self.entry.items()}
        return [inv.get(struct.unpack(">I", self.guest(self.lst + 4 * i, 4))[0]) for i in range(n)]

    def guest(self, a, n):
        return bytes(self.mem.get(a + k, 0) for k in range(n))

    def write(self, addr, data, code=False):
        if self.fail:
            raise OSError("writing at %X did not hold" % addr)
        a = addr - hodmod.GUEST_BASE
        self.writes.append((a, data))
        for k, b in enumerate(data):
            self.mem[a + k] = b

    def alive(self):
        return self.live


LIST = ["stage00_00", "stage00_01", "stage05_00", "stage31_99"]
g = FakeGame(LIST, mode=1)
w = sa.Watcher(g, "stage31_99")
ok("in co-op the list is left alone", w.tick() is None and not g.writes and w.checked)
g.put32(sa.GAME_MODE, sa.SURVIVAL)
ok("in Survival, between stages, the arena is swapped to entry 0", w.tick() == "swapped" and
   g.order() == ["stage31_99", "stage00_01", "stage05_00", "stage00_00"], g.order())
ok("only the two entries are written", len(g.writes) == 2 and {a for a, _ in g.writes} == {g.lst, g.lst + 12})
ok("once (it stays swapped)", w.tick() is None and len(g.writes) == 2)
g.put32(g.mgr + sa.OFF_INDEX, 0)   # (Survival started: entry 0 is running)
g.put32(sa.GAME_MODE, 1)
ok("never changed while a stage runs", w.tick() is None and len(g.writes) == 2)
g.put32(g.mgr + sa.OFF_INDEX, sa.IDLE)
ok("put back in the game's own order once out of Survival", w.tick() == "restored" and g.order() == LIST, g.order())
g.put32(sa.GAME_MODE, sa.SURVIVAL)
w.tick()
ok("leaving puts the game's own order back", w.tick(leaving=True) == "restored" and g.order() == LIST, g.order())
g = FakeGame(LIST, index=0, mode=sa.SURVIVAL)
ok("a Survival already running on the game's own stage is left alone", sa.Watcher(g, "stage31_99").tick() is None
   and not g.writes)
g = FakeGame(LIST, mode=sa.SURVIVAL)
ok("an arena the game does not list changes nothing", sa.Watcher(g, "stage44_00").tick() is None and not g.writes
   and not sa.Watcher(g, "stage44_00").in_list() and sa.Watcher(g, "stage05_00").in_list())
g = FakeGame(["stage00_01", "stage00_00", "stage31_99"], mode=sa.SURVIVAL)
ok("a list that does not start with the base stage changes nothing", sa.Watcher(g, "stage31_99").tick() is None
   and not g.writes)
g = FakeGame(LIST, mode=sa.SURVIVAL)
w = sa.Watcher(g, "stage31_99")
w.tick()
g.put32(g.lst, g.entry["stage00_00"])   # (the game rebuilt its list: its own order again)
g.put32(g.lst + 12, g.entry["stage31_99"])
ok("a list the game rebuilt is swapped again", w.tick() == "swapped" and g.order()[0] == "stage31_99")
g = FakeGame(LIST, mode=sa.SURVIVAL, path=b"stage/survival_set.dax\0")
try:
    sa.Watcher(g, "stage31_99").tick()
    ok("another game's Survival code is refused", False)
except sa.GameMismatch:
    ok("another game's Survival code is refused, nothing written", not g.writes)
g = FakeGame(LIST, mode=sa.SURVIVAL)
g.guest = (lambda orig: (lambda a, n: None if a == sa.SET_PATH else orig(a, n)))(g.guest)
w = sa.Watcher(g, "stage31_99")
ok("a failed read of the build check: nothing yet, no refusal", w.tick() is None and not w.checked and not g.writes)
g = FakeGame(LIST, mode=sa.SURVIVAL, path=bytes(len(sa.SET_PATH_TEXT)))
w = sa.Watcher(g, "stage31_99")
ok("the build check reading zeros (memory not filled yet): nothing yet, no refusal",
   w.tick() is None and not w.checked and not g.writes)
for k, b in enumerate(sa.SET_PATH_TEXT):
    g.mem[sa.SET_PATH + k] = b
ok("... and once it is filled, the swap", w.tick() == "swapped" and w.checked)
g = FakeGame(LIST, mode=sa.SURVIVAL, path=b"stage/survival_set.dax")
g.put32(sa.STAGE_MANAGER, 0)
ok("no build check before the stage manager is there (no early refusal)", sa.Watcher(g, "stage31_99").tick() is None)
g = FakeGame(LIST, mode=sa.SURVIVAL)
g.put32(g.mgr + sa.OFF_LIST_END, g.lst + 4 * 1000)
ok("a damaged list length writes nothing", sa.Watcher(g, "stage31_99").tick() is None and not g.writes)
g = FakeGame(LIST, mode=sa.SURVIVAL)
g.write = (lambda orig: (lambda addr, data, code=False: (_ for _ in ()).throw(OSError("did not hold"))
                         if addr == hodmod.GUEST_BASE + g.lst and data != struct.pack(">I", g.entry["stage00_00"])
                         else orig(addr, data)))(g.write)
try:
    sa.Watcher(g, "stage31_99").tick()
    ok("a second write that fails is said", False)
except OSError:
    ok("a second write that fails puts the first back (the list keeps all its stages)", g.order() == LIST, g.order())
g = FakeGame(LIST, mode=sa.SURVIVAL)
g.put32(sa.STAGE_MANAGER, 0)
ok("no stage manager yet: nothing", sa.Watcher(g, "stage31_99").tick() is None and not g.writes)

# ---------------------------------------------------------------- the session thread
g = FakeGame(LIST, mode=sa.SURVIVAL)
sess = hodmod.Session(g, [("survival-arena", {"survival_arena": True, "modules": {}, "early": [], "overlays": []})])
sess.survival_arena = ("stage31_99", "Survival plays stage31_99")
t = threading.Thread(target=sess._survival_arena, args=(["survival-arena"],), daemon=True)
t.start()
for _ in range(50):
    if g.order()[0] == "stage31_99":
        break
    time.sleep(0.02)
ok("the session swaps the arena in", g.order()[0] == "stage31_99", g.order())
st = sess.status()["survival-arena"]
ok("and says so", st["state"] == "applied" and "Survival will play stage31_99" in st["msg"] and st["applied"] == 1, st)
sess.stop.set()
t.join(2)
ok("letting go of a running game puts its own order back", g.order() == LIST and not t.is_alive(), g.order())
sess = hodmod.Session(FakeGame(LIST, mode=sa.SURVIVAL), [("survival-arena", {"survival_arena": True})])
sess.survival_arena = (None, "no installed chapter is a Survival arena (Survival keeps its own stage)")
sess._survival_arena(["survival-arena"])
st = sess.status()["survival-arena"]
ok("with no arena it is on and says why", st["state"] == "applied" and "no installed chapter" in st["msg"]
   and not st["needs_loader"], st)

# ---------------------------------------------------------------- arenas among the installed packages
GAME_STAGE = os.path.join(gamefiles.DATA, "stage")


def package(root, folder, stage, files=sa.SET_FILES, junk=False):
    d = os.path.join(root, folder, "data", "stage")
    os.makedirs(d)
    sd = StageDef(*BASE_DEFS[0])
    sd.stage = stage
    with open(os.path.join(d, "stage%s_def.dat" % stage[5:7]), "wb") as f:
        f.write(sd.serialize())
    for name in files:
        with open(os.path.join(d, name), "wb") as f:
            if junk:
                f.write(b"nope")
            elif os.path.isfile(os.path.join(GAME_STAGE, name)):
                f.write(open(os.path.join(GAME_STAGE, name), "rb").read())
            else:
                f.write(SetFile(players=[(400, 2336)] * 6).serialize())


scratch = tempfile.mkdtemp()
try:
    package(scratch, "HoDMod_31", "stage31_00")
    package(scratch, "HoDEditor_30", "stage30_99", files=("survival_set.dat",))
    package(scratch, "HoDMod_29", "stage29_00", junk=True)
    package(scratch, "HoDMod_28", "stage28_00", files=())
    package(scratch, "HoDMod_27.old", "stage27_00")
    package(scratch, "OfficialDLC", "stage26_00")
    ar = sa.arenas_from_content(scratch)
    by = {a["stage"]: a for a in ar}
    ok("packages with Survival set files are arenas (loader and editor installs only, no .old)",
       set(by) == {"stage31_00", "stage30_99", "stage29_00"}, sorted(by))
    ok("a complete one is usable", by["stage31_00"]["problem"] is None, by["stage31_00"])
    ok("one without its _hard file is not", "survival_set_hard.dat is missing" in (by["stage30_99"]["problem"] or ""))
    ok("one with broken files is not", "not a set file" in (by["stage29_00"]["problem"] or ""))
    ok("the one usable arena is picked", sa.pick(ar) == ("stage31_00", "Survival plays stage31_00"))
    ok("a pick of an unusable one says why", sa.pick(ar, "stage30_99")[0] is None and "missing" in sa.pick(ar, "stage30_99")[1])
    package(scratch, "HoDMod_25", "stage25_00")
    ar = sa.arenas_from_content(scratch)
    ok("with two usable ones none is played until one is picked", sa.pick(ar)[0] is None and "pick one" in sa.pick(ar)[1])
    ok("the player's pick is played", sa.pick(ar, "stage25_00")[0] == "stage25_00")
    ok("no arena installed: none", sa.pick([]) == (None, "no installed chapter is a Survival arena (Survival keeps its "
                                                         "own stage)"))
    ok("no content folder: no arenas", sa.arenas_from_content(None) == [] and sa.arenas_from_content(
        os.path.join(scratch, "missing")) == [])
    ok("no pick file: no pick", sa.chosen(scratch) is None)
    with open(os.path.join(scratch, sa.CHOICE_FILE), "w", encoding="utf-8") as f:
        json.dump({"stage": "stage25_00"}, f)
    ok("the pick file is read", sa.chosen(scratch) == "stage25_00")
    with open(os.path.join(scratch, sa.CHOICE_FILE), "w", encoding="utf-8") as f:
        f.write("[1, 2")
    ok("a broken pick file is no pick", sa.chosen(scratch) is None)
    # the pick handed to an OpenHoD build with "survival-chapters" once (settle at each start, given after the file is written)
    sa.save_choice(scratch, None)
    ok("no pick: no file", not os.path.exists(os.path.join(scratch, sa.CHOICE_FILE)))
    ff = os.path.join(scratch, sa.FORK_FILE)
    ok("nothing given: nothing taken", not sa.settle(scratch, ff) and not os.path.exists(os.path.join(scratch, sa.CHOICE_FILE)))
    sa.save_choice(scratch, "stage25_00")
    sa.given(scratch)
    with open(ff, "w") as f:
        f.write(sa.fork_text("stage25_00"))
    ok("given, the game's file still there: not taken, whatever this start does with the file", not sa.settle(scratch, ff) and
       sa.chosen(scratch) == "stage25_00")
    os.remove(ff)
    ok("... so a start of another game that removes it doesn't count as taken", not sa.settle(scratch, ff))
    sa.given(scratch)
    ok("given and the file gone: taken", sa.settle(scratch, ff) and sa.chosen(scratch) == "stage25_00")
    ok("... for good, also after another pick or none for an older game", sa.settle(scratch, ff) and
       (sa.save_choice(scratch, "stage31_00"), sa.settle(scratch, ff))[1] and (sa.save_choice(scratch, None), sa.settle(scratch, ff))[1])
finally:
    shutil.rmtree(scratch, ignore_errors=True)

# fork_text: the OpenHoD build's kinds\survival_arena.txt (its stage start in source, fork survivalarena.h)
ok("fork_text: the header and the arena", sa.fork_text("stage31_99") == "survivalarena 1\nstage31_99\n")
ok("fork_text: no arena, no file", sa.fork_text(None) == "")
for bad_name in ("", "stage 31", "stage/31", "a" * 32, 5):
    try:
        sa.fork_text(bad_name)
        ok("fork_text refuses %r" % (bad_name,), False)
    except ValueError:
        ok("fork_text refuses %r" % (bad_name,), True)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
