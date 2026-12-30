"""hodlib/savedormant.py: what an OpenHoD save keeps for content that is off, read offline (T-recomp-fork-uuid-tools).
  py -3 -I tools/hodlib/test_savedormant.py"""
import os
import struct
import sys
import uuid as uuidlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import saveconvert, savedormant  # noqa: E402

FAILS = []
U = [str(uuidlib.UUID(int=i + 1)) for i in range(8)]   # item A, item B, enemy, chapter, character, ...


def b(u):
    return uuidlib.UUID(u).bytes


def check(c, what):
    print("%s %s" % ("ok  " if c else "FAIL", what))
    if not c:
        FAILS.append(what)


def ohit(entries):
    out = b""
    for u, copies, mast in entries:
        out += b(u) + bytes([copies, 0, 0, 0, len(mast)]) + b"".join(b(c) + struct.pack(">I", p) for c, p in mast)
    return out


def save(chunks):
    return bytes(saveconvert.STOCK_SIZE) + saveconvert.build_area(chunks)


chuu = saveconvert.encode_chuu([{"uuid": U[3], "high_score": [5, 6], "best_time": [1, 2], "bgm": [0, 0, 0],
                                 "bgm_flags": [0, 0, 0], "cleared": [1, 0], "music": None}])
ohen = b(U[2]) + struct.pack(">3I", 41, 1, 99) + b(U[5]) + struct.pack(">3I", 0, 1, 0)   # (the second: seen only)
oheq = b(U[4]) + struct.pack(">HH", 3, 0) + b(U[0])
s = save([(b"OHIT", 1, 1, ohit([(U[0], 2, [(U[4], 70)]), (U[1], 1, [])])), (b"OHEQ", 2, 1, oheq),
          (b"OHEN", 1, 1, ohen), (saveconvert.CHUU, 1, 1, chuu), (b"ZZZZ", 1, 0, b"x")])
k = savedormant.read_save(s)
check(k["items"][U[0]] == {"copies": 2, "mastery": [(U[4], 70)]} and k["items"][U[1]]["copies"] == 1, "items with copies and mastery")
check(k["equips"] == [(U[4], 3, U[0])], "equips (v2: slot u16)")
check(savedormant.read_equips(b(U[4]) + bytes([3, 0, 0, 0]) + b(U[0]), 1) == [(U[4], 3, U[0])], "equips (v1: slot u8)")
check(k["kills"] == {U[2]: 41}, "kills; a seen-only entry is not a kill")
check(list(k["chapters"]) == [U[3]], "chapter records by uuid")
check(k["notes"] == [], "an unknown chunk is not a problem")
stock = savedormant.read_save(bytes(saveconvert.STOCK_SIZE))
check(not stock["items"] and not stock["kills"] and stock["notes"] == [], "a stock save keeps nothing")
cut = save([(b"OHIT", 1, 1, ohit([(U[0], 2, [(U[4], 70)])])[:-3]), (b"OHEN", 1, 1, ohen)])
c = savedormant.read_save(cut)
check(not c["items"] and c["kills"] == {U[2]: 41} and len(c["notes"]) == 1 and "OHIT" in c["notes"][0],
      "a cut chunk is skipped and said, the others still read")
bad = savedormant.read_save(bytes(saveconvert.STOCK_SIZE) + b"junk-junk-junk")
check(len(bad["notes"]) == 1, "an unreadable area is a note, not an error")

g, un = savedormant.by_owner(k, {"item": {U[0]: "rod", U[1]: "rod"}, "enemy": {U[2]: "rod"}, "chapter": {}})
check(g == {"rod": {"items": 2, "copies": 3, "equipped": 1, "kills": 41, "enemies": 1, "chapters": 0}} and un == 1,
      "grouped by owner; the chapter nobody owns counts as unowned")
line = savedormant.phrase(g["rod"], "Shield Rod")
check(line == "this save keeps 2 items and 41 kills of Shield Rod while it is off", line)
check(savedormant.phrase({"items": 0, "copies": 0, "equipped": 0, "kills": 0, "enemies": 0, "chapters": 0}, "X") == "", "nothing kept: no line")
check(savedormant.phrase({"items": 1, "copies": 1, "equipped": 0, "kills": 2, "enemies": 1, "chapters": 3}, "X", False)
      == "this save keeps 1 item, 2 kills and 3 chapter records of X", "three kinds, still on")
print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
sys.exit(1 if FAILS else 0)
