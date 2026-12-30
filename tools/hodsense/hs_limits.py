"""hodsense part: the game's fixed object limits, read from guest memory. Reads only.

  kit steps   {"read": "handles", "as": "h"}   {"read": "files", "as": "f"}
  hodsense.py read handles | files              (one JSON line)
  hodsense.py --selftest limits

Facts (static reading of the v0.6.0 guest image with tools/ppc.py, 2026-12-06; tags as in hodsense.py OFFSETS):
- Object handles [code]. The entity manager mgr = *(0x8291D9F0).
  - 825BE978 (the table's reset) sizes the vector at mgr+0xAC/+0xB0 to 0x1000 rows of 16 bytes. Each row is
    {+0 handle (row index | generation << 16), +4 object, +8, +0xC next free row}. It then chains rows 4095 down to
    1 onto a free list: head row pointer at mgr+0xB8, tail at mgr+0xBC. Row 0 is never free, so 4,095 handles are
    usable.
  - 825BEAE8 (take a handle) pops the head (mgr+0xB8 = head+0xC, head+0xC = 0) with no empty check. On an empty
    list it reads guest 0x0000000C.
  - 825BE380 (give a handle back) clears row+4 and row+0xC, adds 0x10000 to the handle and appends the row at the
    tail (old tail+0xC = row, mgr+0xBC = row).
  - Its 8 callers take a handle (825BEAE8) and pass it to the base object constructor 825BD588. That stores it at
    obj+4 and writes obj into its row's +4 at once, so an object is in the table from its constructor on.
  - If the list is ever emptied, the head becomes 0 while the tail still names the popped row, so a row given back
    later can't be reached from the head: the walk then reads free 0. That only happens at exhaustion.
  So: free = the rows walked from mgr+0xB8 along +0xC to 0; live = rows - 1 - free.
  OpenHoD (build stamp "entity-table-grow", T-recomp-fork-entity-rows) reserves rows of capacity (+0xB4: 16384, since the
  enemy-counts branch 65535, the end of the 16-bit row index) and
  appends rows past 4096 while a stage needs them (the reset cuts back to 4096): cap = capacity rows - 1, any row count.
- File records [code]. The file manager fm = *(0x8291D9E8). The boot setup 82221030 builds it at 0x822210EC with
  825B45E0(fm, 0x800).
  - 825B45E0 stores the count at fm+0, sizes the record vector at fm+8/+0xC to count x 0x34 bytes, sets each record's
    +0x18 (state) to 0 and +0x2C (next free index) to i + 1, sets the last record's +0x2C to -1 and fm+0x78 (the free
    head index) to 0.
  - 825B5568 (open a file) pops the head index (fm+0x78 = rec+0x2C, rec+0x2C = -1) and sets rec+0x18 = 1. With the
    head at -1 it carries on with record -1 and writes in front of the array (OBJECT_HEAP.md 12.2).
  So: free = the indices walked from fm+0x78 along +0x2C to -1; used = count - free.
  The release path was not traced. The walk counts only what the allocator would hand out next, which is the limit
  the game hits.
- Walks are bounded by the table size. A pointer or index out of range, or a cycle, gives "ok": false with the
  reason, never a guess.
"""
import struct

import hodsense as hs

ENTITY_MANAGER = hs.ENTITY_MANAGER   # 0x8291D9F0
FILE_MANAGER = 0x8291D9E8
HANDLE_ROWS = 0x1000                 # 825BE978: cmplwi 0x1000 / li 0x1000
HANDLE_CAP = HANDLE_ROWS - 1         # rows 1..4095 (li 0xFFF, from row 0xFFF0 / 16 down)
FILE_CAP = 0x800                     # 822210EC: li r4, 0x800
FILE_REC = 0x34


def handles(mem):
    """{"rows", "cap", "free", "live", "rows_in_use", "ok", "why"} or None outside a game (no manager)."""
    mgr = mem.u32(ENTITY_MANAGER)
    if not hs.is_ptr(mgr):
        return None
    t, e, c = mem.u32(mgr + 0xAC), mem.u32(mgr + 0xB0), mem.u32(mgr + 0xB4)
    cap_rows = (c - t) // 16 if hs.is_ptr(c) and c >= e and (c - t) % 16 == 0 else 0
    out = dict(rows=0, cap=max(HANDLE_CAP, min(cap_rows, 0x10000) - 1), free=None, live=None, rows_in_use=None,
               ok=False, why="")
    if not hs.is_ptr(t) or e < t or (e - t) % 16 or (e - t) // 16 > 0x10000:
        out["why"] = "table vector unreadable (0x%08X..0x%08X)" % (t, e)
        return out
    n = (e - t) // 16
    out["rows"] = n
    raw = mem.raw(t, n * 16)
    if raw is None or len(raw) < n * 16:
        out["why"] = "table rows unreadable"
        return out
    rows = [struct.unpack_from(">IIII", raw, 16 * i) for i in range(n)]
    out["rows_in_use"] = sum(1 for i, r in enumerate(rows) if i and r[1])
    at, seen, free = mem.u32(mgr + 0xB8), set(), 0
    while at:
        i, off = divmod(at - t, 16)
        if at < t or off or i >= n:
            out.update(free=free, why="free row 0x%08X is outside the table" % at)
            return out
        if i in seen:
            out.update(free=free, why="the free list loops at row %d" % i)
            return out
        seen.add(i)
        free += 1
        at = rows[i][3]
    out.update(free=free, live=n - 1 - free, ok=True)
    if n < HANDLE_ROWS:
        out["why"] = "the table has %d rows, fewer than %d" % (n, HANDLE_ROWS)
    return out


def files(mem):
    """{"count", "cap", "free", "used", "ok", "why"} or None before the boot setup made the manager."""
    fm = mem.u32(FILE_MANAGER)
    if not hs.is_ptr(fm):
        return None
    count, b, e = mem.u32(fm), mem.u32(fm + 8), mem.u32(fm + 0xC)
    out = dict(count=count, cap=FILE_CAP, free=None, used=None, ok=False, why="")
    first = (e - b) // FILE_REC   # the records made at boot; OpenHoD adds blocks elsewhere and counts them (filetable.h)
    if not 0 < count <= 0x4000000 or not hs.is_ptr(b) or (e - b) % FILE_REC or not 0 < first <= min(count, 0x10000):
        out["why"] = "record vector unreadable (count %d, 0x%08X..0x%08X)" % (count, b, e)
        return out
    raw = mem.raw(b, first * FILE_REC)
    if raw is None or len(raw) < first * FILE_REC:
        out["why"] = "records unreadable"
        return out
    at, seen, free = mem.s32(fm + 0x78), set(), 0
    while at != -1:
        if at < 0 or (at >= first and count == first):
            out.update(free=free, why="free index %d is outside the %d records" % (at, count))
            return out
        if at in seen:
            out.update(free=free, why="the free list loops at record %d" % at)
            return out
        seen.add(at)
        free += 1
        if free > count:
            out.update(free=free, why="more than the %d records are free" % count)
            return out
        if at < first:
            at = struct.unpack_from(">i", raw, at * FILE_REC + 0x2C)[0]
            continue
        # a further block's: its number is any that makes the sum come out right (32 bits)
        nxt = mem.s32((b + at * FILE_REC + 0x2C) & 0xFFFFFFFF)
        if nxt is None:
            out.update(free=free, why="free record %d is unreadable" % at)
            return out
        at = nxt
    out.update(free=free, used=count - free, ok=True)
    return out


# ----------------------------------------------------------------------------------------------------- selftest
def selftest():
    m = hs.MemImage({})
    mem = hs.Mem(m)
    assert handles(mem) is None and files(mem) is None
    mgr, table, fm, recs = 0x40000000, 0x40100000, 0x40300000, 0x40400000
    m.blocks[mgr] = bytes(0x100)
    m.blocks[table] = bytes(HANDLE_ROWS * 16)
    m.put(ENTITY_MANAGER, ">I", mgr)
    m.put(mgr + 0xAC, ">II", table, table + HANDLE_ROWS * 16)

    def row(i):
        return table + 16 * i

    # the reset (825BE978): rows 4095..1 pushed at the head, so the list runs 1, 2, .. 4095 and 4095's +0xC is 0
    for i in range(1, HANDLE_ROWS):
        m.put(row(i), ">I", i)
        m.put(row(i) + 0xC, ">I", row(i + 1) if i < HANDLE_CAP else 0)
    m.put(mgr + 0xB8, ">II", row(1), row(HANDLE_CAP))
    h = handles(mem)
    assert h["ok"] and h["free"] == 4095 and h["live"] == 0 and h["rows_in_use"] == 0, h

    def take():                     # 825BEAE8
        r = mem.u32(mgr + 0xB8)
        m.put(mgr + 0xB8, ">I", mem.u32(r + 0xC))
        m.put(r + 0xC, ">I", 0)
        return r

    def give(r):                    # 825BE380
        m.put(r + 4, ">I", 0)
        m.put(r + 0xC, ">I", 0)
        m.put(mem.u32(mgr + 0xBC) + 0xC, ">I", r)
        m.put(mgr + 0xBC, ">I", r)

    taken = [take() for _ in range(300)]
    for r in taken:
        m.put(r + 4, ">I", 0x41000000 + r - table)   # (825BD588: the object into its row)
    for r in taken[:100]:
        give(r)
    h = handles(mem)
    assert h["ok"] and h["live"] == 200 and h["free"] == 3895 and h["rows_in_use"] == 200, h
    m.put(row(4000) + 0xC, ">I", row(3999))            # a damaged list loops
    h = handles(mem)
    assert not h["ok"] and "loops" in h["why"], h

    # OpenHoD's grown table (entity-table-grow): 65535 rows reserved (the 16-bit index's end; 16384 before), 4352
    # rows now (a chunk of 256 appended), 4300 live
    big = 0x40500000
    m.blocks[big] = bytes(0xFFFF * 16)
    m.put(mgr + 0xAC, ">III", big, big + 4352 * 16, big + 0xFFFF * 16)
    for i in range(1, 4352):
        m.put(big + 16 * i, ">I", i)
        m.put(big + 16 * i + 4, ">I", 0x41000000 + i if i <= 4300 else 0)
        m.put(big + 16 * i + 0xC, ">I", big + 16 * (i + 1) if 4300 < i < 4351 else 0)
    m.put(mgr + 0xB8, ">II", big + 16 * 4301, big + 16 * 4351)
    h = handles(mem)
    assert h["ok"] and h["rows"] == 4352 and h["cap"] == 0xFFFE and h["free"] == 51 and h["live"] == 4300, h
    assert h["rows_in_use"] == 4300 and not h["why"], h

    # file records: 825B45E0 then 825B5568
    m.blocks[fm] = bytes(0x100)
    m.blocks[recs] = bytes(FILE_CAP * FILE_REC)
    m.put(FILE_MANAGER, ">I", fm)
    m.put(fm, ">I", FILE_CAP)
    m.put(fm + 8, ">II", recs, recs + FILE_CAP * FILE_REC)
    for i in range(FILE_CAP):
        m.put(recs + i * FILE_REC + 0x2C, ">i", i + 1 if i < FILE_CAP - 1 else -1)
    m.put(fm + 0x78, ">i", 0)
    f = files(mem)
    assert f["ok"] and f["free"] == FILE_CAP and f["used"] == 0, f

    def open_file():
        i = mem.s32(fm + 0x78)
        r = recs + i * FILE_REC
        m.put(fm + 0x78, ">i", mem.s32(r + 0x2C))
        m.put(r + 0x2C, ">i", -1)
        m.put(r + 0x18, ">I", 1)

    for _ in range(FILE_CAP - 2):
        open_file()
    f = files(mem)
    assert f["ok"] and f["free"] == 2 and f["used"] == FILE_CAP - 2, f
    open_file()
    open_file()
    f = files(mem)
    assert f["ok"] and f["free"] == 0 and f["used"] == FILE_CAP, f
    m.put(fm + 0x78, ">i", 5000)
    f = files(mem)
    assert not f["ok"] and "outside" in f["why"], f
    # OpenHoD: 4,096 more records in a block of their own, their numbers far above the count (the address wraps)
    k = 50000000
    at = (recs + k * FILE_REC) & 0xFFFFFFFF
    m.blocks[at] = bytes(4096 * FILE_REC)
    for i in range(4096):
        m.put(at + i * FILE_REC + 0x2C, ">i", k + i + 1 if i < 4095 else -1)
    m.put(fm, ">I", FILE_CAP + 4096)
    m.put(fm + 0x78, ">i", k + 1)
    f = files(mem)
    assert f["ok"] and f["count"] == FILE_CAP + 4096 and f["free"] == 4095 and f["used"] == FILE_CAP + 1, f
    print("limits: ok (handle free list, file-record free list, damaged lists)")
    return 0
