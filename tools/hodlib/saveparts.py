"""The mods' items, characters and enemy records of an OpenHoD save, by UUID: what the save keeps of each, and taking chosen
ones out (Clear Save Data Options: hodlib/saveclear.py). Bytes in, bytes out; no file is opened here.

An OpenHoD save is the game's own block (15,104 bytes) and an extension area of chunks (saveconvert.py). A mod's things are in
the chunks by UUID; OHMT says which numbers of the block were whose when the file was written, and the game reads a byte of the
block back to that UUID when no chunk entry stands for it. So a thing taken out goes from both places:
  item       OHIT (owned, mastery), OHEQ (equipped), OHCR (a mod character's equipment and mastery), OHSK (skill sets), OHGR
             (extra slots); in the block its inventory byte and the equipped words with its number
  character  OHCR (play time, counters, equipment, mastery, color), OHEQ, OHIT's mastery of it, OHSK, OHGR, OHLK (its chosen
             look); in the block the rows of a seat 12-15 that is its, and with OHCR the old copies at the seats (what every character there has is in its own entry)
  enemy      OHEN (kills, seen, first kill's time); in the block its kill count (records below 256)
Custom palettes the player made (OHPL), the selected character (OHMT), and every chunk not named here stay byte for byte.
A chunk left with no entry stays in the file, empty: the game treats a missing one as a save from before it existed.
The layouts are the fork's (src/hod: items/items_save.h, chars/rows.h, chars/sets.h, chars/groups.h, chars/looks.h, bestiary.h,
ports/save_meta.h). A chunk is changed only if this module writes its unchanged content back to the same bytes; a newer or
damaged one makes read() refuse. take_out() reads its own result again and refuses unless exactly the chosen things are gone.
"""
import struct
import uuid as uuidlib

from . import charsave, saveconvert as sc, saveremap as sr

OHIT, OHEQ, OHEN, OHMT = sc.OHIT, sc.OHEQ, sc.OHEN, sc.OHMT
OHCR, OHSK, OHGR, OHLK = b"OHCR", b"OHSK", b"OHGR", b"OHLK"
NEWEST = {OHIT: 1, OHEQ: 2, OHEN: 1, OHMT: 1, OHCR: 1, OHSK: 2, OHGR: 2, OHLK: 1}   # (the versions whose layout is known here)
NIL = str(uuidlib.UUID(int=0))
SEATS = charsave.SEATS                 # (12-15: a mod character's place in the block before OHCR)
ROWS = 290                             # (OHCR: the fork's rows.h kRowBytes)
_official = {}


class PartsError(ValueError):
    pass


def _u(b):
    return str(uuidlib.UUID(bytes=bytes(b)))


def _b(u):
    return uuidlib.UUID(u).bytes


def seat_uuid(seat):
    """The UUID the game keeps a seat's rows under until a character takes them over (rows.cpp SeatUuid)."""
    return "5ea70012-0f0c-4c12-9e1d-%012x" % seat


def official(kind):
    """The UUIDs of the game's own (and official DLC's) items, characters or enemies: never offered, never taken out."""
    if kind not in _official:
        from . import itemslots
        if kind == "item":
            ns = [itemslots.value(k, i, "id") for k, s in itemslots.KINDS.items() for i in range(s.official)]
        elif kind == "character":
            ns = sc.OFFICIAL_CHARACTERS
        else:
            ns = [n for a, z in sc.OFFICIAL_ENEMIES for n in range(a, z + 1)]
        _official[kind] = frozenset(sc.official_uuid(kind, n) for n in ns)
    return _official[kind]


# ---------------------------------------------------------------- the chunks: bytes -> entries -> the same bytes
class _Reader:
    def __init__(self, d, tag):
        self.d, self.at, self.tag = d, 0, tag

    def take(self, n):
        if self.at + n > len(self.d):
            raise PartsError("%s ends in the middle of an entry" % self.tag.decode("latin-1"))
        self.at += n
        return bytes(self.d[self.at - n:self.at])

    def num(self, fmt):
        return struct.unpack(">" + fmt, self.take(struct.calcsize(">" + fmt)))[0]

    def uuid(self):
        return _u(self.take(16))

    def left(self):
        return len(self.d) - self.at


def _dec_ohit(d, _v):
    r, out = _Reader(d, OHIT), []
    while r.left():
        e = {"item": r.uuid(), "byte": r.num("B"), "pad": r.take(3)}
        e["mastery"] = [(r.uuid(), r.num("I")) for _ in range(r.num("B"))]
        out.append(e)
    return out


def _enc_ohit(es, _v):
    return b"".join(_b(e["item"]) + bytes([e["byte"]]) + e["pad"] + bytes([len(e["mastery"])]) + b"".join(_b(c) + struct.pack(">I", p) for c, p in e["mastery"]) for e in es)


def _dec_oheq(d, _v):
    r, out = _Reader(d, OHEQ), []
    while r.left():
        out.append({"char": r.uuid(), "slot": r.take(4), "item": r.uuid()})
    return out


def _enc_oheq(es, _v):
    return b"".join(_b(e["char"]) + e["slot"] + _b(e["item"]) for e in es)


def _dec_ohen(d, _v):
    r, out = _Reader(d, OHEN), []
    while r.left():
        out.append({"enemy": r.uuid(), "kills": r.num("I"), "rest": r.take(8)})
    return out


def _enc_ohen(es, _v):
    return b"".join(_b(e["enemy"]) + struct.pack(">I", e["kills"]) + e["rest"] for e in es)


def _dec_ohcr(d, _v):
    r, out = _Reader(d, OHCR), []
    while r.left():
        e = {"char": r.uuid(), "version": r.num("H")}
        body = r.take(r.num("I"))
        if e["version"] == 1:
            q = _Reader(body, OHCR)
            e["rows"] = q.take(ROWS)
            e["equips"] = [(q.num("B"), q.uuid()) for _ in range(q.num("B"))]
            e["mastery"] = [(q.uuid(), q.num("I")) for _ in range(q.num("H"))]
            if q.left():
                raise PartsError("OHCR: an entry has bytes left over")
        else:   # (a newer game's: its character can go whole, nothing in it can be told)
            e["raw"] = body
        out.append(e)
    return out


def _enc_ohcr(es, _v):
    out = b""
    for e in es:
        body = e["raw"] if "raw" in e else (e["rows"] + bytes([len(e["equips"])]) + b"".join(bytes([s]) + _b(i) for s, i in e["equips"]) +
                                            struct.pack(">H", len(e["mastery"])) + b"".join(_b(i) + struct.pack(">I", p) for i, p in e["mastery"]))
        out += _b(e["char"]) + struct.pack(">HI", e["version"], len(body)) + body
    return out


def _dec_ohsk(d, v):
    r, n, out = _Reader(d, OHSK), "H" if v >= 2 else "B", []
    for _ in range(r.num("H")):
        e = {"char": r.uuid(), "active": r.num(n)}
        stored, mask, e["pad"] = r.num(n), r.num("B"), r.take(3 if v >= 2 else 1)
        e["stored"] = [{"set": r.num(n), "pad": r.take(2 if v >= 2 else 3), "items": [r.uuid() for _ in range(4)]} for _ in range(stored)]
        e["dormant"] = {j: r.uuid() for j in range(8) if mask >> j & 1}
        out.append(e)
    if r.left():
        raise PartsError("OHSK has bytes left over")
    return out


def _enc_ohsk(es, v):
    n, out = ">H" if v >= 2 else ">B", struct.pack(">H", len(es))
    for e in es:
        out += _b(e["char"]) + struct.pack(n, e["active"]) + struct.pack(n, len(e["stored"])) + bytes([sum(1 << j for j in e["dormant"])]) + e["pad"]
        out += b"".join(struct.pack(n, s["set"]) + s["pad"] + b"".join(_b(i) for i in s["items"]) for s in e["stored"])
        out += b"".join(_b(e["dormant"][j]) for j in sorted(e["dormant"]))
    return out


def _dec_ohgr(d, v):
    r, out = _Reader(d, OHGR), []
    for _ in range(r.num("H")):
        e = {"char": r.uuid(), "rings": []}
        rings, e["pad"] = r.num("B"), r.take(3)
        for _ in range(rings):
            g = {"host": r.num("B"), "entries": []}
            if v >= 2:
                g["pad"], n = r.take(3), r.num("I")
            else:
                n, g["pad"] = r.num("B"), r.take(2)
            if n > r.left():
                raise PartsError("OHGR ends in the middle of an entry")
            for _ in range(n):
                what = r.num("B")
                if v >= 2:
                    ln, idx, pad = r.num("B"), r.num("H"), b""
                else:
                    idx, ln, pad = r.num("B"), r.num("B"), r.take(1)
                g["entries"].append({"what": what, "index": idx, "pad": pad, "name": r.take(ln), "item": r.uuid() if what in (1, 2) else None})
            e["rings"].append(g)
        out.append(e)
    if r.left():
        raise PartsError("OHGR has bytes left over")
    return out


def _enc_ohgr(es, v):
    out = struct.pack(">H", len(es))
    for e in es:
        out += _b(e["char"]) + bytes([len(e["rings"])]) + e["pad"]
        for g in e["rings"]:
            out += bytes([g["host"]]) + (g["pad"] + struct.pack(">I", len(g["entries"])) if v >= 2 else bytes([len(g["entries"])]) + g["pad"])
            for x in g["entries"]:
                out += bytes([x["what"]]) + (struct.pack(">BH", len(x["name"]), x["index"]) if v >= 2 else bytes([x["index"], len(x["name"])]) + x["pad"])
                out += x["name"] + (_b(x["item"]) if x["item"] else b"")
    return out


def _dec_ohlk(d, _v):
    r = _Reader(d, OHLK)
    out = [{"char": r.uuid(), "rest": r.take(17)} for _ in range(r.num("I"))]
    if r.left():
        raise PartsError("OHLK has bytes left over")
    return out


def _enc_ohlk(es, _v):
    return struct.pack(">I", len(es)) + b"".join(_b(e["char"]) + e["rest"] for e in es)


CODECS = {OHIT: (_dec_ohit, _enc_ohit), OHEQ: (_dec_oheq, _enc_oheq), OHEN: (_dec_ohen, _enc_ohen), OHCR: (_dec_ohcr, _enc_ohcr), OHSK: (_dec_ohsk, _enc_ohsk),
          OHGR: (_dec_ohgr, _enc_ohgr), OHLK: (_dec_ohlk, _enc_ohlk)}


# ---------------------------------------------------------------- reading
class Parts:
    """An OpenHoD save taken apart. .chunks: [[tag, version, flags, data, entries or None]] in file order; .numbers: OHMT's
    {("item" | "character" | "enemy", number): uuid}, or None when the save has no OHMT."""

    def __init__(self, data):
        self.stock, chunks = sc.split_save(bytes(data))
        if chunks is None:
            raise PartsError("this is not an OpenHoD save")
        self.chunks, self.numbers = [], None
        for tag, ver, flags, d in chunks:
            es = None
            if tag in NEWEST:
                if not 1 <= ver <= NEWEST[tag]:
                    raise PartsError("this save was written by a newer OpenHoD than these tools know (%s version %d): update HoD Tools" % (tag.decode("latin-1"), ver))
                if any(c[0] == tag for c in self.chunks):
                    raise PartsError("%s is in the save twice" % tag.decode("latin-1"))
            if tag == OHMT:
                words = {sc.KIND_ITEM: "item", sc.KIND_CHARACTER: "character", sc.KIND_ENEMY: "enemy", sc.KIND_CHAPTER: "chapter"}
                self.numbers = {(words[k], n): u for k, n, u in sc.decode_ohmt(d)["numbers"] if k in words}
            elif tag in CODECS:
                dec, enc = CODECS[tag]
                es = dec(d, ver)
                if enc(es, ver) != d:
                    raise PartsError("%s could not be read back unchanged" % tag.decode("latin-1"))
            self.chunks.append([tag, ver, flags, d, es])

    def of(self, tag):
        """The entries of one chunk ([] without it)."""
        return next((c[4] for c in self.chunks if c[0] == tag), [])

    def has(self, tag):
        return any(c[0] == tag for c in self.chunks)

    def numbered(self, kind):
        """[(number, uuid)] OHMT gives for the block."""
        return [(n, u) for (k, n), u in (self.numbers or {}).items() if k == kind]

    def seat_rows(self):
        """{seat: rows} of seats 12-15 in the block that the game still reads from there: only without OHCR (rows.h)."""
        if self.has(OHCR):
            return {}
        rows = {s: charsave.read_rows(self.stock, s) for s in SEATS}
        return {s: r for s, r in rows.items() if any(r)}

    def build(self):
        return bytes(self.stock) + sc.build_area([(t, v, f, CODECS[t][1](es, v) if es is not None else d) for t, v, f, d, es in self.chunks])


def _word(stock, i):
    return struct.unpack_from(">I", stock, sr.EQUIP + 4 * i)[0]


def _words():
    return range(sr.CHARS * sr.EQUIP_WORDS)


def _unnumbered(stock):
    """Whether the block holds an item or a kill count at a number that is not the game's own."""
    from . import itemslots

    def own(n):
        ki = itemslots.index_of_id(n)
        return ki is None or ki[1] < itemslots.KINDS[ki[0]].official
    return (any(stock[sr.INVENTORY + n] and not own(n) for n in range(1, sr.INVENTORY_SIZE)) or
            any(_word(stock, i) and not own(_word(stock, i)) for i in _words()) or
            any(struct.unpack_from(">I", stock, sr.KILLS + 4 * n)[0] and not sc.official_enemy(n) for n in range(sr.RECORDS)))


def read(data):
    """What the save keeps of mods -> {"items": {uuid: {"copies", "equipped", "sets", "mastery"}}, "characters": {uuid: {"what":
    [words], "seat": n or None}}, "enemies": {uuid: {"kills", "seen"}}}. The game's own things are left out. PartsError (or
    saveconvert.ConvertError) when it can't be read whole, or when it has mod things but no OHMT."""
    p = Parts(data)
    items, chars, enemies = {}, {}, {}

    def item(u):
        return items.setdefault(u, {"copies": 0, "equipped": 0, "sets": 0, "mastery": 0}) if u != NIL and u not in official("item") else None

    def char(u, what, seat=None):
        if u == NIL or u in official("character"):
            return
        c = chars.setdefault(u, {"what": [], "seat": None})
        if what not in c["what"]:
            c["what"].append(what)
        c["seat"] = c["seat"] or seat

    def add(u, key, n=1):
        i = item(u)
        if i is not None:
            i[key] += n
    in_ohit = set()
    for e in p.of(OHIT):
        in_ohit.add(e["item"])
        add(e["item"], "copies", e["byte"] >> 4)
        for c, pts in e["mastery"]:
            add(e["item"], "mastery", pts)
            char(c, "mastery")
    for e in p.of(OHEQ):
        add(e["item"], "equipped")
        char(e["char"], "equipment")
    for e in p.of(OHCR):
        seat = next((s for s in SEATS if seat_uuid(s) == e["char"]), None)
        char(e["char"], "progress", seat)
        for _s, i in e.get("equips", ()):
            add(i, "equipped")
        for i, pts in e.get("mastery", ()):
            add(i, "mastery", pts)
    for e in p.of(OHSK):
        char(e["char"], "skill sets")
        for i in [i for s in e["stored"] for i in s["items"]] + list(e["dormant"].values()):
            add(i, "sets")
    for e in p.of(OHGR):
        char(e["char"], "extra slots")
        for x in (x for g in e["rings"] for x in g["entries"]):
            if x["item"]:
                add(x["item"], "sets")
    for e in p.of(OHLK):
        char(e["char"], "chosen look")
    for e in p.of(OHEN):
        if e["enemy"] not in official("enemy"):
            enemies.setdefault(e["enemy"], {"kills": 0, "seen": True})["kills"] += e["kills"]
    # what only the block has: the bytes at OHMT's numbers no chunk entry stands for
    held = {}
    for i in _words():
        if _word(p.stock, i):
            held[_word(p.stock, i)] = held.get(_word(p.stock, i), 0) + 1
    for n, u in p.numbered("item"):
        if u not in in_ohit and n < sr.INVENTORY_SIZE and p.stock[sr.INVENTORY + n]:
            add(u, "copies", p.stock[sr.INVENTORY + n] >> 4)
        if held.get(n) and u not in items:
            add(u, "equipped", held[n])
    for n, u in p.numbered("enemy"):
        if u not in enemies and u not in official("enemy") and n < sr.RECORDS:
            k = struct.unpack_from(">I", p.stock, sr.KILLS + 4 * n)[0]
            if k:
                enemies[u] = {"kills": k, "seen": True}
    seats = {n: u for n, u in p.numbered("character")}
    for s in p.seat_rows():
        char(seats.get(s) or seat_uuid(s), "progress", s)
    order = ("progress", "equipment", "mastery", "skill sets", "extra slots", "chosen look")
    for c in chars.values():
        c["what"].sort(key=order.index)
    if p.numbers is None and (items or enemies) and _unnumbered(p.stock):   # (every mod off: the game writes no list then, and
        # the block holds nothing of a mod)
        raise PartsError("this save has no list of the numbers it was written with (an early OpenHoD): start the game once and save, then open this again")
    return {"items": items, "characters": chars, "enemies": enemies}


# ---------------------------------------------------------------- taking out
def _facts(p):
    """Everything the save says, one tuple for each, with the UUIDs of the items, characters and enemies it is about ->
    [(frozenset of (kind, uuid), the rest)], sorted. The check of take_out()."""
    out = []

    def f(names, *rest):
        out.append((frozenset(n for n in names if n[1] != NIL), rest))
    for tag, ver, flags, d, es in p.chunks:
        t = tag.decode("latin-1")
        if es is None:
            f((), t, ver, flags, d)
            continue
        f((), t, ver, flags)
        for e in es:
            c, i = ("character", e.get("char", NIL)), ("item", e.get("item", NIL))
            if tag == OHIT:
                f((i,), t, "byte", e["byte"], e["pad"])
                for m, pts in e["mastery"]:
                    f((i, ("character", m)), t, "mastery", pts)
            elif tag == OHEQ:
                f((c, i), t, e["slot"])
            elif tag == OHEN:
                f((("enemy", e["enemy"]),), t, e["kills"], e["rest"])
            elif tag == OHCR:
                f((c,), t, e["version"], e.get("rows"), e.get("raw"))
                for s, x in e.get("equips", ()):
                    f((c, ("item", x)), t, "equip", s)
                for x, pts in e.get("mastery", ()):
                    f((c, ("item", x)), t, "mastery", pts)
            elif tag == OHSK:
                f((c,), t, "active", e["active"], e["pad"])
                for s in e["stored"]:
                    for j, x in enumerate(s["items"]):
                        if x != NIL:
                            f((c, ("item", x)), t, "set", s["set"], j, s["pad"])
                for j, x in e["dormant"].items():
                    f((c, ("item", x)), t, "dormant", j)
            elif tag == OHGR:
                f((c,), t, e["pad"])
                for g in e["rings"]:
                    f((c,), t, "ring", g["host"], g["pad"])
                    for x in g["entries"]:
                        f((c, ("item", x["item"] or NIL)), t, "slot", g["host"], x["what"], x["index"], x["pad"], x["name"])
            elif tag == OHLK:
                f((c,), t, e["rest"])
    return sorted(out, key=repr)


def _stock_without(p, items, chars, enemies):
    """The block with the chosen things' bytes 0: only at the numbers OHMT gives for them, and a chosen seat's rows."""
    out = bytearray(p.stock)
    ids = {n for n, u in p.numbered("item") if u in items}
    for n in ids:
        if n < sr.INVENTORY_SIZE:
            out[sr.INVENTORY + n] = 0
    for i in _words():
        if _word(p.stock, i) in ids:
            struct.pack_into(">I", out, sr.EQUIP + 4 * i, 0)
    for n, u in p.numbered("enemy"):
        if u in enemies and n < sr.RECORDS:
            struct.pack_into(">I", out, sr.KILLS + 4 * n, 0)
    for n, u in p.numbered("character"):
        if u in chars and n in SEATS:
            charsave.write_rows(out, n, bytes(charsave.ROW_SIZE))
    # A save from before OHCR has a character's rows at its seat too, and the game leaves them there as an old copy (rows.h: with
    # OHCR it reads a seat's rows only for an entry of the seat itself). It reads them again once a save has no OHCR, as some
    # later write may leave it out (rows.cpp WriteChunk), and nothing says whose they are. So with a character taken out the
    # copies no entry stands for go; the other characters have theirs in OHCR. Not a seat OHMT names for another one: only a save
    # converted from the older version says that (saveconvert.py), and that one's newest progress may be there alone.
    left = {e["char"] for e in p.of(OHCR)} - set(chars)
    others = {n for n, u in p.numbered("character") if u not in chars}
    for s in SEATS:
        if seat_uuid(s) in chars or chars and p.has(OHCR) and seat_uuid(s) not in left and s not in others:
            charsave.write_rows(out, s, bytes(charsave.ROW_SIZE))
    return bytes(out)


def take_out(data, items=(), characters=(), enemies=()):
    """The save's bytes without these mods' items, characters and enemy records (UUIDs). Everything else stays as it is.
    PartsError, and nothing changed, for a UUID of the game's own things or when the result isn't exactly that."""
    items, chars, enemies = ({str(uuidlib.UUID(u)) for u in us} for us in (items, characters, enemies))
    for kind, us in (("item", items), ("character", chars), ("enemy", enemies)):
        own = us & official(kind) or us & {NIL}
        if own:
            raise PartsError("%s %s is the game's own" % (kind, sorted(own)[0]))
    p, before = Parts(data), Parts(data)
    for c in p.chunks:
        tag, es = c[0], c[4]
        if es is None:
            continue
        es = [e for e in es if e.get("char") not in chars]
        if tag == OHIT:
            es = [dict(e, mastery=[m for m in e["mastery"] if m[0] not in chars]) for e in es if e["item"] not in items]
        elif tag == OHEQ:
            es = [e for e in es if e["item"] not in items]
        elif tag == OHEN:
            es = [e for e in es if e["enemy"] not in enemies]
        elif tag == OHCR:
            es = [e if "raw" in e else dict(e, equips=[x for x in e["equips"] if x[1] not in items], mastery=[x for x in e["mastery"] if x[0] not in items]) for e in es]
        elif tag == OHSK:
            es = [dict(e, stored=[dict(s, items=[NIL if i in items else i for i in s["items"]]) for s in e["stored"]],
                       dormant={j: i for j, i in e["dormant"].items() if i not in items}) for e in es]
        elif tag == OHGR:
            es = [dict(e, rings=[dict(g, entries=[x for x in g["entries"] if x["item"] not in items]) for g in e["rings"]]) for e in es]
        c[4] = es
    p.stock = _stock_without(before, items, chars, enemies)
    new = p.build()
    chosen = {("item", u) for u in items} | {("character", u) for u in chars} | {("enemy", u) for u in enemies}
    after = Parts(new)
    if _facts(after) != sorted((f for f in _facts(before) if not f[0] & chosen), key=repr) or after.stock != p.stock or [c[:3] for c in after.chunks] != [c[:3] for c in before.chunks]:
        raise PartsError("the changed save did not read back as expected; nothing was changed")
    return new
