"""Does a player's save carry over when mods move from format 1 to format 2 (hodlib/modswap.py)? The saves here are made up and
go through the game's own load and write code (the fork's src/hod/tests/test_items_save.cpp, --make and --play).

  1  the comparison: made-up format 1 mods and what `hodtools modernize` makes of them have the same UUIDs; every kind of loss
     (an item, a character or an enemy gone, another kind, another mod UUID, nobody to wear it) is found
  2  saves, for the whole set of mods in one install:
       a save made with the old versions (every item owned, some worn and mastered, the characters' own rows filled) is loaded
       with the new ones, in several load orders; written; loaded with the old versions again
       the mods updated one after the other, in either order
       each mod off for one session and on again, with the new and with the old versions; two and all of them off over
       several sessions. (An item whose mod is off has no number: test_mods2_start.py off_test)
       a stock save (the proxy route's: item numbers, seats 12-15, numbers.json) through the start's remap and saveconvert
     each time everything the player has must read the same, by UUID, and nothing may stand at a number that is no item
  3  hod.store: the new version finds the file the old one wrote, and may write it; the old one still reads it
  4  the same on tables with one thing changed: it must be found

  py -3 -I tools/modloader/test_modswap.py --exe <test_items_save.exe>
  py -3 -I tools/modloader/test_modswap.py --exe <...> --real OLD_FOLDER NEW_FOLDER MOD [MOD ...]
      real mods, each OLD_FOLDER/<mod> and NEW_FOLDER/<mod> (folders, or .hodmod files with that name); mods that can't be on
      together are put in sets of their own. Their files are only read; numbers come from stand-ins with the same UUIDs.
Without --exe the newest one an OpenHoD checkout beside this one built is taken (built_exe); with none part 2 is skipped, and without the game's files parts 2 and 4 are.
"""
import argparse
import copy
import glob
import itertools
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mods2_package as pk  # noqa: E402
import test_modernize as tm  # noqa: E402
from charhost import charbuild  # noqa: E402
from hodlib import (charsave, forkchars, hodmod, identity, itemslots, mod2check, modernize, modernize_items, modstores, modswap,  # noqa: E402
                    saveconvert as sc, saveparts, saveremap, testmods2)

check, base = pk.check, pk.base
XUID = "E000000000000001"
FIRST_SEAT = 13
STAND_IN = "swap-"


# ============================================================ the mods
def made_up():
    """[(old Identity, new Identity)] of made-up mods in the shapes of real ones."""
    out = []

    def add(m, files=()):
        old = modswap.of_manifest(m, dict(files))
        TESTED.update(tested_of(m))
        out.append((old, modswap.of_manifest(modernize.convert(copy.deepcopy(m), dict(files)).out, dict(files))))
    for name, char in (("Vlad", None), ("Golem", None), ("Vlad", list(itemslots.HOST_ROWS)[1])):   # (host characters; the third
        m, files = tm.builder(name)                        # as Rusty: his UUID and weapon row, and one of his sub-weapons)
        if char:
            first, rows, others = itemslots.HOST_ROWS[char]
            text = json.dumps(m).replace(m["characters"][0]["uuid"], char).replace(m["uuid"], tm.uid("as-rusty"))
            m = json.loads(text)
            m.update(id="as-rusty", needs=sorted(set(m["needs"]) | {"item-slots"}),
                     item_slots=(m.get("item_slots") or []) + [tm.item("sub", "subweapon", 23, blank=True, uuid=sorted(others)[0])])
            for spec in m["packages"]:
                spec["uuid"] = tm.uid("as-rusty", "package", spec["id"])
                for r in spec["make"].values():
                    if r["kind"] == "table-row":
                        r["params"]["first"] = first
        add(m, files)
    kinds = [("soul", 111), ("soul", 112), ("weapon", 160), ("subweapon", 20), ("glyph", 12), ("spell", 27)]
    add(dict(tm.mod(["item-slots"], item_slots=[tm.item("%s-%d" % k, k[0], k[1], blank=True) for k in kinds]), id="things", version=4))
    add(dict(tm.mod(["item-slots"], item_slots=[tm.item("worm", "soul", 116, blank=True, uuid=itemslots.PIN_ITEMS["soul", 116][1])]), id="worm", uuid=itemslots._COTM))   # (at a pinned number)
    add(dict(tm.append(itemslots._NATHAN, 11), id="kicker"))   # (a row in the game's own table, known by its old pin)
    return out


def real(old_root, new_root, mods):
    def path(root, m):
        p = os.path.join(root, m)
        return p if os.path.isdir(p) or not os.path.isfile(p + ".hodmod") else p + ".hodmod"
    return [(modswap.read(path(old_root, m)), modswap.read(path(new_root, m))) for m in mods]


def sets_of(pairs):
    """The mods in sets that can be on together: two with one item can't."""
    out = []
    for n in range(len(pairs), 0, -1):
        for c in itertools.combinations(range(len(pairs)), n):
            us = [u for i in c for u in {**pairs[i][0].items, **pairs[i][1].items}]
            if len(us) == len(set(us)) and not any(set(c) <= set(s) for s in out):
                out.append(c)
    return [[pairs[i] for i in c] for c in out]


# ============================================================ part 1
def comparison(pairs, broken):
    for old, new in pairs:
        d = modswap.differences(old, new)
        check(not d and (old.items or old.characters), "%s: %d items, %d characters, %d enemies: the same UUIDs %s" % (
            old.id, len(old.items), len(old.characters), len(old.enemies), d[:4]))
        for t in modswap.notes(old, new):
            print("      note: " + t[:160])
    if not broken:
        return
    a = modswap.Identity("m" * 8, "m", 3, 1, {"i1": ("soul", "one"), "i2": ("weapon", "two")}, {"c1": "Hero"}, {"e1": "bat"},
                         {("c1", "i1"), ("game:character/soma", "i2")}, True, {"c1": (2, {"cards": 3})}, {"l1": "red"})

    def b(**kw):
        return modswap.differences(a, modswap.dataclasses.replace(copy.deepcopy(a), fmt=2, version=4, **kw))
    check(b() == [], "the same UUIDs: nothing is lost")
    for what, kw, words in (
            ("the mod's UUID", {"uuid": "n" * 8}, "it is another mod"),
            ("an item gone", {"items": {"i1": ("soul", "one")}}, "two (weapon, i2) is gone"),
            ("an item with another UUID", {"items": {"i1": ("soul", "one"), "i9": ("weapon", "two")}}, "has another UUID now, i9"),
            ("an item of another kind", {"items": {"i1": ("spell", "one"), "i2": ("weapon", "two")}}, "is a spell now, was a soul"),
            ("a character gone", {"characters": {"c2": "Hero"}}, "the character Hero (c1) is gone"),
            ("an enemy gone", {"enemies": {}}, "the enemy bat (e1) is gone"),
            ("a skill set gone", {"layouts": {"c1": (1, {"cards": 3})}}, "has 1 skill sets, had 2"),
            ("slots gone", {"layouts": {"c1": (2, {"card": 3})}}, "\"cards\" are 0, were 3"),
            ("a look gone", {"looks": {}}, "the look red (l1) is gone"),
            ("nobody to wear it", {"wears": {("c1", "i1")}}, "game:character/soma can't wear two any more")):
        got = b(**kw)
        check(any(words in t for t in got), "found: %s: %s" % (what, got[:1]))
    old, files = tm.builder("Vlad")
    old["characters"][0]["equips"] = dict(old["characters"][0].get("equips") or {})
    old["characters"][0]["equips"]["items"] = list(old["characters"][0]["equips"].get("items") or []) + [testmods2.uid("another mod's")]
    new = modernize.convert(copy.deepcopy(old), dict(files)).out
    before, ids = modswap.of_manifest(old, files), {i["id"]: i["uuid"] for i in new["items"]}
    for c in new["characters"]:   # (the same mod, its items named by uuid and by {"uuid", "name"})
        c["equips"]["items"] = [ids.get(r, r) if isinstance(r, str) else r for r in c["equips"]["items"]]
        c["start"] = {k: {"uuid": ids[r], "name": r} if isinstance(r, str) and r in ids else r for k, r in c["start"].items()}
    check(before.wears and modswap.differences(before, modswap.of_manifest(new, files)) == [], "items named by uuid count as named by id")
    bat = modswap.of_manifest(tm.modernize.load(tm.COTM)[0], tm.modernize.load(tm.COTM)[1]) if os.path.isfile(tm.COTM) else None
    if bat:   # (a real enemy kit, when the tools have one: its enemies' UUIDs are the ones the converter writes)
        m, f = tm.modernize.load(tm.COTM)
        check(len(bat.enemies) == 3 and modswap.differences(bat, modswap.of_manifest(modernize.convert(m, f).out, f)) == [], "an enemy kit: the enemies keep their UUIDs")
    low = modswap.differences(a, modswap.dataclasses.replace(a, version=2))
    check(any("only read" in t for t in low), "found: a lower version, which may not write its store")


# ============================================================ part 2: numbers
def stand_in(ident, read):
    """A format 2 mod with the UUIDs and kinds of `ident` and nothing else of it."""
    m, files = testmods2.with_art(pk.plain(testmods2.rusty(1)), read)
    hero, weapon = m["characters"][0], m["items"][0]
    # (an id of its own: the Mod Loader gives a mod without a kit that has the id of its own CotM enemies their compiled kit)
    m.update(id=STAND_IN + ident.id, uuid=ident.uuid, title=ident.id.title(), version=ident.version, items=[], characters=[])
    names = {}
    for n, (u, (kind, _name)) in enumerate(ident.items.items()):
        names[u] = "i%d" % n
        e = {"id": names[u], "uuid": u, "kind": kind, "name": "%s %d" % (ident.id, n), "description": "", "icon": "files/icons/whip.png"}
        if kind == "weapon":
            e.update(copy_of=weapon["copy_of"], art=weapon["art"])
        elif kind in ("martial",):
            e.update(copy_of="game:martial/tackle")
        else:
            e.update(copy_of=modernize_items._game_name(kind, 0))
        m["items"].append(e)
    first = next((names[u] for u, (k, _n) in ident.items.items() if k == "weapon"), None)
    for n, u in enumerate(ident.characters):
        c = copy.deepcopy(hero)
        c.pop("skill_list", None)
        c.update(id="hero%d" % n, uuid=u, name="%s %d" % (ident.id, n), start={"main_hand": first} if first else {},
                 equips={"like": "game:character/simon", "items": list(names.values())})
        m["characters"].append(c)
    if not m["characters"]:
        m["characters"] = [{"id": "game:character/soma", "equips": {"items": list(names.values())}}]
    used = json.dumps(m)
    return m, {n: b for n, b in files.items() if any(n.startswith(p) for p in ("files/art/hero/", "files/art/menu/", "files/sound/hero/"))
               and m["characters"][0]["id"].startswith("hero") or n in used or any(n.startswith(p) for p in ("files/art/whip/",)) and first}


def old_table(idents, tested):
    """{uuid: {"id", "kind", "owner", "name"}} as format 1 mods get their numbers (itemslots.assign), and the registry."""
    taken = {k: set() for k in itemslots.KINDS}
    table, wanted = {}, []
    for o in idents:
        slots = []
        for u, (kind, name) in o.items.items():
            t = tested.get(u)
            if t is None or t[1] == "slot":
                index = t[0] if t else itemslots.KINDS[kind].official
                slots.append({"id": name, "uuid": u, "kind": kind, "tested_index": index})
            else:   # (a host character's row, or a row of the game's own table: a number the mod's own table fixes)
                taken[kind].add(t[0])
                table[u] = {"id": itemslots.value(kind, t[0], "id"), "kind": kind, "owner": o.uuid, "name": name}
        if slots:
            wanted.append((o.uuid, o.id, slots))
    s = itemslots.assign({}, wanted, taken, ext=True)
    assert not s.errors, s.errors
    for u, (kind, i) in s.at.items():
        table[u] = {"id": itemslots.value(kind, i, "id"), "kind": kind, "owner": s.owner[u], "name": s.items[u]["id"]}
    return table, s.registry


def fixed_rows(old):
    """{uuid: (index, "row")} of an old mod's items that aren't item slots: the host weapon rows, the pins."""
    out = {}
    for u, (kind, name) in old.items.items():
        if name.startswith("host "):
            out[u] = (TESTED[u], "row")
        elif name.startswith("pin "):
            out[u] = (int(name.split()[1]), "row")
    return out


def chars_of(idents):
    return {u: {"owner": o.uuid, "def": "data/player/player_test%d.def" % (20 + n), "name": str(name)}
            for n, (u, name, o) in enumerate((u, name, o) for o in idents for u, name in o.characters.items())}


def ids_json(table, chars):
    items = [{"id": e["id"], "uuid": u, "name": str(e["name"]), "owner": e["owner"]} for u, e in sorted(table.items(), key=lambda kv: kv[1]["id"])]
    cs = [{"def": c["def"], "uuid": u, "name": c["name"], "hidden": False, "owner": c["owner"]} for u, c in chars.items()]
    return json.dumps({"version": 1, "package": {"uuid": testmods2.uid("swap", "ids"), "name": "Numbers"}, "items": items, "characters": cs})


# ============================================================ part 2: the game's own code
class Game:
    def __init__(self, exe, tmp):
        self.exe, self.tmp, self.n, self.runs = exe, tmp, 0, 0

    def path(self, ext):
        self.n += 1
        return os.path.join(self.tmp, "%04d.%s" % (self.n, ext))

    def numbers(self, table, chars):
        p = self.path("json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(ids_json(table, chars))
        return p

    def _run(self, *args):
        self.runs += 1
        r = subprocess.run([self.exe] + list(args), capture_output=True, text=True, timeout=60)
        state = {"strays": [], "kept": None}
        for line in r.stdout.splitlines():
            w = line.split(" ")
            if w[0] in ("count", "row"):
                state[w[0], w[1]] = w[2]
            elif w[0] in ("equip", "mastery"):
                state[w[0], w[1], w[2]] = w[3]
            elif w[0] == "kept":
                state["kept"] = (int(w[1]), int(w[2]))
            elif w[0] == "stray":
                state["strays"].append(line)
        if r.returncode or state["kept"] is None:
            raise AssertionError("the save code said %d: %s" % (r.returncode, (r.stdout + r.stderr)[-400:]))
        return state

    def make(self, ids):
        out = self.path("dat")
        return out, self._run("--make", ids, out)

    def play(self, ids, save, off=()):
        """(the save written, what the player has) of a session."""
        out = self.path("dat")
        return out, self._run("--play", ids, save, out, *off)


def differs(want, got):
    """What of a player's things isn't the same: [text]."""
    out = ["a number that is no item: " + s for s in got["strays"]]
    keys = {k for k in {**want, **got} if isinstance(k, tuple)}
    return out + ["%s: %s, was %s" % (" ".join(k), str(got.get(k))[:24], str(want.get(k))[:24]) for k in sorted(keys) if want.get(k) != got.get(k)]


def cut(state):
    """The state with only the play time of each character's row."""
    return {k: v[:8] if isinstance(k, tuple) and k[0] == "row" else v for k, v in state.items()}


def without(state, table, chars, owner):
    """What the player sees while the mod `owner` is off: nothing of its items and characters, the rest the same."""
    gone = {u for t in (table, chars) for u, e in t.items() if e["owner"] == owner}
    return {k: v for k, v in state.items() if not isinstance(k, tuple) or not (set(k[1:]) | {v if k[0] == "equip" else None}) & gone}


def stock_save(table, chars):
    """A stock save with every item owned, some worn and mastered, and the characters' rows at the seats 13-15 (as the proxy
    route kept them) -> (bytes, {character uuid: seat}, what the player has)."""
    b, want = bytearray(sc.STOCK_SIZE), {}
    seats = dict(zip(sorted(chars), range(FIRST_SEAT, 16)))
    for n, u in enumerate(sorted(seats)):
        charsave.write_rows(b, seats[u], bytes(60) + bytes(1 + (i * 5 + n) % 240 for i in range(28)) + bytes(200) + bytes((1, 2)))
    who = {sc.official_uuid("character", 1): 1, sc.official_uuid("character", 2): 2, **seats}
    order = sorted(table.items(), key=lambda kv: kv[1]["id"])
    for n, (u, e) in enumerate(order):
        b[sc.OFF_INVENTORY + e["id"]] = 1 + (n * 37) % 255
        want["count", u] = str(b[sc.OFF_INVENTORY + e["id"]])
    for n, (cu, c) in enumerate(who.items()):
        # (its own mod's items first, then others; always some of a kind that has mastery: a seat's are saved with its rows)
        mine = [x for x in order if x[1]["owner"] == chars[cu]["owner"]][:8] if cu in chars else order[:8]
        skills = [x for x in order if x[1]["kind"] in saveremap.MASTERY_KINDS and x not in mine]
        for slot, (u, e) in enumerate((mine + skills)[:14]):
            struct.pack_into(">I", b, sc.OFF_EQUIP + (c - 1) * sc.EQUIP_ROW + slot * 4, e["id"])
            want["equip", cu, str(slot)] = u
    used = saveremap.mastery_users(b)
    for kind in saveremap.MASTERY_KINDS:
        for u, e in order:
            index = itemslots.index_of_id(e["id"])[1]
            if e["kind"] != kind or index >= sc.MASTERY_SLOTS:
                continue
            for cu, c in who.items():
                at = sc.OFF_MASTERY + (c - 1) * sc.MASTERY_ROW + index * 4
                if c in used.get(kind, ()) and not struct.unpack_from(">I", b, at)[0]:
                    struct.pack_into(">I", b, at, 1000 + index + c)
                    want["mastery", cu, u] = str(1000 + index + c)
    return bytes(b), seats, want


def convert(tmp, name, stock, numbers, registry):
    """The stock save through what a start of OpenHoD does with it: the remap (numbers.json), then the converter."""
    root = os.path.join(tmp, name)
    save = os.path.join(root, XUID, saveremap.TITLE_ID, "00000001", "SAVE", "savedata.dat")
    data = os.path.join(root, "loader_data")
    os.makedirs(os.path.dirname(save))
    os.makedirs(data)
    with open(save, "wb") as f:
        f.write(stock)
    np = sc.numbers_path(root, XUID)
    os.makedirs(os.path.dirname(np), exist_ok=True)
    saveremap.write_snapshot(np, numbers, saveremap.sha256(stock))
    ident = os.path.join(root, "identity.txt")
    with open(ident, "w", encoding="utf-8") as f:
        f.write("# none\n")
    now = saveremap.current_numbers(registry, {})   # (modloader.start_setup's order)
    sc.to_openhod(save, root, XUID, ident, now=now)
    saveremap.remap_profile(save, XUID, now, data)
    return save


def saves(game, pairs, site, quick=False):
    """Part 2 for one set of mods. -> what part 4 needs."""
    olds, news = [o for o, _n in pairs], [n for _o, n in pairs]
    names = ", ".join(o.id for o in olds)
    print("-- saves: " + names)
    tested = {}
    for o in olds:
        rows = fixed_rows(o)
        tested.update({u: (TESTED[u], "slot") for u in o.items if u in TESTED})
        tested.update(rows)
    A, registry = old_table(olds, tested)
    chars_a, chars_b = chars_of(olds), chars_of(news)
    ia = game.numbers(A, chars_a)
    save_a, want = game.make(ia)
    check(len([k for k in want if k[0] == "count"]) == len(A) and not differs(want, want),
          "a save with the old versions: %d items owned, %d worn, %d mastered, %d characters" % (
              len(A), sum(k[0] == "equip" for k in want), sum(k[0] == "mastery" for k in want), len(chars_a)))

    mods = [n.id for n in news]
    orders = [mods, mods[::-1]] + ([] if quick else [mods[1:] + mods[:1]])
    tables = []
    for order in orders:
        for k, mid in enumerate(order):
            site.loader.store["hodmods.json"][STAND_IN + mid]["order"] = k
        bad = site.sync()
        if bad or not site.folder():
            check(False, "the mods in the order %s: %s %s" % (order, bad, site.notes))
            return None
        ids = site.doc(mod2check.IDS_FILE)
        B = {e["uuid"]: {"id": e["id"], "kind": itemslots.index_of_id(e["id"])[0], "owner": e["owner"], "name": e["name"]} for e in ids["items"]}
        lacks = {STAND_IN + o.id for o in olds for u in o.items if u not in B}
        if lacks:
            on = {i: m.get("error") or m.get("status_text") or m.get("reason") or m.get("status") for i, m in site.loader.scan()[0].items() if i in lacks}
            check(False, "every mod is in the mods' package: not %s (%s)" % (on, site.notes))
            return None
        tables.append(B)
        ib = game.numbers(B, chars_b)
        moved = sum(A[u]["id"] != B[u]["id"] for u in A if u in B)
        save_b, got = game.play(ib, save_a)
        d = differs(want, got)
        check(not d and got["kept"] == (0, 0), "new versions, order %s: everything is there (%d of %d items have another number) %s" % (
            " ".join(order), moved, len(A), d[:3]))
        _s, back = game.play(ia, save_b)
        check(not differs(want, back), "  and the old versions again: everything is there %s" % differs(want, back)[:3])
    B, ib = tables[0], game.numbers(tables[0], chars_b)

    # one mod updated after the other: the others keep their old numbers meanwhile
    for order in (olds, olds[::-1]):
        done, save, table, bad = set(), save_a, A, []
        for o in order[:-1]:
            done.add(o.uuid)
            free = _renumbered(B, done, A)
            table = {u: (free[u] if e["owner"] in done else e) for u, e in A.items()}
            save, got = game.play(game.numbers(table, chars_b), save)
            bad += differs(want, got)
        _s, got = game.play(ib, save)
        bad += differs(want, got)
        check(not bad, "updated one after the other (%s): everything is there after each %s" % (" ".join(o.id for o in order), bad[:3]))

    # a mod off for a session
    for o in olds:
        bad = []
        for ids, table, chars in ((ib, B, chars_b), (ia, A, chars_a)):
            save, got = game.play(ids, save_a, [o.uuid])
            bad += differs(without(want, table, chars, o.uuid), got)
            for again in (ib, ia):
                _s, got = game.play(again, save)
                bad += differs(want, got)
        check(not bad, "%s off for a session, then on, new or old version: its things come back, the others' never change %s" % (o.id, bad[:3]))

    # a session without the Mod Loader's files: the items have their numbers, no table has their rows, and everybody enters a stage
    for ids, what in ((ib, "new"), (ia, "old")):
        bad = []
        for gone in [[o.uuid] for o in olds] + [[o.uuid for o in olds]]:
            save, got = game.play(ids, save_a, ["norow:" + u for u in gone])
            bad += ["count of " + k[1] for k in want if k[0] == "count" and got.get(k) != want[k]]
            for again in (ib, ia):
                # (of a row its play time: the stage also sets the amount in the consumables' slot)
                bad += [t for t in differs(cut(want), cut(game.play(again, save)[1]))]
        check(not bad, "a stage without the mods' tables (%s versions), then with them: everything is worn again %s" % (what, bad[:3]))

    # to the old format while a mod is off, and back
    for o in olds:
        bad = []
        for ids in (ib, ia):
            save, _got = game.play(ids, save_a, [o.uuid])
            root, path = os.path.join(game.tmp, "round%d" % game.n), None
            path = os.path.join(root, XUID, saveremap.TITLE_ID, "00000001", "SAVE", "savedata.dat")
            os.makedirs(os.path.dirname(path))
            shutil.copyfile(save, path)
            ident = os.path.join(root, "identity.txt")
            open(ident, "w").close()
            sc.to_stock(path, root, XUID, ident)
            sc.to_openhod(path, root, XUID, ident, now=saveremap.current_numbers(registry, {}))
            got = game.play(ib, path)[1]
            bad += [t for t in differs(want, got) if not t.startswith("row ")]
        check(not bad, "%s off, the save to the old format and back at the next start, then on: everything is there %s" % (o.id, bad[:3]))

    # two mods off together, then one of them, then all, a session each that saves; the mods on are the new versions or the old
    for ids, table, chars, what in ((ib, B, chars_b, "new"), (ia, A, chars_a, "old")):
        bad = []
        for a, b in itertools.combinations([o.uuid for o in olds], 2):
            save = save_a
            for off in ([a, b], [a, b], [b], [o.uuid for o in olds], [a]):
                save, got = game.play(ids, save, off)
                left = want
                for u in off:
                    left = without(left, table, chars, u)
                bad += differs(left, got)
            for again in (ib, ia):
                bad += differs(want, game.play(again, save)[1])
        check(not bad, "two mods off, one, all, over five starts that save (%s versions): then on again, everything is there %s" % (what, bad[:3]))

    # a stock save
    few = dict(sorted(chars_a.items())[:16 - FIRST_SEAT])
    stock, seats, has = stock_save(A, few)
    numbers = {}
    for u, e in A.items():
        numbers.setdefault(e["kind"], {})[u] = itemslots.index_of_id(e["id"])[1]
    if seats:
        numbers["character"] = seats
    # (HoD Tools 0.9.0's record: pins beside or in place of items, and no word of the host characters' own weapons)
    older, known = {k: dict(v) for k, v in numbers.items()}, {identity.host_item(c, k) for c in chars_a for k in range(9)}
    for u in known & set(A):
        del older["weapon"][u]
    for kind, by in itemslots.pins().items():
        kept = older.setdefault(kind, {})
        for u, i in by.items():
            item = itemslots.PIN_ITEMS.get((kind, i), (None, None))[1]
            if item in kept:
                del kept[item]
            if i not in kept.values():
                kept[u] = i
    for n, (what, reg, numbers) in enumerate((("the loader's own record of numbers", registry, numbers), ("a new install of the tools", {}, numbers),
                                              ("a record HoD Tools 0.9.0 wrote", registry, older), ("the same, a new install", {}, older))):
        before = {k: v for k, v in has.items()}
        path = convert(game.tmp, "stock%d-%d" % (game.n, n), stock, numbers, reg)
        save, got = game.play(ib, path)
        check(all(any(k[0] == "mastery" and k[1] == u for k in before) for u in seats), "  (every character of a seat has mastery)")
        d = [t for t in differs(before, {k: v for k, v in got.items() if not (isinstance(k, tuple) and k[0] == "row")})]
        d += ["the rows of %s are empty" % u for u in seats if set(got.get(("row", u), "0")[:56]) == {"0"}]
        for u, c in seats.items():
            r = charsave.read_rows(stock, c)[60:].hex()
            if got.get(("row", u)) != r:
                d.append("the rows of %s differ" % u)
        check(not d, "a stock save, %s: items, worn, mastered and %d characters' records are there %s" % (what, len(seats), d[:3]))
        _s, again = game.play(ia, save)
        check(not differs({k: v for k, v in got.items()}, again), "  and with the old versions %s" % differs(got, again)[:3])
    return A, B, chars_a, chars_b, save_a, want


TESTED = {}   # ({item uuid: tested index} of the format 1 manifests)


def _renumbered(B, done, A):
    """The new numbers of the mods in `done`, moved past every number an old one still has (as the loader does: a number that is
    taken is given to nobody else)."""
    taken = {e["id"] for e in A.values() if e["owner"] not in done}
    out = {}
    for u, e in sorted(B.items(), key=lambda kv: kv[1]["id"]):
        if e["owner"] not in done:
            continue
        kind, index = itemslots.index_of_id(e["id"])
        while itemslots.value(kind, index, "id") in taken:
            index += 1
        out[u] = dict(e, id=itemslots.value(kind, index, "id"))
        taken.add(out[u]["id"])
    return out


def crossed(game, sets, done):
    """Two mods with one item (never on together): what the player has with the one is there with the other."""
    for (a, da), (b, db) in itertools.permutations(list(zip(sets, done)), 2):
        both = set(da[0]) & set(db[1])
        only = [o.id for o, _n in a if o.uuid not in {x.uuid for x, _y in b}], [o.id for o, _n in b if o.uuid not in {x.uuid for x, _y in a}]
        shared = {u for u in both if da[0][u]["owner"] != db[1][u]["owner"]}
        _s, got = game.play(game.numbers(db[1], db[3]), da[4])
        lost = [u for u in shared if got.get(("count", u)) != da[5]["count", u]]
        check(shared and not lost and not got["strays"], "%s replaced by the new %s: the item they share is still owned %s" % (
            "/".join(only[0]), "/".join(only[1]), lost))


# ============================================================ part 3
def stores(pairs, tmp):
    for old, new in pairs:
        if not old.scripts:
            continue
        root = os.path.join(tmp, "stores", old.id)
        a, b = modstores.store_dir(root, old.uuid, XUID), modstores.store_dir(root, new.uuid, XUID)
        raw = modstores.encode({"kept": [1, 2, 3]}, old.id, old.version)
        later = max(new.version, old.version + 1)   # (the owner raises it; modswap.notes says so while it is the same)
        head = modstores.decode(raw)
        back = modstores.decode(modstores.encode({"kept": [1, 2, 3]}, new.id, later))
        check(a == b and modstores.newer_stamp(head, later) is None and modstores.newer_stamp(back, old.version) == later and back["value"] == {"kept": [1, 2, 3]},
              "%s: the new version finds and may write what the old one kept; the old one only reads it afterwards" % old.id)


# ============================================================ part 4
def must_fail(game, done):
    A, B, chars_a, chars_b, save_a, want = done
    by = sorted(B, key=lambda u: B[u]["id"])

    def red(what, change):
        t, c = copy.deepcopy(B), copy.deepcopy(chars_b)
        change(t, c)
        _s, got = game.play(game.numbers(t, c), save_a)
        d = differs(want, got)
        check(bool(d), "found: %s: %s" % (what, d[:1]))
    red("an item with another UUID", lambda t, c: t.__setitem__(testmods2.uid("other"), t.pop(by[0])))
    red("an item left out", lambda t, c: t.pop(by[-1]))
    red("a character with another UUID", lambda t, c: c.__setitem__(testmods2.uid("nobody"), c.pop(sorted(c)[0])))
    ids = game.numbers(B, chars_b)
    stock, _seats, has = stock_save(A, {})
    a, b = next((x, y) for x in by for y in by if x != y and A[x]["kind"] == A[y]["kind"] and has["count", x] != has["count", y])
    numbers = {}
    for u, e in A.items():
        numbers.setdefault(e["kind"], {})[{a: b, b: a}.get(u, u)] = itemslots.index_of_id(e["id"])[1]
    _s, got = game.play(ids, convert(game.tmp, "swapped", stock, numbers, {}))
    d = [t for t in differs(has, got) if a in t and t.startswith("count")]
    check(bool(d), "found: two items' numbers taken for each other: %s" % d[:1])


def tested_of(m):
    """{item uuid: index} of a format 1 manifest: its item slots, and the weapon rows of its host characters' own tables."""
    out = {i["uuid"]: i["tested_index"] for i in m.get("item_slots") or [] if i.get("uuid")}
    for spec in m.get("packages") or []:
        for c in [c for c in m.get("characters") or [] if c.get("package") == spec["id"]][:1]:
            out.update({h["uuid"]: h["id"] - forkchars.HOST_ITEM_BASE for h in forkchars.host_items(spec, c["uuid"])})
    return out


def built_exe():
    """The newest test_items_save.exe with --play that an OpenHoD checkout built (HOD_FORK_TREE, else the ones beside this one)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    trees = [os.environ["HOD_FORK_TREE"]] if os.environ.get("HOD_FORK_TREE") else glob.glob(
        os.path.join(root, "recomps", "hodfork", "HarmonyRecomp*")) + glob.glob(os.path.join(root, "..", "HarmonyRecomp*"))
    found = [p for t in trees for p in glob.glob(os.path.join(glob.escape(t), "out", "hodtests", "parts", "*", "test_items_save.exe"))]
    for p in sorted(found, key=os.path.getmtime, reverse=True):
        try:
            with open(p, "rb") as f:
                if b"norow:" in f.read():
                    return p
        except OSError:
            pass
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--exe", default=os.environ.get("HOD_SAVE_EXE") or built_exe())
    ap.add_argument("--real", nargs="+", metavar="PATH", help="OLD_FOLDER NEW_FOLDER MOD [MOD ...]")
    a = ap.parse_args(argv)
    if a.real and len(a.real) < 3:
        ap.error("--real OLD_FOLDER NEW_FOLDER MOD [MOD ...]")
    t0 = time.time()
    if a.real:
        pairs = real(a.real[0], a.real[1], a.real[2:])
        for m in a.real[2:]:
            p = os.path.join(a.real[0], m)
            TESTED.update(tested_of(modernize.load(p if os.path.isdir(p) else p + ".hodmod")[0]))
    else:
        pairs = made_up()
    print("-- the comparison")
    comparison(pairs, not a.real)
    ready, mod2check.TOOLS_READY = mod2check.TOOLS_READY, True
    try:
        with tempfile.TemporaryDirectory(prefix="modswap_") as tmp:
            print("-- what the mods remember")
            stores(pairs, tmp)
            if not a.exe or not os.path.isfile(a.exe):
                print("skip: the saves need --exe <the fork's test_items_save.exe>")
            elif not os.path.exists(pk.EXE):
                print("skip: the game's files are not in this checkout")
            else:
                read = charbuild.game_reader(pk.EXE)
                base.fake_images()
                game = Game(os.path.abspath(a.exe), tmp)
                sets, done = sets_of(pairs), []
                for n, s in enumerate(sets):
                    folder = os.path.join(tmp, "site%d" % n)
                    os.makedirs(folder)
                    site = pk.Site(folder, read)
                    site.loader.put(*[stand_in(new, read) for _old, new in s])
                    done.append(saves(game, s, site))
                if len(sets) > 1 and all(done):
                    print("-- one item in two mods")
                    crossed(game, sets, done)
                if done[0]:
                    print("-- every check must be able to fail")
                    must_fail(game, done[0])
                print("   %d sessions of the game's save code" % game.runs)
    finally:
        mod2check.TOOLS_READY = ready
    print("\n%s (%.0f s)" % ("%d FAILED: %s" % (len(pk.FAILS), pk.FAILS) if pk.FAILS else "all passed", time.time() - t0))
    return 1 if pk.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
