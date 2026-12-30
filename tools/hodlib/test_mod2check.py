"""Offline tests of format 2 mods in the Mod Loader's scan (hodlib/mod2check.py and its branches in hodmod.py, hodmods.py,
itemslots.py and conflicts.py): how they are listed, every reason one can't be on, their item numbers beside format 1 mods,
and that format 1 mods are treated as before. A made-up game (its tables, text and official packages) and a faked OpenHoD
stamp; nothing is installed and no game is started.

  .venv/Scripts/python.exe -I tools/hodlib/test_mod2check.py
  .venv/Scripts/python.exe -I tools/hodlib/test_mod2check.py --before 23b75bdc
        the Mod Loader's answers for every format 1 .hodmod in the checkout, on the real older game and the newest OpenHoD
        build here, with the four files of that commit (read from git) and with today's: they must be equal
"""
import copy
import glob
import hashlib
import importlib.abc
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gamefiles  # noqa: E402
CHANGED = ("hodlib.hodmod", "hodlib.itemslots", "modloader.hodmods", "modloader.conflicts")
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


# ================================================================ before and after (format 1 mods only)
class _Old(importlib.abc.MetaPathFinder, importlib.abc.SourceLoader):
    """The CHANGED modules as a commit has them, under their own names and paths."""

    def __init__(self, commit):
        self.commit = commit

    def find_spec(self, name, path, target=None):
        return importlib.util.spec_from_loader(name, self, origin=self.get_filename(name)) if name in CHANGED else None

    def get_filename(self, name):
        return os.path.join(TOOLS, *name.split(".")) + ".py"

    def get_data(self, path):
        rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
        return subprocess.run(["git", "show", "%s:%s" % (self.commit, rel)], cwd=ROOT, check=True, capture_output=True).stdout


def _games():
    """[(name, exe, content root)] of the games here: the older PC build's, and the OpenHoD builds with the longest feature list, one
    that can't take a format 2 mod and one that can ("openhod format 2")."""
    out = []
    if os.path.isfile(gamefiles.OLD_EXE):
        out.append(("harmonyrecomp", gamefiles.OLD_EXE, gamefiles.USER))
    best = {}
    for f in glob.glob(os.path.join(ROOT, "recomps", "hodfork", "game*", "openhod.json")):
        try:
            with open(f, encoding="utf-8") as fh:
                got = json.load(fh).get("features") or []
        except (OSError, ValueError):
            continue
        exe = os.path.join(os.path.dirname(f), "harmonyrecomp.exe")
        name = "openhod format 2" if {"shared-package", "item-table"} <= set(got) else "openhod"
        if os.path.isfile(exe) and (name not in best or len(got) > best[name][0]):
            best[name] = (len(got), exe, out[0][2] if out else None)
    if out:
        out += [(name, best[name][1], best[name][2]) for name in sorted(best)]
    return out


def probe(dst, commit, mods_dir):
    """What the Mod Loader answers for the mods of a folder, on each game, as JSON in dst."""
    if commit:
        sys.meta_path.insert(0, _Old(commit))
    from hodlib import hodmod, itemslots
    from modloader import conflicts, hodmods, modloader
    print("hodmod.py: %s, %d mods" % ("as in " + commit if commit else "today's", len(os.listdir(mods_dir))))
    assert hasattr(hodmod, "Format2Error") == bool(commit)
    ids = []
    for f in sorted(os.listdir(mods_dir)):
        try:
            ids.append(hodmod.Patch(os.path.join(mods_dir, f)).id)
        except (hodmod.PatchError, OSError):
            pass
    # (all on, half of them on, none: what clashes in one set fits in another)
    sets = {"all": set(ids), "half": set(ids[::2]), "other half": set(ids[1::2]), "reversed": set(ids), "off": set()}
    out = {}
    for game, exe, content in _games():
        cfg = {"exe": exe, "content_root": content}
        for name, on in sets.items():
            tmp = tempfile.mkdtemp(prefix="mod2check_")
            try:
                order = list(reversed(ids)) if name == "reversed" else ids
                store = {"hodmods.json": {i: {"enabled": i in on, "order": n} for n, i in enumerate(order)}}
                m = hodmods.Mods(os.path.join(TOOLS, "modloader", "mods"), tmp, store.get, store.__setitem__,
                                 modloader.HODMODS._game_data, modloader.HODMODS._packages, lambda c: [])
                m.user_dir = mods_dir
                t = time.time()
                mods, stack = m.scan(cfg)
                took = time.time() - t
                act = m.active(mods)
                got = {"page": m.public(mods), "plans": {x["id"]: _plain((x.get("check") or {}).get("plan")) for x in mods},
                       "slots": {k: _plain(getattr(stack.slots, k)) for k in (
                           "at", "items", "owner", "errors", "notes", "registry", "segments", "taken", "bits")},
                       "seats": {k: _plain(getattr(stack.seats, k, None)) for k in (
                           "at", "bench", "owner", "errors", "notes", "templates", "bases", "equip_items")},
                       "items.json": itemslots.items_decls(stack.slots, m.start_layouts(act)),
                       "files": _plain(stack.data), "by": stack.by, "item_error": stack.item_error,
                       "conflicts": conflicts.overlaps(mods, stack),
                       "start": hodmod.conflicts([x["patch"] for x in act])}
                with open(m.identity_path, encoding="utf-8") as f:
                    got["catalog"] = json.load(f)
                out["%s, %s" % (game, name)] = json.loads(json.dumps(got, sort_keys=True, default=str).replace(
                    json.dumps(tmp)[1:-1], "<tmp>"))
                print("  %s, %s: %d on and fitting, %d items, %d characters, %d pairs, %.1f s" % (
                    game, name, len(act), len(stack.slots.at), len(stack.seats.owner), got["conflicts"]["count"], took))
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, sort_keys=True)


def _plain(v):
    """v as JSON can hold it: bytes as their sha256, sets sorted, keys as text."""
    if isinstance(v, (bytes, bytearray)):
        return hashlib.sha256(v).hexdigest()
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (set, frozenset)):
        return sorted(map(_plain, v), key=str)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v if v is None or isinstance(v, (str, int, float, bool)) else repr(v)


def _differ(a, b, path=""):
    if type(a) is not type(b):
        return ["%s: %.80r, %.80r" % (path, a, b)]
    if isinstance(a, dict):
        return [d for k in sorted(set(a) | set(b)) for d in (
            _differ(a[k], b[k], path + "/" + k) if k in a and k in b else ["%s/%s: in one only" % (path, k)])]
    if isinstance(a, list) and len(a) == len(b):
        return [d for n, (x, y) in enumerate(zip(a, b)) for d in _differ(x, y, "%s[%d]" % (path, n))]
    return [] if a == b else ["%s: %.80r, %.80r" % (path, a, b)]


def before_and_after(commit):
    from hodlib import hodmod
    with tempfile.TemporaryDirectory(prefix="mod2check_") as tmp:
        mods_dir, seen, n = os.path.join(tmp, "mods"), set(), 0
        os.makedirs(mods_dir)
        for pattern in ("tools/modloader/loader_data/hodmods/*.hodmod", "examples/*/*.hodmod", "examples/*/*/*.hodmod",
                        "work/*/*.hodmod", "work/*/out/*.hodmod", "work/*/*/out/*.hodmod"):
            for f in sorted(glob.glob(os.path.join(ROOT, *pattern.split("/")))):
                try:
                    p = hodmod.Patch(f)
                except (hodmod.PatchError, OSError):
                    continue
                if p.m.get("mod2") or p.uuid in seen or p.id in seen or os.path.getsize(f) > 4 << 20 or n >= 90:
                    continue
                seen |= {p.uuid, p.id}
                shutil.copy(f, os.path.join(mods_dir, "%03d-%s.hodmod" % (n, p.id)))
                n += 1
        got = []
        for c in (commit, ""):
            dst = os.path.join(tmp, "out-%s.json" % (c or "now"))
            subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--probe", dst, c, mods_dir], check=True)
            with open(dst, encoding="utf-8") as f:
                got.append(json.load(f))
    for k in sorted(got[0]):
        d = _differ(got[0][k], got[1].get(k))
        check(not d, "%s: the same before and after (%d bytes of answers)%s" % (
            k, len(json.dumps(got[0][k])), "".join("\n        " + x for x in d[:10])))
    games = len(_games())
    check(games and len(got[0]) == 5 * games, "%d games, five sets of mods each" % games)


# ================================================================ a made-up game
DLC = {1: "PYRAMID", 2: "NEWMANY", 3: "LORDFLIES", 4: "ORIGINS", 7: "LEGENDFUMA", 11: "JULIUS", 12: "MARIA", 13: "RICHTER",
       14: "YOKO", 15: "SIMON", 16: "GETSU"}
FORK = {"shared-package", "item-table", "char-modules", "item-ext-ids", "content-rows", "text-keys", "behaviour"}


def game(tmp, dlc=tuple(DLC)):
    """(game data folder, packages folder): every item table of the base game and the official packages, rows of zeros, and
    six text banks."""
    from hodlib import itemslots, mod2check, txrc
    gd, root = os.path.join(tmp, "assets"), os.path.join(tmp, "content")

    def put(path, data):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def table(k, first, count):
        return k.magic.encode() + struct.pack(">IIII", k.version, count, first, 0) + bytes(count * k.size)
    bank = txrc.write([[["Base"] for _ in range(17)]])
    for k in itemslots.KINDS.values():
        put(os.path.join(gd, "data", "player", k.set + ".dat"), table(k, 0, itemslots.BASE_COUNT[k.name]))
    for lang in itemslots.LANGS:
        put(os.path.join(gd, "data", "text", "textres_%s.txrc" % lang), bank)
    for n in dlc:
        put(os.path.join(root, DLC[n], "000info", "package%02d.dat" % n), b"PackageInfo\r\n")
        for lang in itemslots.LANGS:
            put(os.path.join(root, DLC[n], "data", "text", "textres%02d_%s.txrc" % (n, lang)), bank)
        for kind, by in mod2check.ITEM_DLC.items():
            if n in by:
                k = itemslots.KINDS[kind]
                put(os.path.join(root, DLC[n], "data", "item", "%s_dlc%02d.dat" % (k.set, n)),
                    table(k, by[n][0], by[n][1] - by[n][0] + 1))
    return gd, root


class Loader:
    """A Mod Loader on the made-up game. feats: what the stamp lists (None: not an OpenHoD build)."""

    def __init__(self, tmp, feats=FORK, dlc=tuple(DLC), exe="game.exe"):
        from modloader import hodmods
        self.tmp, self.store, self.exe = tmp, {"hodmods.json": {}}, exe
        self.gd, self.root = game(tmp, dlc)
        self.dir = os.path.join(tmp, "mods")
        os.makedirs(self.dir)

        class M(hodmods.Mods):
            stamp = feats

            @classmethod
            def fork_serves_files(cls, cfg):
                return cls.stamp is not None and bool(cfg.get("exe"))

            @classmethod
            def fork_has(cls, cfg, name):
                return cls.stamp is not None and name in cls.stamp

            @classmethod
            def runs_feature(cls, fid, cfg):
                return cls.fork_has(cfg, fid)
        self.m = M(self.dir, os.path.join(tmp, "data"), self.store.get, self.store.__setitem__, lambda c: self.gd,
                   lambda c: self.root, lambda c: [])

    def put(self, *mods, on=True):
        """mods: (manifest, files) in load order, below those already there."""
        from hodlib import testmods2
        for m, files in mods:
            with open(os.path.join(self.dir, m["id"] + ".hodmod"), "wb") as f:
                f.write(testmods2.pack(m, files))
            s = self.store["hodmods.json"]
            s[m["id"]] = {"enabled": on, "order": len(s)}
        return self

    def scan(self):
        mods, stack = self.m.scan({"exe": self.exe, "content_root": self.root})
        return {m["id"]: m for m in mods}, stack


def fake_images():
    """No builder here: every character's template image counts as ready."""
    from hodlib import playerhost
    playerhost.image_status = lambda *a, **k: None


def in_tmp(fn):
    def run():
        print("-- " + fn.__name__[5:].replace("_", " "))
        with tempfile.TemporaryDirectory(prefix="mod2check_") as tmp:
            fn(tmp)
    return run


# ================================================================ the tests
def test_shim():
    print("-- the parsed manifest")
    from hodlib import behaviourmod, hodmod, identity, luacheck, testmods2
    m, files = testmods2.rusty(7)
    p = hodmod.Patch(testmods2.pack(m, files))
    old = hodmod.parse_manifest({"format": "hodmod", "format_version": 1, "uuid": identity.mint(), "id": "x",
                                 "needs": ["text-keys"], "text_keys": {"x": "x"}})
    check(set(old) <= set(p.m) and set(p.m) - set(old) == {"mod2", "mod2_problem"}, "every key of a format 1 mod (%s)" % sorted(
        set(old) ^ set(p.m)))
    check(p.m["needs"] == [] and p.m["item_slots"] is None and p.m["packages"] == [] and p.m["overlays"] == [] and
          p.m["groups"] == [] and p.m["text_keys"] is None and p.m["title"] == "Rusty 07", "empty but for its head")
    u = testmods2.uid("rusty-07", "character", "hero")
    c, = p.m["characters"]
    check(c["uuid"] == u and c["def"] == "data/player/player_c%s.def" % u[:8].upper() and c["owner"] == p.uuid and
          c["equips"]["like"] == identity.official("character", 10) and len(c["equips"]["items"]) == 5, "its character: %s" % c["def"])
    check([h["host"] for h in hodmod.host_characters(p.m)] == ["simon"], "its host")
    check([s for s, _b in luacheck.lua_scripts(p)] == ["hero"] and luacheck.lua_scripts(p)[0][1] == files["files/hero.lua"] and
          p.m["behaviour"]["scripts"][0]["file"] == "files/behaviour/hero.lua" and p.files["files/hero.lua"],
          "its script under the name api 1 takes")
    ids = p.identities()
    check([(e["kind"], e["name"]) for e in ids] == [("mod", "Rusty 07"), ("weapon", "Whip 07"), ("subweapon", "Bomb 07"),
                                                    ("subweapon", "Ring 07"), ("subweapon", "Shot 07"),
                                                    ("subweapon", "Flame 07"), ("character", "Rusty 07")] and
          all(e["owner"] == p.uuid for e in ids[1:]), "the catalog's names")
    sprites = [s["path"] for s in p.m["behaviour"]["assets"]["sprites"]]
    check(len(sprites) == 4 and sprites[0] == "data/opd/skill/oh/p_%s.opd" % testmods2.uid("rusty-07", "item", "bomb")[:8],
          "its skills' art by tag, the weapon's not")
    try:
        hodmod.Patch(testmods2.pack(dict(m, id="openhod-shared"), files))
        check(False, "the shared package's id")
    except hodmod.PatchError as e:
        check("own package" in str(e), "the shared package's id is refused: %s" % e)
    from hodlib import behaviourmod
    many = dict(m, characters=[dict(m["characters"][0], id="c%d" % i, uuid=testmods2.uid("many", str(i))) for i in range(20)])
    p = hodmod.Patch(testmods2.pack(many, files))
    needs = behaviourmod.list_needs(p.m["behaviour"]) if p.m["behaviour"] else None
    check(p.m["mod2_problem"] is None and len(hodmod.host_characters(p.m)) == 20 and needs == ["20 characters with scripts (4)"],
          "20 characters with scripts: it reads, and an engine without mod-lists-grow is told (%s, %s)" % (p.m["mod2_problem"], needs))


def test_item_dlc():
    print("-- which DLC an item comes with")
    from hodlib import gamenames, hodmod, hodmod2, itemslots, mod2check, sharedchars, charmodules
    for kind, k in itemslots.KINDS.items():
        got = [mod2check.item_dlc(hodmod2.Ref("game", kind, g.name, g.uuid, g.number)) is not None
               for g in sorted(gamenames.names()[kind].values(), key=lambda g: g.number)]
        check(got == [i >= itemslots.BASE_COUNT[kind] for i in range(k.official)], "%s: the base game's have none, every "
              "other one has" % kind)
    rooms = {}
    for g in gamenames.names()["character"].values():
        ref = hodmod2.Ref("game", "character", g.name, g.uuid, g.number)
        rooms[mod2check.template_of(ref)] = (sharedchars._builder().record_room(sharedchars._template(
            type("C", (), {"host": ref}))), mod2check._host_dlc(ref))
    check(set(rooms) == set(charmodules.TEMPLATES) and rooms["simon"] == (5, 15) and rooms["axearmor"] == (0, None),
          "the hosts' skill places and DLC: %s" % rooms)
    games = _games()
    if not games:
        print("skip the real packages (no game here)")
        return
    from modloader import modloader
    cfg = {"exe": games[0][1], "content_root": games[0][2]}
    st = hodmod.Stack(modloader.HODMODS._game_data(cfg), None, modloader.HODMODS._packages(cfg))
    real = {}
    for kind, k in itemslots.KINDS.items():
        for n in range(1, 100):
            b = st.original("dlc:%02d/data/item/%s_dlc%02d.dat" % (n, k.set, n))
            if b:
                count, first = struct.unpack_from(">II", b, 8)
                real.setdefault(kind, {})[n] = (first, first + count - 1)
    check(all(mod2check.ITEM_DLC[k][n] == r for k, d in real.items() for n, r in d.items()) and real,
          "as the official packages installed here number them (%d tables)" % sum(map(len, real.values())))


@in_tmp
def test_hundred(tmp):
    from hodlib import itemslots, testmods2
    os.environ["HOD_DEV_FORMAT2"] = "1"
    try:
        ld = Loader(tmp).put(*testmods2.hundred())
        t = time.time()
        mods, stack = ld.scan()
        took = time.time() - t
    finally:
        del os.environ["HOD_DEV_FORMAT2"]
    bad = {i: m["reason"] for i, m in mods.items() if m["status"] != "compatible"}
    check(len(mods) == 100 and not bad, "100 mods are listed and fit (%.1f s) %s" % (took, list(bad.items())[:2]))
    by = {}
    for u, (kind, index) in stack.slots.at.items():
        by.setdefault(kind, []).append(index)
    check({k: (min(v), len(v)) for k, v in by.items()} == {"weapon": (147, 150), "subweapon": (20, 200), "soul": (119, 1000),
                                                          "martial": (12, 50)} and
          all(sorted(v) == list(range(min(v), min(v) + len(v))) for v in by.values()),
          "one run of numbers a kind, after the game's and the pinned ones (%s)" % {k: (min(v), len(v)) for k, v in by.items()})
    check(len(stack.seats.owner) == 100 and len(stack.seats.images) == 1, "100 characters on one image")
    d = itemslots.items_decls(stack.slots)
    check(len(d["items"]) == 1400 and sum(i.get("slot") == "enchant" for i in d["items"]) == 500 and
          max(i["id"] for i in d["items"]) > itemslots.EXT_BASE, "items.json lists them, extension ids too")
    notes = [i for i, m in mods.items() if "no voice on Character Select" in m["reason"]]
    check(len(notes) == 85 and "rusty-15" not in notes and "rusty-16" in notes, "15 select voices, a note for the others")
    check(all("mod-loot" in mods["nathan-%02d" % n]["reason"] for n in range(1, 51)) and "mod-loot" not in mods["rusty-01"]["reason"],
          "no loot: a note")
    r = mods["rusty-02"]
    b = r["check"]["plan"]["behaviour"]
    bomb = testmods2.uid("rusty-02", "item", "bomb")
    check([s["path"] for s in b["assets"]["sprites"]][:1] == ["data/opd/skill/oh/p_%s.opd" % bomb[:8]] and
          len(set(stack.mod2.tags.values())) == 1400, "art files by this start's tags")
    check(b["items"]["bomb"] == dict(stack.slots.info(bomb)) and sorted(b["items"]) == ["bomb", "flame", "ring", "shot", "whip"]
          and len(b["rows"]) == 5 and (2, b["items"]["bomb"]["index"], False) in b["rows"], "a script's items with this start's "
          "numbers: %s" % b["items"]["bomb"])
    check(len(mods["nathan-01"]["check"]["plan"]["behaviour"]["rows"]) == 22, "a Nathan-shaped mod: 22 rows")
    k = itemslots.KINDS["martial"]
    table = itemslots.table_target("martial", itemslots.BASE)
    check(not stack.slots.segments and not stack.slots.registry and not stack.item_error and set(stack.data) == {table} | {
        itemslots.bank_target(itemslots.BASE, x) for x in itemslots.LANGS} and struct.unpack_from(">I", stack.data[table], 8)[0] == 62
        and len(stack.data[table]) == 20 + 62 * k.size, "no table and no registry entry of the old kind: only the game's martial "
        "arts table and text are changed (62 rows)")
    from modloader import conflicts
    o = conflicts.overlaps(list(mods.values()), stack)
    check(o["count"] == 0 and not o["notes"], "no two of them clash (%s)" % o["notes"])
    type(ld.m).stamp = FORK | {mod2check.SELECT_VOICE}
    os.environ["HOD_DEV_FORMAT2"] = "1"
    try:
        mods, newer = ld.scan()
    finally:
        del os.environ["HOD_DEV_FORMAT2"]
    check(not [i for i, m in mods.items() if "no voice on Character Select" in m["reason"]] and
          len(newer.mod2.voices) == 100, "a build that plays the select voices itself: all 100 have theirs, no note")
    ld.store["hodmods.json"]["rusty-01"]["enabled"] = False
    type(ld.m).stamp = FORK - {"behaviour"}
    mods, _s = ld.scan()
    check("not supported" not in mods["rusty-01"]["reason"] and "scripts" in mods["rusty-01"]["reason"] and
          mods["rusty-01"]["status"] == "incompatible", "without the switch its scripts keep it off, off or on: %s" %
          mods["rusty-01"]["reason"])


def bare(n, shape="rusty"):
    """A test mod without its scripts."""
    from hodlib import testmods2
    m, files = getattr(testmods2, shape)(n)
    m = copy.deepcopy(m)
    del m["scripts"], m["characters"][0]["scripts"]
    return m, files


def test_lowering():
    """What a character's moves, the mod's data and its sound banks become for the script engine."""
    print("-- lowering")
    from hodlib import behaviourmod, hodmod, testmods2
    m, files = testmods2.moves(1)
    p = hodmod.Patch(testmods2.pack(m, files))
    b = p.m["behaviour"]
    check(p.m["mod2_problem"] is None and b is not None, "the script engine takes it (%s)" % p.m["mod2_problem"])
    h = b["characters"]["hero"]
    check(h["move"] == {"walk_speed": 1.5, "air_jumps_max": 2} and h["native_off"] == ["whip"] and
          h["mechanics"] == [{"from": "shanoa", "group": "magnes"}] and h["borrow"] == m["characters"][0]["borrow"], "its moves")
    check(h["motions"] == "motions-2" and {d["name"] for d in b["data"]} == {"moves", "motions-1", "motions-2"} and
          p.files["files/behaviour/motions-2.json"] == files["files/motions.json"] and
          p.files["files/behaviour/motions-1.json"] == files["files/more.json"], "its data, the motions under a free name")
    check(b["assets"]["sounds"] == [], "the banks' paths come at the start")
    check(p.m["character_layout"] == [p.m["mod2"].characters[0].layout] and p.m["needs_features"] == ["char-mechanics"],
          "its slots and the feature it needs")
    axe = copy.deepcopy(m)
    axe["characters"][0].update(mechanics=[], borrow=[{"name": "x", "from": "axe-armor", "state": 5}])
    got = hodmod.Patch(testmods2.pack(axe, files)).m
    check(got["behaviour"]["characters"]["hero"]["borrow"][0]["from"] == "axearmor", "a game name as its template's")
    for key, value, words in (("move", {"walk_speed": 99}, "walk_speed"), ("move", {"fly": 1}, "no movement field"),
                              ("native_off", ["kick"], "native_off"), ("borrow", [], "in \"borrow\"")):
        bad = copy.deepcopy(m)
        bad["characters"][0][key] = value
        why = hodmod.Patch(testmods2.pack(bad, files)).m["mod2_problem"]
        check(why and words in why, "it reads, and can't be on: %s" % why)
    five = copy.deepcopy(m)
    five["sounds"] = [{"id": "s%d" % i, "art": "lines"} for i in range(behaviourmod.MAX_BANKS + 1)]
    why = hodmod.Patch(testmods2.pack(five, files)).m["mod2_problem"]
    check(why is None, "more banks than an older engine gives one mod: it reads (test_sounds has the games): %s" % why)


@in_tmp
def test_sounds(tmp):
    """The sound banks of the mods that are on: an older engine's 16, the select voice in one of them, and the paths a start gives."""
    from hodlib import mod2check, testmods2

    def scan(n, feats, each=4, made=False):
        d = os.path.join(tmp, "%d-%s-%d-%s" % (n, "v" if "select-voice" in feats else "", each, made))
        os.makedirs(d)
        mods = []
        for i in range(1, n + 1):
            m, files = testmods2.moves(i)
            m["sounds"] = [{"id": "voice" if not k else "s%d" % k, "art": "lines"} for k in range(each)]
            mods.append((m, files))
        ld = Loader(d, feats).put(*mods)
        if made:
            folder = os.path.join(ld.root, "HoDGameMod_60")
            os.makedirs(folder)
            with open(os.path.join(folder, "mod.json"), "w", encoding="utf-8") as f:
                json.dump({"hodmod": mod2check.SHARED_ID, "package_id": mod2check.SHARED_PACKAGE, "sounds": {mods[0][0]["uuid"]: {"voice": "data/sound/VX_T01.xsb"}},
                           "select_voice": {mods[0][0]["characters"][0]["uuid"]: {
                               "bank": "data/sound/VX_T01.xsb", "cue": "VX_T01_SELECT"}}}, f)
        return ld.scan()
    feats = FORK | {"char-mechanics"}
    got, _st = scan(5, feats)
    check([got["rusty-%02d" % i]["status"] for i in range(1, 6)] == ["compatible"] * 4 + ["incompatible"] and
          "room for 0 of the 16" in got["rusty-05"]["reason"], "the fifth mod with 4 banks: %s" % got["rusty-05"]["reason"])
    got, _st = scan(2, feats - {"select-voice"}, made=True)
    b = got["rusty-01"]["check"]["plan"]["behaviour"]
    check(b["assets"]["sounds"] == [{"id": "voice", "xsb": "data/sound/VX_T01.xsb", "xwb": "data/sound/VX_T01.xwb"}] and
          b["characters"]["hero"]["select_voice"] == {"cue": "VX_T01_SELECT", "bank": "voice"},
          "a start has the installed bank, and its select voice in the same one")
    check(got["rusty-01"]["check"]["plan"]["mod2"]["voice_banks"] == ["data/sound/VX_T01.xsb"], "its banks for the Voice language mod")
    got, _st = scan(1, feats | {"select-voice"}, each=1, made=True)
    b = got["rusty-01"]["check"]["plan"]["behaviour"]
    check(len(b["assets"]["sounds"]) == 1 and b["characters"]["hero"]["select_voice"] is None,
          "a build that plays select voices itself: the bank for the scripts alone")
    # (a build whose tables grow: any number of banks a mod and in all; the banks' files are not built here)
    from hodlib import behaviourmod
    grown = feats | {behaviourmod.GROWN_FEATURE}
    got, _st = scan(2, grown, each=70)
    check([got["rusty-%02d" % i]["status"] for i in (1, 2)] == ["compatible"] * 2, "70 banks in each of two mods: both on (%s)" % got[
        "rusty-01"]["reason"])
    got, st = scan(6, grown, each=4)
    check(all(x["status"] == "compatible" and "no voice" not in (x["reason"] or "") for x in got.values()),
          "24 banks and the select voices without select-voice: all on, no note")
    got, _st = scan(2, feats, each=5, made=True)
    why = got["rusty-01"]["reason"]
    check([x["status"] for x in got.values()] == ["incompatible"] * 2 and "5 sound banks (4 in one mod)" in why and
          "a newer OpenHoD build has no limit" in why, "an older build: the mod with 5 banks is off and says why: %s" % why)


@in_tmp
def test_script_values(tmp):
    """Which api a start runs a mod's scripts as, the mod's UUID, and the scripts a game character lists."""
    from hodlib import behaviourmod, hodmod, testmods2
    m, files = testmods2.rusty(1)
    m["scripts"].append({"id": "maria", "lua": "files/maria.lua"})
    files["files/maria.lua"] = files["files/hero.lua"] = b'hod.on("stage_start", function() hod.log("info", "x") end)\n'
    m["characters"] += [{"id": "game:character/maria", "scripts": ["maria"]}, {"id": "game-maria", "uuid": testmods2.uid(
        "rusty-01", "character", "game-maria"), "name": "G", "host": "simon", "scripts": ["hero"], "menu_art": "files/art/menu/", "hud_icon": {"portrait": testmods2.HEAD}}]

    def start(name, feats):
        d = os.path.join(tmp, name)
        os.makedirs(d)
        r = Loader(d, feats).put((m, files)).scan()[0]["rusty-01"]
        check(r["status"] == "compatible", "%s: it fits: %s" % (name, r["reason"]))
        p, got = hodmod.Patch(testmods2.pack(m, files)), r["check"]["plan"]["behaviour"]
        block = dict(p.m["behaviour"], api=got["api"], mod_uuid=got["mod_uuid"], rows=got["rows"], items_data=got["items"],
                     characters_data=got["characters"], assets=got.get("assets"))
        out = behaviourmod._mod_out("rusty-01", block, p.files, False, None, False)
        return out["behaviour.txt"].decode().splitlines(), json.loads(out["characters.json"])
    text, chars = start("values", FORK | {"script-values"})
    check(text[:2] == ["api 2", "mod_uuid " + m["uuid"].replace("-", "")], "a build with script-values: api 2 and the mod's UUID")
    uid = next(c.character.uuid for c in hodmod.Patch(testmods2.pack(m, files)).m["mod2"].character_changes)
    check(chars["game-maria-2"] == {"uuid": uid, "scripts": ["maria"]} and chars["game-maria"]["scripts"] == ["hero"] and
          set(chars) == {"hero", "game-maria", "game-maria-2"}, "a game character's scripts, under a name of no other character")
    check([x for x in text if x.startswith("character ")] == [x for x in text if x.startswith(("character hero ", "character game-maria "))],
          "and no character line for it")
    text, chars = start("numbers", FORK)
    check(text[0] == "api 1" and not any(x.startswith("mod_uuid") for x in text) and set(chars) == {"hero", "game-maria"},
          "a build without: api 1, as before")
    try:
        behaviourmod.manifest_text(1, [("a", "lua")], mod_uuid="0" * 32)
        check(False, "a mod UUID in api 1 is refused")
    except behaviourmod.BehaviourError:
        check(True, "a mod UUID in api 1 is refused")


@in_tmp
def test_reasons(tmp):
    from hodlib import identity, testmods2
    n = [0]

    def why(change=None, feats=FORK, dlc=tuple(DLC), exe="game.exe", shape="rusty", on=True, build=bare, others=()):
        n[0] += 1
        d = os.path.join(tmp, str(n[0]))
        os.makedirs(d)
        m, files = build(1, shape) if build is bare else build
        if change:
            change(m)
        mods, _st = Loader(d, feats, dlc, exe).put(*others).put((m, files), on=on).scan()
        r = mods[m["id"]]
        return r["status"], r["reason"]

    def no(what, *words, **kw):
        st, text = why(**kw)
        check(st in ("incompatible", "needs-files") and all(w in text for w in words), "%s: %s" % (what, text))
    st, text = why()
    check(st == "compatible", "a mod without scripts fits: %s" % text)
    check(why(on=False)[0] == "compatible", "and says so while it is off")
    check("nobody can use" not in text, "every item has somebody who may use it")
    st, text = why(change=lambda m: m["items"].append({"id": "lost", "uuid": testmods2.uid("lost"), "kind": "armor", "copy_of": "game:armor/sandals", "name": "Lost"}))
    check(st == "compatible" and "nobody can use its item lost" in text, "an item nobody lists is noted: %s" % text)
    no("no game chosen", "choose the game", exe="")
    no("not OpenHoD", "only OpenHoD", feats=None)
    from hodlib import mod2check
    mod2check.TOOLS_READY = False
    try:
        no("a build with everything, before the tools can install one", "can't install yet")
    finally:
        mod2check.TOOLS_READY = True
    no("today's builds", "not supported by this build yet", "shared-package and item-table", feats=FORK - {"shared-package", "item-table"})
    no("one of the two", "it needs item-table, which", feats=FORK - {"item-table"})
    no("characters", "char-modules", feats=FORK - {"char-modules"})
    no("scripts", "has scripts", "script-values", build=testmods2.rusty(1))
    check(why(build=testmods2.rusty(1), feats=FORK | {"script-values"})[0] == "compatible", "scripts with script-values")

    def scripted(src):
        m, files = testmods2.rusty(1)
        return m, dict(files, **{"files/hero.lua": src})
    same = b'hod.on("input", function(p) hod.log("info", "x") end, {filter = {character = "hero"}})\n'
    st, text = why(build=scripted(same))
    check(st == "compatible", "a script that means the same in api 1 and 2 runs without script-values: %s" % text)
    no("the script's line and what it uses", "script-values", "hero:2 uses the field character",
       build=scripted(same + b'hod.on("tick", function(p) return p.character end, {filter = {character = "hero"}})'))
    no("a player event for every player in a character's script", "without the character filter", 'character = "hero"',
       build=scripted(same + b'hod.on("tick", function(p) end)'))
    check(why(build=scripted(same + b'hod.on("tick", function(p) return p.character end, {filter = {character = "hero"}})'),
              feats=FORK | {"script-values"})[0] == "compatible", "and with script-values the check isn't asked")
    no("text by name", "text-keys", feats=FORK - {"text-keys"}, change=lambda m: m.update(text_keys={"hello": "Hello"}))
    no("a feature it asks for", "it needs fly-mode", change=lambda m: m.update(needs_features=["fly-mode"]))
    no("art nobody makes", "names the art swing", change=lambda m: m["items"][0].update(art={"art": "swing"}))
    no("art of another game, no resources", "resources", change=lambda m: m.update(art=[
        {"id": "a", "kind": "rom-icon", "params": {}}]))
    no("a skill list too long", "room for 5", change=lambda m: m["characters"][0].update(
        skill_list=["bomb", "ring", "shot", "flame", "game:subweapon/axe", "game:subweapon/knife"]))
    no("Axe Armor has none", "room for none", change=lambda m: m["characters"][0].update(host="axe-armor"))
    no("the host's DLC", "game:character/simon", "Simon Belmont DLC", dlc=(1, 2, 3, 4))
    def menu(like=None, finished=False):   # (a character of the base game with a portrait of its own)
        m, files = bare(1)
        c = m["characters"][0]
        c.update(host="game:character/jonathan", menu_art="files/pics/", hud_icon="files/head.png")
        c.pop("menu_like", None)
        c.update({"menu_like": like} if like else {})
        files = dict(files, **{"files/head.png": b"p"}, **({"files/pics/%s.dds" % n: b"DDS " for n in ("chara_SEL", "ui_chara", "ui_face", "g_face")}
                                                            if finished else {"files/pics/me.png": b"p"}))
        return m, files
    # (a portrait's menu pictures never need a DLC: resrecipes._menu_art, test_character_menu_art.py)
    check(why(dlc=(), build=menu())[0] == "compatible", "a portrait needs no DLC")
    check(why(dlc=(), build=menu("game:character/simon"))[0] == "compatible", "nor one that names Simon's layout")
    check(why(dlc=(), build=menu("game:character/julius"))[0] == "compatible", "nor another DLC character's")
    check(why(dlc=(), build=menu("game:character/jonathan"))[0] == "compatible", "nor a base-game character's")
    made = menu("game:character/jonathan")
    made[0]["characters"][0]["menu_art"] = {"art": "pics"}
    made[0]["art"] = made[0].get("art", []) + [{"id": "pics", "kind": "character-menu-art", "params": {
        "files": {"portrait.png": "files/pics/me.png"}, "crops": {"select": [0, 0, 1, 1], "panel": [0, 0, 1, 1], "face": [0, 0, 1, 1]}}}]
    check(why(dlc=(), build=made)[0] == "compatible", "nor a portrait made by a recipe")
    check(why(dlc=(), build=menu(finished=True))[0] == "compatible", "four finished pictures need none either")
    # (parts copied from a DLC's character: its files are needed, whatever the character is made on)
    def parts(kind, params):
        m, files = menu()
        m["art"] = m.get("art", []) + [{"id": "part", "kind": kind, "params": params}]
        return m, files
    for what, kind, name, dlc in (("body", "host-body-art", "Simon Belmont", 15), ("voice", "host-voice-bank", "Simon Belmont", 15), ("body", "host-body-art", "Julius Belmont", 11)):
        who = "simon" if dlc == 15 else "julius"
        got = parts(kind, dict({"from": who, "host": "jonathan"}, **({"sha256": "0" * 64} if kind == "host-body-art" else {})))
        no("a %s from %s without its DLC" % (what, who), "it has a %s from %s" % (what, who.capitalize()), "%s DLC" % name, dlc=(16,), build=got)
        check(why(dlc=(dlc,), build=got)[0] == "compatible", "and with it: it fits")
    got = parts("host-voice-lines", {"name": "K0123ABCD", "cues": {"HELLO": {"from": "simon", "line": "ATK"}, "BYE": {"from": "soma", "line": "ATK1"}}})
    no("a voice line from Simon", "voice lines from Simon", "Simon Belmont DLC", dlc=(16,), build=got)
    got = parts("host-voice-lines", {"name": "K0123ABCD", "cues": {"SELECT": {"from": "julius", "line": "SELECT"}, "BYE": {"own": "bye"}}, "files": {"bye.wav": "files/bye.wav"}})
    check(why(dlc=(), build=got)[0] == "compatible", "every character's select voice is the base game's, an own recording needs nothing")
    check(why(dlc=(), build=parts("host-body-art", {"from": "alucard", "host": "jonathan", "sha256": "0" * 64}))[0] == "compatible", "a base-game body needs none")
    def typed(**commands):   # (a character with typed commands: the whole list must still be read)
        m, files = testmods2.nathan(1)
        m["characters"][0]["commands"] = {k.replace("_", "-"): v for k, v in commands.items()}
        return m, files
    for what, art in (("its own art", "tackle"), ("a game's art", "game:martial/tackle"), ("nothing", None)):
        st, text = why(build=typed(weapon_skill=art), feats=FORK | {"script-values"})
        check(st == "compatible", "a typed command that asks for %s: %s %s" % (what, st, text))
    no("a copied item's DLC", "its item ring is a copy of", "Getsu Fuma DLC", dlc=(15,), change=lambda m: m["items"][2].update(
        copy_of="game:subweapon/" + _dlc_name("subweapon", 16)))
    no("a start item's DLC", "starts with", "Origins DLC", dlc=(15,), change=lambda m: m["characters"][0]["start"].update(
        skill_2="game:subweapon/" + _dlc_name("subweapon", 4)))
    no("a learned skill's DLC", "learns", "Origins DLC", dlc=(15,), change=lambda m: m["characters"][0].update(
        skill_list=["game:subweapon/" + _dlc_name("subweapon", 4)]))
    st, text = why(dlc=(15,), change=lambda m: m["characters"][0]["equips"]["items"].append("game:weapon/" + _dlc_name("weapon", 16)))
    check(st == "compatible" and "is missing: the Getsu Fuma DLC" in text, "an item it may equip is only a note: %s" % text)
    other = testmods2.uid("rusty-02", "item", "whip")
    start = lambda m: m["characters"][0]["start"].update(main_hand={"uuid": other, "name": "Whip 02"})   # noqa: E731
    no("another mod's item, that mod off", "starts with Whip 02, an item of a mod that is not on", change=start)
    check(why(change=start, others=[bare(2)])[0] == "compatible", "and with that mod on it fits")
    no("another mod's item in the wrong slot", "doesn't go in skill", others=[bare(2)], change=lambda m: m["characters"][0][
        "start"].update(skill={"uuid": other}))
    res = {"sources": [{"id": "psx", "kind": "ps1-disc", "label": "Game", "accept": [
        {"volume_id": "GAME", "files": {"A.BIN": "0" * 64}}]}],
           "files": [{"name": "raw/psx/a.bin", "from": "psx", "get": {"path": "A.BIN"}, "sha256": "0" * 64}]}
    no("an art recipe with a wrong value", "its art a: rom-weapon", change=lambda m: m.update(art=[
        {"id": "a", "kind": "rom-weapon", "params": {"rom": "SLUS_00067", "slot": 4}}], resources=res))
    no("files from another game", "needs files from your own Game", change=lambda m: m.update(resources=res))
    no("a copied item", "its item whip is also in", others=[bare(2)], change=lambda m: m["items"][0].update(uuid=other))
    no("a copied character", "its character Rusty 01 is also in", others=[bare(2)], change=lambda m: m["characters"][0].update(
        uuid=testmods2.uid("rusty-02", "character", "hero")))
    tag = testmods2.uid("rusty-02", "character", "hero")[:8] + identity.mint()[8:]
    st = {}
    d = os.path.join(tmp, "tag")
    os.makedirs(d)
    m = bare(1)
    m[0]["characters"][0]["uuid"] = tag
    mods, stack = Loader(d).put(bare(2), m).scan()
    st = [x["status"] for x in mods.values()]
    check(sorted(st) == ["compatible", "incompatible"] and len(stack.slots.at) == 5 and
          any("share the name tag" in x["reason"] for x in mods.values()), "one tag on two characters: one mod is out, its "
          "items too (%s)" % [x["reason"] for x in mods.values()])


@in_tmp
def test_glyph_weapons(tmp):
    """Which of a mod's weapons are glyphs in Shanoa's hands, and what the Mod Loader says of those she may use."""
    from hodlib import hodmod2, identity, mod2check, testmods2
    GLYPH, PLAIN = "shoots nothing when Shanoa uses it", "hits nothing when Shanoa uses it"

    def mod(equips="shanoa", host="simon", scripts=False, **item):
        """A mod whose weapon is the whip with these keys (None: without the key), given to a game character."""
        m, _files = bare(1) if not scripts else testmods2.rusty(1)
        m["characters"][0]["host"] = host
        for k, v in item.items():
            if v is None:
                m["items"][0].pop(k, None)
            else:
                m["items"][0][k] = v
        if equips:
            m["characters"].append({"id": "game:character/" + equips, "equips": {"items": ["whip"]}})
        return hodmod2.parse(m)

    def notes(feats=FORK | {"glyph-weapons"}, **kw):
        env = mod2check.Env("game.exe", True, feats.__contains__, True, lambda n: "x")
        return " | ".join(n for n in mod2check._notes(mod(**kw), env) if "weapon" in n)
    w = "game:weapon/"
    for what, want, kw in (
            ("a copy of Lapiste", True, {"copy_of": w + "lapiste", "art": None}),
            ("a copy of Pneuma", True, {"copy_of": w + "pneuma", "art": None}),
            ("a copy of Dextro Custos", True, {"copy_of": w + "dextro-custos", "art": None}),
            ("a copy of Sinestro Custos", True, {"copy_of": w + "sinestro-custos", "art": None}),
            ("a copy of Lapiste with its own art", False, {"copy_of": w + "lapiste"}),
            ("a copy of Lapiste drawn as Confodere", False, {"copy_of": w + "lapiste", "art": w + "confodere"}),
            ("a copy of Confodere", False, {"copy_of": w + "confodere", "art": None}),
            ("a sword", False, {}), ("a blank weapon", False, {"copy_of": None, "blank": True, "art": None}),
            ("glyph true on a sword", True, {"glyph": True}),
            ("glyph false on a copy of Lapiste", False, {"copy_of": w + "lapiste", "art": None, "glyph": False}),
            ("a class set by hand", None, {"set": {"+0x08": ["u32", 19]}})):
        check(mod2check.is_glyph(mod(**kw).items[0]) is want, "%s: glyph %s" % (what, want))
    check(GLYPH in notes(glyph=True), "a glyph of a mod without scripts: %s" % notes(glyph=True))
    check(not notes(glyph=True, scripts=True), "with a script: no note")
    check(not notes(glyph=True, copy_of=w + "pneuma"), "a copy of Pneuma fires her shot: no note")
    for name, number in (("lapiste", 184), ("pneuma", 185), ("dextro-custos", 188), ("sinestro-custos", 189)):
        got = mod2check.shot_of(mod(copy_of=w + name).items[0], False)
        check(got == str(identity.official("item", number)), "a copy of %s fires its shot: %s" % (name, got))
    check(all(mod2check.shot_of(mod(**kw).items[0], skills) is None for skills in (False, True) for kw in (
        {"copy_of": w + "confodere"}, {}, {"copy_of": None, "blank": True, "art": None})), "no other weapon has one")
    check(PLAIN in notes(art=None), "a whip without art for her: %s" % notes(art=None))
    check(not notes() and not notes(copy_of=w + "confodere", art=None), "own art, or Confodere's: no note")
    check(not notes(art=None, equips="simon") and not notes(art=None, equips=None), "a weapon she can't use: no note")
    check(PLAIN in notes(art=None, equips=None, host="shanoa"), "the mod's own character on her moves: the same note")
    check("glyph-weapons" in notes(FORK, glyph=True, scripts=True) and not notes(FORK), "a build without the feature")


@in_tmp
def test_skill_shots(tmp):
    """A copy of one of the game's skills fires its shot: items.json, the script engine's rows, and the Mod Loader's notes."""
    from hodlib import hodmod2, identity, itemslots, mod2check, testmods2
    COPIES = {"subweapon": "knife", "soul": "axe-knight", "darkmagic": "soul-steal", "spell": "heal", "glyph": "ignis",
              "spirit": "holy-flames", "beast": "bai-hu"}
    SHOTS = FORK | {"skill-shots", "script-values"}

    def mod(lua=None, name="shots"):
        u = lambda i: testmods2.uid(name, "item", i)   # noqa: E731
        m = {"format": "hodmod", "format_version": 2, "uuid": testmods2.uid(name), "id": name, "version": 1, "title": name,
             "author": "Test", "items": [{"id": "my-" + k, "uuid": u(k), "kind": k, "copy_of": "game:%s/%s" % (k, n),
                                          "name": k, "description": ""} for k, n in COPIES.items()]}
        m["items"] += [{"id": "my-sword", "uuid": u("w"), "kind": "weapon", "copy_of": "game:weapon/short-sword", "name": "w", "description": ""},
                       {"id": "my-art", "uuid": u("m"), "kind": "martial", "copy_of": "game:martial/tackle", "name": "m", "description": ""},
                       {"id": "empty", "uuid": u("b"), "kind": "glyph", "blank": True, "name": "b", "description": ""},
                       {"id": "passive", "uuid": u("p"), "kind": "soul", "slot": "enchant", "blank": True, "name": "p", "description": ""}]
        m["characters"] = [{"id": "game:character/soma", "equips": {"items": [i["id"] for i in m["items"]]}}]
        if lua is None:
            return m, {}
        return dict(m, scripts=[{"id": "main", "lua": "files/main.lua"}]), {"files/main.lua": lua}
    n = [0]

    def start(feats, lua=None):
        n[0] += 1
        d = os.path.join(tmp, str(n[0]))
        os.makedirs(d)
        mods, stack = Loader(d, feats).put(mod(lua)).scan()
        r = mods["shots"]
        check(r["status"] == "compatible", "it fits: %s" % r["reason"])
        given = {e["uuid"]: e.get("shot_of") for e in itemslots.items_decls(stack.slots)["items"]}
        return r, {i["id"]: given[i["uuid"]] for i in mod()[0]["items"]}
    want = {i.id: i.copy_of.uuid for i in hodmod2.parse(mod()[0]).items if i.kind in COPIES and i.copy_of}
    check(len(want) == 7 and len(set(want.values())) == 7, "seven kinds")
    r, given = start(SHOTS)
    check({k: v for k, v in given.items() if v} == want, "items.json names the original of each kind's copy, of nothing else")
    note = r["reason"]
    check("my-art does nothing" in note and "empty shoots nothing" in note and "passive" not in note and "my-glyph" not in note and
          "my-sword" not in note, "the notes: a martial art and a blank skill: %s" % note)
    r, given = start(FORK)
    check(not any(given.values()) and all("my-%s shoots nothing: this OpenHoD build" % k in r["reason"] for k in COPIES),
          "a build without skill-shots: no shot, and a note for each copy")

    def natives(r):
        b = r["check"]["plan"]["behaviour"]
        back = {(itemslots.KINDS[v["kind"]].cast, v["index"]): k for k, v in b["items"].items()}
        return {back[k, i] for k, i, native in b["rows"] if native}, {back[k, i] for k, i, native in b["rows"] if not native}
    quiet = b'hod.on("stage_start", function() hod.log("info", "x") end)\n'
    r, _g = start(SHOTS, quiet)
    check(natives(r) == (set(want) | {"my-sword"}, {"empty", "passive"}), "with a script: the copies are cast as the game's own "
          "skills are, a plain weapon strikes by itself, the others wait for a claim: %s" % (natives(r),))
    check("shot too" not in r["reason"] and "nothing" not in r["reason"], "and no note: %s" % r["reason"])
    r, _g = start(FORK | {"script-values"}, quiet)
    check(natives(r)[0] == {"my-sword"}, "a build without skill-shots: every skill waits for a claim, as before")
    hears = b'hod.on( "cast", function(p, e) end)\n'
    r, _g = start(SHOTS, hears)
    check("own shot too" in r["reason"] and all(k in r["reason"] for k in want) and "my-sword" not in r["reason"],
          "a script that hears casts and claims none: %s" % r["reason"])
    for what, feats, lua in (("a script that claims", SHOTS, hears + b'hod.claim_skill{item = "my-glyph", result = "handled"}\n'),
                             ("a build without", FORK | {"script-values"}, hears),
                             ("only cast_fire", SHOTS, hears.replace(b'"cast"', b'"cast_fire"'))):
        check("shot too" not in start(feats, lua)[0]["reason"], "%s: no such note" % what)


def _dlc_name(kind, package):
    """A game item of a DLC package, by name."""
    from hodlib import gamenames, itemslots, mod2check
    n = itemslots.KINDS[kind].base + mod2check.ITEM_DLC[kind][package][0]
    return next(g.name for g in gamenames.names()[kind].values() if g.number == n)


@in_tmp
def test_numbers(tmp):
    """What the numbers start after, the installed package's numbers, a damaged registry, too many martial arts."""
    from hodlib import itemslots, mod2check, testmods2
    ld = Loader(tmp).put(bare(1), bare(2))
    whip = [testmods2.uid("rusty-%02d" % n, "item", "whip") for n in (1, 2)]
    check([ld.scan()[1].slots.at[u] for u in whip] == [("weapon", 147), ("weapon", 148)], "after the pinned 145 and 146")
    os.makedirs(ld.m.user_dir, exist_ok=True)
    off = "11111111-2222-4333-8444-555555555555"
    reg = itemslots.Registry({"weapon": {off: 340}})
    itemslots.save_registry(ld.m.slots_path, reg)
    before = open(ld.m.slots_path, "rb").read()
    _m, st = ld.scan()
    ld.m.save_slots(st)
    check([st.slots.at[u][1] for u in whip] == [341, 342] and open(ld.m.slots_path, "rb").read() == before,
          "after an item of a mod that is off; the registry is not written")
    # an installed shared package: its tables don't push, its numbers are used while they cover the mods that are on
    pk = os.path.join(ld.root, "HoDGameMod_60")
    os.makedirs(os.path.join(pk, "data", "item"))
    k = itemslots.KINDS["weapon"]
    with open(os.path.join(pk, "data", "item", "weaponset_dlc60.dat"), "wb") as f:
        f.write(k.magic.encode() + struct.pack(">IIII", k.version, 2, 400, 0) + bytes(2 * k.size))
    with open(os.path.join(pk, "mod.json"), "w") as f:
        json.dump({"hodmod": mod2check.SHARED_ID, "package_id": mod2check.SHARED_PACKAGE}, f)
    check([ld.scan()[1].slots.at[u][1] for u in whip] == [341, 342], "the last start's own table pushes nothing")
    check(400 in itemslots.disk_tables(ld.root)["weapon"] and 400 not in itemslots.disk_tables(ld.root, ["HoDGameMod_60"])["weapon"],
          "disk_tables(skip=)")
    items = [(i["uuid"], i["kind"]) for n in (1, 2) for i in testmods2.rusty(n)[0]["items"]]
    def ids(at):   # noqa: E306
        with open(os.path.join(pk, "openhod_ids.json"), "w") as f:
            json.dump({"version": 1, "items": [{"uuid": u, "id": itemslots.value(kd, at + n, "id")}
                                               for n, (u, kd) in enumerate(items)]}, f)
    ids(400)
    _m, st = ld.scan()
    check(st.mod2.from_package and st.slots.at[whip[0]] == ("weapon", 400), "the installed numbers are used (%s)" % (
        st.slots.at[whip[0]],))
    ids(340)
    _m, st = ld.scan()
    check(not st.mod2.from_package and st.slots.at[whip[0]] == ("weapon", 341), "not when another mod's item has one of them")
    ids(400)
    ld.put(bare(3))
    _m, st = ld.scan()
    check(not st.mod2.from_package and st.slots.at[whip[0]] == ("weapon", 341), "nor when a mod is on that they don't cover")
    with open(ld.m.slots_path, "w") as f:
        f.write("{")
    mods, st = ld.scan()
    check(all(m["status"] == "incompatible" and "item numbers file" in m["reason"] for m in mods.values()) and not st.slots.problem,
          "a damaged registry: no number from it (%s)" % mods["rusty-01"]["reason"][:90])
    d = os.path.join(tmp, "martial")
    os.makedirs(d)
    many = []
    for n in (1, 2, 3):
        m, files = bare(n, "nathan")
        m["items"] = [dict(m["items"][-1], id="move-%d" % i, uuid=testmods2.uid(m["id"], "move", str(i))) for i in range(40)]
        m["characters"], m["loot"] = [], {}
        many.append((m, files))
    mods, st = Loader(d).put(*many).scan()
    check([m["status"] for m in mods.values()] == ["compatible", "compatible", "incompatible"] and "martial" in
          mods["nathan-03"]["reason"] and len(st.slots.at) == 80, "120 martial arts: the last mod is out (%s)" %
          mods["nathan-03"]["reason"])


def glyph_mod(mid, name=None, uuid=None, item=None):
    """A format 1 mod that adds a glyph."""
    from hodlib import testmods2
    return {"format": "hodmod", "format_version": 1, "id": mid, "uuid": uuid or testmods2.uid(mid), "title": mid.title(),
            "version": 1, "needs": ["item-slots"], "item_slots": [
                {"id": "light", "uuid": item or testmods2.uid(mid, "item", "light"), "kind": "glyph", "tested_index": 8,
                 "blank": True, "text": {"en": [name or mid.title(), ""]}}]}, {}


@in_tmp
def test_mixed(tmp):
    """Format 2 mods beside format 1 mods with items: both numbered, no number moved, and an unfit format 2 mod changes
    nothing for the others."""
    from hodlib import hodmod, testmods2
    from modloader import conflicts
    games = _games()
    if not games:
        print("skip (no game here for the format 1 mods' check)")
        return
    fork_route, engine = hodmod._fork_route, hodmod._fork_engine
    hodmod._fork_route, hodmod._fork_engine = lambda e: False, lambda e: None
    try:
        glyph2 = bare(1)
        glyph2[0]["items"].append({"id": "sun", "uuid": testmods2.uid("sun"), "kind": "glyph", "blank": True, "name": "Sun"})
        ld = Loader(tmp, exe=games[0][1]).put(glyph_mod("alpha"), glyph2, glyph_mod("beta"))
        mods, st = ld.scan()
        check(all(m["status"] == "compatible" for m in mods.values()), "they fit together (%s)" % [m["reason"] for m in mods.values()])
        a, b, sun = testmods2.uid("alpha", "item", "light"), testmods2.uid("beta", "item", "light"), testmods2.uid("sun")
        check([st.slots.at[u] for u in (a, b, sun)] == [("glyph", 10), ("glyph", 11), ("glyph", 12)] and
              len(st.slots.segments) == 1 and sun not in st.slots.registry["glyph"], "the format 2 glyph after both others, in no "
              "table of theirs")
        n, = [struct.unpack_from(">II", v, 8) for t, v in st.data.items() if "glyphset" in t]
        check(n == (2, 10), "their table: two rows from 10")

        def answer(feats, extra, twin=None):
            type(ld.m).stamp = feats
            ld.store["hodmods.json"]["rusty-01"]["enabled"] = extra
            mods, st = ld.scan()
            page = [dict(x, order=0) for x in ld.m.public(list(mods.values())) if x["id"] in ("alpha", "beta")]
            return _plain([page, st.slots.at, st.slots.items, st.slots.registry, st.slots.segments, st.slots.errors, st.data,
                           st.seats.at, [p for p in conflicts.overlaps(list(mods.values()), st)["pairs"]]]), mods
        unfit = FORK - {"item-table"}
        on, mods = answer(unfit, True)
        off, _m = answer(unfit, False)
        check(mods["rusty-01"]["status"] == "incompatible" and not _differ(on, off), "a format 2 mod that can't be on changes nothing %s" % _differ(on, off)[:4])
        ld.store["hodmods.json"].clear()
        for f in os.listdir(ld.dir):
            os.remove(os.path.join(ld.dir, f))
        # the format 2 version of a format 1 mod, with its item, above it
        twin = bare(1)
        twin[0]["items"].append({"id": "light", "uuid": a, "kind": "glyph", "blank": True, "name": "Light"})
        ld.put(twin, glyph_mod("alpha"), glyph_mod("beta"))
        on, mods = answer(unfit, True)
        off, _m = answer(unfit, False)
        check(not _differ(on, off) and mods["alpha"]["status"] == "compatible", "nor does one that has a format 1 mod's item %s" %
              _differ(on, off)[:4])
        type(ld.m).stamp = FORK
        ld.store["hodmods.json"]["rusty-01"]["enabled"] = True
        mods, st = ld.scan()
        o = conflicts.overlaps(list(mods.values()), st)
        check(mods["alpha"]["status"] == "incompatible" and "also in Rusty 01" in mods["alpha"]["reason"] and
              mods["beta"]["status"] == "compatible" and st.slots.owner[a] == mods["rusty-01"]["uuid"],
              "where it fits, the lower of the two is out (%s)" % mods["alpha"]["reason"])
        check([(p["a"], p["b"], p["refused"]) for p in o["pairs"]] == [("rusty-01", "alpha", True)], "and the conflict view says so")
        ld.store["hodmods.json"]["rusty-01"]["order"] = 9
        mods, st = ld.scan()
        check(mods["alpha"]["status"] == "compatible" and "also in Alpha" in mods["rusty-01"]["reason"], "the other way round: %s" %
              mods["rusty-01"]["reason"])
        try:
            st.slots.at[sun], st.slots.items[sun] = ("glyph", 30), {"id": "sun", "mod2": True}
            st.slots.resolve({"item": sun, "kind": "glyph", "tested": 8}, "alpha", [], "x")
            check(False, "a format 1 mod naming a format 2 item")
        except ValueError as e:
            check("only format 2 mods" in str(e), "a format 1 mod can't name a format 2 item: %s" % e)
    finally:
        hodmod._fork_route, hodmod._fork_engine = fork_route, engine


@in_tmp
def test_slot_icons(tmp):
    from hodlib import testmods2
    from modloader import conflicts
    two = []
    for n in (1, 2):
        m, files = bare(n, "nathan")
        m["characters"] = [{"id": "game:character/alucard", "slot_icons": {"enchanted": "files/icons/slot.png"}}]
        two.append((m, files))
    ld = Loader(tmp).put(*two)
    mods, st = ld.scan()
    p, = conflicts.overlaps(list(mods.values()), st)["pairs"]
    check(not p["refused"] and "Nathan 02's is shown" in p["items"][0]["winner"], "one slot's drawing from two mods: %s, %s" % (
        p["items"][0]["what"], p["items"][0]["winner"]))
    check(testmods2.uid("nathan-01") in st.mod2.why and all(m["status"] == "compatible" for m in mods.values()), "both fit")


def test_real_builds():
    print("-- the real builds here")
    from hodlib import hodmod, testmods2
    from modloader import modloader
    for name, exe, content in _games():
        with tempfile.TemporaryDirectory(prefix="mod2check_") as tmp:
            ld = Loader(tmp)
            ld.put(bare(1), testmods2.nathan(1))
            from modloader import hodmods
            m = hodmods.Mods(ld.dir, os.path.join(tmp, "data"), ld.store.get, ld.store.__setitem__, modloader.HODMODS._game_data,
                             modloader.HODMODS._packages, lambda c: [])
            mods, stack = m.scan({"exe": exe, "content_root": content})
            if name == "openhod format 2":
                check(mods[0]["status"] == "compatible" and m.active(mods), "%s: the mod without a script fits: %s" % (
                    name, mods[0]["reason"]))
                continue
            check(len(mods) == 2 and all(x["status"] == "incompatible" and "format 2" in x["reason"] for x in mods) and
                  not stack.slots.at and not m.active(mods), "%s: incompatible: %s" % (name, mods[0]["reason"]))
            r = hodmod.check(hodmod.Patch(testmods2.pack(*bare(1))), exe, modloader.HODMODS._game_data({"exe": exe}))
            check(r["reason"] == mods[0]["reason"], "%s: hodmod.check gives the same answer" % name)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--probe"]:
        probe(*sys.argv[2:5])
        sys.exit(0)
    if sys.argv[1:2] == ["--before"]:
        before_and_after(sys.argv[2])
    else:
        from hodlib import mod2check
        mod2check.TOOLS_READY = True   # (test_reasons turns the switch off for itself)
        fake_images()
        for test in (test_shim, test_lowering, test_sounds, test_script_values, test_item_dlc, test_hundred, test_reasons, test_glyph_weapons, test_skill_shots, test_numbers, test_mixed,
                     test_slot_icons, test_real_builds):
            test()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
