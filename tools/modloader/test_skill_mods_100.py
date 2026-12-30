"""100 glyph and spell mods at once on OpenHoD (asked for by the user; the mods: hodlib/testskills.py): 50 glyphs for Shanoa
and 50 spells for Charlotte, 80 mods of format 2 and 20 of format 1, 40 with a script. Each is written as a modder's folder,
packed by `hodtools pack`, added by the Mod Loader's Add, then installed and started by its own sync and start, on the
player's own game files (read only), in %TEMP%; nothing goes into the user's mods and no game is started. It passes when
  1. every mod is on, and its item is there with its own name, description, icon, power, MP and element, read back by UUID;
  2. its character may use it, and its script and the script's item number are the ones of that mod;
  3. the same build twice gives the same files, and another load order the same items (by UUID: a number may move, a save
     holds the UUID);
  4. 101, 200 and 400 mods: nothing is left out without the Mod Loader saying so; with ids of 40 letters the start goes on;
     on a build without the limit of 64 (the stamp's script-mods-grow) 100 and 200 mods, each with a script, all run;
  5. planted faults turn each check red;
  6. format 2 scripts that name their item and answer its cast (api 2): on a build with script-values all run, the format 1
     ones beside them as api 1; on a build without it those mods are refused, each with the reason, and the others run.
Known limits, checked here so that a raised one shows (T-recomp-fork-behaviour-mod-caps): an OpenHoD build without
"script-mods-grow" runs 64 script mods and 2,047 letters of ids, and format 1 icons share the free cells of one sheet (format 2 icons have pages of their own).
Skipped without the game's files.
  py -3 -I tools/modloader/test_skill_mods_100.py [--engine tools\\hodproxy\\tests\\harness\\out\\fork\\fork_manymods.exe]"""
import collections
import copy
import hashlib
import json
import os
import random
import re
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_mods2_start as ts  # noqa: E402  (its Start: a content folder, the Mod Loader on it, the sync and a start)
from test_char_mods_100 import cell_of  # noqa: E402
from charhost import charbuild  # noqa: E402
from hodlib import (behaviourmod, hodmod2, itemslots, mod2check, modpack, sharedicons,  # noqa: E402
                    sharedpack, testskills, txrc)

SEED = 100
SUB_SHEET = "data/gimmick/icon/icon00_sub.dds"
EN, JA = "en", "ja"
HERO_UUID = {k: hodmod2.parse(testskills.skill_mod(k, 1)[0]).character_changes[0].character.uuid for k in testskills.GAME}
FAILS = []
ENGINE = sys.argv[sys.argv.index("--engine") + 1] if "--engine" in sys.argv else ""


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def who(m):
    """(kind, n) of a test mod."""
    kind, n = re.match(r"(glyph|spell)-(\d+)", m["id"]).groups()
    return kind, int(n)


class Box:
    """One Mod Loader of its own with these mods added and on, in this order."""

    def __init__(self, tmp, read, mods, grow=False):
        had = ts.FEATURES
        if grow:   # (the stamp of a build that runs any number of script mods)
            ts.FEATURES = sorted(set(had) | {behaviourmod.MODS_FEATURE})
        try:
            self.s, self.read = ts.Start(tmp, read), read
        finally:
            ts.FEATURES = had
        self.mods, src = mods, os.path.join(tmp, "folders")
        self.store = self.s.loader.store["hodmods.json"]
        for mod in mods:
            mid, data, _notes = modpack.pack(testskills.folder(mod, src))
            self.s.loader.m.add(data)
            self.store[mid] = {"enabled": True, "order": len(self.store)}

    def order(self, ids):
        for n, mid in enumerate(ids):
            self.store[mid]["order"] = n

    def build(self):
        """scan, sync and start -> the Snap of what the game would get."""
        t = time.time()
        self.listed, _stack = self.s.loader.scan()
        self.failed = self.s.sync()
        self.st = self.s.start()
        self.took = time.time() - t
        return Snap(self)


class Snap:
    """What one start gives the game, read back from its files: {item uuid: everything about it}."""

    def __init__(self, box):
        s = box.s
        with open(os.path.join(os.path.dirname(s.exe), "hodmods", "items.json"), encoding="utf-8") as f:
            self.ids = {e["uuid"]: e["id"] for e in json.load(f)["items"]}
        self.doc, self.info = s.doc(mod2check.IDS_FILE), s.doc(sharedpack.ITEMS_FILE)
        self.owner = {e["uuid"]: e["owner"] for e in self.doc["items"]}
        self.icon = {e["uuid"]: e.get("icon") for e in self.info["items"]}
        self.pages, self.sheet = [s.file(p) for p in self.info["icon_pages"]], s.served(SUB_SHEET)
        self.equips = {c["uuid"]: set(c["equips"]["items"]) for c in self.doc.get("game_characters", [])}
        self.tables = {}    # ({(kind, index): (row, name, description) getter's source})
        shared = int(s.folder()[-2:])
        self._table(lambda rel: s.file(rel), shared)
        with open(s.ml.HODMODS.start_redirects, encoding="utf-8") as f:
            served = [line.split("\t")[0] for line in f if "\t" in line]
        for nn, prefix in sorted({(int(m.group(2)), m.group(1)) for m in (
                re.match(r"(content:[^/]+/)data/item/(?:glyph|learning)set_dlc(\d+)\.dat", x) for x in served) if m}):
            self._table(lambda rel, p=prefix: s.served(p + rel), nn)
        self.run = behaviourmod.listed(s.ml.HODMODS.feature_root(), box.st["env"].get("HOD_BEHAVIOUR", ""))
        self.scripts = {}
        for mid in self.run:
            folder = os.path.dirname(s.script_path(mid, "main.lua"))
            self.scripts[mid] = {n: s.script(mid, n) for n in sorted(os.listdir(folder))}
        self.files = {p: hashlib.sha256(s.file(p)).hexdigest() for p in s.tree() if p != "mod.json"}
        self.files["mod.json"] = {k: v for k, v in s.doc("mod.json").items() if k != "installed"}   # (the time it was put in)

    def _table(self, get, nn):
        banks = {lang: txrc.read(get("data/text/textres%02d_%s.txrc" % (nn, lang)))[1][0] for lang in (EN, JA)}
        for kind in ("glyph", "spell"):
            k = itemslots.KINDS[kind]
            t = get("data/item/%s_dlc%02d.dat" % (k.set, nn))
            if t is None:
                continue
            _v, count, first = struct.unpack_from(">III", t, 4)
            for i in range(count):
                row = t[20 + i * k.size:20 + (i + 1) * k.size]
                words = [struct.unpack_from(">I", row, off - 4)[0] for off in k.text]
                text = {lang: tuple(b[g][w] if w < len(b[g]) else None for g, w in zip(k.groups, words))
                        for lang, b in banks.items()}
                self.tables.setdefault((kind, first + i), []).append((row, text))


def half(row, off):
    return struct.unpack_from(">H", row, off - 4)[0]


def source_elements(read):
    """{(kind, the game's name): its element word}, and each kind's row 0 under None."""
    out = {}
    for kind, names in testskills.GAME.items():
        k = itemslots.KINDS[kind]
        t = read("data/player/%s.dat" % k.set)
        rows = {None: 0}
        for nm in names:
            rows[nm] = itemslots.index_of_id(hodmod2.parse(testskills.skill_mod(kind, names.index(nm))[0])
                                             .items[0].copy_of.number)[1]
        for nm, i in rows.items():
            out[kind, nm] = half(t[20 + i * k.size:], 0x10), struct.unpack_from(">I", t, 20 + i * k.size + k.mask - 4)[0]
    return out


def verify(sn, mods, elements):
    """[(what is wrong, which mod)] of everything the game would get, against each mod, by UUID."""
    bad, seen = [], collections.Counter(sn.ids.values())
    if set(sn.ids) != {testskills.item_uuid(*who(m)) for m, _f in mods}:
        bad.append(("items", "%d there, %d made" % (len(sn.ids), len(mods))))
    for m, files in mods:
        (kind, n), old = who(m), m["format_version"] == 1
        u, mid = testskills.item_uuid(kind, n), m["id"]
        number = sn.ids.get(u)
        if number is None:
            bad.append(("items", mid))
            continue
        if seen[number] != 1:
            bad.append(("number", mid))
        got = itemslots.index_of_id(number)
        at = sn.tables.get(got, [])
        if got[0] != kind or got[1] < itemslots.KINDS[kind].official or len(at) != 1:
            bad.append(("row", "%s: %d rows at %s" % (mid, len(at), got)))
            continue
        row, text = at[0]
        want = {EN: (testskills.name(kind, n), testskills.description(kind, n, old))}
        want[JA] = want[EN] if old else (want[EN][0] + " J", want[EN][1])
        bad += [("text", "%s %s: %r" % (mid, lang, text[lang])) for lang in want if text[lang] != want[lang]]
        if (half(row, 0x20), half(row, 0x22), half(row, 0x28)) != testskills.numbers(kind, n):
            bad.append(("values", mid))
        element, mask = elements[kind, None if old else testskills.GAME[kind][n % len(testskills.GAME[kind])]]
        if half(row, 0x10) != element:
            bad.append(("element", mid))
        if old:
            cell = sharedicons.cell_at(sn.sheet, half(row, 0x32) & 0x7F)
            able = struct.unpack_from(">I", row, itemslots.KINDS[kind].mask - 4)[0] == mask != 0
        else:
            at = sn.icon.get(u) or {}
            cell = sharedicons.cell_at(sn.pages[at["page"]], at["cell"]) if "cell" in at else None
            able = [c for c, items in sn.equips.items() if u in items] == [HERO_UUID[kind]]
            if sn.owner.get(u) != m["uuid"]:
                bad.append(("owner", mid))
        if cell != cell_of(files["files/icon.png"]):
            bad.append(("icon", mid))
        if not able:
            bad.append(("equip", mid))
    return bad + verify_scripts(sn, mods)


def verify_scripts(sn, mods):
    """[(what, mod)] for the scripts this start runs: each mod's own text, and its own item's number."""
    bad = []
    for m, files in mods:
        mid, (kind, n) = m["id"], who(m)
        out = sn.scripts.get(mid)
        if out is None:
            continue
        lua = next(b for name, b in files.items() if name.endswith("main.lua")).decode()
        data = json.loads(out.get("items.json", "{}")).get("skill", {})
        kind_at, index = itemslots.index_of_id(sn.ids[testskills.item_uuid(kind, n)])
        row = "row %d %d" % (itemslots.KINDS[kind].cast, index)
        if out.get("main.lua") != lua:
            bad.append(("script", mid))
        if (data.get("kind"), data.get("index")) != (kind_at, index) or row not in out["behaviour.txt"].splitlines():
            bad.append(("script", "%s: its item" % mid))
    return bad


def by_uuid(sn):
    """{item uuid: everything the player sees of it}, without its number or its places."""
    out = {}
    for u, number in sn.ids.items():
        kind, index = itemslots.index_of_id(number)
        row, text = sn.tables[kind, index][0]
        k, at = itemslots.KINDS[kind], sn.icon.get(u)
        page, cell = (sn.pages[at["page"]], at["cell"]) if at else (sn.sheet, half(row, 0x32) & 0x7F)
        plain = bytearray(row)
        for off, size in [(o, 4) for o in k.text] + ([] if at else [(0x32, 2)]):
            plain[off - 4:off - 4 + size] = bytes(size)
        out[u] = kind, bytes(plain), text, sharedicons.cell_at(page, cell)
    return out


def plants(sn, mods, elements):
    print("-- 5. the checks can fail (faults put in memory)")

    def red(label, expect, change):
        c = copy.copy(sn)
        for k in ("ids", "tables", "icon", "owner", "equips", "scripts"):
            setattr(c, k, copy.deepcopy(getattr(sn, k)))
        change(c)
        found = {w for w, _d in verify(c, mods, elements)}
        check(expect in found, "planted: %s -> %s goes red %s" % (label, expect, sorted(found)))
    a, b = (testskills.item_uuid("glyph", n) for n in (2, 3))
    old = testskills.item_uuid("spell", 1)
    at = lambda u: itemslots.index_of_id(sn.ids[u])   # noqa: E731

    def swap(d, x, y):
        d[x], d[y] = d[y], d[x]

    def patch(c, u, off, value):
        row, text = c.tables[at(u)][0]
        row = bytearray(row)
        struct.pack_into(">H", row, off - 4, value)
        c.tables[at(u)] = [(bytes(row), text)]
    red("two items' numbers swapped", "values", lambda c: swap(c.ids, a, b))
    red("an item gone", "items", lambda c: c.ids.pop(a))
    red("two items on one number", "number", lambda c: c.ids.update({a: c.ids[b]}))
    red("two rows on one number", "row", lambda c: c.tables[at(a)].append(c.tables[at(b)][0]))
    red("another item's text", "text", lambda c: c.tables.update({at(a): [(c.tables[at(a)][0][0], c.tables[at(b)][0][1])]}))
    red("another element", "element", lambda c: patch(c, a, 0x10, 0x7FFF))
    red("two icons swapped", "icon", lambda c: swap(c.icon, a, b))
    red("a format 1 icon one cell off", "icon", lambda c: patch(c, old, 0x32, half(c.tables[at(old)][0][0], 0x32) + 1))
    red("another mod owns it", "owner", lambda c: swap(c.owner, a, b))
    red("its character may not use it", "equip", lambda c: [v.discard(a) for v in c.equips.values()])
    red("another mod's script", "script", lambda c: swap(c.scripts, "glyph-001", "glyph-006"))


def hundred(tmp, read, elements):
    mods = testskills.mods(100, read)
    forms = collections.Counter(m["format_version"] for m, _f in mods)
    scripted = [m["id"] for m, _f in mods if m.get("scripts") or m.get("behaviour")]
    kinds = collections.Counter(who(m)[0] for m, _f in mods)
    print("-- 1. and 2. 100 mods: %d glyphs, %d spells, %d of format 2, %d of format 1, %d with a script" % (
        kinds["glyph"], kinds["spell"], forms[2], forms[1], len(scripted)))
    box = Box(os.path.join(tmp, "a"), read, mods)
    A = box.build()
    off = [(i, m["reason"]) for i, m in box.listed.items() if m["status"] != "compatible"]
    check(len(box.listed) == 100 and not off and not box.failed, "all 100 are on, nothing refused (%.1f s) %s" % (
        box.took, (off + box.failed)[:2]))
    check(len(box.st["act"]) == 100 and not box.st["save_notes"], "the start takes all 100 and has nothing to say %s" % (
        box.st["save_notes"][:2],))
    wrong = verify(A, mods, elements)
    check(not wrong, "every item has its own name, description, icon, power, MP and element, and its character may use it %s" % (
        wrong[:3],))
    check(A.run == scripted, "all %d scripts are handed to the game, in load order" % len(scripted))

    print("-- 3. the same again, and another load order")
    again = box.build()
    check(again.files == A.files and again.ids == A.ids and again.scripts == A.scripts, "built again: the same files")
    ids = [m["id"] for m, _f in mods]
    random.Random(SEED).shuffle(ids)
    box.order(ids)
    wrong = verify(box.build(), mods, elements)
    check(not wrong, "its mods put in a seeded order: everything reads right %s" % wrong[:3])
    other = Box(os.path.join(tmp, "b"), read, mods)   # (from here on the Mod Loader is this box's)
    other.order(ids)
    B = other.build()
    wrong = verify(B, mods, elements)
    check(not wrong and not other.failed, "a fresh install in a seeded order reads right %s" % wrong[:3])
    moved = sum(A.ids[u] != B.ids[u] for u in A.ids)
    check(moved > 25 and by_uuid(A) == by_uuid(B), "the same 100 items by UUID, though %d have another number" % moved)
    C = Box(os.path.join(tmp, "c"), read, mods).build()
    differ = sorted(p for p in set(A.files) | set(C.files) if A.files.get(p) != C.files.get(p))
    check(not differ and C.ids == A.ids, "a fresh install in the first order gives the same files %s" % differ[:5])
    plants(A, mods, elements)
    return mods


def more(tmp, read, elements):
    cap = behaviourmod.script_mods_max()
    print("-- 4. more than 100 (the script engine runs %d script mods)" % cap)
    for count in (101, 200, 400):
        mods = testskills.mods(count, read)
        box = Box(os.path.join(tmp, "n%d" % count), read, mods)
        sn = box.build()
        out = {i: m["reason"] for i, m in box.listed.items() if m["status"] != "compatible"}
        on = [x for x in mods if x[0]["id"] not in out]
        wrong = verify(sn, on, elements)
        check(not wrong and len(box.listed) == count and len(box.st["act"]) == len(on),
              "%d mods: the %d that are on read right (%.1f s) %s" % (count, len(on), box.took, wrong[:3]))
        icons = all("cell 60 of the sub sheet is taken" in w and testskills.is_old(who({"id": i})[1]) for i, w in out.items())
        check(icons and (count == 400 or not out), "%d mods: %d refused, each saying that its format 1 icon finds no free "
              "cell" % (count, len(out)))
        scripted = [m["id"] for m, _f in on if m.get("scripts") or m.get("behaviour")]
        said = [x for x in box.st["save_notes"] if x.startswith("%d script mods are on, but" % len(scripted))]
        check(sn.run == scripted[:cap] and len(said) == (len(scripted) > cap), "%d mods: %d of %d scripts run%s" % (
            count, len(sn.run), len(scripted), ": " + said[0] if said else ""))


def all_scripted(tmp, read, elements):
    cap = behaviourmod.script_mods_max()
    print("-- 4. all 100 with a script, then with ids of 40 letters")
    mods = testskills.mods(100, read, script=True)
    box = Box(os.path.join(tmp, "s"), read, mods)
    sn = box.build()
    check(len(sn.run) == cap and len(box.st["save_notes"]) == 1 and not verify(sn, mods, elements),
          "all 100 items are there, %d scripts run, the others are named: %s" % (len(sn.run), box.st["save_notes"]))
    for m, _f in mods:
        m["id"] = (m["id"] + "-" + "x" * 40)[:40]
    box = Box(os.path.join(tmp, "l"), read, mods)
    sn = box.build()
    fits = (behaviourmod.MAX_IDS + 1) // 41
    check(sn.run == [m["id"] for m, _f in mods][:fits] and len(box.st["save_notes"]) == 1,
          "ids of 40 letters: the start goes on with the %d that fit: %s" % (len(sn.run), box.st["save_notes"]))


def no_limit(tmp, read, elements):
    """A build whose stamp says script-mods-grow: every mod's script runs. With --engine EXE (the engine's suite manymods in
    its OpenHoD form) the engine itself loads what this start wrote."""
    print("-- 5. a build that runs any number of script mods")
    for count, pad in ((100, 0), (200, 0), (200, 40)):
        mods = testskills.mods(count, read, script=True)
        for m, _f in mods if pad else ():
            m["id"] = (m["id"] + "-" + "x" * pad)[:pad]
        what = "%d mods%s" % (count, " with ids of %d letters" % pad if pad else "")
        box = Box(os.path.join(tmp, "g%d_%d" % (count, pad)), read, mods, grow=True)
        sn = box.build()
        out = [m["reason"] for m in box.listed.values() if m["status"] != "compatible"]
        check(not out and not box.failed and sn.run == [m["id"] for m, _f in mods], "%s, each with a script: %d scripts run %s" % (
            what, len(sn.run), out[:2]))
        check(not [x for x in box.st["save_notes"] if "script mods are on" in x] and not verify(sn, mods, elements),
              "%s: every item has its own name, text, row and script, nothing is named as left out" % what)
        rows = [x.split()[1:3] for mid in sn.run for x in sn.scripts[mid]["behaviour.txt"].splitlines() if x.startswith("row ")]
        check(len(rows) >= count and len({tuple(r) for r in rows}) == len(rows), "%s: %d added rows, each one mod's" % (what, len(rows)))
        if ENGINE:
            env = dict(os.environ, HOD_FEATURE_DATA=box.s.ml.HODMODS.feature_root(), HOD_BEHAVIOUR=box.st["env"]["HOD_BEHAVIOUR"])
            r = subprocess.run([ENGINE, "--load"], env=env, capture_output=True, text=True, errors="replace")
            check(r.returncode == 0 and r.stdout.strip().splitlines()[-1:] == ["%d of %d loaded" % (count, count)],
                  "%s: the engine loads them all: %s" % (what, r.stdout.strip()[-400:]))


def by_values(tmp, read, elements):
    had = ts.FEATURES
    print("-- 6. 100 mods whose scripts name their item (api 2)")
    mods = testskills.mods(100, read, script=True, values=True)
    new = [m["id"] for m, _f in mods if m["format_version"] == 2]
    try:
        ts.FEATURES = sorted(set(had) | {behaviourmod.VALUES_FEATURE, behaviourmod.MODS_FEATURE})
        box = Box(os.path.join(tmp, "v"), read, mods)
        sn = box.build()
        off = [(i, m["reason"]) for i, m in box.listed.items() if m["status"] != "compatible"]
        wrong = verify(sn, mods, elements)
        check(not off and not box.failed and not wrong and len(sn.run) == 100,
              "a build with %s: all are on, all %d scripts run, each beside its own item's row %s" % (
                  behaviourmod.VALUES_FEATURE, len(sn.run), (off + wrong)[:2]))
        uuids = {m["id"]: m["uuid"].replace("-", "") for m, _f in mods}
        bad = []
        for mid in sn.run:
            lines = sn.scripts[mid]["behaviour.txt"].splitlines()
            want = ["api 2", "mod_uuid " + uuids[mid]] if mid in new else ["api 1"]
            if [x for x in lines if x.split()[0] in ("api", "mod_uuid")] != want:
                bad.append((mid, lines[:3]))
        check(not bad and any(i in new for i in sn.run) and any(i not in new for i in sn.run),
              "the format 2 scripts run as api 2 with their mod's UUID, the format 1 ones as api 1 %s" % bad[:2])
        ts.FEATURES = sorted(set(had) - {behaviourmod.VALUES_FEATURE})
        box = Box(os.path.join(tmp, "w"), read, mods)
        out = {i: m["reason"] for i, m in box.s.loader.scan()[0].items() if m["status"] != "compatible"}   # (no Snap: no format 2 item)
        box.s.sync()
        run = box.s.start()["env"].get("HOD_BEHAVIOUR", "").split(",")
        check(sorted(out) == sorted(new) and all(out.values()) and run == [m["id"] for m, _f in mods if m["id"] not in new],
              "a build without it: the %d api 2 mods are refused, the %d others run: %s" % (len(out), len(run), out.get(new[0])))
    finally:
        ts.FEATURES = had


def main():
    t0 = time.time()
    if not os.path.exists(ts.pk.EXE):
        print("skip (the game's files are not in this checkout)")
        return 0
    read = charbuild.game_reader(ts.pk.EXE)
    ts.pk.base.fake_images()
    elements = source_elements(read)
    with tempfile.TemporaryDirectory(prefix="skills100_") as tmp:
        for name in ("a", "b", "c", "n101", "n200", "n400", "s", "l", "g100_0", "g200_0", "g200_40", "v", "w"):
            os.makedirs(os.path.join(tmp, name))
        hundred(tmp, read, elements)
        more(tmp, read, elements)
        all_scripted(tmp, read, elements)
        no_limit(tmp, read, elements)
        by_values(tmp, read, elements)
    print("\nNOT COVERED: the game itself (menus, equipping, casting, the scripts running): C-fork-skill-mods-100.")
    print("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed", "(%.0f s)" % (time.time() - t0))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
