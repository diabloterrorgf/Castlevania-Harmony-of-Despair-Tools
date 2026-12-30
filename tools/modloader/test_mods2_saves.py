"""Offline proof that game saves keep a mod's items when an old (format 1) mod is replaced by its format 2 twin
(T9 of the 100 character mods plan, section 6; docs/research/OPENHOD_100_CHAR_MODS.md section 7). A save holds items by
UUID and the numbers change between starts, so everything is compared as {uuid: kind} sets and uuid <-> number maps.

  1  the old route (itemslots.assign, forkchars.host_items, itemslots.pin_uuid) gives each of old Nathan, Rusty and
     Tomba a {uuid: kind} set (the uuids made from a character's or mod's uuid are also written out in IN_SAVES, as
     players' saves hold them); a hand-written format 2 twin of each gives exactly that set through the real format 2
     route (the Mod Loader's sync, openhod_ids.json), in three load orders with ten other mods on; the same for the
     character UUID
  2  table A (the old numbers) and table B (the shared package's numbers): same items by UUID, owner and kind; a save
     written in A reads the same by UUID in B, back in A, and with one mod off and on again (inventory, equipped
     words, mastery)
  3  a number that is item X in A and item Y in B, both in the save: neither takes the other's count
  4  saveconvert.plan_to_openhod with Nathan's numbers.json, then step 2; the compiled Nathan's weapons 145 and 146
     (under their pin UUIDs) are in neither table: today's Nathan doesn't show them either (design section 7)
     What the engine does with a save is only modelled here (translate): its own proof is the fork's
     src/hod/tests/test_items_save.cpp, which reads the two tables --write-tables makes
  5  every check above is run again on copies of the data with one thing changed (a kind, a number, a dropped item ...)
     and must turn red

The fixtures hold only uuids, ids, kinds and numbers: Nathan from make_hodmods (the real functions), Rusty from Dana's
CVHDmods manifest; Tomba's manifest is not in this checkout, so its uuids are made up (testmods2.uid) and its numbers
are the ones docs/research/OPENHOD_100_CHAR_MODS.md section 9 gives. On the player's own game files (read only), a
content folder in %TEMP%; no game is started.

  py -3 -I tools/modloader/test_mods2_saves.py                    (skips when the game's files are not in this checkout)
  py -3 -I tools/modloader/test_mods2_saves.py --write-tables DIR  also writes mods2_save_old_ids.json (table A) and
                                                                   mods2_save_new_ids.json (table B) into DIR
"""
import copy
import json
import os
import struct
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mods2_package as pk  # noqa: E402
from charhost import charbuild  # noqa: E402
import make_hodmods as mh  # noqa: E402
from hodlib import forkchars, identity, itemslots, mod2check, saveconvert as sc, saveremap, testmods2  # noqa: E402

base, check = pk.base, pk.check
OLD_FILE, NEW_FILE = "mods2_save_old_ids.json", "mods2_save_new_ids.json"
WEAPON = itemslots.KINDS["weapon"]
NATHAN_UUID = itemslots._NATHAN
NATHAN_CARDS = [c for c in itemslots._NATHAN_CARDS if c]
# Uuids that players' saves hold and that the tools make from another uuid: never to change (written out, not computed)
IN_SAVES = {"nathan": ("7d47b930-42c2-5981-aafe-91fef5f2b8f6", "92462241-4868-5fb0-ad2e-bd2053477ea6",   # whip, swap
                       "97e45bcc-f397-5db1-9d72-6985192cd07e"),                                          # tackle
            "rusty": ("36e442ee-6aea-5806-924e-4c8e3de17329",)}                                          # whip


# ============================================================ the old route: three real mods
class Old:
    """One old mod as a fixture: its uuids, kinds and numbers, and what the old route makes of them."""

    def __init__(self, mid, uuid, char, name, seat, first, utility, items, pins=()):
        self.id, self.uuid, self.char, self.name, self.seat = mid, uuid, char, name, seat
        self.spec = {"id": mid, "make": {"data/item/weaponset_dlc%02d.dat" % seat: {"kind": "table-row", "params": {
            "from": {"host": "simon"}, "first": first, "utility": utility}}}}
        self.items, self.pins = items, list(pins)   # items: [{id, uuid, kind, tested_index}]; pins: [(kind, index)]

    def host(self):
        return forkchars.host_items(self.spec, self.char)

    def kinds(self, slots):
        """{uuid: kind} the old route gives this mod: item_slots (itemslots.assign's `at`), the host weapon table rows
        (forkchars.host_items) and the pins its character's save holds (itemslots.pin_uuid)."""
        out = {u: kind for u, (kind, _i) in slots.at.items() if slots.owner[u] == self.uuid}
        out.update({h["uuid"]: "weapon" for h in self.host()})
        out.update({itemslots.pin_uuid(self.uuid, kind, i): kind for kind, i in self.pins})
        return out


def old_mods():
    nat = [dict(it, uuid=mh.BUILTIN_UUIDS["nathan"]["item/soul/%s" % it["id"]]) for it in mh.nathan_items()]
    spec = mh.nathan_host_package()
    p = next(r["params"] for r in spec["make"].values() if r["kind"] == "table-row")
    n = Old("nathan", NATHAN_UUID, mh.nathan_host_uuid(), "Nathan Graves", 13, p["first"], p["utility"], nat,
            pins=[("martial", 11)])
    n.spec = spec
    # Dana's Rusty (CVHDmods hodmods/rusty/hodmod.json): weapon row 164 on the Julius host, subweapons 20-23
    r = Old("rusty", "e399d2d4-635f-4876-8357-7db8b13cba20", "900586b1-dcf0-42ee-bbf3-e66b1a2429fe", "Rusty", 14, 164,
            0, [
        {"id": k, "uuid": u, "kind": "subweapon", "tested_index": 20 + i} for i, (k, u) in enumerate((
            ("chappy", "bfa3fa36-9965-4edf-a5b6-6829c666a0b4"), ("hourglass", "f415c1b8-2317-4652-92e3-ada5ba81e41f"),
            ("mind-slasher", "07d0e597-6df1-422c-96a4-7d12c22c0920"),
            ("shadow-dance", "633957a2-c813-4690-87c0-30a5c097cc75")))])
    # Tomba (public mod, manifest not here: made-up uuids, the author-picked numbers of section 9): weapon row 340,
    # weapons 151-154, bags (subweapons) 40-43, soul 130
    u = lambda *a: testmods2.uid("tomba", *a)  # noqa: E731
    t = Old("tomba", u(), u("character", "hero"), "Tomba", 15, 340, 0,
            [{"id": "w%d" % k, "uuid": u("item", "w%d" % k), "kind": "weapon", "tested_index": 151 + k}
             for k in range(4)] +
            [{"id": "bag%d" % k, "uuid": u("item", "bag%d" % k), "kind": "subweapon", "tested_index": 40 + k}
             for k in range(4)] +
            [{"id": "soul", "uuid": u("item", "soul"), "kind": "soul", "tested_index": 130}])
    return [n, r, t]


def old_numbers(olds, others):
    """Table A: {uuid: dict(id, kind, owner, name)} as the old route numbers it: the three mods and `others` (format 2
    test mods, numbered as if each of their items were an item_slots item), through itemslots.assign from an empty
    registry, the host rows' numbers taken, extension ids on (an OpenHoD build). -> (A, slots, char list)"""
    taken = {k: set() for k in itemslots.KINDS}
    for o in olds:
        taken["weapon"] |= {h["id"] - forkchars.HOST_ITEM_BASE for h in o.host()}
    wanted = [(o.uuid, o.id, o.items) for o in olds]
    for m, _files in others:
        wanted.append((m["uuid"], m["id"], [{"id": i["id"], "uuid": i["uuid"], "kind": i["kind"],
                                             "tested_index": itemslots.KINDS[i["kind"]].official} for i in m["items"]]))
    s = itemslots.assign({}, wanted, taken, ext=True)
    assert not s.errors, s.errors
    table = {}
    for u, (kind, idx) in s.at.items():
        table[u] = {"id": itemslots.value(kind, idx, "id"), "kind": kind, "owner": s.owner[u]}
    for o in olds:
        for h in o.host():
            table[h["uuid"]] = {"id": h["id"], "kind": "weapon", "owner": o.uuid}
        for kind, i in o.pins:
            table[itemslots.pin_uuid(o.uuid, kind, i)] = {"id": itemslots.value(kind, i, "id"), "kind": kind,
                                                         "owner": o.uuid}
    return table, s


# ============================================================ the format 2 twins
def twin(mod, mid, uuid, char, items):
    """A hand-written format 2 twin: the shape of a test mod with the old mod's uuids. items: {local id: uuid}."""
    m, files = copy.deepcopy(mod[0]), dict(mod[1])
    m.update(id=mid, uuid=uuid, title=mid.title())
    for it in m["items"]:
        it["uuid"] = items[it["id"]]
    m["characters"][0].update(uuid=char, name=mid.title())
    return pk.plain((m, files))


def twins(olds):
    n, r, t = olds
    cards = {"card-%02d" % (k + 1): c[1] for k, c in enumerate(NATHAN_CARDS)}
    nat = twin(testmods2.nathan(1), "nathan", n.uuid, n.char, dict(cards, **{
        "hunter-whip": identity.host_item(n.char, 0), "card-swap": identity.host_item(n.char, 1),
        "tackle": itemslots.pin_uuid(n.uuid, "martial", 11)}))
    rus = twin(testmods2.rusty(1), "rusty", r.uuid, r.char, dict({"whip": identity.host_item(r.char, 0)}, **{
        s: it["uuid"] for s, it in zip(("bomb", "ring", "shot", "flame"), r.items)}))
    m, files = copy.deepcopy(testmods2.rusty(2)[0]), dict(testmods2.rusty(2)[1])
    whip, subs = m["items"][0], m["items"][1:]
    soul = copy.deepcopy(testmods2.nathan(2)[0]["items"][2])
    m["items"] = [whip] + [dict(copy.deepcopy(whip), id="w%d" % k, name="Tomba Whip %d" % k) for k in range(4)]
    m["items"] += subs + [soul]
    soul["id"] = "soul"
    files["files/icons/card.png"] = testmods2.png((9, 9, 9))
    m["characters"][0]["equips"]["items"] = [i["id"] for i in m["items"]]
    want = {"whip": identity.host_item(t.char, 0)}
    want.update({it["id"]: it["uuid"] for it in t.items if it["kind"] == "weapon"})
    bags = [i for i in t.items if i["kind"] == "subweapon"]
    want.update({s: it["uuid"] for s, it in zip(("bomb", "ring", "shot", "flame"), bags)})
    want["soul"] = [i for i in t.items if i["kind"] == "soul"][0]["uuid"]
    tom = twin((m, files), "tomba", t.uuid, t.char, want)
    return [nat, rus, tom]


# ============================================================ the format 2 route
def run_site(s, mods, order):
    """Sync the mods in `order` (mod ids) on the site -> (items {uuid: id, kind, owner, name}, chars {uuid: owner})."""
    for n, mid in enumerate(order):
        s.loader.store["hodmods.json"][mid]["order"] = n
    bad = s.sync()
    check(not bad and s.folder(), "synced in %.1f s %s" % (s.took, bad))
    if bad or not s.folder():
        print("\n".join(s.notes))
        raise SystemExit(1)
    ids = s.doc(mod2check.IDS_FILE)
    items = {e["uuid"]: {"id": e["id"], "kind": itemslots.index_of_id(e["id"])[0], "owner": e["owner"],
                         "name": e["name"]}
             for e in ids["items"]}
    chars = {c["uuid"]: {"owner": c["owner"], "def": c["def"], "name": c["name"]} for c in ids["characters"]}
    return items, chars, ids


# ============================================================ the pure checks (also run on changed copies: part 5)
def by_owner(table):
    out = {}
    for u, e in table.items():
        out.setdefault(e["owner"], {})[u] = e["kind"]
    return out


def translate(save, src, dst):
    """A save read in table `src` and written in table `dst`, by UUID: -> (new save, {uuid: what} of what dst has no
    place for: kept aside, back when it has one). save: {"inv": {id: n}, "equip": {(char uuid, slot): id},
    "mastery": {(char uuid, id): points}}; tables {uuid: {"id", ...}}."""
    sid = {e["id"]: u for u, e in src.items()}
    did = {u: e["id"] for u, e in dst.items()}
    out, kept = {"inv": {}, "equip": {}, "mastery": {}}, {"inv": {}, "equip": {}, "mastery": {}}
    for n, c in save["inv"].items():
        u = sid[n]
        (out["inv"], kept["inv"])[u not in did][did.get(u, u)] = c
    for where, n in save["equip"].items():
        u = sid[n]
        (out["equip"], kept["equip"])[u not in did][where] = did.get(u, u)
    for (ch, n), p in save["mastery"].items():
        u = sid[n]
        (out["mastery"], kept["mastery"])[u not in did][ch, did.get(u, u)] = p
    return out, kept


def untranslate_kept(save, kept, src, dst):
    """The kept-aside part comes back into `save` (written in dst) when the table has the items again."""
    did = {u: e["id"] for u, e in dst.items()}
    save = copy.deepcopy(save)
    for u, c in kept["inv"].items():
        save["inv"][did[u]] = c
    for k, u in kept["equip"].items():
        save["equip"][k] = did[u]
    for (ch, u), p in kept["mastery"].items():
        save["mastery"][(ch, did[u])] = p
    return save


def naive(save, src, dst):
    """A wrong remap that keeps the numbers: what a save would do without UUIDs (used to show the check isn't empty)."""
    return {k: dict(v) for k, v in save.items()}, {"inv": {}, "equip": {}, "mastery": {}}


def make_save(table, chars):
    """A save in `table`'s numbers: every item has its own count (1-250, none equal to its neighbour's by chance: a
    number that holds another item's count shows), the characters wear some, and have mastery in some."""
    inv = {e["id"]: 1 + (int(u.replace("-", ""), 16) % 250) for u, e in table.items()}
    ordered = sorted(table.items(), key=lambda kv: kv[1]["id"])
    cs = sorted(chars)
    equip = {(cs[k % len(cs)], k % 15): e["id"] for k, (u, e) in enumerate(ordered[::7])}
    mastery = {(cs[k % len(cs)], e["id"]): 100 + k for k, (u, e) in enumerate(ordered[::5])}
    return {"inv": inv, "equip": equip, "mastery": mastery}


def read_by_uuid(save, table):
    """The save as {uuid: ...}: what the player sees, whatever the numbers."""
    uid = {e["id"]: u for u, e in table.items()}
    who = lambda n: uid.get(n, "no item at %s" % n)  # noqa: E731
    return ({who(n): c for n, c in save["inv"].items()}, {k: who(n) for k, n in save["equip"].items()},
            {(ch, who(n)): p for (ch, n), p in save["mastery"].items()})


def tables_problems(A, B):
    out = []
    if set(A) != set(B):
        out.append("tables: the items differ by uuid: only in A %s, only in B %s" % (sorted(set(A) - set(B))[:2],
                                                                                    sorted(set(B) - set(A))[:2]))
    for name, t in (("A", A), ("B", B)):
        ids = [e["id"] for e in t.values()]
        if len(ids) != len(set(ids)):
            out.append("table %s: a number is two items" % name)
        for u, e in t.items():
            k = itemslots.index_of_id(e["id"])
            if not k or k[0] != e["kind"]:
                out.append("table %s: %s is a %s but its number is %s's" % (name, u, e["kind"], k and k[0]))
    for u in set(A) & set(B):
        if (A[u]["kind"], A[u]["owner"]) != (B[u]["kind"], B[u]["owner"]):
            out.append("tables: %s is %s of %s in A, %s of %s in B" % (
                u, A[u]["kind"], A[u]["owner"], B[u]["kind"], B[u]["owner"]))
    return out


def roundtrip_problems(A, B, save, tr=translate):
    out, want = [], read_by_uuid(save, A)
    ab, kept = tr(save, A, B)
    if kept["inv"] or kept["equip"] or kept["mastery"]:
        out.append("A -> B: %d item(s) have no place in B" % len(kept["inv"]))
    if read_by_uuid(ab, B) != want:
        out.append("A -> B: the save reads differently by uuid")
    ba, kept = tr(ab, B, A)
    if ba != save:
        out.append("A -> B -> A: not the save that went in")
    return out


def off_problems(A, B, save, owners, tr=translate):
    out = []
    ab, _ = tr(save, A, B)
    want = read_by_uuid(ab, B)
    for o in owners:
        off = {u: e for u, e in B.items() if e["owner"] != o}
        mine = {u for u, e in B.items() if e["owner"] == o}
        part, kept = tr(ab, B, off)
        if set(kept["inv"]) != mine & set(read_by_uuid(ab, B)[0]) or not kept["inv"]:
            out.append("off %s: kept %d item(s), its mod has %d with a count" % (o, len(kept["inv"]), len(mine)))
        if set(read_by_uuid(part, off)[0]) & mine:
            out.append("off %s: its items are still there" % o)
        again = untranslate_kept(tr(part, off, B)[0], kept, off, B)
        if read_by_uuid(again, B) != want or again != ab:
            out.append("off %s, then on: not the save that went in" % o)
    return out


def clash(A, B):
    """(n, X, Y): the smallest number that is X in A and a different item Y in B, X and Y both in both."""
    a = {e["id"]: u for u, e in A.items()}
    b = {e["id"]: u for u, e in B.items()}
    for n in sorted(set(a) & set(b)):
        if a[n] != b[n] and a[n] in B and b[n] in A:
            return n, a[n], b[n]
    return None


def clash_problems(A, B, save, tr=translate):
    c = clash(A, B)
    if not c:
        return ["clash: no number is one item in A and another in B: the check would be empty"]
    n, x, y = c
    out = []
    ab, _ = tr(save, A, B)
    cx, cy = A[x], A[y]
    if save["inv"][cx["id"]] == save["inv"][cy["id"]]:
        return ["clash: X and Y have one count: it can't tell them apart"]
    inv_b = ab["inv"]
    if inv_b.get(B[x]["id"]) != save["inv"][A[x]["id"]] or inv_b.get(B[y]["id"]) != save["inv"][A[y]["id"]]:
        out.append("clash: X (A %d, B %d) or Y (A %d, B %d) has the other's count" % (
            A[x]["id"], B[x]["id"], A[y]["id"], B[y]["id"]))
    if inv_b.get(n) != save["inv"][A[y]["id"]]:
        out.append("clash: number %d in B isn't Y's count" % n)
    if naive(save, A, B)[0]["inv"][n] == save["inv"][A[y]["id"]]:
        out.append("clash: the counts of X and Y are the same")
    return out


def route_problems(old, runs):
    out = []
    for label, kinds, chars in runs:
        for mid, want in old.items():
            if kinds.get(mid) != want:
                got = kinds.get(mid) or {}
                out.append("route %s, %s: items differ (missing %s, extra %s, kinds %s)" % (
                    label, mid, sorted(set(want) - set(got))[:2], sorted(set(got) - set(want))[:2],
                    sorted(u for u in set(want) & set(got) if want[u] != got[u])[:2]))
    return out


def char_problems(chars_old, runs):
    return ["character %s of %s: not in %s as that mod's" % (c, o, label)
            for label, _k, chars in runs for c, o in chars_old.items() if chars.get(c, {}).get("owner") != o]


def plan_problems(D):
    """Part 4: plan_to_openhod's numbering and OHIT of Nathan's numbers.json, then the step 2 move."""
    out, p = [], D["plan"]
    if p["ohmt"] != p["numbers"]:
        out.append("plan: OHMT's numbers aren't the numbers.json's")
    if p["ohit"] != p["bytes"]:
        out.append("plan: OHIT doesn't hold every byte by uuid (%d of %d)" % (len(p["ohit"]), len(p["bytes"])))
    A, B = D["A"], D["B"]
    lost = sorted(u for u in p["bytes"] if u not in B)
    if lost != sorted(p["pins_lost"]):
        out.append("plan: lost %s, but only the compiled Nathan's two pin weapons may be" % [u[:8] for u in lost])
    for u in p["pins_lost"]:
        if u in A or u in B or u in {h for h in p["host_uuids"]}:
            out.append("plan: the pin %s is in a table or is a host item: today's Nathan would show it" % u[:8])
    for u, b in p["bytes"].items():
        if u in B and D["after"].get(B[u]["id"]) != b:
            out.append("plan: %s has byte %s in B, not %d" % (u[:8], D["after"].get(B[u]["id"]), b))
    return out


def verdicts(D, tr=translate):
    """{check name: [problems]} of the whole data."""
    A, B, save = D["A"], D["B"], D["save"]
    return {"route": route_problems(D["old"], D["runs"]) + char_problems(D["chars_old"], D["runs"]),
            "tables": tables_problems(A, B), "roundtrip": roundtrip_problems(A, B, save, tr),
            "off": off_problems(A, B, save, D["owners"], tr), "clash": clash_problems(A, B, save, tr),
            "plan": plan_problems(D)}


# ============================================================ part 4: the save converter
def plan_data(olds, A, B):
    """Nathan's numbers.json (the cards at their fixed souls and the pins of his save, itemslots.pins) through
    saveconvert.plan_to_openhod, then the step 2 move to B."""
    n = olds[0]
    cards = {it["uuid"]: it["tested_index"] for it in n.items}
    pins = {kind: {u: i for u, i in by.items() if u in {itemslots.pin_uuid(NATHAN_UUID, k, i) for k, i in
                                                          [("weapon", 145), ("weapon", 146), ("martial", 11)]}}
            for kind, by in itemslots.pins().items()}
    numbers = {"soul": cards, **{k: v for k, v in pins.items() if v and k in ("weapon", "martial")}}
    numbers = saveremap.known_rows(numbers)   # (the converter completes an old record so: his two host weapons, too)
    byte_of = {}
    stock = bytearray(sc.STOCK_SIZE)
    nums = sc.numbers_to_ohmt(numbers)
    for k, num, u in nums:
        if k == sc.KIND_ITEM:
            byte_of[u] = 1 + len(byte_of) * 3 % 97
            stock[sc.OFF_INVENTORY + num] = byte_of[u]
    out, _report = sc.plan_to_openhod(bytes(stock), [], {}, {}, numbers)
    chunks = sc.split_save(out)[1]
    by_tag = {c[0]: c for c in chunks}
    ohmt = sorted((num, u) for k, num, u in sc.decode_ohmt(by_tag[sc.OHMT][3])["numbers"] if k == sc.KIND_ITEM)
    ohit = {e["uuid"]: e["byte"] for e in sc.decode_ohit(by_tag[sc.OHIT][3])}
    pin_uuids = [itemslots.pin_uuid(NATHAN_UUID, "weapon", 145), itemslots.pin_uuid(NATHAN_UUID, "weapon", 146)]
    # step 2: the converted save, read in the numbers OHMT holds (they must be A's), written in B's
    ohmt_table = {u: {"id": num} for num, u in ohmt}
    inv = {num: ohit[u] for num, u in ohmt}
    after = {B[u]["id"]: c for u, e in ohmt_table.items() if u in B for c in [ohit[u]]}
    same_a = all(A[u]["id"] == e["id"] for u, e in ohmt_table.items() if u in A)
    return {"numbers": sorted((itemslots.value(kind, i, "id"), u) for kind, by in numbers.items()
                              for u, i in by.items()),
            "ohmt": ohmt, "ohit": ohit, "bytes": {u: byte_of[u] for u in byte_of}, "pins_lost": pin_uuids, "inv": inv,
            "host_uuids": [h["uuid"] for h in olds[0].host()], "same_a": same_a}, after


# ============================================================ the files for the fork
def tables_json(table, chars, package):
    items = sorted(({"id": e["id"], "uuid": u, "name": e["name"], "owner": e["owner"]} for u, e in table.items()),
                   key=lambda e: (e["id"], e["uuid"]))
    cs = sorted(({"def": c["def"], "uuid": u, "name": c["name"], "hidden": False, "owner": c["owner"]}
                 for u, c in chars.items()), key=lambda c: (c["def"], c["uuid"]))
    return json.dumps({"version": 1, "package": package, "items": items, "characters": cs},
                      indent=1, ensure_ascii=False) + "\n"


def write_tables(folder, A, A_chars, B, B_chars, ids):
    os.makedirs(folder, exist_ok=True)
    old = {"uuid": testmods2.uid("saves", "old"), "name": "Old numbers"}
    for name, text in ((OLD_FILE, tables_json(A, A_chars, old)), (NEW_FILE, tables_json(B, B_chars, ids["package"]))):
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


# ============================================================ main
def mutations(D):
    """[(what, changed copy of D, check that must go red, translate)]: the same checks on data with one thing wrong."""
    out = []

    def m(what, check_name, fn, tr=translate):
        d = copy.deepcopy(D)
        fn(d)
        out.append((what, check_name, d, tr))
    mid = "nathan"
    first = lambda d: next(iter(d))  # noqa: E731
    m("a kind changed in a format 2 run", "route",
      lambda d: d["runs"][0][1][mid].update({first(d["runs"][0][1][mid]): "armor"}))
    m("an item dropped from a format 2 run", "route",
      lambda d: d["runs"][1][1]["rusty"].pop(first(d["runs"][1][1]["rusty"])))
    m("an item of Tomba with another uuid", "route", lambda d: d["runs"][2][1]["tomba"].__setitem__(
        testmods2.uid("x"), next(iter(d["runs"][2][1]["tomba"].values()))))
    m("a character uuid of another mod", "route", lambda d: d["runs"][0][2][d["olds"][1].char].update(owner="nobody"))
    m("an item dropped from table B", "tables",
      lambda d: d["B"].pop(next(u for u in d["B"] if d["B"][u]["owner"] == d["olds"][2].uuid)))
    m("two items on one number in B", "tables",
      lambda d: d["B"][sorted(d["B"])[0]].update(id=d["B"][sorted(d["B"])[1]]["id"]))

    def swap_kinds(d):
        a = next(u for u, e in d["B"].items() if e["kind"] == "soul")
        b = next(u for u, e in d["B"].items() if e["kind"] == "weapon")
        d["B"][a]["id"], d["B"][b]["id"] = d["B"][b]["id"], d["B"][a]["id"]
    m("a soul and a weapon swapped numbers in B", "tables", swap_kinds)
    m("an owner changed in B", "tables", lambda d: d["B"][sorted(d["B"])[0]].update(owner="nobody"))
    m("a kind changed in B only", "tables", lambda d: d["B"][sorted(d["B"])[0]].update(kind="armor"))
    m("a remap by number, not by uuid", "roundtrip", lambda d: None, naive)
    m("a remap by number, not by uuid", "clash", lambda d: None, naive)
    m("B numbered as A (no number changes meaning)", "clash",
      lambda d: d["B"].update({u: dict(d["B"][u], id=d["A"][u]["id"]) for u in d["B"]}))

    def one_count(d):
        x, y = clash(d["A"], d["B"])[1:]
        d["save"]["inv"][d["A"][y]["id"]] = d["save"]["inv"][d["A"][x]["id"]]
    m("X and Y with one count", "clash", one_count)

    def lose(part):
        def f(save, src, dst):
            s, k = translate(save, src, dst)
            s[part].pop(min(s[part]))
            return s, k
        return f
    for part in ("inv", "equip", "mastery"):
        m("a remap that loses one entry of %s" % part, "roundtrip", lambda d: None, lose(part))
    m("a mod switched off loses its items", "off", lambda d: None,
      lambda s, a, b: (translate(s, a, b)[0], {"inv": {}, "equip": {}, "mastery": {}}))
    m("the plan's OHIT lacks an item", "plan", lambda d: d["plan"]["ohit"].pop(next(iter(d["plan"]["ohit"]))))
    m("a pin weapon in table B", "plan", lambda d: d["B"].__setitem__(d["plan"]["pins_lost"][0], {
        "id": 700, "kind": "weapon", "owner": d["olds"][0].uuid, "name": "pin"}))
    m("a wrong byte after the move", "plan",
      lambda d: d["after"].__setitem__(first(d["after"]), 255 - d["after"][first(d["after"])]))
    return out


def main_test(tmp, read, folder):
    olds = old_mods()
    real = twins(olds)
    others = [testmods2.rusty(n) for n in range(11, 16)] + [testmods2.nathan(n) for n in range(11, 16)]
    others = [testmods2.with_art(pk.plain(x), read) for x in others]
    twin_mods = [testmods2.with_art(x, read) for x in real]
    print("-- the old route")
    t0 = time.time()
    A, slots = old_numbers(olds, others)
    old = {o.id: o.kinds(slots) for o in olds}
    check([len(old[o.id]) for o in olds] == [23, 5, 10],
          "old Nathan 23 items (2 host rows, 20 cards, Tackle), Rusty 5, Tomba 10: %s" % [len(old[o.id]) for o in olds])
    made = {o.id: {h["uuid"] for h in o.host()} | {itemslots.pin_uuid(o.uuid, *x) for x in o.pins} for o in olds}
    check(all(made[mid] == set(u) for mid, u in IN_SAVES.items()), "the uuids the tools make are the ones in saves")
    index = lambda u: itemslots.index_of_id(A[u]["id"])[1]  # noqa: E731
    souls = lambda mid: sorted(index(u) for u in old[mid] if A[u]["kind"] == "soul")  # noqa: E731
    check(souls("nathan") == [i for i in range(90, 111) if i != 101], "Nathan's cards sit at souls 90-110 but 101 in A")
    check(sorted(index(u) for u in old["nathan"] if A[u]["kind"] == "weapon") == [149, 150] and
          A[itemslots.pin_uuid(NATHAN_UUID, "martial", 11)]["id"] == itemslots.value("martial", 11, "id") and
          [A[h["uuid"]]["id"] for h in olds[1].host()] == [215] and souls("tomba") == [130],
          "A holds weapon rows 149, 150 (Nathan) and 164 (Rusty), martial 11, Tomba's soul 130")
    print("   (%.1f s)" % (time.time() - t0))

    s = pk.Site(tmp, read)
    s.loader.put(*twin_mods, *others)
    ids_of = [m[0]["id"] for m in twin_mods + others]
    mids = ["nathan", "rusty", "tomba"]
    rest = [m[0]["id"] for m in others]
    orders = [("load order 1", mids + rest), ("load order 2", rest[::-1] + mids[::-1]),
              ("load order 3", rest[:3] + ["tomba"] + rest[3:7] + ["nathan"] + rest[7:] + ["rusty"])]
    check(len(set(ids_of)) == 13, "13 mods: the three twins and ten others")
    runs, first = [], None
    print("-- the format 2 route")
    for label, order in orders:
        items, chars, ids = run_site(s, twin_mods + others, order)
        kinds = by_owner(items)
        runs.append((label, {o.id: kinds.get(o.uuid, {}) for o in olds}, chars))
        if first is None:
            first = (items, chars, ids)
        for o in olds:
            check(runs[-1][1][o.id] == old[o.id],
                  "%s: %s gives the old set of %d uuids and kinds" % (label, o.id, len(old[o.id])))
        check(all(chars.get(o.char, {}).get("owner") == o.uuid for o in olds),
              "%s: the three characters keep their uuids" % label)
    B, B_chars, ids = first
    exts = sorted(itemslots.index_of_id(e["id"])[0] for e in B.values() if e["id"] >= itemslots.EXT_BASE)
    check(len(exts) > 0, "B holds %d extension ids (%s)" % (len(exts), ", ".join(sorted(set(exts)))))
    A = {u: dict(e, name=B[u]["name"] if u in B else u) for u, e in A.items()}
    A_chars = {}
    for o in olds:
        A_chars[o.char] = {"owner": o.uuid, "def": "data/player/player_test%d.def" % o.seat, "name": o.name}
    for m, _f in others:
        c = m["characters"][0]
        A_chars[c["uuid"]] = {"owner": m["uuid"], "def": "data/player/player_test%d.def" % (16 + len(A_chars)),
                              "name": B_chars[c["uuid"]]["name"]}
    check(set(A_chars) == set(B_chars), "the same characters in both files")

    print("-- the save checks")
    save = make_save(A, A_chars)
    plan, after = plan_data(olds, A, B)
    check(plan["same_a"], "the numbers OHMT holds are table A's")
    D = {"old": old, "olds": olds, "chars_old": {o.char: o.uuid for o in olds}, "runs": runs, "A": A, "B": B, "save": save,
         "owners": [o.uuid for o in olds], "plan": plan, "after": after}
    v = verdicts(D)
    for name, text in (("route", "format 2 route = old route: {uuid: kind} sets and characters, three load orders"),
                       ("tables", "A and B: same uuids, owners and kinds; numbers unique and of their kind"),
                       ("roundtrip", "a save in A reads the same by uuid in B and back in A (inventory, equipped, mastery)"),
                       ("off", "one mod off keeps its items aside and brings them back on (Nathan, Rusty, Tomba)"),
                       ("clash", "a number that is X in A and Y in B: neither takes the other's count"),
                       ("plan", "plan_to_openhod with Nathan's numbers.json, then B: bytes kept; pins 145/146 shown lost")):
        check(not v[name], "%s %s" % (text, v[name][:3]))
    c = clash(A, B)
    if c:
        n, x, y = c
        print("     number %d: A %s (%s), B %s (%s); X = A %d / B %d, Y = A %d / B %d" % (
            n, A[x]["name"], A[x]["kind"], B[y]["name"], B[y]["kind"], A[x]["id"], B[x]["id"], A[y]["id"], B[y]["id"]))
        print("     X = %s (%s), Y = %s (%s)" % (x, B[x]["owner"], y, B[y]["owner"]))
    check(sorted(plan["pins_lost"]) == sorted(u for u in plan["bytes"] if u not in B),
          "the compiled Nathan's weapons 145 and 146 are in no table: not in today's Nathan either (design section 7)")
    print("-- every check must be able to fail")
    for what, name, d, tr in mutations(D):
        got = verdicts(d, tr)[name]
        check(bool(got), "red: %s -> %s (%s)" % (what, name, (got or ["still green"])[0][:70]))
    if folder:
        write_tables(folder, A, A_chars, B, B_chars, ids)
        print("tables written to %s: %s (%d items, %d characters), %s (%d items, %d characters)" % (
            folder, OLD_FILE, len(A), len(A_chars), NEW_FILE, len(B), len(B_chars)))


def main():
    if not os.path.exists(pk.EXE):
        print("skip: the game's files are not in this checkout")
        return 0
    folder = None
    if "--write-tables" in sys.argv:
        rest = sys.argv[sys.argv.index("--write-tables") + 1:]
        if not rest or not os.path.isdir(rest[0]):
            print("--write-tables needs a folder that is there")
            return 2
        folder = rest[0]
    read = charbuild.game_reader(pk.EXE)
    base.fake_images()
    ready = mod2check.TOOLS_READY
    mod2check.TOOLS_READY = True
    t0 = time.time()
    try:
        with tempfile.TemporaryDirectory(prefix="mods2_saves_") as tmp:
            main_test(tmp, read, folder)
    finally:
        mod2check.TOOLS_READY = ready
    print("\n%s (%.0f s)" % ("%d FAILED: %s" % (len(pk.FAILS), pk.FAILS) if pk.FAILS else "all passed", time.time() - t0))
    return 1 if pk.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
