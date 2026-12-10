"""hodsense part: the Monster Compendium. Reads the list page (type 25) and the entry page (type 26), and opens an entry
by record index (or the last entry, or a list position) with the menu Driver. Reads only; never takes window focus.

  hodsense.py compendium                     the open page: list state (25) or the entry spread (26), as JSON
  hodsense.py compendium --last | --index N | --pos P   goto the list (Gear row 3), put the cursor on that entry,
                                             press A, check the entry page shows it; prints PASS/FAIL + the entry JSON
  hodsense.py compendium --selftest          offline: a simulated list/entry pair driven through all of it

Facts (RE 2026-12-09 from the recompiled exe, handlers 823F9790 [list] and 823F7978 [entry]; tags [code] = read in the
code, [guess] = inferred, none of it live-confirmed yet; a live read must check the items in `LIVE_CHECKS`):
- list page 25, data D = *(page+156): D+92 cursor (position in the list), D+96 count, D+100 top row, D+108 list
  object L, D+112 scroll bar (11 visible rows) [code]. L+0 selected position (the entry page reads it), L+16/L+20 begin/end of
  a vector of 4-byte entry pointers [code]. An entry (built by 823F7178): +0 record pointer, +4 record index (u8),
  +5 hidden byte, 1 when kills[index] == 0 [code]. A on a hidden entry only plays a buzzer [code].
- entry page = TYPE 26 (RE 2026-12-10 from the factory 82417E48; type 28 is only the page-turn animation 823FA5A8 that
  shows after A and then requests {26, dir}; 27 is the turn back to the list after B). +128 is the page's own fixed
  type, never rewritten [code]. LIVE 2026-12-09 (GTC 4): the type read 26 for 6 s with the Mist Bat entry up, 28 in an
  earlier run (the animation), and D+188 read as a heap pointer on the type-28 page (its D is another object).
  Entry D = *(page+156) (ctor 823F7340; vtable 821E8518 [code], update thunk 823F7540 [guess]): D+196 = L (the same
  list as D25+108), D+200 = the page (sanity check), D+188 left position (L+0 rounded down to even: two entries per
  spread), D+192 a right entry exists [code]. Picture holders (16 bytes): left D+120, right D+136: +4 file id (-1 =
  none), +8 load handle, +12 texture (filled on the first draw) [code]. read() trusts D only when D+200 == the page,
  D+196 is the list kept from page 25 and D+188 is in range; otherwise it falls back to the shared list (left = L+0 &
  ~1) and reports entry_ok false with the raw words. Types 27/28 read as "page turn in progress" (open_entry waits).
  The name is built from the text bank into a widget whose text storage was not found, so the name is checked by
  `read text "NAME"` counts before and after (live: 0 -> 2).
- A custom enemy's record index is 56 + (package - 1) * 10 + k: its package depends on the install, so a kit uses
  --last (custom enemies are listed after the official ones, in index order).
"""
import json
import struct

import hodsense as hs

LIST_TYPE, ENTRY_TYPE = 25, 26
TURN_TYPES = (27, 28)     # (page-turn animation pages: 28 = list -> entry, 27 = entry -> list [code RE 12-10])
LIVE_CHECKS = [
    "page 25: D+96 equals the list length; D+92/D+100 follow the cursor (top moves at visible rows 3 and 7)",
    "*(D25+108) == *(D26+196): one shared list; L+0 equals the cursor after A",
    "the last entry's index byte is the Mist Bat's record and its hidden byte is 0 after a kill",
    "page type 28 (turn animation) shows for a moment between 25 and 26; vtable at page+0 is 821E8518 on 26",
    "D26+124 != 0xFFFFFFFF, D26+128 != 0 and D26+132 != 0 (drawn) for the page that shows the bat (the picture holders)",
    "`read text \"Mist Bat\"` counts go up on the entry page",
]
MAX_ENTRIES = 1024


def _data(mem):
    s = hs_menu().screen(mem)
    return s, (s.get("data") if hs.is_ptr(s.get("data")) else None)


def hs_menu():
    import hs_menu as m
    return m


def entries(mem, lst):
    """[(position, record pointer, record index, hidden)] from the list object's vector, or None when unreadable."""
    b, e = mem.u32(lst + 16), mem.u32(lst + 20)
    if not (hs.is_ptr(b) and hs.is_ptr(e)) or e < b or (e - b) // 4 > MAX_ENTRIES:
        return None
    raw = mem.raw(b, e - b) or b""
    out = []
    for i in range(len(raw) // 4):
        p = struct.unpack_from(">I", raw, 4 * i)[0]
        if not hs.is_ptr(p):
            return None
        out.append((i, mem.u32(p), mem.u8(p + 4), bool(mem.u8(p + 5))))
    return out


def read(mem, lst=None):
    """The open page's state: {"page": 25|26, ...} or {"page": other type, "error": why}. lst = the list object kept
    from page 25 (entry page: D is trusted only if D+200 is the page and D+196 is lst; else L+0 gives the entry)."""
    s, d = _data(mem)
    t = s.get("type")
    if t in TURN_TYPES:     # (the page-turn animation: its data is another object; wait it out)
        return {"page": t, "turning": True, "error": "page turn in progress (type %s)" % t}
    if t not in (LIST_TYPE, ENTRY_TYPE) or d is None:
        return {"page": t, "error": "not on the Monster Compendium (page %s)" % t}
    if t == LIST_TYPE:
        lst = mem.u32(d + 108)
        es = entries(mem, lst) if hs.is_ptr(lst) else None
        return {"page": 25, "cursor": mem.s32(d + 92), "count": mem.s32(d + 96), "top": mem.s32(d + 100),
                "list": lst, "selected": mem.s32(lst) if hs.is_ptr(lst) else None,
                "entries": None if es is None else [dict(pos=p, rec=r, index=i, hidden=h) for p, r, i, h in es]}
    raw = dict(page=s.get("page"), page_type=t, d=d, d188=mem.u32(d + 188), d192=mem.u8(d + 192), d196=mem.u32(d + 196),
               d200=mem.u32(d + 200))
    d_ok = raw["d200"] == s.get("page") and hs.is_ptr(raw["d196"]) and (lst is None or raw["d196"] == lst)
    if d_ok:
        lst = raw["d196"]
        n_ = (mem.u32(lst + 20) - mem.u32(lst + 16)) // 4 if hs.is_ptr(mem.u32(lst + 16)) else 0
        d_ok = 0 <= mem.s32(d + 188) < max(n_, 1)      # (a half-built D with a stale left position takes the fallback)
    if not hs.is_ptr(lst or 0):
        return {"page": 26, "entry_ok": False, "raw": raw, "error": "no list object (entry-page data not settled)"}
    es = entries(mem, lst)
    if es is None:
        return {"page": 26, "entry_ok": d_ok, "raw": raw, "error": "entry list unreadable"}
    if d_ok:
        left, right = mem.s32(d + 188), bool(mem.u8(d + 192))
    else:
        left = max(0, min(mem.s32(lst), len(es) - 1)) & ~1    # (L+0 clamped, then even: what init stores [code])
        right = left + 1 < len(es)
    if not 0 <= left < len(es):
        return {"page": 26, "left": left, "entry_ok": d_ok, "raw": raw, "error": "left position outside the list"}
    sides = [(0, left)] + ([(1, left + 1)] if right and left + 1 < len(es) else [])
    shown = []
    for k, pos in sides:
        _, rec, idx, hid = es[pos]
        item = dict(side="left" if k == 0 else "right", pos=pos, rec=rec, index=idx, hidden=hid)
        if d_ok:
            fid, handle, tex = (mem.u32(d + 120 + 16 * k + o) for o in (4, 8, 12))
            item.update(picture_file=-1 if fid == 0xFFFFFFFF else fid, picture_handle=handle, picture_texture=tex,
                        picture=fid != 0xFFFFFFFF and handle != 0, picture_drawn=tex != 0)
        else:
            item.update(picture=None, picture_drawn=None)
        shown.append(item)
    return {"page": 26, "left": left, "count": len(es), "entry_ok": d_ok, "raw": raw, "shown": shown}


def pick(state, index=None, last=False, pos=None):
    """The list position wanted (None + why when it cannot be opened). state = read() on page 25."""
    es = state.get("entries")
    if not es:
        return None, "the list is empty or unreadable (%s)" % state.get("error", "no entries")
    if pos is not None:
        want = pos
    elif last:
        want = len(es) - 1
    else:
        hit = [e["pos"] for e in es if e["index"] == index]
        if not hit:
            return None, "record index %s is not in the list (%d entries)" % (index, len(es))
        want = hit[0]
    if not 0 <= want < len(es):
        return None, "position %s is outside the list (%d entries)" % (want, len(es))
    if es[want]["hidden"]:
        return None, ("entry %d (record index %d) is hidden: never defeated (kills[index] == 0), so its name and "
                      "picture are not shown and A only buzzes" % (want, es[want]["index"]))
    return want, ""


def open_entry(d, index=None, last=False, pos=None):
    """Driver d: goto the list, cursor on the entry, A, check the entry page. (ok, why, its state or None)."""
    ok, why = d.goto(LIST_TYPE)
    if not ok:
        return False, "cannot reach the Monster Compendium list: " + why, None
    d.settle()
    st = read(d.mem)
    want, why = pick(st, index, last, pos)
    if want is None:
        return False, why, st
    lst = st.get("list")
    ok, why = d.move_to(want)
    if not ok:
        return False, "cursor to position %d: %s" % (want, why), st
    ok, s, why = d.confirm("A")
    if not ok:
        return False, why, st
    d.settle()
    en = read(d.mem, lst)
    end = d.now() + 6.0     # (page 28 = the turn animation shows between 25 and the entry page 26, whose data is built a few frames after
    while d.now() < end:    # the type shows [live 12-09 GTC 4]: wait for page 26, then for trusted data)
        if en.get("entry_ok") or en.get("page") not in (LIST_TYPE, ENTRY_TYPE) + TURN_TYPES:
            break
        if en.get("page") == ENTRY_TYPE and d.now() > end - 3.0 and "error" not in en:
            break               # (28 read fine from the list but its own data stays untrusted: 3 s is enough)
        d.sleep(0.25)
        en = read(d.mem, lst)
    if en.get("page") != ENTRY_TYPE or "error" in en:
        return False, "A did not open the entry page: %s" % (en.get("error") or en), en
    idx = st["entries"][want]["index"]
    if want not in [x["pos"] for x in en["shown"]]:
        return False, "the entry page shows positions %s, not %d" % ([x["pos"] for x in en["shown"]], want), en
    sh = next(x for x in en["shown"] if x["pos"] == want)
    if sh["index"] != idx or sh["hidden"]:
        return False, "the entry page has index %s (hidden %s), wanted %s" % (sh["index"], sh["hidden"], idx), en
    en["wanted"] = dict(pos=want, index=idx, picture=sh["picture"], picture_drawn=sh["picture_drawn"],
                        entry_ok=en["entry_ok"])
    note = "" if sh["picture"] else (" (entry-page data not trusted: shown entry read from the list, picture unchecked)"
                                     if not en["entry_ok"] else " (picture holder empty)")
    return True, "entry at position %d (record index %d) is open on the entry page (26)%s" % (want, idx, note), en


# ---------------------------------------------------------------- selftest
class SimComp:
    """Pages 25/26 in a MemImage: 5 entries (record indices 0,1,56,57,136; hidden: 1 and 57). A opens page 26 (the
    entry spread) on the cursor's entry unless hidden; B on 26 goes back to 25. D/U move the cursor (wrapping)."""
    IDX, HID = (0, 1, 56, 57, 136), (0, 1, 0, 1, 0)

    def __init__(self, m):
        self.m, self.t, self.n, self.page_type = m, 0.0, 0, None
        self.garbage, self.drawn, self.transition, self.pending = False, True, 0.0, None
        self.ui, self.L = 0x50000000, 0x50400000
        m.blocks[0x50100000] = bytes(16)
        m.put(hs_menu().UI_PTR, ">I", 0x50100000)
        m.put(0x50100000, ">I", self.ui)
        m.blocks[self.ui] = bytes(1024)
        m.blocks[0x50200000] = bytes(64)
        m.put(hs_menu().MSGBOX, ">I", 0x50200000)
        m.blocks[self.L] = bytes(64)
        ev, recs = 0x50410000, 0x50420000
        m.blocks[ev], m.blocks[recs] = bytes(8 * 8), bytes(4 * 8)
        for i, (ix, h) in enumerate(zip(self.IDX, self.HID)):
            m.put(ev + 8 * i, ">I", recs + 4 * i)
            m.put(ev + 8 * i + 4, ">BB", ix, h)
        vec = 0x50430000
        m.blocks[vec] = bytes(4 * 8)
        for i in range(5):
            m.put(vec + 4 * i, ">I", ev + 8 * i)
        m.put(self.L + 16, ">II", vec, vec + 20)
        self.thunk = {25: 0x823F95A8, 26: 0x823F7540}
        self.open(25)

    def open(self, t):
        page, data, vt = 0x51000000 + t * 0x10000, 0x51008000 + t * 0x10000, 0x51004000 + t * 0x10000
        m = self.m
        if page not in m.blocks:
            m.blocks[page], m.blocks[data], m.blocks[vt] = bytes(160), bytes(1024), bytes(64)
        m.put(page, ">I", vt)
        m.put(vt + 12, ">I", self.thunk[t])
        m.put(page + 128, ">I", t)
        m.put(page + 156, ">I", data)
        m.put(self.ui + 832, ">I", 0)
        m.put(self.ui + 800, ">I", page)
        m.put(self.ui + 916, ">B", 5)
        m.put(hs_menu().PRESENCE, ">B", 3)
        self.page_type = t
        if t == 25:
            m.put(data + 96, ">i", 5)
            m.put(data + 108, ">I", self.L)
        else:
            left = hs.Mem(m).s32(self.L) & ~1
            m.put(data + 188, ">i", left)
            m.put(data + 192, ">B", 1 if left + 1 < 5 else 0)
            m.put(data + 196, ">I", self.L)
            m.put(data + 200, ">I", page)
            for k, pos in ((0, left), (1, left + 1)):
                m.put(data + 124 + 16 * k, ">III", self.IDX[pos] if pos < 5 else 0xFFFFFFFF, 0x6000 + pos if pos < 5 else 0,
                      0x7000 + pos if pos < 5 and self.drawn else 0)
            if self.garbage:      # (the live failure: D+188 holds a heap pointer, D+196/D+200 are not the list/page)
                m.put(data + 188, ">I", 0x400FE32C)
                m.put(data + 196, ">I", 0x400FE000)
                m.put(data + 200, ">I", 0)

    def press(self, btn):
        self.n += 1
        self.t += 1.0
        mem, t = hs.Mem(self.m), self.page_type
        data = 0x51008000 + t * 0x10000
        if t == 25:
            c = mem.s32(data + 92)
            if btn in ("D", "U"):
                self.m.put(data + 92, ">i", (c + (1 if btn == "D" else -1)) % 5)
            elif btn == "A" and not self.HID[c]:
                self.m.put(self.L, ">i", c)
                self.open(26)
                if self.transition:     # (live/code: page 28 = the turn animation shows first, then the entry page 26)
                    self.m.put(0x51000000 + 26 * 0x10000 + 128, ">I", 28)
                    self.pending = self.t + self.transition
        elif btn == "B":
            self.open(25)

    def sleep(self, s):
        self.t += s
        if self.pending is not None and self.t >= self.pending:
            self.m.put(0x51000000 + 26 * 0x10000 + 128, ">I", 26)
            self.pending = None

    def now(self):
        return self.t


def selftest():
    m, _ = hs.synth()
    m.blocks[hs.GAME_STATE] = bytes(0x2000)
    sim = SimComp(m)
    mem = hs.Mem(m)
    log = []
    d = hs_menu().Driver(mem, sim.press, sleep=sim.sleep, now=sim.now, log=log.append, learned={})
    st = read(mem)
    assert st["page"] == 25 and st["count"] == 5 and st["cursor"] == 0 and len(st["entries"]) == 5, st
    assert [e["index"] for e in st["entries"]] == [0, 1, 56, 57, 136] and st["entries"][1]["hidden"], st
    # --last: the last entry (index 136, shown) opens as the LEFT page of spread 4 (position 4 is even)
    ok, why, en = open_entry(d, last=True)
    assert ok and en["page"] == 26 and en["left"] == 4 and en["shown"][0]["index"] == 136, (why, en)
    assert en["shown"][0]["picture"] and len(en["shown"]) == 1 and en["wanted"]["pos"] == 4, en
    sim.open(25)
    # --index 56 (position 2, even: left page; position 3 hidden is the right page of the spread)
    ok, why, en = open_entry(d, index=56)
    assert ok and en["left"] == 2 and [x["index"] for x in en["shown"]] == [56, 57] and en["shown"][1]["hidden"], (why, en)
    sim.open(25)
    # a hidden entry and a missing index are refused with the reason, nothing pressed on the entry
    ok, why, en = open_entry(d, index=57)
    assert not ok and "hidden" in why and "never defeated" in why, why
    ok, why, en = open_entry(d, index=999)
    assert not ok and "not in the list" in why, why
    ok, why, en = open_entry(d, pos=9)
    assert not ok and "outside" in why, why
    # an odd position is the right page: position 1 is hidden; make 3 visible and open it
    m.put(0x50410000 + 8 * 3 + 5, ">B", 0)
    sim.HID = (0, 1, 0, 0, 0)
    ok, why, en = open_entry(d, index=57)
    assert ok and en["left"] == 2 and en["wanted"]["pos"] == 3 and en["shown"][1]["index"] == 57, (why, en)
    assert read(hs.Mem(m))["page"] == 26
    # the live failure: page-28 data not trusted (D+188 a pointer): the shown entry comes from the shared list
    sim.open(25)
    sim.garbage = True
    ok, why, en = open_entry(d, index=136)
    assert ok and en["entry_ok"] is False and en["shown"][0]["index"] == 136 and en["shown"][0]["picture"] is None, (why, en)
    assert "not trusted" in why and en["raw"]["d188"] == 0x400FE32C, (why, en)
    sim.garbage = False
    sim.open(25)
    ok, why, en = open_entry(d, index=136)
    assert ok and en["entry_ok"] is True and en["wanted"]["picture_drawn"] is True and en["shown"][0]["picture"], (why, en)
    sim.drawn = False
    sim.open(25)
    ok, why, en = open_entry(d, index=136)
    assert ok and en["shown"][0]["picture"] and en["wanted"]["picture_drawn"] is False, (why, en)
    sim.open(25)
    # page 28 (the turn animation) shows ~1.5 s after A: the reader waits for the entry page 26 (and its data)
    sim.transition = 1.5
    ok, why, en = open_entry(d, index=136)
    assert ok and en["page"] == 26 and en["entry_ok"] and en["shown"][0]["index"] == 136, (why, en)
    sim.transition = 99.0       # (the turn page never ends inside the 6 s wait: a clear failure, not a wrong read)
    sim.open(25)
    ok, why, en = open_entry(d, index=136)
    assert not ok and "did not open" in why and "page turn" in why, why
    sim.transition, sim.pending = 0.0, None
    sim.open(25)
    m.put(0x51000000 + 25 * 0x10000 + 128, ">I", 17)      # (any other page type is no compendium page)
    assert read(mem, None)["page"] == 17 and "error" in read(mem, None)
    sim.transition, sim.pending = 0.0, None
    sim.open(25)
    # off the compendium: a clear error, not a crash
    sim.open(25)
    m.put(0x51000000 + 25 * 0x10000 + 128, ">I", 17)
    assert "error" in read(mem)
    print("compendium: ok (%d presses; list read, --last/--index/--pos, hidden refused, odd position on the right page)" % sim.n)
    return 0
