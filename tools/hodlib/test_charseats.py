"""Offline test of the character seat registry (hodlib/charseats.py, docs/research/CHARACTER_SLOTS_DESIGN.md §3, piece
S1): the seats (no pins after 0.7.1: the compiled Nathan's pin to 12 was dropped, so four characters fit; the pin
machinery under a test pin), the per-start rule (UUID order, preferred seats, a mod refused whole when no seat is
left, the same seats for the same set in any order), every host template fitting seat 12's room, refusals, the {"character": uuid, "as": ...} reference (this
start's numbers and the ones a mod was made with) and identity.json numbers.character.

  .venv/Scripts/python.exe -I tools/hodlib/test_charseats.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charseats as cs, identity as idn  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, needle=None):
    try:
        fn()
    except (cs.SeatError, idn.IdentityError) as e:
        check(needle is None or needle in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (did not raise)")


NATHAN_MOD = "bdfa65ec-5776-56e0-aff3-5faf57048e5b"
# (character uuids chosen so their UUID order is A < B < C < D < E)
A = "10000000-0000-4000-8000-000000000001"
B = "20000000-0000-4000-8000-000000000002"
C = "30000000-0000-4000-8000-000000000003"
D = "40000000-0000-4000-8000-000000000004"
E = "50000000-0000-4000-8000-000000000005"
M1, M2, M3, M4, M5 = ("a%07d-0000-4000-8000-00000000000%d" % (i, i) for i in range(1, 6))


def ch(u, name, seat=None, pin=None):
    return {"uuid": u, "name": name, "seat": seat, "pin": pin}


HOST_NATHAN = "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"   # (the host Nathan, make_hodmods "character/nathan-host")
NATHAN = (NATHAN_MOD, "nathan", [ch(HOST_NATHAN, "Nathan", 13)])   # (as nathan.hodmod: preferred seat 13, no pin)
A2 = "15000000-0000-4000-8000-000000000015"   # (between A and B in UUID order)
F = "f0000000-0000-4000-8000-00000000000f"

# ------------------------------------------------------------------ constants
check(cs.SEATS == (12, 13, 14, 15) and 16 not in cs.SEATS, "seats are 12-15; 16 is Axe Armor's")
check(cs.BASES == {12: 0x836C0000, 13: 0x85700000, 14: 0x85900000, 15: 0x85B00000}, "image bases per seat (§4)")
check(cs.BASES[15] + cs.SLOT_SIZE == 0x85D00000, "the pool ends at 0x85D00000")
check(cs.PINS == {}, "no pins after 0.7.1 (the compiled Nathan's pin to 12 dropped)")
check(cs.NATHAN == "6e55c659-a89a-5382-a312-6a40a141cc7b" and cs.BUILTIN == {cs.NATHAN},
      "the compiled Nathan's uuid kept (fixed value), for built-in mods only")
check(idn.migrate_character(NATHAN_MOD, "nathan") == cs.NATHAN, "Nathan's character uuid = v5(his mod, character/nathan)")
check(cs.free_seats() == [12, 13, 14, 15], "all four seats free")


def _fits_12():   # (a pooled seat 12 keeps 0x836C0000: every host template's clone fits its room, playermodule.SLOTS)
    from charhost import template as T
    from hodlib import playermodule as pm
    names = sorted(n[:-5] for n in os.listdir(T.TEMPLATES) if n.endswith(".json"))
    bad = []
    for n in names:
        m = T.load(n)["module"]
        num = lambda v: int(v, 0) if isinstance(v, str) else v  # noqa: E731
        try:
            pm.placement(pm.BASES[12], num(m["image_size"]), num(m["code_size"]), text_va=num(m["code_rva"]),
                         slot=pm.SLOTS[12])
        except pm.PlayerModuleError as e:
            bad.append("%s: %s" % (n, e))
    return names, bad


names, bad = _fits_12()
check(len(names) >= 12 and not bad, "every host template (%d) fits seat 12 at 0x836C0000 (%s)" % (len(names), bad))

# ------------------------------------------------------------------ parse_block
got = cs.parse_block([{"uuid": A.upper(), "name": " Julius ", "seat": 14, "package": "x"}])
check(got == [ch(A, "Julius", 14)], "an entry parses (uuid canonical, name trimmed, other keys left to the caller)")
check(cs.parse_block([{"uuid": cs.NATHAN, "name": "Nathan", "seat": 12}], builtin=True)[0]["seat"] == 12,
      "the retired Nathan's uuid parses with a preferred seat")
raises(lambda: cs.parse_block([{"uuid": cs.NATHAN, "pin": 12}], builtin=True), "his old pin is refused now", "not this")
raises(lambda: cs.parse_block([{"uuid": cs.NATHAN, "pin": 12}]), "pin refused outside built-ins", "built-in")
raises(lambda: cs.parse_block([{"uuid": A, "pin": 12}], builtin=True), "a pin PINS doesn't give is refused", "not this")
raises(lambda: cs.parse_block([{"name": "x"}]), "an entry without a uuid", "no uuid")
raises(lambda: cs.parse_block([{"uuid": "julius"}]), "a name is not a uuid", "not a UUID")
raises(lambda: cs.parse_block([{"uuid": A, "seat": 16}]), "seat 16 refused", "Axe Armor")
raises(lambda: cs.parse_block([{"uuid": A, "seat": 11}]), "seat 11 refused", "12-15")
raises(lambda: cs.parse_block([{"uuid": A, "seat": True}]), "seat True refused", "12-15")
raises(lambda: cs.parse_block([{"uuid": A}, {"uuid": A.upper()}]), "one uuid twice in a mod", "one uuid")
five = cs.parse_block([{"uuid": u} for u in (A, B, C, D, E)])
check(len(five) == 5, "five characters in one mod are read (OpenHoD takes them)")
check("5 characters" in cs.assign([(M1, "five", five)]).errors.get(idn.parse(M1), ""), "with seats, five are refused by their number")
raises(lambda: cs.parse_block([{"uuid": A}] * 257), "257 entries: a broken file", "at most 256")
raises(lambda: cs.parse_block([]), "an empty block", "list")
raises(lambda: cs.parse_block(["x"]), "an entry that isn't an object", "object")
raises(lambda: cs.parse_block([{"uuid": A, "name": 5}]), "a name that isn't text", "name")

# ------------------------------------------------------------------ the rule
s = cs.assign([NATHAN, (M1, "julius", [ch(A, "Julius")])])
check(s.numbers() == {A: 12, HOST_NATHAN: 13}, "the lowest free seat is 12 now; the host Nathan his preferred 13")
check(not s.errors and s.owner[A] == M1 and s.holder(12) == A, "owner and holder")
s = cs.assign([(M1, "julius", [ch(A, "Julius", 12)])])
check(s.at[A] == 12 and not s.notes, "a preferred 12 is given (%s)" % s.notes)

s = cs.assign([(M1, "m1", [ch(A, "Ann", 15)]), (M2, "m2", [ch(B, "Bob", 15)])])
check(s.numbers() == {A: 15, B: 12}, "UUID order decides who gets a contested preferred seat")
check("held by Ann" in s.notes[M2][0], "the note names the holder (%s)" % s.notes.get(M2))

# the same set in any mod order, on any PC: the same seats
w = [NATHAN, (M1, "m1", [ch(D, "Dan", 13)]), (M2, "m2", [ch(B, "Bob")]), (M3, "m3", [ch(C, "Cid", 14)])]
first = cs.assign(w).numbers()
check(all(cs.assign(list(p)).numbers() == first for p in (w[::-1], [w[2], w[0], w[3], w[1]])),
      "deterministic from the set: %s" % first)
check(first == {B: 12, D: 13, C: 14, HOST_NATHAN: 15}, "in UUID order: B (no preference) takes the lowest free 12, C "
      "its preferred 14, D its preferred 13, the host Nathan (last) the one left, 15 (%s)" % first)

# four characters fit (one per seat), a fifth is refused, the others keep their seats
w = [(m, m[:2], [ch(u, n)]) for m, u, n in ((M1, A, "Ann"), (M2, B, "Bob"), (M3, C, "Cid"), (M4, D, "Dan"))]
s = cs.assign(w)
check(s.numbers() == {A: 12, B: 13, C: 14, D: 15} and not s.errors, "four characters fit: seats 12-15")
s = cs.assign(w + [(M5, "m5", [ch(E, "Eve")])])
check(s.numbers() == {A: 12, B: 13, C: 14, D: 15} and list(s.errors) == [M5], "fifth character refused")
check("12-15" in s.errors[M5] and "Ann, Bob, Cid, Dan" in s.errors[M5] and "turn one off" in s.errors[M5],
      "the refusal names the seats and holders (%s)" % s.errors[M5])
check(E not in s.at and E not in s.characters, "a refused character has no seat")
s = cs.assign([NATHAN, (M1, "m1", [ch(A, "Ann")]), (M2, "m2", [ch(B, "Bob")]), (M3, "m3", [ch(C, "Cid")])])
check(s.numbers() == {A: 12, B: 13, C: 14, HOST_NATHAN: 15} and not s.errors,
      "the host Nathan and three more: all four on (A-C before him in UUID order take 12-14 first) (%s %s)" % (s.numbers(), s.errors))

# a mod is seated whole or not at all; mods go in the order of their first character's UUID
w = [(M1, "m1", [ch(A, "Ann"), ch(E, "Eve")]), (M2, "m2", [ch(B, "Bob")]), (M3, "m3", [ch(C, "Cid")]),
     (M4, "m4", [ch(D, "Dan")])]
s = cs.assign(w)
check(list(s.errors) == [M4] and s.numbers() == {A: 12, B: 13, C: 14, E: 15},
      "m1 (first character A) seated whole, m4 left out (%s %s)" % (s.numbers(), s.errors))

# a mod that doesn't fit doesn't stop a later one that does (order by first character: ma A, mx A2, mc B, mb D)
w = [(M1, "ma", [ch(A, "a1"), ch(E, "a2")]), (M2, "mb", [ch(D, "b1")]), (M3, "mc", [ch(B, "c1"), ch(C, "c2")]),
     (M4, "mx", [ch(A2, "x1")])]
s = cs.assign(w)
check(list(s.errors) == [M3] and s.numbers() == {A: 12, A2: 13, D: 14, E: 15},
      "mc refused, mb still fits after it (%s %s)" % (s.numbers(), s.errors))
check("a1, x1, b1, a2" in s.errors[M3], "the refusal names the final holders (%s)" % s.errors[M3])
check(all(cs.assign(p).numbers() == s.numbers() and set(cs.assign(p).errors) == {M3}
          for p in ([w[3], w[1], w[0], w[2]], w[::-1])), "the same in any mod order")

# one character in two mods (a copy): neither is on
s = cs.assign([(M1, "one", [ch(A, "Ann")]), (M2, "two", [ch(A, "Ann")]), (M3, "m3", [ch(B, "Bob")])])
check(set(s.errors) == {M1, M2} and s.numbers() == {B: 12} and "two" in s.errors[M1] and "one" in s.errors[M2],
      "one character in two mods: both refused, naming each other (%s)" % s.errors)

# a pin claimed without parse_block's say-so; the retired uuid (refused for added mods by the Mod Loader: BUILTIN)
s = cs.assign([(M1, "fake", [ch(A, "Ann", pin=12)])])
check(M1 in s.errors and "pin" in s.errors[M1], "a pin PINS doesn't give is refused in assign too")
s = cs.assign([(M1, "m", [ch(cs.NATHAN.upper(), "N")])])
check(s.numbers() == {cs.NATHAN: 12} and not s.errors, "assign parses character uuids; the retired uuid seats normally")
s = cs.assign([(M1, "self", [ch(M1, "Me")])])
check(M1 in s.errors, "a character with its mod's own uuid is refused")
raises(lambda: cs.assign([(M1, "a", []), (M1.upper(), "b", [])]), "one mod given twice")

# the pin machinery, kept for a future built-in pin (a test pin on 12)
saved = cs.PINS
try:
    cs.PINS = {F: 12}
    check(cs.free_seats() == [13, 14, 15], "a test pin: free seats 13-15")
    s = cs.assign([(M1, "julius", [ch(A, "Julius", 12)])])
    check(s.at[A] == 13 and "kept for" in s.notes[M1][0], "preferred 12 is not given while pinned (%s)" % s.notes)
    s = cs.assign([(M2, "pinned", [ch(F, "Pinned", None, 12)]), (M1, "m1", [ch(A, "Ann")])])
    check(s.numbers() == {F: 12, A: 13} and not s.errors, "the pinned character takes its pin")
    raises(lambda: cs.probe({"character": F, "tested": 13}, [], "x"), "a pinned character tested off its pin", "pinned")
finally:
    cs.PINS = saved

# the catalog: a uuid known as another kind
cat = idn.Catalog()
cat.see(B, "item", "Refectio")
s = cs.assign([(M1, "m1", [ch(A, "Ann")]), (M2, "m2", [ch(B, "Bob")])], known=cat)
check(list(s.errors) == [M2] and "item" in s.errors[M2] and s.numbers() == {A: 12}, "uuid copied from an item refused")

# moved()
s = cs.assign([(M1, "m1", [ch(B, "Bob")])])
check(cs.moved({cs.NATHAN: 12, B: 14, A: 13}, s) == [(B, 14, 12)], "moved lists seat changes only")

# ------------------------------------------------------------------ references
s = cs.assign([(M1, "m1", [ch(A, "Ann", 14)]), (M2, "m2", [ch(B, "Bob", 14)])])
own = [ch(B, "Bob", 14)]
v = {"params": [{"character": B, "as": "id"}, {"character": B, "as": "bit"}, {"character": B, "as": "index"},
                {"character": B, "as": "base", "plus": 0x28E8}, {"character": B}],
     "item": {"item": A, "as": "index"},
     "other": {"character": A, "name": "Ann", "tested": 15, "as": "index"}}
r = s.resolve(v, M2, own, "feature x settings")
check(r["params"] == [12, 1 << 11, 11, 0x836C0000 + 0x28E8, 12], "this start's id/bit/index/base(+plus) (%s)" % r)
check(r["item"] == {"item": A, "as": "index"}, "item references are left for itemslots")
check(r["other"] == 13, "another mod's character: its seat now (tested ignored)")
check(s.info(A) == {"uuid": A, "seat": 14, "id": 14, "bit": 0x2000, "index": 13, "base": 0x85900000}, "info")
p = cs.probe(v, own, "feature x settings")
check(p["params"] == [14, 1 << 13, 13, 0x85900000 + 0x28E8, 14] and p["other"] == 14,
      "probe: the numbers the mod was made with (own preferred, tested) (%s)" % p)
check(cs.probe({"character": C}, [ch(C, "Cid")], "x") == 12, "probe: own without a preferred seat -> first free (12)")
check(cs.ref_uuids(v, own, "x") == [B, B, B, B, B, A], "ref_uuids")
check(cs.has_refs(v) and not cs.has_refs({"item": A}) and not cs.is_ref({"character": A, "item": A}),
      "has_refs / is_ref (an item reference is not a character one)")
s2 = cs.assign([(M2, "m2", own)])
raises(lambda: s2.resolve({"character": A, "tested": 13}, M2, own, "x"), "a character that is off", "is off")
s3 = cs.assign([(m, "m", [ch(u, "c")]) for m, u in ((M1, A), (M2, B), (M3, C), (M4, D), (M5, E))])
raises(lambda: s3.resolve({"character": E}, M5, [ch(E, "c")], "x"), "own character without a seat", "can't be on")
raises(lambda: cs.probe({"character": A}, own, "x"), "another mod's character needs tested", "tested")
raises(lambda: cs.probe({"character": B, "tested": 13}, own, "x"), "own character with tested", "own character")
raises(lambda: cs.probe({"character": "julius", "tested": 13}, own, "x"), "a name is not a reference", "display")
raises(lambda: cs.probe({"character": A, "tested": 16}, own, "x"), "tested 16", "tested")
raises(lambda: cs.probe({"character": B, "as": "number"}, own, "x"), "unknown as", "as is")
raises(lambda: cs.probe({"character": B, "plus": 4}, own, "x"), "plus without base", "plus")
raises(lambda: cs.probe({"character": B, "as": "base", "plus": 0x200000}, own, "x"), "plus beyond the slot", "plus")
check(cs.probe({"character": cs.NATHAN, "tested": 12}, own, "x") == 12,
      "the retired Nathan is referenced like any other mod's character (tested)")
raises(lambda: cs.probe({"character": cs.NATHAN}, own, "x"), "... and needs tested now (no pin)", "tested")
raises(lambda: cs.value(16), "value(16)", "seat")
two = [ch(A, "a"), ch(B, "b")]
check(cs.probe([{"character": A}, {"character": B}], two, "x") == [12, 13], "probe seats a mod's own characters together")
two = [ch(A, "a", 14), ch(B, "b", 14)]
check(cs.probe([{"character": A}, {"character": B}], two, "x") ==
      [cs.assign([(M1, "m", two)]).at[u] for u in (A, B)] == [14, 12], "probe matches a start with that mod alone")
raises(lambda: cs.value(13, "number"), "value with an unknown as", "as is")
raises(lambda: cs.probe({"character": B, "As": "bit"}, own, "x"), "a mistyped key is refused, not passed over", "'As'")
check(cs.probe({"character": C}, [ch(C, "Cid", 12)], "x") == 12, "probe: own preferring 12 -> 12, as a start")

# ------------------------------------------------------------------ identity.json numbers.character
tmp = tempfile.mkdtemp()
try:
    path = os.path.join(tmp, "identity.json")
    idn.Catalog.update(path, lambda c: c.other.__setitem__("numbers", {"package": {M5: 40}, "character": {E: 15}}))
    s = cs.assign([NATHAN, (M1, "m1", [ch(A, "Ann")])])
    cs.record(path, s)
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    check(d["numbers"] == {"package": {M5: 40}, "character": {A: 12, HOST_NATHAN: 13}},
          "numbers.character = this start's seats (old entries gone), other kinds kept (%s)" % d["numbers"])
    c = idn.Catalog.load(path)
    check(c.kind(A) == "character" and c.owner(A) == M1 and c.name(A) == "Ann" and c.owner(HOST_NATHAN) == NATHAN_MOD,
          "seated characters seen in the catalog with their mod as owner")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("\n%d failed" % len(FAILS) if FAILS else "\nall ok")
sys.exit(1 if FAILS else 0)
