"""Offline test of taking mods' items, characters and enemy records out of an OpenHoD save by UUID (hodlib/saveparts.py) and of
its groups in Clear Save Data Options (hodlib/saveclear.py). Made-up saves in memory; the chunks are written out here by hand
(the fork's layouts), not with the code under test.

  .venv/Scripts/python.exe -I tools/hodlib/test_saveparts.py
"""
import os
import struct
import sys
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import itemslots, saveclear as cl, saveconvert as sc, saveparts as P, saveremap as sr  # noqa: E402

RESULTS = []
NIL = str(uuid.UUID(int=0))


def uid(n):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "test_saveparts/%d" % n))


MOD_A, MOD_B = (uid(0xA0 + i) for i in range(2))
A1, A2, B1, LOST = (uid(0x1000 + i) for i in range(4))          # items: two of mod A, one of mod B, one of a removed mod nobody knows
C1, C2 = (uid(0x2000 + i) for i in range(2))                    # mod characters
E1, E2, E3 = (uid(0x3000 + i) for i in range(3))                # enemies: E1, E2 of A, E3 of B
KNIFE, SOMA, ZOMBIE = sc.official_uuid("item", 0x33), sc.official_uuid("character", 1), sc.official_uuid("enemy", 5)
N_A1, N_A2, N_B1, N_LOST = 2071, 0x10000 + 5, 2072, 2073                       # A2 has an extension number: no byte in the block
R1, R2, R3 = 140, 300, 141                                                     # E2's record is above the block's 256
OWN = {A1: MOD_A, A2: MOD_A, B1: MOD_B, C1: MOD_A, C2: MOD_B, E1: MOD_A, E2: MOD_A, E3: MOD_B}
NAMES = {MOD_A: "Mod A", MOD_B: "Mod B", A1: "Ring", A2: "Whip", B1: "Boots", C1: "Hero", C2: "Rival", E1: "Imp", E2: "Ogre", E3: "Bat"}


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def b(u):
    return uuid.UUID(u).bytes


def u32(n):
    return struct.pack(">I", n)


def u16(n):
    return struct.pack(">H", n)


def ohit(es):
    return b"".join(b(u) + bytes([v, 0, 0, 0, len(m)]) + b"".join(b(c) + u32(p) for c, p in m) for u, v, m in es)


def oheq(es):
    return b"".join(b(c) + u16(s) + b"\0\0" + b(i) for c, s, i in es)


def ohen(es):
    return b"".join(b(e) + u32(k) + u32(3) + u32(777) for e, k in es)


def ohcr(es):
    out = b""
    for c, fill, eq, ma in es:
        body = bytes([fill]) * 290 + bytes([len(eq)]) + b"".join(bytes([s]) + b(i) for s, i in eq) + u16(len(ma)) + b"".join(b(i) + u32(p) for i, p in ma)
        out += b(c) + u16(1) + u32(len(body)) + body
    return out


def ohsk(es, v=1):   # (char, active, [(set, [4 items])], {j: item})
    n = (lambda x: bytes([x])) if v == 1 else u16
    out = u16(len(es))
    for c, act, stored, dorm in es:
        out += b(c) + n(act) + n(len(stored)) + bytes([sum(1 << j for j in dorm)]) + bytes(1 if v == 1 else 3)
        out += b"".join(n(k) + bytes(3 if v == 1 else 2) + b"".join(b(i) for i in its) for k, its in stored) + b"".join(b(dorm[j]) for j in sorted(dorm))
    return out


def ohgr(es, v=1):   # (char, [(host, [(what, index, name, item or None)])])
    out = u16(len(es))
    for c, rings in es:
        out += b(c) + bytes([len(rings), 0, 0, 0])
        for h, xs in rings:
            out += bytes([h, len(xs), 0, 0]) if v == 1 else bytes([h, 0, 0, 0]) + u32(len(xs))
            for w, i, name, it in xs:
                out += (bytes([w, i, len(name), 0]) if v == 1 else bytes([w, len(name)]) + u16(i)) + name.encode() + (b(it) if it else b"")
    return out


def ohlk(es):
    return u32(len(es)) + b"".join(b(c) + b(look) + bytes([1]) for c, look in es)


def ohmt(nums):
    return u16(3) + b"dev" + bytes(16) + b(C1) + struct.pack(">Q", 9) + u32(len(nums)) + b"".join(bytes([k]) + u32(n) + b(u) for k, n, u in nums)


NUMS = [(1, N_A1, A1), (1, N_A2, A2), (1, N_B1, B1), (1, N_LOST, LOST), (0, R1, E1), (0, R2, E2), (0, R3, E3), (3, 0x120, C1), (3, 0x121, C2), (2, 40, uid(0x4000))]


def no_rows(d, *seats):
    for at, size in ((0x28, 60), (0x2478, 4), (0x24B8, 4), (0x24F8, 4), (0x2538, 15), (0x2628, 1), (0x2638, 200), (0x32B8, 1), (0x32C9, 1)):   # (rows.h kFields)
        for s in seats:
            d[at + (s - 1) * size:at + s * size] = bytes(size)


def stock(gone=()):
    """The block: no byte 0 that must stay; the mods' things at their numbers. `gone`: UUIDs whose bytes are 0."""
    d = bytearray((i * 7 + 3) % 251 + 1 for i in range(sr.SAVE_SIZE))
    for i in range(sr.CHARS * sr.EQUIP_WORDS):
        struct.pack_into(">I", d, sr.EQUIP + 4 * i, 0x33)
    for n, u, v in ((N_A1, A1, 0x23), (N_B1, B1, 0x13), (N_LOST, LOST, 0x11)):
        d[sr.INVENTORY + n] = 0 if u in gone else v
    for slot, n, u in ((3, N_A1, A1), (4, N_A2, A2), (5, N_B1, B1)):   # (Soma's)
        struct.pack_into(">I", d, sr.EQUIP + 4 * slot, 0 if u in gone else n)
    if {C1, C2} & set(gone):   # (the seats' old copies: one could come back with a save without OHCR)
        no_rows(d, 12, 13, 14, 15)
    for n, u, k in ((R1, E1, 12), (R3, E3, 8)):
        struct.pack_into(">I", d, sr.KILLS + 4 * n, 0 if u in gone else k)
    return bytes(d)


def save(gone=(), v=1, block=None):
    """The whole save without the things in `gone`, as the game would have written it (an emptied chunk stays)."""
    g = set(gone)
    keep = lambda *us: not g & set(us)  # noqa: E731
    it = lambda i: NIL if i in g else i  # noqa: E731
    items = [(A1, 0x23, [(SOMA, 50), (C1, 60)]), (A2, 0x13, [(C1, 70)]), (B1, 0x13, []), (LOST, 0x11, [(C2, 5)])]
    chunks = [
        (b"OHMT", 1, 1, ohmt(NUMS)),
        (b"OHIT", 1, 1, ohit([(u, n, [m for m in ma if keep(m[0])]) for u, n, ma in items if keep(u)])),
        (b"OHEQ", 2, 1, oheq([e for e in ((SOMA, 3, A1), (SOMA, 4, A2), (SOMA, 5, B1), (C1, 17, B1)) if keep(e[0], e[2])])),
        (b"OHEN", 1, 1, ohen([e for e in ((ZOMBIE, 99), (E1, 12), (E2, 30), (E3, 8)) if keep(e[0])])),
        (b"CHUU", 1, 1, bytes(range(68))),
        (b"OHCR", 1, 0, ohcr([(c, f, [e for e in eq if keep(e[1])], [m for m in ma if keep(m[0])]) for c, f, eq, ma in (
            (C1, 7, [(0, A1), (6, B1)], [(A1, 9)]), (C2, 8, [(2, LOST)], [])) if keep(c)])),
        (b"OHSK", v, 1, ohsk([(c, a, [(k, [it(i) for i in its]) for k, its in st], {j: i for j, i in do.items() if keep(i)}) for c, a, st, do in (
            (SOMA, 1, [(0, [A1, KNIFE, NIL, B1])], {2: A2}), (C1, 0, [(1, [B1, NIL, NIL, NIL])], {})) if keep(c)], v)),
        (b"OHGR", v, 1, ohgr([(c, [(h, [x for x in xs if keep(x[3])]) for h, xs in rs]) for c, rs in (
            (C1, [(6, [(0, 1, "rings", None), (1, 0, "", A1), (1, 2, "rings", KNIFE)])]), (C2, [(13, [(2, 0, "", B1)])])) if keep(c)], v)),
        (b"OHLK", 1, 0, ohlk([x for x in ((SOMA, A1), (C1, B1)) if keep(x[0])])),
        (b"OHPL", 1, 0, b"palettes: " + b(C1)),
        (b"ZZZZ", 9, 0, b"unknown " + b(A1) + b(C1) + b(E1))]
    return (stock(g) if block is None else block) + sc.build_area(chunks)


def refused(fn):
    try:
        fn()
    except (P.PartsError, sc.ConvertError, cl.ClearError) as e:
        return str(e)
    return ""


def test_read():
    r = P.read(save())
    check(set(r["items"]) == {A1, A2, B1, LOST} and set(r["characters"]) == {C1, C2} and set(r["enemies"]) == {E1, E2, E3}, "every mod's things, none of the game's own", r)
    check(r["items"][A1] == {"copies": 2, "equipped": 2, "sets": 2, "mastery": 119}, "an item: copies, where it is equipped, in sets and extra slots, mastery", r["items"][A1])
    check(r["characters"][C1]["what"] == ["progress", "equipment", "mastery", "skill sets", "extra slots", "chosen look"], "a character: what it has", r["characters"][C1])
    check(r["enemies"][E2]["kills"] == 30, "an enemy with a record above 255")


def test_take():
    for v in (1, 2):
        whole = save(v=v)
        check(P.take_out(whole) == whole, "nothing chosen: the same bytes (versions %d)" % v)
        for what, args, gone in (("one item", {"items": [A1]}, [A1]), ("an item with an extension number", {"items": [A2]}, [A2]), ("an item of a removed mod", {"items": [LOST]}, [LOST]),
                                 ("two mods' items", {"items": [A1, A2, B1]}, [A1, A2, B1]), ("a character", {"characters": [C1]}, [C1]), ("another", {"characters": [C2]}, [C2]),
                                 ("an enemy", {"enemies": [E1]}, [E1]), ("one above record 255", {"enemies": [E2]}, [E2]),
                                 ("all of it", {"items": [A1, A2, B1, LOST], "characters": [C1, C2], "enemies": [E1, E2, E3]}, [A1, A2, B1, LOST, C1, C2, E1, E2, E3])):
            got, want = P.take_out(whole, **args), save(gone, v)
            check(got == want, "%s taken out: exactly that, every other byte stays (versions %d)" % (what, v), next((i for i in range(min(len(got), len(want))) if got[i] != want[i]), None))
    left = P.read(P.take_out(save(), [A1, A2, B1, LOST], [C1, C2], [E1, E2, E3]))
    check(not any(left.values()), "nothing of them is left to read", left)
    order = P.take_out(P.take_out(save(), enemies=[E1]), items=[A1], characters=[C1])
    check(order == P.take_out(save(), [A1], [C1], [E1]), "one after another is the same as at once")


def test_block_only():
    """Things only the block has (a save converted from the older version): found and cleared at OHMT's numbers."""
    area = sc.build_area([(b"OHMT", 1, 1, ohmt(NUMS + [(3, 13, C2)]))])
    r = P.read(stock() + area)
    check({A1, B1, LOST} <= set(r["items"]) and r["items"][A1]["copies"] == 2 and r["enemies"][E1]["kills"] == 12, "items and kills at their numbers", r)
    check(r["characters"][C2]["seat"] == 13 and P.seat_uuid(12) in r["characters"], "a seat's character by OHMT, and a seat nobody is named for", r["characters"])
    n = P.take_out(stock() + area, [A1], [C2], [E1])
    want = bytearray(stock([A1, E1]))
    no_rows(want, 13)
    check(n == bytes(want) + area, "only their bytes and seat 13's rows change")
    s = P.take_out(stock() + area, characters=[P.seat_uuid(12)])
    check(P.charsave.read_rows(s, 12) == bytes(290) and P.charsave.read_rows(s, 14) == P.charsave.read_rows(stock(), 14), "a seat nobody is named for, alone")


def test_old_copy():
    """A character of the older version: its rows in OHCR, and an old copy still at its seat in the block"""
    def game_writes(d):   # (Store::WriteChunk: no entry, no OHCR)
        head, chunks = sc.split_save(d)
        return head + sc.build_area([c for c in chunks if c[0] != b"OHCR" or c[3]])
    area = lambda es: sc.build_area([(b"OHMT", 1, 1, ohmt(NUMS)), (b"OHCR", 1, 0, ohcr(es))])  # noqa: E731
    one, two = area([(C2, 8, [], [])]), area([(C1, 7, [], []), (C2, 8, [], [])])
    check(P.read(P.take_out(stock() + one, characters=[C2]))["characters"] == {} and P.read(game_writes(P.take_out(stock() + one, characters=[C2])))["characters"] == {},
          "taken out, it stays gone when the game's next save has no OHCR")
    bare = bytearray(stock())
    no_rows(bare, 12, 13, 14, 15)
    got = P.take_out(stock() + two, characters=[C1])
    check(got == bytes(bare) + one and set(P.read(got)["characters"]) == {C2}, "with another character left: that one's own entry stays, the old copies go")
    check(P.take_out(stock() + two, items=[A1]) == stock([A1]) + two, "with only an item chosen the seats stay as they are")
    s13 = [(P.seat_uuid(13), 8, [], [])]   # (a seat's character that is not installed: the game leaves OHCR out while its entry equals the block's rows)
    want = bytearray(stock())
    no_rows(want, 12, 14, 15)
    got = P.take_out(stock() + area([(C1, 7, [], [])] + s13), characters=[C1])
    check(got == bytes(want) + area(s13), "with only a seat's character left: that one's rows stay, the other seats' old copies go")
    check(set(P.read(game_writes(sc.split_save(got)[0] + area([])))["characters"]) == {P.seat_uuid(13)}, "and only that one is read again without OHCR")
    named = sc.build_area([(b"OHMT", 1, 1, ohmt(NUMS + [(3, 13, C2)])), (b"OHCR", 1, 0, ohcr([(C1, 7, [], [])]))])   # (saveconvert.py: seat 13 is C2's)
    want = bytearray(stock())
    no_rows(want, 12, 14, 15)
    check(P.take_out(stock() + named, characters=[C1])[:sr.SAVE_SIZE] == bytes(want), "a converted save: a seat named for another character keeps its rows")


def test_refuse():
    whole = save()
    for what, args in (("item", {"items": [KNIFE]}), ("character", {"characters": [SOMA]}), ("enemy", {"enemies": [ZOMBIE]})):
        check("the game's own" in refused(lambda: P.take_out(whole, **args)), "an official %s is refused" % what)
    newer = whole.replace(b"OHSK" + u16(1), b"OHSK" + u16(3))
    check("newer OpenHoD" in refused(lambda: P.read(newer)) and refused(lambda: P.take_out(newer, [A1])), "a chunk of a newer version: refused")
    head, chunks = sc.split_save(whole)
    for tag in (b"OHIT", b"OHEQ", b"OHEN", b"OHCR", b"OHSK", b"OHGR", b"OHLK"):
        cut = head + sc.build_area([(t, v, f, d[:-1] if t == tag else d) for t, v, f, d in chunks])
        check(refused(lambda: P.read(cut)) and refused(lambda: P.take_out(cut, [A1])), "%s cut short: refused" % tag.decode())
    check("start the game once" in refused(lambda: P.read(head + sc.build_area([c for c in chunks if c[0] != b"OHMT"]))), "no list of numbers: refused, with what to do")
    check(refused(lambda: P.read(head)) and refused(lambda: P.read(whole[:-4])), "a stock save and a cut one: refused")


def groups(data):
    parts, why = cl.openhod_parts(data)
    return parts, why, cl.options(data, {}, NAMES.get, cl.top_owner(OWN.get), None, (), (), "", {}, parts)


def test_groups():
    whole = save()
    parts, _why, gs = groups(whole)
    by = {g["id"]: g for g in gs}
    check([g["id"] for g in gs] == ["chapter", "char", "items", "kills", "store", "official"], "the groups, items, characters and enemies apart", [g["id"] for g in gs])
    check([i["key"] for i in by["items"]["items"]] == ["items:" + MOD_A, "items:" + MOD_B, "items:unknown"], "items by mod, what nobody owns last", by["items"]["items"])
    check([i["label"] for i in by["char"]["items"]] == ["Hero (from Mod A)", "Rival (from Mod B)"], "characters by name", by["char"]["items"])
    check(by["kills"]["items"][0]["detail"] == "42 kills of 2 enemies: Imp, Ogre", "enemies by mod", by["kills"]["items"])
    for keys, gone in ((["items:" + MOD_A], [A1, A2]), (["items:unknown"], [LOST]), (["char:" + C1], [C1]), (["kills:" + MOD_A], [E1, E2]), (["kills:" + MOD_B, "items:" + MOD_B], [E3, B1])):
        out, _r, _s, lines = cl.plan_clear(whole, {}, keys, gs, cl.top_owner(OWN.get), False, {}, parts)
        check(bytes(out) == save(gone) and len(lines) == len(keys), "%s: exactly those go, with a line each" % ", ".join(keys), lines)
    check("Mod A: items taken out of the inventory (Ring ×2, Whip)" in cl.plan_clear(whole, {}, ["items:" + MOD_A], gs, cl.top_owner(OWN.get), False, {}, parts)[3][0], "the line names them")
    check("not offered" in refused(lambda: cl.plan_clear(whole, {}, ["char:" + SOMA], gs, OWN.get, False, {}, parts)), "a key that isn't offered: refused")
    _p, why, gs = groups(whole.replace(b"OHSK" + u16(1), b"OHSK" + u16(3)))
    check("newer OpenHoD" in why and [g["id"] for g in gs] == ["chapter", "store", "official"], "a newer save: chapters still, the rest not offered, and why", why)
    pin, card = itemslots.pin_uuid(itemslots._NATHAN, "weapon", 0x91), next(iter(itemslots.FIXED))
    data = stock() + sc.build_area([(b"OHMT", 1, 1, ohmt(NUMS)), (b"OHIT", 1, 1, ohit([(pin, 0x13, []), (card, 0x13, []), (LOST, 0x13, [])]))])
    parts, _w, gs = groups(data)
    keys = [i["key"] for i in next(g for g in gs if g["id"] == "items")["items"]]
    out = cl.plan_clear(data, {}, ["items:" + itemslots._NATHAN], gs, cl.top_owner(OWN.get), False, {}, parts)[0]
    check("items:" + itemslots._NATHAN in keys and pin not in P.read(bytes(out))["items"] and card not in P.read(bytes(out))["items"] and LOST in P.read(bytes(out))["items"],
          "an item the tools keep at one place is its mod's, though no catalog has it", keys)
    chain = {E1: C1, C1: MOD_A}
    check(cl.top_owner(chain.get)(E1) == MOD_A and cl.top_owner({A1: B1, B1: A1}.get)(A1) in (A1, B1) and cl.top_owner({}.get)(A1) is None, "the owner at the top, also in a circle")


def test_many():
    """300 mods with 10 items each, 200 characters, 3,000 enemies"""
    import time
    us = lambda base, n: [uid(base + i) for i in range(n)]  # noqa: E731
    items, chars, enemies = us(1 << 40, 3000), us(2 << 40, 200), us(3 << 40, 3000)
    nums = [(1, 0x20000 + i, u) for i, u in enumerate(items)] + [(3, 0x200 + i, u) for i, u in enumerate(chars)] + [(0, 200 + i, u) for i, u in enumerate(enemies)]
    data = bytes(sr.SAVE_SIZE) + sc.build_area([(b"OHMT", 1, 1, ohmt(nums)), (b"OHIT", 1, 1, ohit([(u, 0x13, [(chars[i % 200], i + 1)]) for i, u in enumerate(items)])),
                                                (b"OHCR", 1, 0, ohcr([(c, 1, [(0, items[i])], [(items[i + 1], 3)]) for i, c in enumerate(chars)])), (b"OHEN", 1, 1, ohen([(e, 2) for e in enemies]))])
    own = {u: MODS[i // 10] for i, u in enumerate(items)}
    t = time.perf_counter()
    parts, _w = cl.openhod_parts(data)
    gs = cl.options(data, {}, {}.get, own.get, None, (), (), "", {}, parts)
    out, _r, _s, _l = cl.plan_clear(data, {}, ["items:" + MODS[7], "char:" + chars[3]], gs, own.get, False, {}, parts)
    t, r = time.perf_counter() - t, P.read(bytes(out))
    check(len(next(g for g in gs if g["id"] == "items")["items"]) == 300 and set(items) - set(r["items"]) == set(items[70:80]) and set(chars) - set(r["characters"]) == {chars[3]} and
          len(r["enemies"]) == 3000, "one mod's items and one character go from among them all")
    check(t < 20, "in reasonable time", "%.1f s" % t)


MODS = [uid((9 << 40) + i) for i in range(300)]

if __name__ == "__main__":
    assert itemslots.EXT_BASE == 0x10000
    for test in (test_read, test_take, test_block_only, test_old_copy, test_refuse, test_groups, test_many):
        print("-- " + (test.__doc__ or test.__name__))
        test()
    print("test_saveparts: %d ok, %d failed" % (RESULTS.count(True), RESULTS.count(False)))
    raise SystemExit(not all(RESULTS))
