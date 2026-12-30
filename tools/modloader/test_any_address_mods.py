"""Mods whose enemies and shots have no slot (OpenHoD; T-recomp-fork-enemy-slots step 6) in the Mod Loader and in levels:

  * 100 mods with one enemy and one shot of the same names, all on: each behaviour.txt names its own files; the names stay
    from start to start, in any order, off and on, and when a mod is removed and added again; an old mod with a slot
    beside them keeps its line and its name; Reload keeps the names of its start; an item's shot names the file here;
  * a game that can't run them (no OpenHoD, or a build without the features) refuses them with one message;
  * the packages' sync: their shot modules under this PC's names, nothing made again at the second start; the proxy
    side takes those and no others;
  * levels: an installed mod enemy, its record and UUID; the chapter's hash and a pack made from the install are the
    same on a PC where the module has another name; a level's clone renamed at its install likewise; a level from before
    the mod's change says to install it again; a clone and a mod's enemy never share a name.

  .venv/Scripts/python.exe -I tools/modloader/test_any_address_mods.py

No game, DLC or compiler: module files and libraries are stand-ins, everything is written to a temp folder. With --build
EXE CONTENT (an OpenHoD build's exe and the folder of the official DLC, both only read) it also makes one real enemy and
one real shot module, builds their libraries (minutes) and reads them back.
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod, chapterpack, cotmkit, customenemies as ce, enemyclone, enemyproxy, forkids  # noqa: E402
from hodlib import hodmod, identity, itemslots, levelrefs, modpackage, moduleclone, playerhost, relocmodule  # noqa: E402
from hodlib import toolcaps, txrc  # noqa: E402
from hodlib.stage import Enemy, SetFile  # noqa: E402
from modloader import hodmods, modlist, modloader as ml  # noqa: E402

FAILS = []
BASE = relocmodule.BASE
FEATURES = {"behaviour", "fields", "script-values", "content-rows", "ids", behaviourmod.MODULE_FEATURE,
            behaviourmod.SHOTS_FEATURE, behaviourmod.MODS_FEATURE,
            behaviourmod.LISTS_FEATURE, behaviourmod.COUNTS_FEATURE, behaviourmod.SPAWN_FEATURE}
MARKS = {"hodshotmodules 3", "hodshotpool 64", relocmodule.MARK}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, exc, part, what):
    try:
        fn()
    except exc as e:
        check(part in str(e), "%s (%s)" % (what, str(e)[:160]))
    else:
        check(False, what + ": did not raise")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))


def png():
    import io
    from PIL import Image
    out = io.BytesIO()
    Image.new("RGBA", (96, 68), (200, 40, 40, 255)).save(out, "PNG")
    return out.getvalue()


PNG = png()


def uid(n):
    return "%08x-0000-4000-8000-%012x" % ((0x10000000 + n * 0x00F00F01) & 0xFFFFFFFF, n)


def mod(n, enemy="DLL_ExBat", shot="mist-ball", slot=None):
    """(manifest, files) of mod n: one enemy with a script and one shot; slot: the old form, the shot's 1 MB after it."""
    at = (lambda k: {"slot": "0x%08X" % (slot + k * 0x100000)}) if slot else (lambda k: {})
    sprite = {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_none.opd",
              "module_name": "{name}"}
    ball = dict({"template": "dllshotRegionHuman", "name": shot}, **at(1))
    if slot:
        ball["set"] = {"shot_id": 0x4051}
    m = {"format": "hodmod", "format_version": 1, "id": "bats%03d" % n, "uuid": uid(n), "version": 1,
         "title": "Bats %d" % n, "summary": "Synthetic.", "author": "test", "needs": ["packages", "behaviour"],
         "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
         "packages": [{"id": "kit", "uuid": uid(n + 5000), "title": "Bats %d" % n, "built_package": 10, "max_package": 63,
                       "make": {"dll/shot/%s.dll" % shot: {"kind": "module-clone", "params": ball}}}],
         "enemy_kit": {"package": "kit", "templates": [2, 4], "items": [],
                       "recipes": [{"kind": "module-clone", "params": dict(
                           {"template": "DLL_FCbat", "name": enemy, "art": "template", "strings": sprite}, **at(0))}],
                       "enemies": {enemy: dict({"title": "Mist Bat %d" % n, "template": "DLL_FCbat", "stats": {"hp": 24},
                                                "kit_shots": [shot]}, **at(0))},
                       "shots": {shot: at(1)["slot"]} if slot else [shot],
                       "files": {enemy + "/portrait.png": "files/kit/p.png"}},
         "behaviour": {"api": 1 if slot else 2, "families": ["harmonyrecomp"],
                       "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                       "enemies": [dict({"id": "mistbat", "module": enemy, "think": "beside", "base": "bat"},
                                        **({"slot": "auto"} if slot else {"preload_shots": [{"shot": "ball"}]}))],
                       "shots": [dict({"id": "ball", "module": shot, "think": "beside", "base": "legion_body"},
                                      **({"slot": "auto"} if slot else {}))]}}
    if not slot:
        m["needs_features"] = [behaviourmod.MODULE_FEATURE, behaviourmod.SHOTS_FEATURE]
    return m, {"files/kit/p.png": PNG, "files/behaviour/main.lua": b"-- nothing\n",
               "files/packages/kit/data/%s.txt" % m["id"]: b"kit %d" % n}


class Patched:
    """Attributes set for a test, put back after it."""

    def __init__(self, *sets):
        self.sets, self.old = sets, []

    def __enter__(self):
        self.old = [(o, k, o.__dict__[k] if k in o.__dict__ else None, k in o.__dict__) for o, k, _ in self.sets]
        for o, k, v in self.sets:
            setattr(o, k, v)

    def __exit__(self, *a):
        for o, k, v, own in self.old:
            setattr(o, k, v) if own else delattr(o, k)


class Loader:
    """A Mod Loader in a temp folder whose game is an OpenHoD build with `features` (None: another game)."""

    def __init__(self, tmp, features=FEATURES):
        self.tmp, self.features = tmp, features
        self.builtin, self.user = os.path.join(tmp, "builtin"), os.path.join(tmp, "data", "hodmods")
        self.market, self.kits, self.hdr = (os.path.join(tmp, x) for x in ("content", "kits", "headers"))
        self.gd = os.path.join(tmp, "game")
        for d in (self.builtin, self.user, self.market, self.kits, self.hdr, self.gd):
            os.makedirs(d)
        self.exe = os.path.join(tmp, "harmonyrecomp.exe")
        write(self.exe, b"")
        self.store = {"hodmods.json": {}}
        self.m = hodmods.Mods(self.builtin, os.path.join(tmp, "data"), lambda n, d: self.store.get(n, d),
                              lambda n, v: self.store.__setitem__(n, v), lambda c: self.gd, lambda c: self.market, lambda c: [])
        self.cfg = {"exe": self.exe, "content_root": tmp}

    def patched(self, *more):
        fork = lambda: self.features is not None   # noqa: E731
        return Patched(
            (ce, "ADDED_MODS_DIR", self.user), (ce, "BUILTIN_MODS_DIR", self.builtin), (ce, "MOD_ENEMY_STORE", self.kits),
            (ce, "MOD_STATE_FILE", os.path.join(self.tmp, "none.json")),
            (enemyproxy, "fork_without_proxy", lambda exe: fork()), (enemyproxy, "fork_api", lambda exe: 99 if fork() else 0),
            (enemyproxy, "fork_features", lambda exe: set(self.features or ())),
            (enemyproxy, "fork_marks", lambda exe: set(MARKS) if fork() else set()),
            (hodmod, "identify", lambda exe: {"path": exe, "sha256": "0" * 64, "family": "harmonyrecomp", "known": True,
                                              "build": None if fork() else "harmonyrecomp-v0.6.0"}),
            (cotmkit, "status", lambda *a, **k: None), (toolcaps, "tool_exe", lambda: self.exe),
            (hodmods.Mods, "_proxy_log", classmethod(lambda cls, exe: ({}, {}, {}))),
            (hodmods.Mods, "redirects_ready", classmethod(lambda cls: True)),
            (hodmods.Mods, "hub_ready", classmethod(lambda cls, fid: True)), *more)

    def put(self, *mods, on=True):
        for m, files in mods:
            write(os.path.join(self.user, m["id"] + ".hodmod"), hodmod.build_patch(m, files))
            s = self.store["hodmods.json"].setdefault(m["id"], {"order": len(self.store["hodmods.json"])})
            s["enabled"] = on

    def drop(self, mid):
        os.remove(os.path.join(self.user, mid + ".hodmod"))
        self.store["hodmods.json"].pop(mid)

    def scan(self):
        out, self.stack = self.m.scan(self.cfg)
        return out

    def names(self):
        return {x["id"]: x["kit_names"] for x in self.scan() if x["kit_names"]}

    def make_kits(self, out):
        """Each mod's kit as a start leaves it, as far as the names go."""
        for x in out:
            spec = cotmkit.spec_of(x["patch"].m, names=x["kit_names"])
            if spec.any_address and x["enabled"]:
                cotmkit.write_kit({cotmkit.NAMES_FILE: json.dumps({"mod_uuid": x["uuid"], "modules": {
                    n: spec.local(n) for n in spec.modules}}).encode()}, spec=spec)

    def start(self, root="features", kinds=("enemy", "shot", "preload")):
        """{mod id: its behaviour.txt's enemy, shot and preload lines (kinds)} as the Mod Loader writes them at a start."""
        act = self.m.active(self.scan())
        root = os.path.join(self.tmp, root)
        self.m.feature_root = lambda: root
        self.m.write_behaviour(act, "", None, None, self.cfg)
        out = {}
        for x in act:
            with open(os.path.join(root, "behaviour", x["id"], "behaviour.txt"), encoding="ascii") as f:
                out[x["id"]] = [ln for ln in f.read().splitlines() if ln.split()[0] in kinds]
        return out


def flat(names):
    return [n.lower() for v in names.values() for n in v.values()]


# ------------------------------------------------------------------------------------------------ many mods
def test_hundred(tmp):
    print("-- 100 mods with one enemy and one shot of the same names")
    ld = Loader(tmp)
    mods = [mod(n) for n in range(100)]
    ld.put(*mods)
    with ld.patched():
        out = ld.scan()
        bad = [(x["id"], x["reason"]) for x in out if x["status"] not in ("compatible", "potential") or not x["enabled"]]
        check(len(out) == 100 and not bad, "all are on (%s)" % bad[:2])
        first = {x["id"]: x["kit_names"] for x in out}
        check(len(set(flat(first))) == 200, "200 modules, 200 names in any letter case")
        check(first["bats000"]["DLL_ExBat"] == "DLL_ExBat" and first["bats001"]["DLL_ExBat"] != "DLL_ExBat",
              "the first in the list keeps its own name, the others get one")
        check(all(v["DLL_ExBat"][4:].isalpha() for v in first.values()), "letters only: as many packages as a name can fit")
        check("kit_names" not in ld.m.public(out)[0], "the page is not told them")
        lines = ld.start()
        want = {i: ["enemy mistbat module dll/enemy/%s.dll beside" % n["DLL_ExBat"].lower(),
                    "shot ball module dll/shot/%s.dll beside" % n["mist-ball"].lower(), "preload mistbat shot ball"]
                for i, n in first.items()}
        check(lines == want, "each behaviour.txt names its own files (%s)" % lines["bats099"])
        ld.store["hodmods.json"] = {m["id"]: {"enabled": True, "order": 99 - i} for i, (m, _f) in enumerate(mods)}
        check(ld.names() != first, "in another order before anything was made: the order decides")
        ld.store["hodmods.json"] = {m["id"]: {"enabled": True, "order": i} for i, (m, _f) in enumerate(mods)}
        check(ld.names() == first, "the same order: the same names")
        ld.make_kits(out)
        check(ld.names() == first and ld.start() == want, "the second start: the same names and lines")
        ld.store["hodmods.json"] = {m["id"]: {"enabled": i % 2 == 0, "order": 99 - i} for i, (m, _f) in enumerate(mods)}
        check(ld.names() == first, "in another order, half of them off: the same names")

        reads, real = [], ce.all_kit_names
        with Patched((ce, "all_kit_names", lambda store=None: reads.append(1) or real(store))):
            ld.names()
        check(len(reads) < 5, "the kits' names are read once for all mods, not once a mod (%d)" % len(reads))

        print("-- removed and added again, a newcomer, an old mod")
        ld.drop("bats000")
        ld.put(mod(200))
        now = ld.names()
        check("bats000" not in now and not set(now["bats200"].values()) & set(flat(first)) and
              now["bats200"]["DLL_ExBat"] != "DLL_ExBat", "a mod added while another is away doesn't get its names")
        ld.put(mods[0])
        check(ld.names()["bats000"] == first["bats000"], "added again: its names are back")
        ld.store["hodmods.json"] = {}
        for f in os.listdir(ld.user):
            os.remove(os.path.join(ld.user, f))
        ld.put(mod(300, enemy="dll_exbat"), mod(0))
        check(ld.names()["bats300"]["dll_exbat"].lower() != "dll_exbat", "a name in other letters is the same name")

        old = mod(1, shot="dllshotBall", slot=0x86000000)
        new = mod(2, shot="dllshotBall")
        ld.drop("bats300")
        shutil.rmtree(ld.kits)
        ld.store["hodmods.json"] = {}
        ld.put(new, old)
        got = ld.start()
        n = ld.names()
        check(set(n) == {"bats000", "bats002"} and "dll_exbat" not in flat(n) and "dllshotball" not in flat(n) and
              got["bats001"] == ["enemy mistbat 86000000 beside", "shot ball 86100000 beside"] and
              got["bats002"][0] == "enemy mistbat module dll/enemy/%s.dll beside" % n["bats002"]["DLL_ExBat"].lower(),
              "an old mod with the same names beside a new one: its lines as ever, the new one's files differ (%s)" % got)
        again = mod(3, enemy="DLL_OldBt", shot="dllshotOld", slot=0x86000000)
        ld.put(again)
        out = {x["id"]: x for x in ld.scan()}
        check(out["bats003"]["status"] == "incompatible" and "only one of them can be on" in out["bats003"]["reason"],
              "two old mods at one slot: refused as before (%s)" % out["bats003"]["reason"])


def test_conflicts():
    print("-- the conflict view")
    from modloader import conflicts
    entry = lambda m: {"id": m["id"], "title": m["title"], "uuid": m["uuid"], "enabled": True, "status": "compatible",   # noqa: E731
                       "builtin": False, "version": 1, "chosen": {}, "patch": hodmod.Patch(hodmod.build_patch(*m["_"])),
                       "check": {"plan": {"files": {}, "overlays": [], "features": ["behaviour"], "behaviour": {
                           "rows": [], "motions": []}}}}
    row = lambda x: entry(dict(x[0], _=x))   # noqa: E731
    o = conflicts.overlaps([row(mod(1)), row(mod(2))], None)
    check(not o["pairs"] and not o["notes"], "two new mods with the same enemy and shot names: no conflict (%s %s)" % (
        o["pairs"], o["notes"]))
    a, b = mod(3, shot="dllshotAaa", slot=0x86000000), mod(4, shot="dllshotBbb", slot=0x86000000)
    o = conflicts.overlaps([row(mod(1)), row(a), row(b)], None)
    check([(p["a"], p["b"]) for p in o["pairs"]] == [("bats003", "bats004")] and not o["notes"] and
          {i["kind"] for i in o["pairs"][0]["items"]} == {"enemies", "kits"},
          "a new one and two old ones at one slot: the old pair only (%s)" % o["notes"])


def test_refused(tmp):
    print("-- games that can't run them")
    ld = Loader(tmp)
    ld.put(mod(1), mod(2, enemy="DLL_OldBt", shot="dllshotOld", slot=0x86000000))
    for features, part, what in (
            (None, "only OpenHoD runs", "another game"),
            (FEATURES - {behaviourmod.MODULE_FEATURE}, "it lacks enemy-by-module)", "an OpenHoD build without the enemies"),
            (FEATURES - {behaviourmod.SHOTS_FEATURE}, "it lacks shots-by-name)", "an OpenHoD build without the shots")):
        ld.features = features
        with ld.patched():
            out = {x["id"]: x for x in ld.scan()}
            x = out["bats001"]
            check(x["status"] == "incompatible" and part in x["reason"] and "no guest address of their own" in x["reason"] and
                  x["check"]["plan"] is None, "%s: refused (%s)" % (what, x["reason"]))
            check([m["id"] for m in ld.m.active(list(out.values()))] == ["bats002"] and
                  [x.split()[2] for x in ld.start()["bats002"]] == ["86000000", "86100000"],
                  "... nothing of it reaches the engine, the old mod runs (%s)" % out["bats002"]["reason"])
    ld.features = FEATURES
    with ld.patched():
        act = ld.m.active(ld.scan())
        ld.features = FEATURES - {behaviourmod.MODULE_FEATURE}
        ld.m.feature_root = lambda: os.path.join(tmp, "features")
        raises(lambda: ld.m.write_behaviour(act, "", None, None, ld.cfg), hodmod.PatchError, "was not started",
               "a start with such a mod all the same: refused")


def test_grown(tmp):
    print("-- more than an older engine's tables hold")
    def big(n, banks=0, enemies=0, at=0, preloads=0):
        m, files = mod(n, enemy="DLL_Big%02d" % n, shot="dllshotB%d" % n, slot=0x86000000 + 0x200000 * n)
        b = m["behaviour"]
        if banks:
            b["assets"] = {"sounds": [{"id": "s%d" % i, "bank": "data/sound/VX_B%d_%d.xsb" % (n, i)} for i in range(banks)]}
        b["enemies"][0]["preload_shots"] = [{"category": 11, "id": i} for i in range(preloads)]
        b["enemies"] += [{"id": "more%d" % i, "slot": 0x89F00000 + (at + i) * 0x100000, "think": "beside", "base": "bat"}
                         for i in range(enemies)]
        return m, files
    ld = Loader(tmp)
    old = FEATURES - {behaviourmod.GROWN_FEATURE}
    ld.put(big(1, banks=20), big(2, enemies=30), big(3, preloads=9), big(4, banks=4, preloads=4))
    need = {"bats001": "it has 20 sound banks (4 in one mod): ", "bats002": "it has 32 enemies and shots (16 in one mod)",
            "bats003": "it has 9 preloaded shots for one enemy (4): "}
    for features, words in ((old, "a newer OpenHoD build has no limit"), (None, "only an OpenHoD build takes more")):
        ld.features = features
        with ld.patched():
            out = {x["id"]: x for x in ld.scan()}
        for mid, part in need.items():
            x = out[mid]
            check(x["status"] == "incompatible" and part in x["reason"] and words in x["reason"], "%s refused: %s" % (mid, x["reason"]))
        check(out["bats004"]["status"] == "compatible", "a mod within the older counts is on (%s)" % out["bats004"]["reason"])
    ld.features = FEATURES
    with ld.patched():
        act = ld.m.active(ld.scan())
        lines = ld.start()
        check(len(act) == 4 and len([x for x in lines["bats002"] if x.startswith(("enemy ", "shot "))]) == 32 and
              len([x for x in lines["bats003"] if x.startswith("preload ")]) == 9, "with the feature all four start")
        with open(os.path.join(tmp, "features", "behaviour", "bats001", "assets.json"), encoding="ascii") as f:
            check(len(json.load(f)["sounds"]) == 20, "... and the script is handed all 20 banks")
    # one mod's own lists (behaviourmod.LISTS_FEATURE): the engine before it holds 64 rows and 32 kinds to spawn
    m, files = mod(5, enemy="DLL_Big05", shot="dllshotB5", slot=0x86A00000)
    m["behaviour"].update(rows=[{"kind": 1, "index": 2000 + i} for i in range(100)], spawn=["kind%d" % i for i in range(40)])
    m["needs_features"] = sorted(set(m.get("needs_features") or []) | {behaviourmod.SPAWN_FEATURE})
    ld.put((m, files))
    ld.features = FEATURES - {behaviourmod.LISTS_FEATURE}
    with ld.patched():
        x = {x["id"]: x for x in ld.scan()}["bats005"]
        check(x["status"] == "incompatible" and "it has 100 skill rows (64) and 40 enemies to spawn (32): " in x["reason"],
              "an OpenHoD build before mod-lists-grow: %s" % x["reason"])
    # ... and its scripts (behaviourmod.COUNTS_FEATURE): 16 before it
    few = m["behaviour"]["scripts"]
    m["behaviour"]["scripts"] = few + [dict(few[0], id="more%d" % i) for i in range(20)]
    ld.put((m, files))
    ld.features = FEATURES - {behaviourmod.COUNTS_FEATURE}
    with ld.patched():
        x = {x["id"]: x for x in ld.scan()}["bats005"]
        check(x["status"] == "incompatible" and "it has %d scripts (16): " % (len(few) + 20) in x["reason"],
              "an OpenHoD build before mod-counts-grow: %s" % x["reason"])
    ld.features = FEATURES
    with ld.patched():
        lines = ld.start(kinds=("lua", "row", "spawn"))["bats005"]
        check(len([x for x in lines if x.startswith("lua ")]) == len(few) + 20, "with the feature: all its scripts reach the engine")
        check(len([x for x in lines if x.startswith("row 1 ")]) == 100 and len([x for x in lines if x.startswith("spawn ")]) == 40,
              "with the feature: all its rows and kinds reach the engine")
        with open(os.path.join(tmp, "features", "behaviour", "bats002", "behaviour.txt"), "rb") as f:
            check(f.read().count(b"\nenemy ") == 31, "... and all 31 enemies")
        ld.features = old
        raises(lambda: ld.m.write_behaviour(act, "", None, None, ld.cfg), hodmod.PatchError, "20 sound banks",
               "a start with such a mod on an older build all the same: refused")
    # (48 in all: each mod within its own 16)
    ld = Loader(os.path.join(tmp, "all"))
    ld.put(big(1, enemies=14), big(2, enemies=14, at=14), big(3, enemies=4, at=28), *[big(n) for n in range(4, 11)])
    ld.features = old
    with ld.patched():
        act = ld.m.active(ld.scan())
        ld.m.feature_root = lambda: os.path.join(tmp, "all", "features")
        raises(lambda: ld.m.write_behaviour(act, "", None, None, ld.cfg), hodmod.PatchError, "more than 48 enemies and shots in all",
               "52 enemies and shots of ten mods on an older build")
        ld.features = FEATURES
        check(len(act) == 10 and len(ld.start()) == 10, "... and with the feature: all ten start")


def test_reload(tmp):
    print("-- Reload, and an item's shot")
    ld = Loader(tmp)
    ld.put(mod(1), mod(2))
    ld.store["hodmods.json"]["bats002"]["options"] = {behaviourmod.DEBUG_OPTION: "on"}
    with ld.patched():
        lines = ld.start()
        n = ld.names()["bats002"]
        path = os.path.join(tmp, "features", "behaviour", "bats002")
        m, files = mod(2)
        files["files/behaviour/main.lua"] = b"-- changed\n"
        ld.put((m, files))
        got = ld.m.reload_behaviour("bats002")
        with open(os.path.join(path, "behaviour.txt"), encoding="ascii") as f:
            text = f.read()
        check(got["changed"] == ["main.lua"] and all(x in text for x in lines["bats002"]),
              "Reload writes the script again, with the names of its start (%s)" % got)
        m["enemy_kit"]["enemies"]["more"] = dict(m["enemy_kit"]["enemies"]["DLL_ExBat"])
        m["enemy_kit"]["recipes"].append({"kind": "module-clone", "params": dict(
            m["enemy_kit"]["recipes"][0]["params"], name="more")})
        m["enemy_kit"]["files"]["more/portrait.png"] = "files/kit/p.png"
        ld.put((m, files))
        raises(lambda: ld.m.reload_behaviour("bats002"), hodmod.PatchError, "start the game again",
               "a Reload with an enemy its start had no file for")
        p = hodmod.Patch(hodmod.build_patch(*mod(2)))

    class S:
        pass
    s = S()
    s.at, s.notes, s.owner = {"a": 1, "b": 2}, {}, {"a": uid(2), "b": uid(2)}
    s.items = {"a": {"id": "a", "shot": {"module": uid(2)}}, "b": {"id": "b", "shot": {"module": uid(2), "line": "nope"}}}
    itemslots.shot_files(s, {uid(2): ("Bats", p.m["behaviour"], n)})
    check(s.items["a"]["shot"]["file"] == n["mist-ball"] + ".dll" and "file" not in s.items["b"]["shot"] and
          len(s.notes[uid(2)]) == 1, "an item that fires the mod's shot names its file here (%s)" % s.items["a"]["shot"])


# ------------------------------------------------------------------------------------------------ the kit, stand-ins
def fake_xex(name):
    """A stand-in module file whose headers say relocmodule.BASE (enemyclone.image_base, layout_ok are stand-ins too)."""
    return b"XEX2 %s@%08X" % (name.encode(), BASE)


def fake_runs(res, read, spec=None):
    return [(k, p, {p["module"] + ".dll": fake_xex(p["module"]), "p_FCbat.opd": b"opd"}) for k, p in spec.recipes]


def fake_files(made, version, spec=None, mod_files=None):
    """cotmkit.kit_files of fake_runs' outputs: the sprites under the folder the real recipe gives them."""
    for own in spec.enemies:
        local = spec.local(own)
        for _k, p, outs in made:
            if p["module"] == local:
                outs.pop("p_FCbat.opd", None)
    files = REAL_KIT_FILES([(k, p, o) for k, p, o in made], version, SpriteSpec(spec), dict(mod_files, sprite=b"opd"))
    return files


class SpriteSpec:
    """A KitSpec whose mod carries each enemy's sprite sheet (the stand-in for art "template", which reads the DLC)."""

    def __init__(self, spec):
        self.spec = spec
        self.files = dict(spec.files, **{"%s/sprites/{name}/p_FCbat.opd" % n: "sprite" for n in spec.enemies})

    def __getattr__(self, k):
        return getattr(self.spec, k)


REAL_KIT_FILES = cotmkit.kit_files


def fake_ensure(package_folder, exe, then=None, store=None, cache=None, spec=None):
    """cotmkit.ensure with stand-in libraries, "built" from each module file."""
    for name, xex, out, approve in cotmkit.targets(package_folder, store, spec, prof="hodfork"):
        sha = playerhost._sha_file(xex)
        gp, pe, lib = enemyproxy.module_paths(name)
        write(os.path.join(out, lib), b"LIB of " + sha.encode())
        write(os.path.join(out, "%s.hodfork.json" % name), json.dumps({
            "name": name, "profile": "hodfork", "guest_path": gp, "pe_name": pe, "library": lib, "relocatable": True,
            "image_base": "0x%08X" % BASE, "layout": relocmodule.LAYOUT, "runtime_imports": {}, "kit_xex_sha256": sha}, indent=1))
    return {"state": "ready", "text": ""}


class Site:
    """A PC: a Loader whose mods' packages and kits are made by the Mod Loader's own sync, with stand-ins for what reads the
    DLC, compiles or asks the game."""

    def __init__(self, tmp):
        self.ld = Loader(tmp)
        self.installs = []
        write(os.path.join(self.ld.market, "DLC04", "000info", "package04.dat"), b"PackageInfo\r\n")
        rows = []
        for n in ("DLL_FCzombi", "DLL_FCbat"):
            r = bytearray(ce.RECORD)
            r[0x50:0x60] = n.encode().ljust(16, b"\0")
            rows.append(r)
        os.makedirs(os.path.join(self.ld.market, "DLC04", "data", "enemy"))
        ce.write_records(os.path.join(self.ld.market, "DLC04", "data", "enemy", "EnemyParam04.dat"), rows)
        write(os.path.join(self.ld.market, "DLC04", "dll", "enemy", "DLL_FCzombi.dll"), b"XEX2")
        for f in ce.BASES["DLL_FCzombi"][1]:
            write(os.path.join(self.ld.market, "DLC04", "data", "enemy", f, "x.bin"), b"art")
        self.hdr = os.path.join(self.ld.hdr, "x.header")
        write(self.hdr, bytes(chapterpack.HEADER_SIZE))

    def patched(self):
        from hodlib import build_package
        ld, real = self.ld, modpackage.install

        def install(files, mk, hd, pkg, header, mid, spec, extra=None):
            self.installs.append(mid)
            return real(files, mk, hd, pkg, header, mid, spec, extra)

        def xex_base(b):
            return int(bytes(b).rpartition(b"@")[2], 16)
        return ld.patched(
            (ml, "HODMODS", ld.m), (ml, "marketplace", lambda c: ld.market), (ml, "headers_dir", lambda c: ld.hdr),
            (ml, "game_data_dir", lambda c: ld.gd), (ml, "_relist", lambda cfg, notes: None),
            (ml, "state", lambda sync=False: {"free_packages": list(range(40, 64))}),
            (build_package, "header_template", lambda hd: self.hdr), (modpackage, "install", install),
            (modpackage, "_resource_run", lambda spec, r, *a: {r["params"]["module"] + ".dll": fake_xex(r["params"]["module"])}),
            (cotmkit, "runs", fake_runs), (cotmkit, "kit_files", fake_files), (cotmkit, "ensure", fake_ensure),
            (enemyclone, "image_base", xex_base), (enemyclone, "layout_ok", lambda p: True),
            (enemyclone, "unpack", lambda p: b""), (ce, "target_is_openhod", lambda: True),
            (ce, "clone_image", lambda base, name, ib, src, label=None, boss=None: b"XEX2 %s@%08X" % (name.encode(), ib)),
            (enemyproxy, "_game_running", lambda e: False),
            (enemyproxy, "_approved_path", lambda: os.path.join(ld.tmp, "approved.json")))

    def sync(self):
        """The Mod Loader's package sync: (notes, failed, [mod ids whose package was installed])."""
        self.installs, failed = [], []
        notes = ml._hodmod_packages_sync(self.ld.cfg, failed)
        return notes, failed, self.installs

    def install(self, pkg, enemies, level=uid(900), project=True, ids=None):
        """A level with these custom enemies, each placed once, installed in package `pkg` -> (folder, its entries)."""
        dst = os.path.join(self.ld.market, "HoDMod_%02d" % pkg)
        shutil.rmtree(dst, ignore_errors=True)
        write(os.path.join(dst, "000info", "package%02d.dat" % pkg), b"PackageInfo\r\n")
        write(os.path.join(dst, "data", "text", "textres%02d_en.txrc" % pkg), txrc.write([[[] for _ in range(17)]]))
        _, recipe = ce.placeholders({"custom_enemies": enemies, "normal": {"enemies": [{"name": "@" + e["id"]} for e in enemies]}})
        write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
        sf = SetFile(enemies=[Enemy(10 * k, 20, ce.PLACEHOLDER % k) for k in range(len(enemies))])
        write(os.path.join(dst, "data", "stage", "stage%02d_00_set.dat" % pkg), sf.serialize())
        for e in enemies:
            if e.get("clone"):
                self.library(dst, e["clone"]["name"], b"library of %s" % e["library"]["uuid"].encode())
        if ids:   # (an author's own openhod_ids.json)
            write(os.path.join(dst, forkids.FILE), ids)
        out = ce.finalize(dst, pkg, self.ld.market, self.ld.gd)
        write(os.path.join(dst, "mod.json"), json.dumps({"uuid": level, "title": "A level", "installed_stage": "stage%02d_00" % pkg}))
        if project:
            write(os.path.join(dst, "editor_project.json"), json.dumps({"id": "p", "uuid": level, "custom_enemies": [
                {k: e[k] for k in ("id", "base") if k in e} for e in enemies]}))
        forkids.write_folder(dst)
        return dst, out

    @staticmethod
    def library(dst, name, lib):
        gp, pe, f = enemyproxy.module_paths(name)
        for prof in ("hodfork", "harmonyrecomp"):
            any_ = prof == "hodfork"
            d = os.path.join(dst, enemyproxy.FOLDER, prof)
            write(os.path.join(d, f), lib)
            write(os.path.join(d, "%s.%s.json" % (name, prof)), json.dumps(dict(
                {"name": name, "profile": prof, "guest_path": gp, "pe_name": pe, "library": f, "image_base": "0x%08X" % BASE,
                 "layout": relocmodule.LAYOUT if any_ else enemyclone.LAYOUT, "runtime_imports": {}},
                **({"relocatable": True} if any_ else {})), indent=1).replace("\n", os.linesep))


def bat(i, n=1, name="DLL_ExBat", **kw):
    return dict({"id": "b%d" % i, "base": "mod:bats%03d/%s" % (n, name), "name": "Bat %d" % i}, **kw)


def clone(i, u, name="DLL_AAAAB"):
    return {"id": "c%d" % i, "base": "DLL_FCzombi", "name": "Clone %d" % i, "clone": {"name": name},
            "library": {"id": "aaaab", "version": 1, "uuid": u}}


def read_set(dst, pkg):
    with open(os.path.join(dst, "data", "stage", "stage%02d_00_set.dat" % pkg), "rb") as f:
        return [e.name for e in SetFile.parse(f.read()).enemies]


def test_sync(tmp):
    print("-- packages and kits")
    s = Site(tmp)
    s.ld.put(mod(1), mod(2))
    with s.patched():
        notes, failed, made = s.sync()
        n = s.ld.names()
        check(not failed and made == ["bats001", "bats002"], "both mods' packages are installed (%s)" % (failed or notes))
        inst = modpackage.installed(s.ld.market)
        shots = {i: os.listdir(os.path.join(inst[(i, "kit")]["folder"], "dll", "shot")) for i in n}
        check(shots == {i: [v["mist-ball"] + ".dll"] for i, v in n.items()}, "each with its shot under this PC's name (%s)" % shots)
        notes, failed, made = s.sync()
        check(not failed and not made and s.ld.names() == n, "the second start: nothing is made again (%s %s)" % (made, failed))
        got = [i["name"] for _f, i, _l in enemyproxy.package_modules(s.ld.market, "hodfork")]
        check(sorted(got) == sorted(v["mist-ball"] for v in n.values()), "the proxy side takes both shot modules (%s)" % got)
        folder = inst[("bats001", "kit")]["folder"]
        Site.library(folder, "dllshotStranger", b"x")
        write(os.path.join(folder, "dll", "shot", "dllshotStranger.dll"), b"x")
        check(len(enemyproxy.package_modules(s.ld.market, "hodfork")) == 2, "... and none the mod doesn't name")
        jp = os.path.join(folder, "hodmods", "hodfork", n["bats001"]["mist-ball"] + ".hodfork.json")
        with open(jp, encoding="utf-8") as f:
            d = json.load(f)
        write(jp, json.dumps({k: v for k, v in dict(d, layout=enemyclone.LAYOUT).items() if k != "relocatable"}))
        check(len(enemyproxy.package_modules(s.ld.market, "hodfork")) == 1, "... nor one of them built for a fixed address")
        lst = {e["base"]: e for e in ce.mod_enemies(s.ld.market)}
        check(set(lst) == {"mod:bats001/DLL_ExBat", "mod:bats002/DLL_ExBat"} and all(e["ready"] for e in lst.values()),
              "the editor lists each mod's enemy by the mod's own name, ready (%s)" % [e.get("why") for e in lst.values()])
        shutil.rmtree(s.ld.kits)
        check(s.ld.names() == n, "the kits' folder lost: the same names")


# ------------------------------------------------------------------------------------------------ levels
def record_uuid(package, record):
    """The UUID the fork makes for an enemy record its package declares none for (src/hod/ids/registry.cpp: V5)."""
    return str(uuid.uuid5(uuid.UUID(package), "enemy/" + record))


def registry_uuid(dst, package, o):
    """The UUID the fork's registry has for the installed entry o: the declared one, else record_uuid."""
    ids = forkids.enemy_uuids(dst)
    return ids.get(o["game_name"]) or record_uuid(package, o["game_name"])


def test_old_levels(tmp):
    print("-- levels installed before")
    s = Site(tmp)
    s.ld.put(mod(1, shot="dllshotBall", slot=0x86000000))
    with s.patched():
        # what an install of the old form left: the mod's enemy and a clone, libraries for another game too
        dst, pkg, rec = os.path.join(s.ld.market, "HoDMod_20"), 20, ce.variant_name("DLL_ExBat", 20, 0)
        cl = ce.clone_game_name("DLL_AAAAB", pkg)
        write(os.path.join(dst, "data", "text", "textres20_en.txrc"), txrc.write([[[] for _ in range(17)]]))
        write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps({"enemies": [bat(1), clone(2, uid(901))], "installed": {
            "package": pkg, "enemies": [{"id": "b1", "name": "Bat 1", "game_name": rec, "index": 1, "clone": True,
                                         "base": "mod:bats001/DLL_ExBat", "mod": "bats001", "module": "DLL_ExBat"},
                                        {"id": "c2", "name": "Clone 2", "game_name": cl, "index": 2, "clone": True,
                                         "base": "DLL_FCzombi"}]}}))
        for n in ("DLL_ExBat", "DLL_AAAAB"):
            s.library(dst, n, b"library of %s" % n.encode())
        write(os.path.join(dst, "mod.json"), json.dumps({"uuid": uid(900), "title": "A level", "installed_stage": "stage20_00"}))
        write(os.path.join(dst, "editor_project.json"), json.dumps({"id": "p", "uuid": uid(900), "custom_enemies": [
            {"id": "b1"}, {"id": "c2"}]}))
        libs = lambda: sorted(r for r, _f in modlist.folder_files(dst) if r.startswith("hodmods/"))   # noqa: E731
        code, mine = modlist.game_hash(dst), []
        check(libs() == mine, "no library is part of the level: each PC builds its own (%s)" % libs())
        s.ld.put(mod(1))
        check(modlist.game_hash(dst) == code and libs() == mine, "the mod without slots: the level's set code stays (%s)" % libs())
        pack = os.path.join(tmp, "c.hodchapter")
        chapterpack.export_package(dst, s.hdr, pack, {"title": "zz", "package": 20, "stage": "stage20_00", "map": "map20_00"})
        with zipfile.ZipFile(pack) as z:
            held = [n for n in z.namelist() if "ExBat" in n]
        check(not held, "... and a chapter made from it holds no library of the mod's (%s)" % held)
        check([registry_uuid(dst, uid(900), {"game_name": r}) for r in (rec, cl)] == [record_uuid(uid(900), r) for r in (rec, cl)]
              and forkids.derive(dst).get("enemies") is None,
              "... and its enemies keep the UUIDs the fork made from their records (saves, the Compendium)")
        _n, failed, _m = s.sync()
        ce.finalize(dst, pkg, s.ld.market, s.ld.gd)
        left = [f for f in os.listdir(os.path.join(dst, "hodmods", "harmonyrecomp")) if "ExBat" in f]
        check(not failed and not left, "installed again: the old library goes (%s)" % (left or failed))


def test_other_target(tmp):
    print("-- a level with the mod's enemy on a game that can't run it")
    s = Site(tmp)
    s.ld.put(mod(1))
    base = "mod:bats001/DLL_ExBat"
    with s.patched():
        s.sync()
        s.install(20, [bat(1)])
        for features, part in ((FEATURES - {behaviourmod.MODULE_FEATURE}, "it lacks enemy-by-module"),
                               (FEATURES - {behaviourmod.SHOTS_FEATURE}, "it lacks shots-by-name"), (None, "only OpenHoD runs")):
            s.ld.features = features
            act = s.ld.m.active(s.ld.scan())
            need, _ = ml.chapter_needs([{"kind": "mod", "name": "HoDMod_20", "title": "L", "mod": {"needs_mods": [
                {"uuid": uid(1), "name": "Bats", "added": True}]}}], {}, set(), {}, (), {m["uuid"] for m in act})
            check(len(need) == 1, "the start refuses an installed level that needs it, as for any mod that can't be on")
            raises(lambda: s.install(19, [bat(1)]), ce.CustomEnemyError, part, "an install, Play's too: refused")
            e = ce.mod_enemies(s.ld.market)[0]
            check(e["base"] == base and not e["ready"] and part in (e["why"] or ""), "the editor lists it as not ready (%s)" % e["why"])
            check(ce.read_mod_enemy(base, need_module=False)["name"] == "DLL_ExBat", "... and still reads what it is")
        s.ld.features = FEATURES
        check(ce.mod_enemies(s.ld.market)[0]["ready"], "back on a build that can: ready")


def test_levels(tmp):
    print("-- levels")
    u1, u2 = uid(901), uid(902)
    a, b = Site(os.path.join(tmp, "a")), Site(os.path.join(tmp, "b"))
    a.ld.put(mod(1))
    b.ld.put(mod(2), mod(1))   # (there another mod has the enemy's own name already)
    level = [bat(1), bat(2), clone(3, u1)]
    got = {}
    for s, what in ((a, "a"), (b, "b")):
        with s.patched():
            _n, failed, _m = s.sync()
            check(not failed, "PC %s: the mods are in place (%s)" % (what, failed))
            if s is b:   # (and another enemy of the clone's name)
                s.install(19, [clone(1, u2)], level=uid(903))
            local = s.ld.names()["bats001"]["DLL_ExBat"]
            dst, out = s.install(20, copy.deepcopy(level))
            check([o["game_name"].lower() for o in out[:2]] == [local.lower()] * 2 and out[0]["game_name"] != out[1]["game_name"]
                  and out[0]["module"] == local and out[0]["enemy"] == levelrefs.enemy_uuid(uid(1), "DLL_ExBat") and
                  os.path.isdir(os.path.join(dst, "data", "enemy", local)) and read_set(dst, 20) == [o["game_name"] for o in out],
                  "PC %s: the level's records, files and placements have the local name %s" % (what, local))
            ids = {e["record"]: e["uuid"] for e in forkids.derive(dst)["enemies"]}
            check([registry_uuid(dst, uid(900), o) for o in out] == [
                ids[o["game_name"]] for o in out[:2]] + [record_uuid(uid(900), ce.clone_game_name("DLL_AAAAB", 20))] and
                  [ids[o["game_name"]] for o in out[:2]] == [identity.migrate_level_enemy(uid(900), o["id"]) for o in out[:2]],
                  "PC %s: the fork's registry gets no UUID from a local name, though the project says none: the mod's enemies "
                  "are the level's, as the editor says, the clone keeps the one its author's name gives" % what)
            pack = os.path.join(s.ld.tmp, "c.hodchapter")
            chapterpack.export_package(dst, s.hdr, pack, {"title": "zz", "package": 20, "stage": "stage20_00", "map": "map20_00"})
            with zipfile.ZipFile(pack) as z:
                files = {n: z.read(n) for n in z.namelist() if n.startswith("package/")}
            names = [local, out[2]["game_name"].upper().replace("DLL_", "")] if s is b else [local]
            held = [(n, x) for x in names for n, d in files.items()   # (the mod's own name is the base's)
                    if x.lower().encode() in d.replace(b"/DLL_ExBat", b"").lower() or x.lower() in n.lower()]
            check(not held, "PC %s: a chapter packed again from the install holds no local name (%s)" % (what, held))
            check(modlist.pack_hash(pack) == modlist.repack_hash(dst, s.hdr), "PC %s: ... and has the hash the list gives it" % what)
            got[what] = (modlist.game_hash(dst), files, [o["game_name"] for o in out], local)
            # the pack installed again
            again = os.path.join(s.ld.market, "HoDMod_20")
            shutil.rmtree(again)
            for n, d in files.items():
                write(os.path.join(again, *n.split("/")[1:]), d)
            Site.library(again, "DLL_AAAAB", b"library of " + u1.encode())   # (OpenHoD's is in no shared pack)
            out = ce.finalize(again, 20, s.ld.market, s.ld.gd)
            check([o["game_name"] for o in out] == got[what][2] == read_set(again, 20),
                  "PC %s: the pack installs to the same names" % what)
            # an author's own UUID declarations name the enemies as the level does: they hold on every PC
            ids = json.dumps({"version": 1, "enemies": [{"record": ce.PLACEHOLDER % 0, "uuid": uid(910)}, {
                "record": ce.clone_game_name("DLL_AAAAB", 20), "uuid": uid(911)}]}, separators=(" ,", ":"))
            dst, out = s.install(20, copy.deepcopy(level), ids=ids)
            with open(os.path.join(dst, forkids.FILE), "rb") as f:
                own = f.read()
            check([(e["record"], e["uuid"]) for e in forkids.fork_reads(own)["enemies"]] == [
                (out[0]["game_name"], uid(910)), (out[2]["game_name"], uid(911))],
                "PC %s: an author's UUIDs go to this PC's names of the enemies" % what)
            chapterpack.export_package(dst, s.hdr, pack, {"title": "zz", "package": 20, "stage": "stage20_00", "map": "map20_00"})
            with zipfile.ZipFile(pack) as z:
                own = z.read("package/" + forkids.FILE)
            check(own == ids.encode() and modlist.pack_hash(pack) == modlist.repack_hash(dst, s.hdr),
                  "PC %s: ... and a pack has the author's bytes (%s)" % (what, own))
            got[what] += (modlist.game_hash(dst),)
    check(got["a"][2] != got["b"][2] and got["a"][3] != got["b"][3], "the two PCs have other names (%s, %s)" % (
        got["a"][2], got["b"][2]))
    diff = [n for n in set(got["a"][1]) | set(got["b"][1]) if got["a"][1].get(n) != got["b"][1].get(n)]
    check(not diff and got["a"][0] == got["b"][0], "... and the same chapter: one hash in the set code, one pack (%s)" % diff)

    check(got["a"][4] == got["b"][4] != got["a"][0], "... with an author's UUIDs too, which count")

    print("-- an installed level when the mod changes")
    s = b
    with s.patched():
        dst = os.path.join(s.ld.market, "HoDMod_20")
        local = got["b"][3]
        m, files = mod(1)
        m["version"], m["enemy_kit"]["recipes"][0]["params"]["what"] = 2, "another"
        s.ld.put((m, files))
        lib = os.path.join(dst, "hodmods", "hodfork", "harmonyrecomp_%s.dll" % local)
        with open(lib, "rb") as f:
            old = f.read()
        with Patched((cotmkit, "runs", lambda *a, **k: [(x, p, {n: d.replace(b"XEX2", b"XEX3") for n, d in o.items()})
                                                        for x, p, o in fake_runs(*a, **k)])):
            notes, failed, _m = s.sync()
        with open(lib, "rb") as f:
            check(not failed and f.read() != old, "a new build of its module: the level gets it (%s)" % failed)
        check(s.ld.names()["bats001"]["DLL_ExBat"] == local, "... under the same name")
        check(not any("install the level again" in x for x in notes), "... and nothing to install again")
        recipe = os.path.join(dst, *ce.RECIPE.split("/"))
        with open(recipe, encoding="utf-8") as f:
            r = json.load(f)
        for o in r["installed"]["enemies"][:2]:   # (as an old-form kit's install left it)
            o.pop("enemy")
            o.update(module="DLL_ExBat", game_name=ce.variant_name("DLL_ExBat", 20, 0))
        write(recipe, json.dumps(r))
        notes, failed, _m = s.sync()
        check(not failed and any("install the level again" in x and "Mist Bat 1" in x for x in notes),
              "a level from before the mod lost its slots: told to install it again, the start goes on (%s)" % notes)

    print("-- a fixed copy in a level keeps its name from the new kit")
    s = Site(os.path.join(tmp, "c"))
    s.ld.put(mod(1))
    with s.patched():
        dst = os.path.join(s.ld.market, "HoDMod_20")
        write(os.path.join(dst, "dll", "enemy", ce.variant_name("DLL_ExBat", 20, 0) + ".dll"), b"fixed")
        check(s.ld.names()["bats001"]["DLL_ExBat"].lower() != "dll_exbat", "the new kit's module gets another name")
        shutil.rmtree(dst)
        _n, failed, _m = s.sync()
        check(s.ld.names()["bats001"]["DLL_ExBat"] == "DLL_ExBat" and not failed, "without it: its own")
        _d, out = s.install(19, [clone(1, u1, "DLL_ExBat")])
        check(out[0]["game_name"].lower() != "dll_exbat" and out[0]["own_name"] == "DLL_ExBat",
              "a level's clone of a name a mod's module has here: installed under another")
        d1, o1 = s.install(18, [bat(1)], level=uid(910))
        d2, o2 = s.install(17, [bat(1)], level=uid(911))
        p = [os.path.basename(f) for f, i, _l in enemyproxy.package_modules(s.ld.market, "hodfork") if i["name"] == "DLL_ExBat"]
        check(sorted(p) == ["HoDMod_17", "HoDMod_18"] and o1[0]["game_name"] != o2[0]["game_name"],
              "the mod's enemy in two levels: one module for both, a record each")
        check(ce.packages_for([bat(1)]) == ce.packages_for([{"base": "mod:nobody/some-enemy"}]) != [],
              "the packages such a level fits don't hang on this PC's name")
        k = ce.read_mod_enemy("mod:bats001/DLL_ExBat")
        check(k["enemy"] == levelrefs.enemy_uuid(uid(1), "DLL_ExBat") and k["local"] == "DLL_ExBat" and
              set(k["profiles"]) == {"hodfork"}, "the kit says its enemy's UUID")
        write(k["module"], fake_xex("DLL_Other"))
        raises(lambda: ce.read_mod_enemy("mod:bats001/DLL_ExBat"), ce.CustomEnemyError, "no host library",
               "a library built from another module file is not the kit's")
        s.ld.put(mod(1, shot="dllshotBall", slot=0x86000000))
        raises(lambda: ce.read_mod_enemy("mod:bats001/DLL_ExBat"), ce.CustomEnemyError, "another version of the mod",
               "the mod back to its form with slots: its kit is made again first")


# ------------------------------------------------------------------------------------------------ a real build
def test_build(tmp, exe, content):
    print("-- real modules and libraries (%s)" % exe)
    import time
    ld = Loader(tmp)
    ld.put(mod(1, enemy="mist-bat"))
    read_src = moduleclone.content_reader(content)
    read = lambda rel: read_src(rel) if rel.startswith("dlc:") and "/dll/" in rel else dlc_file(content, rel)   # noqa: E731
    with Patched((ce, "MOD_ENEMY_STORE", ld.kits), (ce, "ADDED_MODS_DIR", ld.user), (ce, "BUILTIN_MODS_DIR", ld.builtin),
                 (ce, "MOD_STATE_FILE", os.path.join(tmp, "none.json")),
                 (enemyproxy, "_approved_path", lambda: os.path.join(tmp, "approved.json"))):
        p = hodmod.Patch(os.path.join(ld.user, "bats001.hodmod"))
        names = cotmkit.pick_all([p.m], content)[uid(1)]
        spec = cotmkit.spec_of(p.m, names=names)
        cotmkit.build_kit(None, read, 1, spec=spec, mod_files=p.files)
        pkg = cotmkit.local_package(p.m["packages"][0], spec)
        folder = os.path.join(tmp, "market", modpackage.PREFIX + "40")
        for rel, b in modpackage.assemble(pkg, p.files, None, 40, read, mod_id=p.id).items():
            write(os.path.join(folder, *rel.split("/")), b)
        for d in os.listdir(content):   # (ensure reads the templates again from the folder the package is in)
            src = os.path.join(content, d, "dll")
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(tmp, "market", d, "dll"))
                shutil.copytree(os.path.join(content, d, "000info"), os.path.join(tmp, "market", d, "000info"))
        t, cache = time.time(), os.path.join(tmp, "cache")
        done = []
        r = cotmkit.ensure(folder, exe, then=lambda *a: done.append(a), spec=spec, cache=cache)
        check(r["state"] == "building", "the build starts (%s)" % r)
        while r["state"] == "building" and not done and time.time() - t < 1500:
            time.sleep(1)
        check(bool(done) and done[0][0] == "done", "both libraries are built (%d s, %s)" % (time.time() - t, done))
        check(cotmkit.ensure(folder, exe, spec=spec, cache=cache)["state"] == "ready", "the next start: in place, nothing built")
        k = ce.read_mod_enemy("mod:bats001/mist-bat")
        check(k["local"] == names["mist-bat"] and set(k["profiles"]) == {"hodfork"}, "the enemy's kit reads, its library fits")
        write(os.path.join(folder, "mod.json"), json.dumps({"kind": "hodmod", "hodmod": "bats001", "package_id": "kit",
                                                            "modules": {"mist-ball": names["mist-ball"]}}))
        got = enemyproxy.package_modules(os.path.join(tmp, "market"), "hodfork")
        check([(i["name"], i.get("relocatable")) for _f, i, _l in got] == [(names["mist-ball"], True)],
              "the shot's library is taken, for any address (%s)" % [i for _f, i, _l in got])


def dlc_file(content, rel):
    """The bytes of "dlc:NN/<path>" in the content folder, None without it."""
    if not rel.startswith("dlc:"):
        return None
    n, _, path = rel[4:].partition("/")
    f = os.path.join(ce.package_folders(content).get(int(n), ""), *path.split("/"))
    if not os.path.isfile(f):
        return None
    with open(f, "rb") as h:
        return h.read()


def main():
    tmp = tempfile.mkdtemp(prefix="anyaddrmods_")
    try:
        if sys.argv[1:2] == ["--build"]:
            test_build(os.path.join(tmp, "build"), sys.argv[2], sys.argv[3])
        else:
            test_hundred(os.path.join(tmp, "many"))
            test_conflicts()
            test_refused(os.path.join(tmp, "refused"))
            test_grown(os.path.join(tmp, "grown"))
            test_reload(os.path.join(tmp, "reload"))
            test_sync(os.path.join(tmp, "sync"))
            test_levels(os.path.join(tmp, "levels"))
            test_old_levels(os.path.join(tmp, "before"))
            test_other_target(os.path.join(tmp, "other"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
