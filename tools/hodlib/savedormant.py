"""What an OpenHoD save keeps for content that is not installed or is off, read offline from the file (no game, no
fork): the Mod Loader's mod list shows it per mod ("this save keeps 3 items and 41 kills of Shield Rod while it is off",
docs/research/OPENHOD_UUID_CONTENT.md §6.1). The save's own extension area (OHSV chunks, hodlib/saveconvert.py) holds
every non-official thing by UUID, so a mod that is off loses nothing and this module can say what waits for it:

  OHIT v1   items:  uuid[16], inventory byte u8 (copies owned), pad[3], mastery count u8, {character uuid[16], points u32} x n
  OHEQ v1/2 equips: v2 entry = character uuid[16], slot u16, pad[2], item uuid[16] (36 bytes); v1 entry has slot u8 + pad[3]
  OHEN v1   kills:  uuid[16], kills u32, flags u32, first_kill_time u32 (28 bytes; official enemies too)
  CHUU v1   chapters: 68-byte entries by chapter uuid (saveconvert.decode_chuu)

(layouts: the fork's src/hod/items/items_save.h, src/hod/bestiary.h, src/hod/ports/chapters.h; all big-endian). A chunk
it can't read whole is skipped and said, never guessed. A save with no area (stock, 15,104 bytes) keeps nothing.
"""
import struct
import uuid as uuidlib

from . import saveconvert

OHIT, OHEQ, OHEN = b"OHIT", b"OHEQ", b"OHEN"
OHEN_ENTRY = 28
OHEQ_V2_ENTRY, OHEQ_V1_ENTRY = 36, 36   # (v1: slot u8 + pad[3] = 4 bytes, the same size)


def _u(b):
    return str(uuidlib.UUID(bytes=bytes(b)))


def read_items(data):
    """{item uuid: {"copies": n, "mastery": [(character uuid, points)]}} of an OHIT chunk. ConvertError when it is cut."""
    out, at = {}, 0
    while at < len(data):
        if len(data) - at < 21:
            raise saveconvert.ConvertError("OHIT: an entry's head runs past the chunk")
        u, copies, n = _u(data[at:at + 16]), data[at + 16], data[at + 20]
        at += 21
        if len(data) - at < 20 * n:
            raise saveconvert.ConvertError("OHIT: a mastery list runs past the chunk")
        mastery = [(_u(data[at + 20 * i:at + 20 * i + 16]), struct.unpack(">I", data[at + 20 * i + 16:at + 20 * i + 20])[0])
                   for i in range(n)]
        at += 20 * n
        out[u] = {"copies": copies, "mastery": mastery}
    return out


def read_equips(data, version=2):
    """[(character uuid, slot, item uuid)] of an OHEQ chunk (v1 and v2 entries have the same size: v1's slot is a u8
    then 3 pad bytes, v2's a u16 then 2)."""
    if len(data) % OHEQ_V2_ENTRY:
        raise saveconvert.ConvertError("OHEQ is %d bytes, not whole %d-byte entries" % (len(data), OHEQ_V2_ENTRY))
    return [(_u(data[a:a + 16]), data[a + 16] if version == 1 else struct.unpack(">H", data[a + 16:a + 18])[0],
             _u(data[a + 20:a + 36]))
            for a in range(0, len(data), OHEQ_V2_ENTRY)]


def read_kills(data):
    """{enemy uuid: kills} of an OHEN chunk (entries with 0 kills, seen-only, left out)."""
    if len(data) % OHEN_ENTRY:
        raise saveconvert.ConvertError("OHEN is %d bytes, not whole %d-byte entries" % (len(data), OHEN_ENTRY))
    out = {}
    for a in range(0, len(data), OHEN_ENTRY):
        k = struct.unpack(">I", data[a + 16:a + 20])[0]
        if k:
            out[_u(data[a:a + 16])] = k
    return out


def read_save(save):
    """What the save's extension area keeps by UUID: {"items": {...}, "equips": [...], "kills": {...}, "chapters": {uuid:
    entry}, "notes": [text]}. A stock save, or an area it can't read: all empty, and a note for the second."""
    out = {"items": {}, "equips": [], "kills": {}, "chapters": {}, "notes": []}
    try:
        _, chunks = saveconvert.split_save(save)
    except saveconvert.ConvertError as e:
        out["notes"].append("the save's extension area can't be read (%s)" % e)
        return out
    for tag, ver, _flags, data in chunks or []:
        try:
            if tag == OHIT:
                out["items"] = read_items(data)
            elif tag == OHEQ:
                out["equips"] = read_equips(data, ver)
            elif tag == OHEN:
                out["kills"] = read_kills(data)
            elif tag == saveconvert.CHUU:
                out["chapters"] = {e["uuid"]: e for e in saveconvert.decode_chuu(data)}
        except saveconvert.ConvertError as e:
            out["notes"].append("%s skipped (%s)" % (tag.decode("latin-1"), e))
    return out


def by_owner(kept, owners):
    """The kept content grouped by the mod that owns it. owners: {"item"|"enemy"|"chapter": {uuid: owner key}} (the
    Mod Loader's, from the manifests it knows, on or off). -> {owner key: {"items": n kinds, "copies": n, "equipped": n,
    "kills": n, "enemies": n, "chapters": n}} and the count of UUIDs nobody owns (a removed mod: they stay in the save)."""
    out, unowned = {}, 0

    def row(k):
        return out.setdefault(k, {"items": 0, "copies": 0, "equipped": 0, "kills": 0, "enemies": 0, "chapters": 0})
    own_i, own_e, own_c = (owners.get(k) or {} for k in ("item", "enemy", "chapter"))
    for u, it in kept["items"].items():
        if own_i.get(u):
            r = row(own_i[u])
            r["items"] += 1
            r["copies"] += it["copies"]
        else:
            unowned += 1
    for _c, _slot, u in kept["equips"]:
        if own_i.get(u):
            row(own_i[u])["equipped"] += 1
    for u, k in kept["kills"].items():
        if own_e.get(u):
            r = row(own_e[u])
            r["enemies"] += 1
            r["kills"] += k
        else:
            unowned += 1
    for u in kept["chapters"]:
        if own_c.get(u):
            row(own_c[u])["chapters"] += 1
        else:
            unowned += 1
    return out, unowned


def phrase(r, title, off=True):
    """One mod's line: 'this save keeps 3 items and 41 kills of Shield Rod while it is off'; "" when it keeps nothing."""
    bits = []
    if r["items"]:
        bits.append("%d item%s" % (r["items"], "" if r["items"] == 1 else "s"))
    if r["kills"]:
        bits.append("%d kill%s" % (r["kills"], "" if r["kills"] == 1 else "s"))
    if r["chapters"]:
        bits.append("%d chapter record%s" % (r["chapters"], "" if r["chapters"] == 1 else "s"))
    if not bits:
        return ""
    return "this save keeps %s of %s%s" % (" and ".join([", ".join(bits[:-1]), bits[-1]] if len(bits) > 2 else bits), title,
                                            " while it is off" if off else "")
