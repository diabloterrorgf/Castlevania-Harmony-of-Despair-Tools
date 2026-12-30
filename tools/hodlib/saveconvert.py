"""Convert a Harmony of Despair save between the stock game and OpenHoD (T-recomp-fork-save-convert).

FORK_HEAP_AND_CHAPTERS_DESIGN.md §2.5. savedata.dat is the game's save model byte for byte: 15,104 bytes. An OpenHoD
save is those bytes followed by one extension area (magic OHSV, chunks; the fork's src/hod/ports/savefile.h):

  area header (12 bytes): 'OHSV' u32, area version u16, chunk count u16, area length u32 (header included)
  chunk: tag u32, version u16, flags u16 (bit 0: required), data length u32, data      (all big-endian)

The chunk this build knows is CHUU (chapters.h): one 68-byte entry per non-official chapter, by chapter UUID:
uuid[16], high score s32[2], best time s32[2], BGM keys u32[3], BGM flags u8[3], cleared u8[2], pad[3], music
pack uuid[16]. Any other chunk is carried as raw bytes.

to-stock (OpenHoD -> stock):
  - the first 15,104 bytes become the save (stock reads them as its own);
  - every chunk is kept aside, raw, in <content root>\\hodmods\\_save_ext\\<XUID>\\chunks.bin (an older file there
    is set aside as chunks.bin.old-<stamp>), so a later to-openhod puts them back;
  - CHUU entries of chapters installed at 33-99 (by hodmods\\identity.txt "chapter N uuid" lines) also go into the
    proxy route's <content root>\\hodmods\\_chapters\\<XUID>\\chapters.json (merged: per difficulty cleared if either,
    the higher score, the lower best time), so the proxy route shows them; numbers.json names those chapters too;
  - CHUU entries of chapters the save's OHMT has at 12-32 go into the stock block at that number, and only there.
to-openhod (stock -> OpenHoD):
  - the 15,104 bytes copied unchanged;
  - the area: the chunks kept aside by an earlier to-stock, if any; then CHUU entries for
    - every non-official chapter 12-32 with a UUID in identity.txt and a record in the stock block (the fork takes
      those chapters' records from CHUU when the save has an area, so they must be there; BGM keys included), and
    - every record of the proxy route's chapters.json (33-99) whose chapter number has a UUID (BGM keys empty);
    a chapter that already has a kept entry is merged with it (cleared if either, higher score, lower time), so
    progress made on the stock route after to-stock is not lost;
  - chapters.json is then set aside (chapters.json.used-<stamp>; records of numbers with no UUID stay in it): its records are in the
    save now, and must not go into another one that takes its place (saveremap.import_save);
  - with nothing to add the save stays a stock file (the fork loads a stock save as it is).
taken over (taken_over): OpenHoD's exe started by itself on a stock save takes it over and never sees what is beside it. The next
start with the tools, "to stock", an export and an import bring chunks.bin and chapters.json into the save by UUID.
Records that can't be matched to a chapter UUID are reported and left where they are (nothing is dropped).

The numbering (OPENHOD_UUID_CONTENT.md §4.2-4.3, §4.6; T-recomp-fork-uuid-convert). The proxy route records the
numbering a stock save is in in <content root>\\hodmods\\_profiles\\<XUID>\\numbers.json (saveremap.py); an OpenHoD
save records it in its OHMT chunk ({kind u8, number u32, uuid[16]} per non-official number; the fork's save_meta.h).
  to-openhod with a numbers.json:
    - OHMT is written from it (items by global item id, chapters 12-32, enemy records, packages, proxy seats 12-15),
      so the fork's load holds every non-official stock byte by UUID before this run's numbering applies (load step
      7: inventory bytes, equipped words, kill counts, chapter records, the last chapter and selected character);
      chapters 12-32 are matched through it first (identity.txt after);
    - OHIT gets every mod item with a byte or mastery: the stock byte and the mastery the stock words hold for it (the
      fork keeps a mod item's mastery by UUID, never in a stock word, so a legacy entry would lose it);
    - OHCR gets the characters of the seats 12-15 (seat_characters): what they wear, their records and mastery;
    - the merge with kept chunks: the stock block wins where it can hold the entry (OHIT byte and the mastery of the
      characters it has; an OHEQ entry is left out where the stock block has an item in that slot; an OHEN kill count
      of a record it counts takes the larger value); the kept tail wins for the rest (dormant items, other
      characters' mastery, slots past 14, records past 255, chapters 33+, OHCR, unknown chunks);
    - numbers.json is then set aside (numbers.json.used-<stamp>): the save's OHMT holds the numbering.
  to-openhod without one: the stock bytes stay at their numbers and no OHMT is written (a kept one is left out); the
    fork then reads them at their numbers, as the proxy route does, and the report says so once.
  to-stock with OHMT: numbers.json is written from it (an older one set aside as .old-<stamp>) for the proxy route's
    remap to take over; OHIT's mastery goes into the stock words (the larger of word and entry: a word is shared by
    every kind's item at that index). Numbers numbers.json can't hold (extension ids, chapters 33+, characters off the
    seats 12-15) stay in chunks.bin and are reported.

The original is always kept as <save>.bak-<stamp> before it is replaced. A file that is not 15,104 bytes or 15,104 +
a well-formed area (magic, area version, chunk lengths summing to the area length) is refused with nothing written.
Offline only: never run this on the save of a running game.

usage:
  saveconvert.py to-stock   SAVE --content ROOT --xuid XUID [--identity FILE] [--dry-run]
  saveconvert.py to-openhod SAVE --content ROOT --xuid XUID --identity FILE [--dry-run]   (identity: required)
  saveconvert.py show       SAVE
"""
import argparse
import filecmp
import json
import os
import shutil
import struct
import sys
import time
import uuid as uuidlib

STOCK_SIZE = 15104
MAGIC = b'OHSV'
AREA_VERSION = 1
FLAG_REQUIRED = 1
CHUU = b'CHUU'
ENTRY_SIZE = 68
FIRST_MOD = 12          # chapters 1-11 are official
FIRST_PROXY = 33        # the proxy route's chapters.json holds 33-99
LAST = 99
NO_SCORE = -1
NO_TIME = 600000
NO_IDENTITY = 'no --identity file (hodmods\\identity.txt): no chapter has a UUID, chapters 12-99 are not carried'


class ConvertError(Exception):
    pass


def _lib():
    """(identity, itemslots, saveremap): hodlib's modules, whether this file runs as hodlib.saveconvert or as a script."""
    if __package__:
        from . import identity, itemslots, saveremap
    else:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from hodlib import identity, itemslots, saveremap
    return identity, itemslots, saveremap


# ---- the container ----

def parse_area(b):
    """[(tag bytes, version, flags, data)] of an area, or ConvertError."""
    if len(b) < 12:
        raise ConvertError('the extension area is shorter than its header')
    magic, ver, count, total = struct.unpack('>4sHHI', b[:12])
    if magic != MAGIC:
        raise ConvertError('no OHSV extension area after the 15,104-byte stock block')
    if ver == 0 or ver > AREA_VERSION:
        raise ConvertError('extension area version %d (this tool reads %d)' % (ver, AREA_VERSION))
    if total != len(b):
        raise ConvertError('extension area length %d, the file has %d' % (total, len(b)))
    at, chunks = 12, []
    for i in range(count):
        if len(b) - at < 12:
            raise ConvertError("chunk %d's header runs past the area" % i)
        tag, cver, flags, n = struct.unpack('>4sHHI', b[at:at + 12])
        at += 12
        if len(b) - at < n:
            raise ConvertError('chunk %s runs past the area' % tag.decode('latin-1'))
        chunks.append((tag, cver, flags, bytes(b[at:at + n])))
        at += n
    if at != len(b):
        raise ConvertError('%d bytes after the last chunk' % (len(b) - at))
    return chunks


def chunks_bytes(chunks):
    return b''.join(struct.pack('>4sHHI', t, v, f, len(d)) + d for t, v, f, d in chunks)


def build_area(chunks):
    body = chunks_bytes(chunks)
    return struct.pack('>4sHHI', MAGIC, AREA_VERSION, len(chunks), 12 + len(body)) + body


def parse_chunk_list(b):
    """The raw chunk sequence of chunks.bin (no area header)."""
    at, chunks = 0, []
    while at < len(b):
        if len(b) - at < 12:
            raise ConvertError('chunks.bin: a chunk header runs past the end')
        tag, v, f, n = struct.unpack('>4sHHI', b[at:at + 12])
        at += 12
        if len(b) - at < n:
            raise ConvertError('chunks.bin: chunk %s runs past the end' % tag.decode('latin-1'))
        chunks.append((tag, v, f, bytes(b[at:at + n])))
        at += n
    return chunks


def split_save(b):
    """(stock bytes, chunks or None for a stock save)."""
    if len(b) < STOCK_SIZE:
        raise ConvertError('%d bytes: a save is 15,104 bytes, or more with an OpenHoD extension area' % len(b))
    if len(b) == STOCK_SIZE:
        return bytes(b), None
    return bytes(b[:STOCK_SIZE]), parse_area(bytes(b[STOCK_SIZE:]))


# ---- CHUU ----

def decode_chuu(data):
    if len(data) % ENTRY_SIZE:
        raise ConvertError('CHUU is %d bytes, not whole %d-byte entries' % (len(data), ENTRY_SIZE))
    out = []
    for at in range(0, len(data), ENTRY_SIZE):
        e = data[at:at + ENTRY_SIZE]
        hs = struct.unpack('>2i', e[16:24])
        bt = struct.unpack('>2i', e[24:32])
        bgm = struct.unpack('>3I', e[32:44])
        out.append({'uuid': str(uuidlib.UUID(bytes=e[:16])), 'high_score': list(hs), 'best_time': list(bt),
                    'bgm': list(bgm), 'bgm_flags': list(e[44:47]), 'cleared': [e[47], e[48]],
                    'music': str(uuidlib.UUID(bytes=e[52:68]))})
    return out


def encode_chuu(entries):
    out = b''
    for r in entries:
        music = uuidlib.UUID(r['music']) if r.get('music') else uuidlib.UUID(int=0)
        out += (uuidlib.UUID(r['uuid']).bytes + struct.pack('>2i', *r['high_score']) +
                struct.pack('>2i', *r['best_time']) + struct.pack('>3I', *r['bgm']) + bytes(r['bgm_flags']) +
                bytes(r['cleared']) + b'\0\0\0' + music.bytes)
    return out


def is_openhod(b):
    """Whether these save bytes are an OpenHoD save (the stock block plus a readable OHSV area)."""
    if len(b) <= STOCK_SIZE:
        return False
    try:
        parse_area(bytes(b[STOCK_SIZE:]))
    except ConvertError:
        return False
    return True


def chuu_reset(b, uuids, cleared=False):
    """An OpenHoD save's bytes with the CHUU entries of these chapter UUIDs reset as a stock save's records are (Clear
    Save Data's score reset: high scores -1, best times 600000, BGM keys and flags 0 and the music pack nil; with
    `cleared` also the cleared flags) -> (new bytes, [uuids reset]). Every other byte, the area's header and every
    other chunk included, is kept as it is (the entries change in place). Raises ConvertError for a save that isn't an
    OpenHoD one or a CHUU that can't be read."""
    out = bytearray(b)
    want = {str(uuidlib.UUID(u)) for u in uuids}
    chunks = split_save(bytes(b))[1]
    if chunks is None:
        raise ConvertError('a stock save has no CHUU')
    at, done = STOCK_SIZE + 12, []
    for tag, _v, _f, data in chunks:
        start, at = at + 12, at + 12 + len(data)
        if tag != CHUU:
            continue
        if len(data) % ENTRY_SIZE:
            raise ConvertError('CHUU is %d bytes, not whole %d-byte entries' % (len(data), ENTRY_SIZE))
        for e in range(start, start + len(data), ENTRY_SIZE):
            u = str(uuidlib.UUID(bytes=bytes(out[e:e + 16])))
            if u not in want:
                continue
            struct.pack_into('>2i2i3I3B', out, e + 16, NO_SCORE, NO_SCORE, NO_TIME, NO_TIME, 0, 0, 0, 0, 0, 0)
            if cleared:
                out[e + 47:e + 49] = b'\0\0'
            out[e + 52:e + 68] = bytes(16)
            done.append(u)
    return bytes(out), done


def _kept_without(chunks, items, characters, enemies):
    """The chunks without these items (as saveparts.take_out), these characters' progress, equipment and mastery (their skill sets, extra
    slots and look stay: the page of an old save doesn't name them) and these enemies' kills. PartsError for a chunk of a newer game's."""
    saveparts = _char_libs()[1]
    b = bytes(STOCK_SIZE) + build_area(chunks)
    p = saveparts.Parts(saveparts.take_out(b, items=items - saveparts.official('item')))
    for c in p.chunks:
        if c[0] in (OHCR, OHEQ):
            c[4] = [e for e in c[4] if e['char'] not in characters]
        elif c[0] == OHIT:
            c[4] = [dict(e, mastery=[m for m in e['mastery'] if m[0] not in characters]) for e in c[4]]
        elif c[0] == OHEN:   # (that it was seen stays; the last four bytes are when it was first killed)
            c[4] = [dict(e, kills=0, rest=e['rest'][:4] + bytes(4)) if e['enemy'] in enemies else e for e in c[4]]
    return split_save(p.build())[1]


def kept_cleared(content, xuid, levels, music=(), items=(), characters=(), enemies=()):
    """For what is cleared in a save that "to stock" made: what it kept aside (chunks.bin) has it too, and the next conversion takes the
    better score, the larger count and the characters it has, so it would be back (B-tools-cleared-score-comes-back,
    B-tools-cleared-others-come-back). levels: {level uuid: whether its cleared marks go too}, music: the levels whose music choice alone
    goes; items, characters, enemies: UUIDs (_kept_without). -> (path, its bytes, its new bytes), or None when there is nothing to change
    (also for a file that can't be read as one: no conversion reads it either). Nothing is written. Raises OSError."""
    path = paths(content, xuid)[0]
    if not (levels or music or items or characters or enemies) or not os.path.isfile(path):
        return None
    with open(path, 'rb') as f:
        raw = f.read()
    try:
        chunks = parse_chunk_list(raw)
        check_chunks(chunks)
    except (ConvertError, ValueError, struct.error):
        return None
    if items or characters or enemies:
        try:
            chunks = _kept_without(chunks, set(items), set(characters), set(enemies))
        except (ValueError, ConvertError):   # (a chunk of a newer game's: only the levels then)
            pass
    for i, (tag, ver, flags, data) in enumerate(chunks):
        if tag != CHUU:
            continue
        entries = decode_chuu(data)
        if not any(e['uuid'] in levels or e['uuid'] in music for e in entries):
            continue
        for e in entries:
            if e['uuid'] in levels:
                e.update(high_score=[NO_SCORE] * 2, best_time=[NO_TIME] * 2)
                if levels[e['uuid']]:
                    e['cleared'] = [0, 0]
            if e['uuid'] in levels or e['uuid'] in music:
                e.update(bgm=[0, 0, 0], bgm_flags=[0, 0, 0], music=None)
        chunks[i] = (tag, ver, flags, encode_chuu(entries))
    new = chunks_bytes(chunks)
    return (path, raw, new) if new != raw else None


def write_kept(path, data):
    """chunks.bin with other bytes and its own time (which characters' files are older is told by it: charsave.kept_rows)."""
    at, tmp = os.path.getmtime(path), path + '.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.utime(tmp, (at, at))   # (before it takes its place: with the time of now, characters played since would count as older)
        _io().replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def with_items(b, items, copies=1):
    """A save's bytes with `copies` (1-9) of each mod item (by UUID) owned, as an OpenHoD save: OHIT holds the inventory
    byte by item UUID (bits 0 seen, 1 owned, the high nibble the copies), so it serves stock-range and extension ids
    alike, whatever number the item has at the next start. An item the save has keeps its mastery and the larger
    count; every other byte and chunk is kept; a stock save gets an area with OHIT alone. For test copies (Game-sense
    setup.save_items, the sandbox agent's save_items), never a player's save. Raises ConvertError for a save or OHIT
    that can't be read."""
    if not 1 <= copies <= 9:
        raise ConvertError('copies is 1-9, not %r' % (copies,))
    stock, chunks = split_save(bytes(b))
    chunks = list(chunks or [])
    at = next((i for i, c in enumerate(chunks) if c[0] == OHIT), None)
    entries = decode_ohit(chunks[at][3]) if at is not None else []
    want = list(dict.fromkeys(str(uuidlib.UUID(u)) for u in items))
    for e in entries:
        if e['uuid'] in want:
            want.remove(e['uuid'])
            byte = (max(e['byte'] >> 4, copies) << 4) | (e['byte'] & 0x0F) | 3
            e['raw'] = e['raw'][:16] + bytes([byte]) + e['raw'][17:]
    data = b''.join(e['raw'] for e in entries) + b''.join(encode_ohit_entry(u, (copies << 4) | 3, []) for u in want)
    if not data:
        return bytes(b)
    if at is None:
        chunks.append((OHIT, OHIT_VERSION, FLAG_REQUIRED, data))
    else:
        chunks[at] = chunks[at][:3] + (data,)
    return stock + build_area(chunks)


# ---- the chapter numbering (hodmods\identity.txt: "kind number uuid name") ----

def read_identity(path):
    """{chapter number: uuid str} of the identity file's chapter lines ({} without one)."""
    out = {}
    if not path:
        return out
    if not os.path.isfile(path):
        raise ConvertError('%s: no such identity file' % path)
    with open(path, encoding='utf-8-sig') as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            p = s.split(None, 3)
            if len(p) < 3 or p[0] != 'chapter' or not p[1].isdigit():
                continue
            try:
                u = str(uuidlib.UUID(p[2]))
            except ValueError:
                continue
            n = int(p[1])
            if FIRST_MOD <= n and n not in out:
                out[n] = u
    return out


# ---- the proxy route's chapters.json ----

def read_chapters_json(path):
    if not os.path.isfile(path):
        return {}
    with open(path, encoding='utf-8') as f:
        return parse_chapters_json(f.read(), path)


def levels_beside(path, notes, dry=False):
    """read_chapters_json for a file of the player's own: one that can't be read is set aside with a note, never a reason to refuse
    every start."""
    try:
        return read_chapters_json(path)
    except (ConvertError, ValueError, TypeError, AttributeError) as e:
        if not dry:
            _lib()[2]._move_aside(path, aside_name(path, 'damaged'))
        notes.append('the records of levels above 32 could not be read and were set aside (%s)' % e)
        return {}


def parse_chapters_json(text, path='chapters.json'):
    j = json.loads(text)
    if not isinstance(j, dict) or j.get('format') != 1 or not isinstance(j.get('chapters'), dict):
        raise ConvertError('%s: not a chapters.json (format 1) this tool reads' % path)
    out = {}
    for k, v in j['chapters'].items():
        if not k.isdigit() or not FIRST_PROXY <= int(k) <= LAST:
            raise ConvertError('%s: chapter %r' % (path, k))
        rec = {'cleared': [0, 0], 'high_score': [NO_SCORE, NO_SCORE], 'best_time': [NO_TIME, NO_TIME]}
        for d, name in enumerate(('normal', 'hard')):
            x = v.get(name, {})
            rec['cleared'][d] = 1 if x.get('cleared') else 0
            rec['high_score'][d] = int(x.get('high_score', NO_SCORE))
            rec['best_time'][d] = int(x.get('best_time', NO_TIME))
            if not all(-1 << 31 <= v < 1 << 31 for v in (rec['high_score'][d], rec['best_time'][d])):
                raise ConvertError('%s: chapter %s has a number the game can\'t hold' % (path, k))
        out[int(k)] = rec
    return out


def merge_record(a, b):
    """The better record per field and difficulty (cleared if either, higher score, lower time)."""
    out = {'cleared': [0, 0], 'high_score': [0, 0], 'best_time': [0, 0]}
    for d in range(2):
        out['cleared'][d] = 1 if (a['cleared'][d] or b['cleared'][d]) else 0
        out['high_score'][d] = max(a['high_score'][d], b['high_score'][d])
        out['best_time'][d] = min(a['best_time'][d], b['best_time'][d])
    return out


def chapter_uuids(identity, numbers=None):
    """{chapter number: uuid}: whose the records at a chapter number of a stock save are. The save's own numbering first
    (numbers.json); a level it names is nowhere else, whatever number the level has now (identity: read_identity)."""
    recorded = {n: u for u, n in ((numbers or {}).get('chapter') or {}).items()}
    named = set(recorded.values())
    return {**{n: u for n, u in identity.items() if u not in named}, **recorded}


def is_default(r):
    return (not any(r['cleared']) and r['high_score'] == [NO_SCORE, NO_SCORE]
            and r['best_time'] == [NO_TIME, NO_TIME])


# the save model's per-chapter arrays (savedata.dat is the model byte for byte; chapters.h kHiScore etc.)
OFF_HISCORE, OFF_BEST, OFF_BGM, OFF_BGM_FLAGS, OFF_CLEARED = 13020, 13276, 13520, 13913, 14012


def stock_record(stock, c):
    """(record, (bgm, bgm_flags)) of chapter c (1-32) in the stock block, as chapters.cpp GetLocked reads it."""
    r = {'cleared': [0, 0], 'high_score': [0, 0], 'best_time': [0, 0]}
    for d in range(2):
        r['high_score'][d] = struct.unpack_from('>i', stock, OFF_HISCORE + (c - 1) * 8 + d * 4)[0]
        r['best_time'][d] = struct.unpack_from('>i', stock, OFF_BEST + (c - 1) * 8 + d * 4)[0]
        r['cleared'][d] = stock[OFF_CLEARED + (c - 1) * 2 + d]
    bgm = list(struct.unpack_from('>3I', stock, OFF_BGM + c * 12))
    flags = list(stock[OFF_BGM_FLAGS + c * 3:OFF_BGM_FLAGS + c * 3 + 3])
    return r, (bgm, flags)


def has_nameless(path):
    """Whether a chapters.json holds only what a conversion left there for want of a name (to_openhod: "nameless")."""
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f).get('nameless') is True
    except (OSError, ValueError, AttributeError):
        return False


def chapters_json_text(xuid, recs, nameless=False):
    body = {}
    for n in sorted(recs):
        r = recs[n]
        if not (any(r['cleared']) or r['high_score'] != [NO_SCORE, NO_SCORE] or r['best_time'] != [NO_TIME, NO_TIME]):
            continue
        body[str(n)] = {name: {'cleared': bool(r['cleared'][d]), 'high_score': r['high_score'][d],
                               'best_time': r['best_time'][d]} for d, name in enumerate(('normal', 'hard'))}
    return json.dumps({'format': 1, 'xuid': xuid, 'chapters': body, **({'nameless': True} if nameless else {})}, indent=2) + '\n'


# ---- the save's numbering: OHMT, OHIT, OHEQ, OHEN (OPENHOD_UUID_CONTENT.md §4.2-4.3, §4.6; T-recomp-fork-uuid-convert)

OHRN = b'OHRN'                         # (empty: the game read the old save by the record beside it, whatever its own numbers are)
OHMT, OHIT, OHEQ, OHEN, OHCR = b'OHMT', b'OHIT', b'OHEQ', b'OHEN', b'OHCR'
OHMT_VERSION, OHIT_VERSION = 1, 1
KIND_ENEMY, KIND_ITEM, KIND_CHAPTER, KIND_CHARACTER, KIND_PACKAGE, KIND_CLONE = range(6)   # ids::Kind
KIND_WORDS = ('enemy', 'item', 'chapter', 'character', 'package', 'cloneclass')            # ids::KindWord
STAMP = 'HoD Tools saveconvert'
# (fork src/hod/ids/official.inc)
OFFICIAL_ENEMIES = ((0, 52), (56, 57), (66, 69), (76, 79), (86, 108), (116, 126))
OFFICIAL_CHARACTERS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16)
ROW_PLAY_TIME = 60                   # (its play time in seconds: u32)
ROW_MASTERY = 88                     # (the mastery words in a character's 290 row bytes: rows.h kMasteryAt)
HOST_ROWS_MOST = 8                   # (the most rows after its weapon a host character's own table is taken to have)
OWNED_ONE = 0x13                     # (an inventory byte: one copy, owned)
BARE_HAND = 172                      # ("Bare Knuckles": the game puts it in an empty hand, slots 0 and 1)
PROXY_SEATS = range(12, 16)          # the proxy route's character seats (charsave.py: numbers.json "character")
STOCK_CHAPTERS = 32                  # the proxy route's numbers.json "chapter": 1-32
# the save model (savedata.dat byte for byte; saveremap's offsets)
OFF_EQUIP, EQUIP_ROW, EQUIP_SLOTS = 0x28, 60, 15
OFF_INVENTORY, INVENTORY_SIZE = 0x3E8, 8331
OFF_MASTERY, MASTERY_ROW, MASTERY_SLOTS = 0x2638, 200, 50
OFF_SELECTED, OFF_LAST_CHAPTER = 0x32C8, 0x36FC
OFF_KILLS, KILL_SLOTS = 0x3700, 256
OHIT_HEAD, MASTERY_ENTRY, OHEN_ENTRY = 21, 20, 28
WARNING = 'warning: '                 # (before a report line the player should see)
NO_NUMBERS = ('no numbers.json for this save (hodmods\\_profiles\\<XUID>): mod items, equipment, kills and chapter '
              'records in the stock block could not be matched to their UUIDs; they stay at their numbers (a later '
              'conversion with a numbers.json matches them)')


def _u(b):
    return str(uuidlib.UUID(bytes=bytes(b)))


def _ub(u):
    return uuidlib.UUID(u).bytes if u else bytes(16)


def official_enemy(n):
    return any(a <= n <= b for a, b in OFFICIAL_ENEMIES)


def official_uuid(kind_word, n):
    return _lib()[0].official(kind_word, n)


def encode_ohmt(m):
    stamp = m.get('stamp', STAMP).encode('utf-8')[:255]
    out = struct.pack('>H', len(stamp)) + stamp + _ub(m.get('last_chapter')) + _ub(m.get('selected_character'))
    out += struct.pack('>QI', m.get('table_hash', 0), len(m['numbers']))
    for k, n, u in m['numbers']:
        out += struct.pack('>BI', k, n) + _ub(u)
    return out


def decode_ohmt(d):
    """{stamp, last_chapter, selected_character (uuid str or None), table_hash, numbers [(kind, number, uuid)]}; the
    fork's Decode rules (a (kind, number) twice keeps the first). ConvertError when malformed."""
    if len(d) < 2:
        raise ConvertError('OHMT is shorter than its stamp length')
    n = struct.unpack_from('>H', d)[0]
    at = 2 + n
    if len(d) < at + 44:
        raise ConvertError('OHMT is shorter than its fixed fields')
    nil = lambda b: None if not any(b) else _u(b)  # noqa: E731
    m = {'stamp': d[2:at].decode('utf-8', 'replace'), 'last_chapter': nil(d[at:at + 16]),
         'selected_character': nil(d[at + 16:at + 32])}
    m['table_hash'], count = struct.unpack_from('>QI', d, at + 32)
    at += 44
    if len(d) - at != count * 21:
        raise ConvertError('OHMT: %d number(s) do not fill its %d bytes' % (count, len(d) - at))
    seen, nums = set(), []
    for i in range(count):
        k, num = struct.unpack_from('>BI', d, at + i * 21)
        if k >= len(KIND_WORDS):
            raise ConvertError('OHMT: a number of an unknown kind %d' % k)
        if (k, num) not in seen:
            seen.add((k, num))
            nums.append((k, num, _u(d[at + i * 21 + 5:at + i * 21 + 21])))
    m['numbers'] = nums
    return m


def decode_ohit(d):
    """[{uuid, byte, mastery [(character uuid, points)], raw}] (ConvertError when an entry runs past the chunk)."""
    out, at = [], 0
    while at < len(d):
        if len(d) - at < OHIT_HEAD:
            raise ConvertError('OHIT: an entry runs past the chunk')
        cnt = d[at + 20]
        end = at + OHIT_HEAD + cnt * MASTERY_ENTRY
        if end > len(d):
            raise ConvertError('OHIT: an entry runs past the chunk')
        mas = [(_u(d[p:p + 16]), struct.unpack_from('>I', d, p + 16)[0])
               for p in range(at + OHIT_HEAD, end, MASTERY_ENTRY)]
        out.append({'uuid': _u(d[at:at + 16]), 'byte': d[at + 16], 'mastery': mas, 'raw': bytes(d[at:end])})
        at = end
    return out


def encode_ohit_entry(u, byte, mastery):
    mastery = mastery[:255]
    return (_ub(u) + bytes([byte & 0xFF, 0, 0, 0, len(mastery)]) +
            b''.join(_ub(c) + struct.pack('>I', p) for c, p in mastery))


def decode_oheq(d, version):
    """[(character uuid, slot, item uuid, raw)] of OHEQ v1 (slot u8, pad[3]) or v2 (slot u16, pad[2])."""
    if len(d) % 36:
        raise ConvertError('OHEQ is %d bytes, not whole 36-byte entries' % len(d))
    out = []
    for at in range(0, len(d), 36):
        slot = d[at + 16] if version == 1 else struct.unpack_from('>H', d, at + 16)[0]
        out.append((_u(d[at:at + 16]), slot, _u(d[at + 20:at + 36]), bytes(d[at:at + 36])))
    return out


def numbers_to_ohmt(numbers):
    """The proxy route's numbering of a stock block ({kind: {uuid: number}}: numbers.json) -> OHMT numbers [(kind,
    number, uuid)]: items by their global item id (stock range only), chapters 12-32, packages and enemy records that are
    not official, characters on the proxy seats 12-15. A (kind, number) twice keeps the first."""
    identity, itemslots, _ = _lib()
    out, seen = [], set()

    def add(k, n, u):
        if (k, n) not in seen:
            seen.add((k, n))
            out.append((k, n, identity.parse(u)))
    for kind in sorted(numbers):
        for u, n in sorted(numbers[kind].items(), key=lambda e: (e[1], e[0])):
            if kind in itemslots.KINDS:
                k = itemslots.KINDS[kind]
                if k.official <= n < itemslots.stock_range(kind):
                    add(KIND_ITEM, itemslots.value(kind, n, 'id'), u)
            elif kind == 'chapter' and FIRST_MOD <= n <= STOCK_CHAPTERS:
                add(KIND_CHAPTER, n, u)
            elif kind == 'enemy_record' and not official_enemy(n):
                add(KIND_ENEMY, n, u)
            elif kind == 'package' and n >= 1:
                add(KIND_PACKAGE, n, u)
            elif kind == 'character' and n in PROXY_SEATS:
                add(KIND_CHARACTER, n, u)
    return out


def ohmt_to_numbers(nums):
    """OHMT numbers -> (the proxy route's numbering {kind: {uuid: number}} the stock block is in, [what has no place
    there]). Items past the stock range (extension ids), chapters past 32, characters off the seats 12-15 and clone
    classes have no place in numbers.json; each UUID and each (kind, number) is kept once."""
    identity, itemslots, _ = _lib()
    out, left = {}, []
    for k, n, u in nums:
        kind, num = None, n
        if not identity.is_uuid(u) or u == str(uuidlib.UUID(int=0)):
            left.append('%s %d (no usable UUID)' % (KIND_WORDS[k], n))
            continue
        if k == KIND_ITEM and n < itemslots.EXT_BASE and n < INVENTORY_SIZE:
            ki = itemslots.index_of_id(n)
            if ki and ki[1] >= itemslots.KINDS[ki[0]].official:   # (an official item is never renumbered)
                kind, num = ki
        elif k == KIND_CHAPTER and FIRST_MOD <= n <= STOCK_CHAPTERS:
            kind = 'chapter'
        elif k == KIND_ENEMY:
            kind = 'enemy_record'
        elif k == KIND_PACKAGE:
            kind = 'package'
        elif k == KIND_CHARACTER and n in PROXY_SEATS:
            kind = 'character'
        if kind is None:
            left.append('%s %d' % (KIND_WORDS[k], n))
            continue
        d = out.setdefault(kind, {})
        if u in d or num in d.values():
            continue
        d[u] = num
    return out, left


def character_ids(nums):
    """{character uuid: character id 1-16}: the official characters and OHMT's / numbers.json's characters."""
    out = {official_uuid('character', c): c for c in OFFICIAL_CHARACTERS}
    for k, n, u in nums:
        if k == KIND_CHARACTER and 1 <= n <= 16:
            out.setdefault(u, n)
    return out


def without_ext_words(stock):
    """The block with the worn slots emptied that hold an extension number (items past the game's own places): the old game has no
    such item, and nothing beside a stock save says whose the number was. OHEQ and OHCR have them."""
    _, itemslots, _ = _lib()
    out = bytearray(stock)
    for at in range(OFF_EQUIP, OFF_EQUIP + 16 * EQUIP_ROW, 4):
        w = struct.unpack_from('>I', out, at)[0]
        if w >= itemslots.EXT_BASE and itemslots.index_of_id(w):
            struct.pack_into('>I', out, at, 0)
    return bytes(out)


def _mastery_word(stock, c, idx):
    return struct.unpack_from('>I', stock, OFF_MASTERY + (c - 1) * MASTERY_ROW + idx * 4)[0]


def item_mastery_from_stock(stock, item_id, users, char_uuid):
    """[(character uuid, points)] of a mod item's mastery in the stock words: its kind's users (saveremap.mastery_users)
    with a non-zero word at the item's index (below 50, mastery kinds only)."""
    _, itemslots, saveremap = _lib()
    ki = itemslots.index_of_id(item_id)
    if not ki or ki[0] not in saveremap.MASTERY_KINDS or ki[1] >= MASTERY_SLOTS:
        return []
    out = []
    for c in sorted(users.get(ki[0], ())):
        w = _mastery_word(stock, c, ki[1])
        if w and c in char_uuid:
            out.append((char_uuid[c], w))
    return out


# The mastery kind each of the game's own characters uses (the masks of the game's item tables: no two kinds have a character in common)
MASTERY_KIND_OF = {**{c: 'subweapon' for c in (3, 4, 5, 10, 11)}, 6: 'glyph', 8: 'spirit', 9: 'beast'}


def without_read_words(stock, nums, users):
    """The block without the mastery words of mods' items that item_mastery_from_stock reads for the game's own characters (users: as
    there): they are in OHIT by UUID then. Left where they are, "to stock" would find them later at a number that another item has by then
    (B-tools-to-stock-stale-mastery-word). A word that can be an item's of the game's own stays."""
    _, itemslots, _ = _lib()
    out, chars = bytearray(stock), {c: c for c in OFFICIAL_CHARACTERS}
    for k, n, _u in nums:
        ki = itemslots.index_of_id(n) if k == KIND_ITEM else None
        for c, _points in item_mastery_from_stock(stock, n, users, chars) if ki else ():
            if ki[1] >= max(itemslots.KINDS[kind].official for kind in (ki[0], MASTERY_KIND_OF.get(c, ki[0]))):
                struct.pack_into('>I', out, OFF_MASTERY + (c - 1) * MASTERY_ROW + 4 * ki[1], 0)
    return bytes(out)


def _char_libs():
    if __package__:
        from . import charsave, saveparts
    else:
        from hodlib import charsave, saveparts
    return charsave, saveparts


def _row_entry(u, rows, item):
    """The OHCR entry of a character from its 290 row bytes (rows.h): a mod item's equipped word and mastery by its UUID. item:
    {item id: uuid} in the numbers of the rows. Mastery is read for the kinds the character wears an item of (as
    saveremap.mastery_users: a word of the row is shared by the kinds)."""
    _, itemslots, saveremap = _lib()
    rows, equips, kinds = bytearray(rows), [], set()
    for s in range(EQUIP_SLOTS):
        w = struct.unpack_from('>I', rows, s * 4)[0]
        ki = itemslots.index_of_id(w) if w else None
        if ki:
            kinds.add(ki[0])
        if w in item:
            equips.append((s, item[w]))
            struct.pack_into('>I', rows, s * 4, 0)
    mastery = []
    for n, iu in sorted(item.items()):
        ki = itemslots.index_of_id(n)
        if ki and ki[0] in kinds and ki[0] in saveremap.MASTERY_KINDS and ki[1] < MASTERY_SLOTS:
            points = struct.unpack_from('>I', rows, ROW_MASTERY + 4 * ki[1])[0]
            if points:
                mastery.append((iu, points))
    return {'char': u, 'version': 1, 'rows': bytes(rows), 'equips': equips, 'mastery': mastery}


def _entry_row(e, at):
    """A character's 290 row bytes for the old game from its OHCR entry (_row_entry's way back). at: {item uuid: its id}; what has none there
    is in the entry alone. The mastery words of mods' items in the entry's rows are in the numbers of some earlier time: they go."""
    _, itemslots, saveremap = _lib()
    rows = bytearray(e['rows'])
    for s, u in e['equips']:
        if s < EQUIP_SLOTS:
            struct.pack_into('>I', rows, 4 * s, at.get(u, 0))
    points = [(itemslots.index_of_id(at[u]), pts) for u, pts in e['mastery'] if u in at]
    kinds = {ki[0] for ki in [itemslots.index_of_id(struct.unpack_from('>I', rows, 4 * s)[0]) for s in range(EQUIP_SLOTS)] + [ki for ki, _p in points] if ki}
    kinds &= set(saveremap.MASTERY_KINDS)
    if kinds:   # (a word is shared by the kinds: the game's own items keep theirs)
        first = min(max(itemslots.KINDS[k].official for k in kinds), MASTERY_SLOTS)
        rows[ROW_MASTERY + 4 * first:ROW_MASTERY + 4 * MASTERY_SLOTS] = bytes(4 * (MASTERY_SLOTS - first))
    for ki, pts in points:
        if ki and ki[0] in kinds and ki[1] < MASTERY_SLOTS:
            w = ROW_MASTERY + 4 * ki[1]
            struct.pack_into('>I', rows, w, max(pts, struct.unpack_from('>I', rows, w)[0]))
    return bytes(rows)


def _items_of(numbers):
    return {n: u for k, n, u in numbers_to_ohmt(numbers) if k == KIND_ITEM}


def seat_characters(stock, nums, kept_data=None, filed=(), notes=None):
    """(OHCR data or None, characters added): the rows of the proxy seats 12-15 as the entries of the characters the save's
    numbering names there, and the rows the Mod Loader kept beside the save for the characters that had no seat (filed: [(character
    uuid, 290 bytes, the numbering they are in)], charsave.kept_rows). Without them the game finds a seat's rows only by the
    record's own number, which a mod character has none of on OpenHoD: it would start with nothing worn and its records empty.
    kept_data: an OHCR kept aside; a character in both is the one played longer, and notes gets a line (None is returned for one that can't be read). In a new
    chunk a seat nobody is named for goes under the game's own UUID for that seat (also when nobody is named for any: the game would
    take such a seat from the block, without its mastery of mods' items)."""
    charsave, saveparts = _char_libs()
    try:
        entries = saveparts._dec_ohcr(kept_data, 1) if kept_data else []
    except ValueError:
        return None, 0
    item = {n: u for k, n, u in nums if k == KIND_ITEM}
    seat = {n: u for k, n, u in nums if k == KIND_CHARACTER and n in PROXY_SEATS}
    have, added, won = set(), 0, {}

    def played(rows):
        return struct.unpack_from('>I', rows, ROW_PLAY_TIME)[0]

    def kept_wins(u, rows):
        """The kept entry of a character stands; one with less play time is taken out."""
        e = next((e for e in entries if e['char'] == u), None)
        if e is None:
            return False
        keep = 'raw' in e or played(rows) <= played(e['rows'])
        if notes is not None and ('raw' in e or min(played(rows), played(e['rows'])) and played(rows) != played(e['rows'])):
            notes.append('a character was played in both the old game and OpenHoD: the %s one, played longer, is kept' % (
                         'OpenHoD' if keep else 'old game\'s'))
        if not keep:
            entries.remove(e)
            won[u] = e['mastery']
        return keep

    def entry(u, rows, items):
        """Its entry, with the mastery the kept one had."""
        e = _row_entry(u, rows, items)
        pts = dict(e['mastery'])
        e['mastery'] = sorted({**pts, **{i: max(p, pts.get(i, 0)) for i, p in won.get(u, ())}}.items())
        return e
    for n in PROXY_SEATS:
        u, rows = seat.get(n), charsave.read_rows(stock, n)
        if not any(rows) or u in have or (u is None and kept_data) or (u is not None and kept_wins(u, rows)):
            continue
        entries.append(entry(u or saveparts.seat_uuid(n), rows, item))
        added += u is not None
    have.update(seat.values())
    for u, rows, numbers in filed:
        if u in have or not any(rows) or kept_wins(u, rows):
            continue
        have.add(u)
        entries.append(entry(u, rows, _items_of(numbers)))
        added += 1
    if not added and (kept_data or not entries):
        return None, 0
    return saveparts._enc_ohcr(sorted(entries, key=lambda e: _ub(e['char'])), 1), added


UNNAMED = ('it holds the progress of %s, but not whose it is: such a character may start fresh. Nothing is lost: open Clear Save '
           'Data Options in the Mod Loader and choose the character under "Characters from an old save"')


def unnamed_seats(b):
    """[{"seat", "seconds" played, "items": [uuid or number worn]}] of an OpenHoD save's rows that an older game left at the seats 12-15
    and that nobody is named for: kept under the seat's own UUID, or in the block when the save has no OHCR yet (saveparts.Parts.seat_rows)."""
    out = []
    for s, e in _unnamed(_char_libs()[1].Parts(b)).items():
        worn = {i: struct.unpack_from('>I', e['rows'], 4 * i)[0] for i in range(EQUIP_SLOTS)}
        items = {**{i: n for i, n in worn.items() if n and n != BARE_HAND}, **{i: u for i, u in e['equips'] if i < EQUIP_SLOTS}}
        out.append({'seat': s, 'seconds': struct.unpack_from('>I', e['rows'], ROW_PLAY_TIME)[0], 'items': [items[i] for i in sorted(items)]})
    return out


def _unnamed(p):
    """{seat: its entry} of unnamed_seats."""
    saveparts = _char_libs()[1]
    if not p.has(OHCR):
        named, items = dict(p.numbered('character')), dict(p.numbered('item'))
        return {s: _row_entry(saveparts.seat_uuid(s), r, items) for s, r in p.seat_rows().items() if s not in named}
    by = {e['char']: e for e in p.of(OHCR) if 'rows' in e}
    return {s: by[saveparts.seat_uuid(s)] for s in PROXY_SEATS if saveparts.seat_uuid(s) in by}


def give_character(b, seat, u, host=False):
    """The OpenHoD save's bytes with the rows of a seat nobody is named for (unnamed_seats) as character u's. What u had so far, if
    anything, takes their place at the seat, so the same again takes it back. host: u has a weapon table of its own, whose rows no numbering names (host_weapons)."""
    itemslots = _lib()[1]
    saveparts = _char_libs()[1]
    p, old = saveparts.Parts(b), saveparts.Parts(b)
    e = _unnamed(p).get(seat)
    if e is None:
        raise ConvertError('the save has no progress at seat %s that needs a character' % seat)
    if u in saveparts.official('character') or u in map(saveparts.seat_uuid, PROXY_SEATS):
        raise ConvertError('that is not a character of a mod')
    if not p.has(OHCR):   # (with one the game reads no seat's rows in the block: all of them come along)
        named, items = dict(p.numbered('character')), dict(p.numbered('item'))
        p.chunks.append([OHCR, 1, 0, b'', [e if s == seat else _row_entry(named.get(s) or saveparts.seat_uuid(s), r, items) for s, r in p.seat_rows().items()]])
    es = p.of(OHCR)
    own = next((x for x in es if x['char'] == u), None)
    if own is not None and 'rows' not in own:
        raise ConvertError("this character's progress was written by a newer OpenHoD than these tools know: update HoD Tools")
    if host and _lib()[0].host_item(u, 0) not in dict(p.numbered('item')).values():   # (as host_weapons)
        known = {ki[1] for ki in (itemslots.index_of_id(n) for n, _u in p.numbered('item')) if ki and ki[0] == 'weapon'}
        rows = bytearray(e['rows'])
        for iu, i in _hand_weapons(u, e['rows'], known).items():
            n = itemslots.value('weapon', i, 'id')
            for s in range(EQUIP_SLOTS):
                if struct.unpack_from('>I', rows, 4 * s)[0] == n:
                    struct.pack_into('>I', rows, 4 * s, 0)
                    e['equips'].append((s, iu))
            if not any(x['item'] == iu for x in p.of(OHIT)):   # (it held it, so it has one)
                if not p.has(OHIT):
                    p.chunks.append([OHIT, OHIT_VERSION, FLAG_REQUIRED, b'', []])
                p.of(OHIT).append({'item': iu, 'byte': max(p.stock[OFF_INVENTORY + n] if n < INVENTORY_SIZE else 0, OWNED_ONE), 'pad': bytes(3), 'mastery': []})
        e['rows'] = bytes(rows)
    e['char'] = u
    if own is not None:
        own['char'] = saveparts.seat_uuid(seat)
    es.sort(key=lambda x: _ub(x['char']))
    out = p.build()
    q = saveparts.Parts(out)
    if q.stock != old.stock or q.of(OHCR) != es or [c for c in q.chunks if c[0] not in (OHCR, OHIT)] != [c for c in old.chunks if c[0] not in (OHCR, OHIT)] or \
            [x for x in old.of(OHIT) if x not in q.of(OHIT)]:
        raise ConvertError('the changed save did not read back as expected; nothing was changed')
    return out


def _hand_weapons(u, rows, known):
    """{item uuid: weapon index} of a host character's own weapons, from its two hands: the weapons there that are at none of the
    indexes `known`."""
    identity, itemslots, _ = _lib()
    hands = []
    for slot in (0, 1):
        ki = itemslots.index_of_id(struct.unpack_from('>I', rows, slot * 4)[0])
        hands.append(ki[1] if ki and ki[0] == 'weapon' and itemslots.KINDS['weapon'].official <= ki[1] and ki[1] not in known else None)
    main, other = hands
    if main is None:
        return {}
    pair = other is not None and 0 < abs(other - main) <= HOST_ROWS_MOST   # (the lower one is the table's first row)
    first = min(main, other) if pair else main
    return {identity.host_item(u, i - first): i for i in ([main, other] if pair else [main])}


def host_weapons(stock, numbers, filed=()):
    """The numbering with the own weapons of the characters at the seats 12-15, and of the filed ones (seat_characters), that it has
    none for: no version of the tools recorded the weapon rows of a host character's own table (forkchars.host_items). Such a
    character holds its weapon (only its own seat may wear that row), and the rows after it are its table's: so the main hand's
    weapon, when the record knows no item at that number, is its item 0, and one in the other hand the item as many rows further
    on (_hand_weapons)."""
    charsave, _ = _char_libs()
    identity, _, _ = _lib()
    out = {k: dict(v) for k, v in numbers.items()}
    who = [(u, charsave.read_rows(stock, seat), {}) for u, seat in sorted((numbers.get('character') or {}).items()) if seat in PROXY_SEATS]
    for u, rows, more in who + [(u, r, n or {}) for u, r, n in filed if n is not None]:   # (None: nobody knows whose the rows are)
        have = out.get('weapon', {})
        if identity.host_item(u, 0) in have:
            continue
        for iu, i in _hand_weapons(u, rows, set(have.values()) | set((more.get('weapon') or {}).values())).items():
            out.setdefault('weapon', {}).setdefault(iu, i)
    return numbers if out == numbers else out


def own_weapons(stock, numbers, filed):
    """(numbers, filed) with the own weapons of host characters, which older records leave out."""
    known_rows = _lib()[2].known_rows
    filed = [(u, rows, known_rows(its) or its) for u, rows, its in filed]
    numbers = host_weapons(stock, known_rows(numbers), filed)
    done = []   # (the rows' own numbering has no host weapons either: the character's own first, then those of the record)
    for u, rows, its in filed:
        weapon = dict((its or {}).get('weapon') or {})
        if its is not None:
            weapon.update(_hand_weapons(u, rows, set(weapon.values())))
        weapon.update({iu: n for iu, n in numbers.get('weapon', {}).items() if iu not in weapon and n not in weapon.values()})
        done.append((u, rows, dict(its or {}, weapon=weapon)))
    return numbers, done


def record_first(stock, numbers, now):
    """(stock bytes, numbering): the save's own numbering completed with this start's (saveremap.current_numbers) where the two
    don't clash, for a conversion: the save's record is right for every number it names, whatever has that number now. A number
    only this start names is a new item's: what stood there is cleared, as the remap does; and an item that kept its place from
    before any record (saveremap.former_numbers_hook) comes to its number."""
    _, _, saveremap = _lib()
    after = saveremap.merge(now, numbers)
    p = saveremap.plan(numbers, after)
    data = bytearray(saveremap.apply(stock, p) if p else stock)
    saveremap.former_numbers_hook()(data, numbers, after, None, None)
    return bytes(data), after


def give_own_weapons(out, stock, before, numbers, kept, filed, now):
    """The converted save `out` with the own weapon of every host character that has played and that the save doesn't name one for: its
    record leaves it out, and only one in the character's hands can be told (host_weapons). Its start equipment has that weapon, so it
    owned one (B-tools-convert-own-weapon-not-held). now: this start's numbering, which says which characters have one. The copies are
    the ones at its number of now when the save's own record (before) names nobody there, else one. stock: the save as it was. A
    character that `kept` (chunks) has is left alone: OpenHoD knew its weapon."""
    charsave, saveparts = _char_libs()
    identity, itemslots, _ = _lib()
    weapons = (now or {}).get('weapon') or {}
    seats = {u: s for u, s in (numbers.get('character') or {}).items() if s in PROXY_SEATS}
    who = {u for u, s in seats.items() if any(charsave.read_rows(stock, s))} | {u for u, rows, _its in filed if any(rows)}
    who = sorted(u for u in who if identity.host_item(u, 0) in weapons and identity.host_item(u, 0) not in (before.get('weapon') or {}))
    if not who or len(out) == STOCK_SIZE:
        return out
    try:
        p, q = saveparts.Parts(out), saveparts.Parts(bytes(STOCK_SIZE) + build_area(kept))
    except saveparts.PartsError:   # (a chunk of a newer game's)
        return out
    had, named, changed = {e['char'] for e in q.of(OHCR)}, set((before.get('weapon') or {}).values()), False
    for u in who:
        iu = identity.host_item(u, 0)
        e = next((e for e in p.of(OHIT) if e['item'] == iu), None)
        if u in had or e is not None and e['byte'] >> 4:
            continue
        i = weapons[iu]
        n = itemslots.value('weapon', i, 'id')
        byte = max(OWNED_ONE, stock[OFF_INVENTORY + n] if n < INVENTORY_SIZE and i not in named else 0)
        if not p.has(OHIT):
            p.chunks.append([OHIT, OHIT_VERSION, FLAG_REQUIRED, b'', []])
        if e is None:
            p.of(OHIT).append({'item': iu, 'byte': byte, 'pad': bytes(3), 'mastery': []})
        else:
            e['byte'] = byte
        changed = True
    return p.build() if changed else out


def openhod_numbering(stock, numbers, kept, filed=()):
    """The numbered chunks of stock -> OpenHoD (§4.6) from the save's numbers.json: OHMT (the stock block's numbering),
    OHIT (every mod item with a UUID and a byte or mastery: the byte from the stock block, mastery from the stock words,
    each merged with a kept entry: the stock block's value per character where it has one, the kept one elsewhere;
    kept entries of other items unchanged), OHCR (the characters of the seats 12-15, and `filed`
    ones, that a kept one doesn't have: seat_characters), OHEQ (kept entries whose slot the stock block holds an item in are dropped:
    the stock block is the newer play), OHEN (kept entries of records the stock block counts take the larger kill
    count). `kept`: the chunk list kept aside (changed in place: those five replaced). -> report lines."""
    _, _, saveremap = _lib()
    nums = numbers_to_ohmt(numbers)
    report = []
    by_tag = {t: i for i, (t, _, _, _) in enumerate(kept)}

    def put(tag, ver, data, flags=FLAG_REQUIRED):
        c = (tag, ver, flags, data)
        if tag in by_tag:
            kept[by_tag[tag]] = c
        else:
            by_tag[tag] = len(kept)
            kept.append(c)

    def drop(tag):
        if tag in by_tag:
            del kept[by_tag.pop(tag)]
            by_tag.clear()
            by_tag.update({t: i for i, (t, _, _, _) in enumerate(kept)})

    chars = character_ids(nums)
    char_uuid = {c: u for u, c in chars.items()}
    users = saveremap.mastery_users(stock)
    # OHIT. A kept item the stock block never held (its mod was off when the save went to stock, or it had an extension id: the
    # kept OHMT gives it no number of the block) is not one the player gave away since: what the block has came on top
    held = {u for k, n, u in decode_ohmt(kept[by_tag[OHMT]][3])['numbers'] if k == KIND_ITEM and n < INVENTORY_SIZE} \
        if OHMT in by_tag else set()
    kept_ohit = decode_ohit(kept[by_tag[OHIT]][3]) if OHIT in by_tag else []
    kept_by = {e['uuid']: e for e in kept_ohit}
    entries, done, n_mas, n_items = [], set(), 0, 0
    for k, n, u in nums:
        if k != KIND_ITEM or u in done:
            continue
        done.add(u)
        byte = stock[OFF_INVENTORY + n]
        mas = dict(item_mastery_from_stock(stock, n, users, char_uuid))
        n_mas += len(mas)
        e = kept_by.get(u)
        if e:
            for c, p in e['mastery']:
                # (the larger of the two for one the block doesn't name: "to stock" writes mastery into its words, and they may be
                # there still from an earlier time, so the two can't be added)
                mas[c] = mas.get(c, p) if u in held else max(mas.get(c, 0), p)
            if u not in held:
                there, aside = byte >> 4, e['byte'] >> 4   # (the most copies the game gives; never fewer than either had)
                byte = max(there, aside, min(saveremap.COPIES_MAX, there + aside)) << 4 | ((byte | e['byte']) & 0x0F)
        if byte or mas:
            entries.append(encode_ohit_entry(u, byte, sorted(mas.items(), key=lambda m: (chars.get(m[0], 99), m[0]))))
            n_items += 1
    for e in kept_ohit:
        if e['uuid'] not in done:
            entries.append(e['raw'])
    if entries:
        put(OHIT, OHIT_VERSION, b''.join(entries))
        report.append('OHIT: %d mod item(s) from the stock block by UUID (%d mastery value(s) from the stock words)'
                      % (n_items, n_mas))
    elif OHIT in by_tag:
        drop(OHIT)
    # OHCR: the characters of the seats 12-15
    was, notes = kept[by_tag[OHCR]] if OHCR in by_tag else None, []
    data, n_chars = seat_characters(stock, nums, was[3] if was else None, filed, notes) if not was or was[1] == 1 else (None, 0)
    report += [WARNING + n for n in notes]
    if data:
        put(OHCR, 1, data, 0)
        if n_chars:
            report.append("OHCR: %d mod character(s)' equipment, records and mastery" % n_chars)
        if not was:   # (the ones a kept chunk has were said when it was made)
            lost = [s for s in unnamed_seats(stock + build_area([(OHCR, 1, 0, data)])) if s['seconds'] or s['items']]
            if lost:
                report.append(WARNING + UNNAMED % ('%d mod characters' % len(lost) if len(lost) > 1 else 'a mod character'))
    # OHEQ: the stock block wins where it holds an item in that slot
    if OHEQ in by_tag:
        tag, ver, flags, data = kept[by_tag[OHEQ]]
        keep, gone = [], 0
        for cu, slot, _iu, raw in decode_oheq(data, ver):
            c = chars.get(cu)
            w = struct.unpack_from('>I', stock, OFF_EQUIP + (c - 1) * EQUIP_ROW + slot * 4)[0] if c and slot < EQUIP_SLOTS else 0
            if w and not (slot < 2 and w == BARE_HAND):
                gone += 1
                continue
            keep.append(raw if ver != 1 else raw[:16] + struct.pack('>HH', raw[16], 0) + raw[20:])
        if gone:
            report.append('%d kept equipped item(s) left out: the save has newer equipment in those slots' % gone)
        if keep:
            kept[by_tag[OHEQ]] = (tag, 2, flags, b''.join(keep))
        else:
            drop(OHEQ)
    # OHEN: kills take the larger count
    if OHEN in by_tag:
        tag, ver, flags, data = kept[by_tag[OHEN]]
        if len(data) % OHEN_ENTRY:
            raise ConvertError('OHEN is %d bytes, not whole %d-byte entries' % (len(data), OHEN_ENTRY))
        rec = {u: n for k, n, u in nums if k == KIND_ENEMY and n < KILL_SLOTS}
        out, raised = bytearray(data), 0
        for at in range(0, len(out), OHEN_ENTRY):
            n = rec.get(_u(out[at:at + 16]))
            if n is None:
                continue
            mine = struct.unpack_from('>I', stock, OFF_KILLS + n * 4)[0]
            if mine > struct.unpack_from('>I', out, at + 16)[0]:
                struct.pack_into('>I', out, at + 16, mine)
                raised += 1
        if raised:
            report.append('%d kept Compendium kill count(s) raised to the save\'s newer count' % raised)
        kept[by_tag[OHEN]] = (tag, ver, flags, bytes(out))
    # OHMT: the stock block's numbering (official chapter / character: the official UUID)
    if nums:
        last, sel = stock[OFF_LAST_CHAPTER], stock[OFF_SELECTED]
        by_num = {(k, n): u for k, n, u in nums}
        m = {'last_chapter': official_uuid('chapter', last) if 1 <= last < FIRST_MOD
             else by_num.get((KIND_CHAPTER, last)),
             'selected_character': official_uuid('character', sel) if sel in OFFICIAL_CHARACTERS
             else by_num.get((KIND_CHARACTER, sel)), 'numbers': nums}
        put(OHMT, OHMT_VERSION, encode_ohmt(m))
        report.append("OHMT: the stock block's numbering (%d number(s)) from numbers.json" % len(nums))
    else:
        drop(OHMT)
    return report


def check_chunks(chunks):
    """ConvertError when a chunk this tool reads (OHMT, OHIT, OHEQ, OHEN, CHUU) is malformed: refused before anything
    is written."""
    for tag, ver, _f, data in chunks:
        if tag == OHMT:
            decode_ohmt(data)
        elif tag == OHIT:
            decode_ohit(data)
        elif tag == OHEQ:
            decode_oheq(data, ver)
        elif tag == OHEN and len(data) % OHEN_ENTRY:
            raise ConvertError('OHEN is %d bytes, not whole %d-byte entries' % (len(data), OHEN_ENTRY))
        elif tag == CHUU:
            decode_chuu(data)


def stock_numbering(stock, chunks):
    """OpenHoD -> stock: (stock bytes with OHIT's mastery written into the stock words, numbers.json numbering or None,
    report lines). The words take the larger of the word and the entry (a word is shared by every kind's item at that
    index: SAVE_NUMBER_KEYED_FIELDS §3.1)."""
    _, itemslots, saveremap = _lib()
    tags = {t: (v, d) for t, v, _, d in chunks}
    charsave, saveparts = _char_libs()
    kept_chars = None   # (the characters whose rows are in OHCR: what the block has at a seat that neither names is an old copy, and
    #                      without a name the old route would file it as somebody's)
    if OHCR in tags and tags[OHCR][0] == 1:
        try:
            entries = {e['char']: e for e in saveparts._dec_ohcr(tags[OHCR][1], 1)}
            kept_chars = set(entries)
        except ValueError:
            pass
    if OHMT not in tags:
        if kept_chars is not None:
            out = bytearray(stock)
            for s in PROXY_SEATS:
                if saveparts.seat_uuid(s) not in kept_chars:
                    charsave.write_rows(out, s, bytes(charsave.ROW_SIZE))
            stock = bytes(out)
        return stock, None, (['no OHMT in the save (written with no mod numbers): no numbers.json written']
                             if any(t in tags for t in (OHIT, OHEQ, OHEN)) else [])
    stock = without_ext_words(stock)
    m = decode_ohmt(tags[OHMT][1])
    numbers, left = ohmt_to_numbers(m['numbers'])
    report = ['numbers.json: %d number(s) from OHMT' % sum(len(v) for v in numbers.values())]
    if left:
        report.append('%d OHMT number(s) have no place in numbers.json (kept in chunks.bin): %s'
                      % (len(left), ', '.join(left[:6]) + (' ...' if len(left) > 6 else '')))
    out, written = bytearray(stock), 0
    if OHIT in tags:
        chars = character_ids(m['numbers'])
        ids = {u: n for k, n, u in m['numbers'] if k == KIND_ITEM}
        for e in decode_ohit(tags[OHIT][1]):
            ki = itemslots.index_of_id(ids[e['uuid']]) if e['uuid'] in ids and ids[e['uuid']] < INVENTORY_SIZE \
                else None
            if ki:   # (the next conversion takes the block's count: with one added up from kept copies, openhod_numbering, only the chunk has all)
                out[OFF_INVENTORY + ids[e['uuid']]] = e['byte']
            if not ki or ki[0] not in saveremap.MASTERY_KINDS or ki[1] >= MASTERY_SLOTS:
                continue
            for cu, p in e['mastery']:
                c = chars.get(cu)
                if not c:
                    continue
                at = OFF_MASTERY + (c - 1) * MASTERY_ROW + ki[1] * 4
                if p > struct.unpack_from('>I', out, at)[0]:
                    struct.pack_into('>I', out, at, p)
                    written += 1
    if kept_chars is not None:
        named = numbers.setdefault('character', {})
        for s in PROXY_SEATS:
            if s not in named.values():
                if saveparts.seat_uuid(s) in kept_chars:   # (nobody was ever named for them: the old route files them under the same name)
                    named[saveparts.seat_uuid(s)] = s
                else:
                    charsave.write_rows(out, s, bytes(charsave.ROW_SIZE))
        # the others: as their entries have them, at these numbers (with an OHCR OpenHoD leaves a seat's rows in the block as they were,
        # maybe an older life in other numbers)
        at = {u: n for k, n, u in m['numbers'] if k == KIND_ITEM and n < INVENTORY_SIZE}
        for u, s in named.items():
            e = next((entries[w] for w in (u, saveparts.seat_uuid(s)) if 'rows' in entries.get(w, ())), None) if s in PROXY_SEATS else None
            if e is not None and any(charsave.read_rows(out, s)):
                charsave.write_rows(out, s, _entry_row(e, at))
    if written:
        report.append('%d mastery value(s) of mod items written into the stock words' % written)
    return bytes(out), numbers, report


# ---- the two directions ----

def stamp():
    return time.strftime('%Y%m%d-%H%M%S')


def _io():
    _lib()
    from hodlib import saveio
    return saveio


def aside_name(path, kind):
    """<path>.<kind>-<stamp>, with -2, -3 ... when that name is taken (two runs in one second)."""
    name = '%s.%s-%s' % (path, kind, stamp())
    n, out = 1, name
    while os.path.exists(out):
        n += 1
        out = '%s-%d' % (name, n)
    return out


def paths(content, xuid):
    hm = os.path.join(content, 'hodmods')
    return (os.path.join(hm, '_save_ext', xuid, 'chunks.bin'), os.path.join(hm, '_chapters', xuid, 'chapters.json'))


def by_record(b, record):
    """(a save OpenHoD's exe took over with what the exe had no name for at the old game's numbers, whether some numbers mean another thing in
    the record). The exe reads an old save by its own numbers and, at a later start with others, moves everything by UUID. So what
    it named stays as it is, also where the record says another thing: which numbers the first start had, nobody can tell. What it didn't
    name stands where the record has it: in the block, and as bare numbers in the characters' rows. Again, it changes nothing more."""
    saveparts = _char_libs()[1]
    p = saveparts.Parts(b)
    c = next((c for c in p.chunks if c[0] == OHMT), None)
    m = decode_ohmt(c[3]) if c else {'numbers': []}

    def in_block(k, n):
        return k == KIND_ITEM and n < INVENTORY_SIZE or k == KIND_CHAPTER and n <= STOCK_CHAPTERS or k == KIND_ENEMY and n < KILL_SLOTS
    old, now = {(k, n): u for k, n, u in numbers_to_ohmt(record)}, {(k, n): u for k, n, u in m['numbers']}
    known = {(k, u) for (k, _n), u in now.items()}
    left = {x: u for x, u in old.items() if x not in now}
    alone = [(k, n, u) for (k, n), u in left.items() if in_block(k, n) and (k, u) in known]   # (named by both, at two numbers)
    stock = bytearray(p.stock)

    def entries(tag, like):
        chunk = next((x for x in p.chunks if x[0] == tag), None)
        if chunk is None:
            chunk = [tag, 1, FLAG_REQUIRED, b'', like]
            p.chunks.append(chunk)
        return chunk
    bare = {n: u for (k, n), u in old.items() if k == KIND_ITEM}   # (a number there is always the old game's: OpenHoD writes the name)
    for e in p.of(OHCR):
        rows = bytearray(e.get('rows', b''))
        for s in range(EQUIP_SLOTS if rows else 0):
            w = struct.unpack_from('>I', rows, 4 * s)[0]
            if w in bare and s not in {x for x, _u in e['equips']}:
                e['equips'].append((s, bare[w]))
                struct.pack_into('>I', rows, 4 * s, 0)
        if rows:
            e['rows'] = bytes(rows)
    for k, n, u in alone:   # (into the chunks, and out of the block, where nothing would name it any more)
        if k == KIND_ITEM and stock[OFF_INVENTORY + n]:
            es = entries(OHIT, [])[4]
            e = next((e for e in es if e['item'] == u), None)
            if e is None:
                es.append({'item': u, 'byte': stock[OFF_INVENTORY + n], 'pad': bytes(3), 'mastery': []})
            else:
                e['byte'] = max(e['byte'], stock[OFF_INVENTORY + n])
            stock[OFF_INVENTORY + n] = 0
        elif k == KIND_ENEMY and struct.unpack_from('>I', stock, OFF_KILLS + 4 * n)[0]:
            kills, es = struct.unpack_from('>I', stock, OFF_KILLS + 4 * n)[0], entries(OHEN, [])[4]
            e = next((e for e in es if e['enemy'] == u), None)
            if e is None:
                es.append({'enemy': u, 'kills': kills, 'rest': struct.pack('>II', 1, 0)})
            else:
                e['kills'] = max(e['kills'], kills)
            struct.pack_into('>I', stock, OFF_KILLS + 4 * n, 0)
        elif k == KIND_CHAPTER:
            r, (keys, flags) = stock_record(stock, n)
            if is_default(r) and not any(keys) and not any(flags):
                continue
            chunk = entries(CHUU, None)
            es = decode_chuu(chunk[3])
            e = next((e for e in es if e['uuid'] == u), None)
            if e is None:
                es.append(dict(r, uuid=u, bgm=keys, bgm_flags=flags, music=None))
            else:
                e.update(merge_record(e, r))
                if not any(e['bgm']) and not any(e['bgm_flags']):
                    e.update(bgm=keys, bgm_flags=flags)
            chunk[3] = encode_chuu(es)
            _lib()[2]._put_level(stock, n, None)
    officials = {official_uuid('character', n): n for n in OFFICIAL_CHARACTERS}
    lone = {n: u for k, n, u in alone if k == KIND_ITEM}
    for cu, n in officials.items():
        for s in range(EQUIP_SLOTS):
            at = OFF_EQUIP + (n - 1) * EQUIP_ROW + 4 * s
            w = struct.unpack_from('>I', stock, at)[0]
            if w in lone:
                chunk = next((x for x in p.chunks if x[0] == OHEQ), None)
                if chunk is None:
                    chunk = [OHEQ, 2, FLAG_REQUIRED, b'', []]
                    p.chunks.append(chunk)
                chunk[4].append({'char': cu, 'slot': bytes([s, 0, 0, 0]) if chunk[1] == 1 else struct.pack('>HH', s, 0), 'item': lone[w]})
                struct.pack_into('>I', stock, at, 0)
    read = any(x[0] == OHRN for x in p.chunks)
    more = [(k, n, u) for (k, n), u in left.items() if (k, u) not in known]
    have = {e['item']: e for e in p.of(OHIT)}
    for k, n, u in more:   # (copies got at a number the game had no name for: its entry would stand against them)
        if k == KIND_ITEM and n < INVENTORY_SIZE and u in have and stock[OFF_INVENTORY + n] >> 4 > have[u]['byte'] >> 4:
            have[u]['byte'] = stock[OFF_INVENTORY + n]
    if more:
        data = encode_ohmt(dict(m, numbers=m['numbers'] + more))
        if c is None:
            p.chunks.append([OHMT, OHMT_VERSION, FLAG_REQUIRED, data, None])
        else:
            c[3] = data
    p.stock = bytes(stock)
    return p.build(), not read and any(in_block(*x) and now.get(x, u) != u for x, u in old.items())


def taken_over(b, np, ext, cj, identity, notes=None, filed=None):
    """An OpenHoD save with a number record beside it: OpenHoD's exe was started by itself on a save of the old game and took it over (or
    a conversion was cut off right after it wrote the save). What the old game had only beside the save, OpenHoD never saw: what an earlier
    "to stock" kept aside (ext) and the records of levels 33 to 99 (cj, by the names of that time). -> (the save's bytes with all of it,
    {chapter number: record} nobody is named for, the record's numbering or None), or None when it is no such save. What the save has
    stands; the longer life of a character, the larger count and the better record win. filed: fn(numbering) -> (the numbering with the seats
    as the old game last saved them, [(character uuid, 290 bytes, the numbering they are in)] of the characters it had without a seat).
    Nothing is written."""
    _, _, saveremap = _lib()
    if not is_openhod(b) or not os.path.isfile(np):
        return None
    try:
        snap = saveremap.load_snapshot(np)
        pend = snap['pending'] or {}
        text, record = None, saveremap.resolve_pending(snap, saveremap.sha256(b))
        if pend.get('import') and saveremap.sha256(b) != pend['save_sha256_before']:
            return b, {}, None   # (an import cut off after it wrote this save: what lies beside it is the replaced save's)
        if pend.get('import') and snap['numbers'] is None:
            return None
        if pend.get('converted') and saveremap.sha256(b) != pend['save_sha256_before']:   # (by the tools, which couldn't set the
            # record aside: all of it is in the save, by its names)
            return b, read_chapters_json(cj) if has_nameless(cj) else {}, None
        if pend.get('to_stock'):   # (cut off: before its last step the file beside the save is as it was)
            if pend.get('levels') is None or saveremap._file_sha(cj) == pend['levels_before']:
                record = snap['numbers']
        else:
            text = saveremap.pending_levels(snap, cj, saveremap.sha256(b))
        levels = parse_chapters_json(text) if text is not None else read_chapters_json(cj)
    except saveremap.RemapError:
        return None
    except (ConvertError, ValueError, TypeError, AttributeError) as e:
        levels = {}
        if notes is not None:
            notes.append('the records of levels above 32 could not be read (%s)' % e)
    kept = []
    if os.path.isfile(ext):
        try:
            with open(ext, 'rb') as f:
                kept = parse_chunk_list(f.read())
            check_chunks(kept)
        except (ConvertError, ValueError, struct.error) as e:
            kept = []
            if notes is not None:
                notes.append('what was kept aside for OpenHoD could not be read (%s)' % e)
    if record is None and not has_nameless(cj):   # (nobody can say whose they are)
        levels = {}
    whose = chapter_uuids(identity, record) if record is not None else {}
    named = {whose[n]: r for n, r in levels.items() if n in whose}
    was, rows = record, ()
    if record and filed:
        was, rows = own_weapons(split_save(b)[0], *filed(record))
    if was:
        b, other = by_record(b, was)
        if other and notes is not None:
            notes.append('OpenHoD was started without HoD Tools, and some mods\' things have other numbers than before: if two of them look '
                         'swapped, import an older backup')
    out = add_kept(b, kept, named, rows, {n: u for u, n in ((was or {}).get('character') or {}).items()}, _items_of(was) if was else None, notes)
    return _seat_words(out), {n: r for n, r in levels.items() if n not in whose}, record


def _seat_words(b):
    """An OpenHoD save's bytes with the mods' items worn in the block's rows of the seats 12-15 at the numbers its OHMT gives them, as the
    entry of the character OHMT names there wears them. The rows of a save OpenHoD took over still have the old game's numbers; with a name for
    the seat the game reads these words by OHMT (items_save.cpp HoldAndClear), and would keep another item for that slot. The words
    alone: the rest of the rows is read again when the start was cut off."""
    itemslots = _lib()[1]
    p = _char_libs()[1].Parts(b)
    at = {u: n for n, u in p.numbered('item') if n < INVENTORY_SIZE}
    by, stock = {e['char']: dict(e['equips']) for e in p.of(OHCR) if 'rows' in e}, bytearray(p.stock)
    for s, u in p.numbered('character'):
        for k in range(EQUIP_SLOTS if s in PROXY_SEATS and u in by else 0):
            word = OFF_EQUIP + (s - 1) * EQUIP_ROW + 4 * k
            n = struct.unpack_from('>I', stock, word)[0]
            ki = itemslots.index_of_id(n) if n else None
            if n and not (ki and ki[1] < itemslots.KINDS[ki[0]].official):
                struct.pack_into('>I', stock, word, at.get(by[u].get(k), 0))
    p.stock = bytes(stock)
    return p.build()


def add_kept(b, kept, levels, filed=(), seats=None, items=None, notes=None, words_only=False):
    """An OpenHoD save's bytes with what it lacks of `kept` (a chunk list), `levels` ({level uuid: record}) and `filed` (taken_over). seats: {seat:
    character uuid} of the old game (OpenHoD files a seat's rows under the seat's own UUID when it can't tell whose they are). items: {item id: uuid} of the old game: the mastery of mods' items is in the
    block's and the seats' words at those numbers, which OpenHoD never reads (it starts such an item with none) and writes back as they were.
    words_only: that mastery alone (repair)."""
    charsave, saveparts = _char_libs()
    p = saveparts.Parts(b)
    q = saveparts.Parts(bytes(STOCK_SIZE) + build_area(kept))

    if filed:
        c = next((c for c in q.chunks if c[0] == OHCR), None)
        if c is None:
            c = [OHCR, 1, 0, b'', []]
            q.chunks.append(c)
        for u, rows, numbers in filed:
            e, was = _row_entry(u, rows, _items_of(numbers or {})), next((e for e in c[4] if e['char'] == u), None)
            if any(rows) and (was is None or 'rows' in was and rows[ROW_PLAY_TIME:ROW_PLAY_TIME + 4] > was['rows'][ROW_PLAY_TIME:ROW_PLAY_TIME + 4]):
                c[4][:] = [x for x in c[4] if x is not was] + [e]

    def mine(tag, like):
        c = next((c for c in p.chunks if c[0] == tag), None)
        if c is None:
            c = [tag, like[1], like[2], b'', None if like[4] is None else []]
            p.chunks.append(c)
        return c

    def played(e):
        return struct.unpack_from('>I', e['rows'], ROW_PLAY_TIME)[0] if 'rows' in e else -1

    def seats_out():
        """The seats' rows as entries: with an OHCR the game no longer reads them in the block."""
        rows, named = p.seat_rows(), {**dict(p.numbered('item')), **(items or {})}   # (they stand in the old game's numbers)
        if rows:
            p.chunks.append([OHCR, 1, 0, b'', [_row_entry(saveparts.seat_uuid(s), r, named) for s, r in rows.items()]])
    if not words_only and (seats or any(c[0] == OHCR and c[4] for c in q.chunks)):
        seats_out()
    itemslots, saveremap = _lib()[1:]
    skilled = {}   # ({item uuid: (kind, index)}: the ones with a word of their own)
    for n, u in (items or {}).items():
        ki = itemslots.index_of_id(n)
        if ki and ki[0] in saveremap.MASTERY_KINDS and ki[1] < MASTERY_SLOTS:
            skilled[u] = ki

    def larger(a, b):
        """Two mastery lists as one: the larger value of each."""
        out = dict(a)
        for who, pts in b:
            out[who] = max(pts, out.get(who, 0))
        return sorted(out.items())
    for e in p.of(OHCR):
        if 'rows' in e and e['char'] in {*map(saveparts.seat_uuid, PROXY_SEATS), *(seats or {}).values()}:
            kinds = {(itemslots.index_of_id(struct.unpack_from('>I', e['rows'], 4 * s)[0]) or (None,))[0] for s in range(EQUIP_SLOTS)}
            kinds |= {(itemslots.index_of_id(n) or (None,))[0] for n, u in (items or {}).items() if u in {x for _s, x in e['equips']}}
            words = [(u, struct.unpack_from('>I', e['rows'], ROW_MASTERY + 4 * i)[0]) for u, (kind, i) in skilled.items() if kind in kinds]
            e['mastery'] = larger(e['mastery'], [w for w in words if w[1]])
    named = {n: u for n, u in p.numbered('character')}
    for s, u in ({} if words_only else {**named, **(seats or {})}).items():
        es = p.of(OHCR)
        e, own = (next((e for e in es if e['char'] == who), None) for who in (saveparts.seat_uuid(s), u))
        if e is None and s in (seats or {}) and p.has(OHCR) and any(charsave.read_rows(p.stock, s)):   # (the exe took them for somebody
            e = _row_entry(saveparts.seat_uuid(s), charsave.read_rows(p.stock, s), items or {})   # else's; the block's stay as they were)
            es.append(e)
        if s not in PROXY_SEATS or e is None or own is e or own is not None and 'raw' in own:
            continue
        if own is not None and 'rows' in e:
            own['mastery'] = e['mastery'] = larger(own['mastery'], e['mastery'])
        if own is None or played(e) > played(own):   # (what the old game had at the seat is that character's)
            if own is not None:
                if p.has(OHRN) and 'rows' in e:   # (the game read the record, and played the character at its seat: what it wore of a mod
                    rows, full = bytearray(e['rows']), {k for k, _u in e['equips']}   # that was off was taken off it, and only `own` has it)
                    for k, iu in own['equips']:
                        if k < EQUIP_SLOTS and k not in full and struct.unpack_from('>I', rows, 4 * k)[0] in ((0, BARE_HAND) if k < 2 else (0,)):
                            struct.pack_into('>I', rows, 4 * k, 0)
                            e['equips'].append((k, iu))
                    e['rows'] = bytes(rows)
                es.remove(own)
            e['char'] = u
        else:
            es.remove(e)
    inside = {u for k, n, u in next((decode_ohmt(c[3])['numbers'] for c in q.chunks if c[0] == OHMT), []) if k == KIND_ITEM and n < INVENTORY_SIZE}
    records = dict(levels)
    for c in q.chunks:
        tag, ver, _f, data, es = c
        if tag == OHMT:   # (the block's numbers of that time)
            continue
        if tag == CHUU:
            for e in decode_chuu(data):
                records[e['uuid']] = {**e, **merge_record(e, records.get(e['uuid'], e))}
            continue
        if es is None:   # (one these tools don't know: whole or not at all)
            if not p.has(tag):
                p.chunks.append(c)
            elif notes is not None and data != next(x[3] for x in p.chunks if x[0] == tag):
                notes.append('%s kept aside stay in chunks.bin beside the save: it has newer ones' % (
                    'the custom palettes' if tag == b'OHPL' else 'some settings (%s)' % tag.decode('latin-1')))
            continue
        if not es:
            continue
        to = mine(tag, c)
        if tag == OHIT:
            have = {e['item']: e for e in to[4]}
            block = {u: p.stock[OFF_INVENTORY + n] for n, u in p.numbered('item') if n < INVENTORY_SIZE}
            steady = {u for n, u in p.numbered('item') if (items or {}).get(n) == u}   # (at the number the old game had it at)
            for e in es:
                m = have.get(e['item'])
                if m is None:
                    # (one the old game had: its count there is the newer one, also when none is left)
                    to[4].append(dict(e, byte=block[e['item']] if e['item'] in inside and e['item'] in steady else max(e['byte'], block.get(e['item'], 0))))
                    continue
                if e['item'] not in inside:   # (the old game never had it)
                    m['byte'] = max(m['byte'], e['byte'])
                m['mastery'] = larger(m['mastery'], e['mastery'])
        elif tag == OHEN:
            have = {e['enemy']: e for e in to[4]}
            block = {u: struct.unpack_from('>I', p.stock, OFF_KILLS + 4 * n)[0] for n, u in p.numbered('enemy') if n < KILL_SLOTS}
            for e in es:
                if e['enemy'] in have:
                    have[e['enemy']]['kills'] = max(have[e['enemy']]['kills'], e['kills'])
                else:
                    to[4].append(dict(e, kills=max(e['kills'], block.get(e['enemy'], 0))))
        elif tag == OHEQ:
            def slot(e, v):
                return e['slot'][0] if v == 1 else struct.unpack_from('>H', e['slot'])[0]
            have = {(e['char'], slot(e, to[1])) for e in to[4]}
            officials = {official_uuid('character', n): n for n in OFFICIAL_CHARACTERS}
            for e in es:
                n, s = officials.get(e['char']), slot(e, ver)
                w = struct.unpack_from('>I', p.stock, OFF_EQUIP + (n - 1) * EQUIP_ROW + s * 4)[0] if n and s < EQUIP_SLOTS else 0
                if (e['char'], s) not in have and (not w or s < 2 and w == BARE_HAND) and (to[1] != 1 or s < 256):
                    to[4].append(dict(e, slot=bytes([s, 0, 0, 0]) if to[1] == 1 else struct.pack('>HH', s, 0)))
        else:   # (OHCR and the other ones by character)
            have = {e['char']: e for e in to[4]}
            for e in es:
                m = have.get(e['char'])
                if tag == OHCR and m is not None and 'rows' in m and 'rows' in e:   # (whichever life stays)
                    m['mastery'] = e['mastery'] = larger(m['mastery'], e['mastery'])
                if m is not None and (tag != OHCR or 'raw' in m or played(m) >= played(e)):
                    continue
                if to[1] != ver and tag != OHCR:   # (another layout of it: left out, the file kept aside has it)
                    if notes is not None:
                        notes.append("a character's %s kept aside could not be brought in: they stay in chunks.bin beside the save" % (
                            'skill sets' if tag == b'OHSK' else 'settings'))
                    continue
                if m is not None:
                    to[4].remove(m)
                to[4].append(e)
    if skilled:   # (the game's own characters: their words in the block)
        kind_of = {u: k for u, (k, _i) in skilled.items()}
        users, numbers = saveremap.mastery_users(p.stock), {n: official_uuid('character', n) for n in OFFICIAL_CHARACTERS}
        for e in p.of(OHEQ):
            for n, u in numbers.items():
                if u == e['char'] and e['item'] in kind_of:
                    users[kind_of[e['item']]].add(n)
        have = {e['item']: e for e in p.of(OHIT)}
        block = {u: p.stock[OFF_INVENTORY + n] for n, u in p.numbered('item') if n < INVENTORY_SIZE}
        for n, u in sorted(items.items()):
            words = item_mastery_from_stock(p.stock, n, users, numbers) if u in skilled else ()
            if not words:
                continue
            if u not in have:
                have[u] = {'item': u, 'byte': block.get(u, 0), 'pad': bytes(3), 'mastery': []}
                mine(OHIT, [OHIT, OHIT_VERSION, FLAG_REQUIRED, b'', []])[4].append(have[u])
            have[u]['mastery'] = larger(have[u]['mastery'], words)
        if not words_only:
            p.stock = without_read_words(p.stock, [(KIND_ITEM, n, u) for n, u in items.items()], users)
    if records:
        c = next((c for c in p.chunks if c[0] == CHUU), None)
        entries = decode_chuu(c[3]) if c else []
        have = {e['uuid']: e for e in entries}
        for n, u in p.numbered('chapter'):   # (one the save has in its block alone: an entry would stand against it)
            if u in records and u not in have and FIRST_MOD <= n <= STOCK_CHAPTERS:
                r, (keys, flags) = stock_record(p.stock, n)
                have[u] = dict(r, uuid=u, bgm=keys, bgm_flags=flags, music=None)
                entries.append(have[u])
        for u, r in sorted(records.items()):
            if u in have:
                have[u].update(merge_record(have[u], r))
                if not any(have[u]['bgm']) and not any(have[u]['bgm_flags']) and 'bgm' in r:
                    have[u].update(bgm=r['bgm'], bgm_flags=r['bgm_flags'])
            elif not is_default(r) or any(r.get('bgm', ())) or any(r.get('bgm_flags', ())):
                entries.append({'bgm': [0, 0, 0], 'bgm_flags': [0, 0, 0], 'music': None, **r, 'uuid': u})
        if c is None and entries:
            c = [CHUU, 1, FLAG_REQUIRED, b'', None]
            p.chunks.append(c)
        if c is not None:
            c[3] = encode_chuu(entries)
    return p.build()


def finish_taken_over(save, content, xuid, identity_path):
    """At a start of OpenHoD: taken_over's bytes written into the save (its original kept as .bak), and what was beside it set aside
    -> [report line]. Done again after being cut off, it changes nothing more."""
    (ext, cj), np, notes = paths(content, xuid), numbers_path(content, xuid), []
    with open(save, 'rb') as f:
        b = f.read()
    try:
        got = taken_over(b, np, ext, cj, read_identity(identity_path), notes,
                         lambda record: _lib()[2].old_characters(content, xuid, np, ext, record))
    except (ConvertError, ValueError, struct.error):   # (a save of a newer game: never a reason to refuse a start)
        got = None
    if got is None:
        return []
    out, loose, _record = got
    if out != b:
        write_with_backup(save, out, False)
        was, now = ([c for c in split_save(x)[1] if c[0] != OHMT] for x in (b, out))
        if was != now:   # (else only names for the numbers in its block)
            notes.append('what the old game had beside your save was brought into it')
    saveremap = _lib()[2]
    try:   # (first: with it gone nothing is brought in again; while it is held the others stay, or the next time couldn't tell old lives)
        saveremap._move_aside(np, aside_name(np, 'used'))
    except OSError:
        saveremap.mark_converted(np, b)
        return [WARNING + n for n in notes]
    if os.path.isfile(ext):
        saveremap._move_aside(ext, aside_name(ext, 'used'))
    if os.path.isfile(cj):
        shutil.copy2(cj, aside_name(cj, 'used'))
        if loose:
            saveremap._write_atomic(cj, chapters_json_text(xuid, loose, True).encode('utf-8'))
        else:
            _io().remove(cj)
    return [WARNING + n for n in notes]


def plan_to_stock(save_bytes, identity, chapters_json_recs, xuid):
    """(stock bytes, chunks.bin bytes or None, merged chapters.json recs or None, report lines, numbers.json numbering
    or None)."""
    stock, chunks = split_save(save_bytes)
    if chunks is None:
        return stock, None, None, ['the save is already a stock save: nothing to convert'], None
    check_chunks(chunks)
    report = ['%d chunk(s) kept aside: %s' % (len(chunks), ', '.join(t.decode('latin-1') for t, _, _, _ in chunks))]
    stock, numbers, more = stock_numbering(stock, chunks)
    report += more
    by_uuid = {u: n for n, u in identity.items()}
    recs = dict(chapters_json_recs)
    unmatched = 0
    changed = False
    # (a level the save's own numbering has in the block: its records go there and nowhere else, whatever number it has now. At that one
    # nothing would name them, and the next level installed there would get them)
    inside = {u: n for u, n in ((numbers or {}).get('chapter') or {}).items() if FIRST_MOD <= n < FIRST_PROXY}
    block = bytearray(stock)
    for tag, _, _, data in chunks:
        if tag != CHUU:
            continue
        for e in decode_chuu(data):
            if e['uuid'] in inside:   # (as OpenHoD reads them: from here, not from the block)
                _lib()[2]._put_level(block, inside[e['uuid']], e, (e['bgm'], e['bgm_flags']))
                continue
            n = by_uuid.get(e['uuid'])
            if n is None or not FIRST_PROXY <= n <= LAST:   # (chapters.json ends at 99)
                unmatched += n is None or n > LAST
                continue
            mine = {k: e[k] for k in ('cleared', 'high_score', 'best_time')}
            recs[n] = merge_record(recs[n], mine) if n in recs else mine
            changed = True
    if unmatched:
        report.append('%d chapter record(s) have no chapter number up to 99 in identity.txt: kept in chunks.bin only'
                      % unmatched)
    if numbers is not None:   # (and the numbers the records in chapters.json are at: read later by this record, not by another start's)
        at = numbers.setdefault('chapter', {})
        for n in recs:
            if n in identity and identity[n] not in at and n not in at.values():
                at[identity[n]] = n
        if not at:
            del numbers['chapter']
    return bytes(block), chunks_bytes(chunks), (recs if changed else None), report, numbers


def plan_to_openhod(save_bytes, kept_chunks, identity, chapters_json_recs, numbers=None, filed=()):
    """(new save bytes, report lines). numbers: the save's numbers.json numbering ({kind: {uuid: number}}) or None. filed: the
    rows of characters without a seat (seat_characters). chapters_json_recs: by chapter number, or by UUID where that is known."""
    stock, chunks = split_save(save_bytes)
    if chunks is not None:
        raise ConvertError('the save already has an OpenHoD extension area: nothing to convert')
    stock = without_ext_words(stock)   # (older tools' "to stock" left them there, and the kept entries would give way to them)
    chunks = list(kept_chunks)
    check_chunks(chunks)
    report = []
    if numbers:   # (what older tools left out of the record, wherever it comes from: a start, an import, by hand)
        numbers, filed = own_weapons(stock, numbers, filed)
    if chunks:
        report.append('%d chunk(s) put back from chunks.bin' % len(chunks))
    chapter_at = chapter_uuids(identity, numbers)
    entries, chuu_at = [], None
    for i, (tag, _, _, data) in enumerate(chunks):
        if tag == CHUU:
            entries, chuu_at = decode_chuu(data), i
    have = {e['uuid']: e for e in entries}
    # (the levels whose music choice the block had when the kept chunks were made: only for those is none there a choice taken back)
    held = next(({u for k, n, u in decode_ohmt(d)['numbers'] if k == KIND_CHAPTER and n < FIRST_PROXY} for t, _, _, d in chunks if t == OHMT), None)
    added = merged = unmatched = 0

    def put(u, r, bgm=None):
        # a kept CHUU entry and a newer stock-route record: the better value per field (merge_record); BGM picks
        # from the stock block are the newest ones (the fork writes 12-32 there too)
        nonlocal added, merged
        e = have.get(u)
        if e is None:
            e = {'uuid': u, 'high_score': r['high_score'], 'best_time': r['best_time'], 'bgm': [0, 0, 0],
                 'bgm_flags': [0, 0, 0], 'cleared': r['cleared'], 'music': None}
            entries.append(e)
            have[u] = e
            added += 1
        else:
            e.update(merge_record(e, r))
            merged += 1
        if bgm is not None and (any(bgm[0]) or any(bgm[1]) or held is None or u in held):
            e['bgm'], e['bgm_flags'] = bgm

    # chapters 12-32 in the stock block: a save with an area has their records in CHUU (the fork resets the stock
    # bytes of every non-official 12-32 chapter with a UUID at such a load), so they go into CHUU here
    for n in range(FIRST_MOD, FIRST_PROXY):
        u = chapter_at.get(n)
        if u is None:
            continue
        r, bgm = stock_record(stock, n)
        if is_default(r) and bgm == ([0, 0, 0], [0, 0, 0]) and u not in have:
            continue
        put(u, r, bgm)
    for n in sorted(chapters_json_recs, key=str):
        u = n if isinstance(n, str) else chapter_at.get(n)
        if u is None:
            unmatched += 1
            continue
        put(u, chapters_json_recs[n])
    if added:
        report.append('%d chapter record(s) added (chapters 12-32 from the save, 33-99 from chapters.json)' % added)
    if merged:
        report.append('%d chapter record(s) merged with the kept OpenHoD record (the better value per field)'
                      % merged)
    if unmatched:
        report.append('%d chapters.json record(s) have no chapter UUID in identity.txt: left in chapters.json'
                      % unmatched)
    if entries or chuu_at is not None:
        chuu = (CHUU, 1, FLAG_REQUIRED, encode_chuu(entries))
        if chuu_at is None:
            chunks.append(chuu)
        else:
            chunks[chuu_at] = chuu
    if numbers is not None:
        report += openhod_numbering(stock, numbers, chunks, filed)
        stock = without_read_words(stock, numbers_to_ohmt(numbers), _lib()[2].mastery_users(stock))
    else:
        if any(t == OHMT for t, _, _, _ in chunks):   # (a kept numbering: the stock block may have moved since)
            chunks = [c for c in chunks if c[0] != OHMT]
            report.append('the kept OHMT is left out: without numbers.json the stock block\'s numbering is not known')
        report.append(NO_NUMBERS)
    if not chunks:
        report.append('nothing to add: the save stays a stock save (OpenHoD loads it as it is)')
        return stock, report
    return stock + build_area(chunks), report


def write_with_backup(path, data, dry):
    if dry:
        return None
    bak, tmp, whole = None, path + '.tmp', False

    def unchanged():   # (another program wrote the save meanwhile: that one has no copy)
        if bak and not filecmp.cmp(path, bak, shallow=False):
            raise OSError('another program changed the save meanwhile: close it and try again')
    try:
        if os.path.exists(path):
            bak = aside_name(path, 'bak')
            shutil.copy2(path, bak)
            whole = True
        with open(tmp, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        _io().replace(tmp, path, before=unchanged)
    except BaseException:   # (no half file, no half copy, and no copy of a save that is as it was: only one that is the same to the byte)
        filecmp.clear_cache()   # (it remembers an answer by size and time: a new save of the same moment and size would pass for the old one)
        for p in (tmp, bak):
            try:
                if p and os.path.exists(p) and (p == tmp or not whole or filecmp.cmp(path, bak, shallow=False)):
                    _io().remove(p)
            except OSError:
                pass
        raise
    return bak


def write_aside(path, data, dry):
    if dry:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):   # (its copy first, on the disk like the new one: whatever breaks off leaves one of the two whole)
        st, old = os.stat(path), aside_name(path, 'old')
        with open(path, 'rb') as f:
            was = f.read()
        _io().write_whole(old, was)
        os.utime(old, ns=(st.st_atime_ns, st.st_mtime_ns))
        try:
            _io().write_whole(path, data)
        except OSError:   # (nothing was replaced: no copy of it either)
            _io().remove(old)
            raise
    else:
        _io().write_whole(path, data)


def numbers_path(content, xuid):
    """The proxy route's record of the save's numbering (saveremap.snapshot_path for a save in the game's layout)."""
    return os.path.join(content, 'hodmods', '_profiles', xuid.upper(), 'numbers.json')


def read_numbers(content, xuid, save=None):
    """The save's numbers.json numbering, or None (no file). ConvertError when it can't be read, or when it holds an unfinished
    change and `save`, the save's bytes, isn't given to tell which side of it the save is on."""
    _, _, saveremap = _lib()
    try:
        snap = saveremap.load_snapshot(numbers_path(content, xuid))
    except saveremap.RemapError as e:
        raise ConvertError(str(e)) from None
    if snap is None:
        return None
    if snap.get('pending') and save is not None:
        numbers = saveremap.resolve_pending(snap, saveremap.sha256(save))
        return numbers and saveremap.known_rows(numbers)
    if snap.get('pending'):
        raise ConvertError('numbers.json holds an unfinished change (start the Mod Loader once on the stock route, '
                           'or remove it)')
    return saveremap.known_rows(snap['numbers'])   # (a record older tools wrote: what they left out)


def to_stock(save, content, xuid, identity_path=None, dry=False):
    ext_path, cj_path = paths(content, xuid)
    with open(save, 'rb') as f:
        b = f.read()
    _, _, saveremap = _lib()
    ident, notes, left, before, record = read_identity(identity_path), [], False, {}, None
    np, sha, src = numbers_path(content, xuid), saveremap.sha256(b), b
    if len(b) > STOCK_SIZE:
        before = levels_beside(cj_path, notes, dry)
        try:
            got = taken_over(b, np, ext_path, cj_path, ident, notes, lambda record: saveremap.old_characters(content, xuid, np, ext_path, record))
        except (ConvertError, ValueError, struct.error):   # (a chunk of a newer game's; a damaged one is refused below)
            got = None
        # A conversion sets the save's numbers.json aside (.used-*). With one there the records are in CHUU already, and what older
        # tools left in chapters.json may be at other levels' numbers by now: only what has no name (has_nameless) stays.
        used = os.path.isdir(os.path.dirname(np)) and any(n.startswith('numbers.json.used-') for n in os.listdir(os.path.dirname(np)))
        if got is not None:
            left = bool(before)
            src, before, record = got
        elif used and before and not has_nameless(cj_path):
            left, before = True, {}
    stock, kept, recs, report, numbers = plan_to_stock(src, ident, before, xuid)
    report += [WARNING + n for n in notes]
    if kept is not None and not identity_path:
        report.insert(0, NO_IDENTITY)
    if kept is None:
        return report
    write_aside(ext_path, kept, dry)
    report.append('chunks kept in %s' % ext_path)
    if left:
        report.append('what was in %s before is kept beside it (.old-)' % cj_path)
        recs = before if recs is None else recs
    text = chapters_json_text(xuid, recs) if recs is not None else None
    was = None   # (chapters.json as it is now)
    if text is not None:
        if os.path.isfile(cj_path) and not dry:
            shutil.copy2(cj_path, aside_name(cj_path, 'old'))
            with open(cj_path, 'rb') as f:
                was = f.read()
        report.append('chapters 33-99 written to %s' % cj_path)
    if numbers is not None:
        report.append('numbers.json written to %s (the proxy route\'s remap takes over from it)' % np)
    if numbers is None or dry:
        if text is not None and not dry:
            saveremap._write_atomic(cj_path, text.encode('utf-8'))
        try:
            bak = write_with_backup(save, stock, dry)
        except OSError:
            if text is not None:
                if was is None:
                    _io().remove(cj_path)
                else:
                    saveremap._write_atomic(cj_path, was)
            raise
    else:
        # The change is written down first, then the save, then what goes with it. Cut off before the save: nothing has happened
        # (drop_unfinished_to_stock); after it: the next start finishes it (settle_levels).
        if os.path.exists(np):
            shutil.copy2(np, aside_name(np, 'old'))
        pending = {'to': numbers, 'save_sha256_before': sha, 'to_stock': True}
        if text is not None:
            pending.update(levels=text, levels_before=saveremap._file_sha(cj_path))
        try:
            saveremap.write_snapshot(np, record, sha, pending=pending)
            bak = write_with_backup(save, stock, dry)
        except OSError:
            saveremap.drop_unfinished_to_stock(np)
            raise
        try:
            if text is not None:
                saveremap._write_atomic(cj_path, text.encode('utf-8'))
            saveremap.write_snapshot(np, numbers, saveremap.sha256(stock))
        except OSError as e:
            report.append('the files beside the save are finished at the next start (%s)' % e)
    report.append('save written as stock (%d bytes)%s' % (len(stock), ', original kept as %s' % bak if bak else ''))
    return report


def to_openhod(save, content, xuid, identity_path=None, dry=False, now=None):
    """The save made an OpenHoD one -> report lines. now: this start's numbering (record_first), at a start of the game."""
    ext_path, cj_path = paths(content, xuid)
    with open(save, 'rb') as f:
        b = f.read()
    if not identity_path:
        raise ConvertError(NO_IDENTITY + '; to-openhod needs it (chapters 12-32 would lose their records at the '
                           'first OpenHoD load)')
    if not dry and len(b) == STOCK_SIZE and os.path.isfile(numbers_path(content, xuid)):
        import hashlib
        try:
            _lib()[2].settle_levels(numbers_path(content, xuid), cj_path, hashlib.sha256(b).hexdigest())
        except _lib()[2].RemapError as e:
            raise ConvertError(str(e)) from None
    kept = []   # (read after settle_levels: that sets a replaced save's aside)
    if os.path.isfile(ext_path):
        with open(ext_path, 'rb') as f:
            kept = parse_chunk_list(f.read())
    numbers, src, filed, notes = read_numbers(content, xuid, b), b, [], []
    record = numbers
    if numbers and len(b) == STOCK_SIZE:
        try:
            charsave, saveparts = _char_libs()
            have = next((d for t, v, _f, d in kept if t == OHCR and v == 1), b'')
            try:
                have = {e['char'] for e in saveparts._dec_ohcr(have, 1)}
            except ValueError:   # (a kept chunk that can't be read stays as it is)
                have = set()
            since = time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(os.path.getmtime(ext_path))) if have else ''
            numbers, filed, notes = charsave.kept_rows(content, xuid, save, numbers, have, since)
        except OSError as e:   # (another program holds a file: not converted without it, a later start takes no second look)
            raise ConvertError("the characters kept beside the save can't be read now (%s): try again" % e) from None
        if now is not None:
            src, numbers = record_first(b, host_weapons(b, numbers, filed), now)
    ident, levels = read_identity(identity_path), levels_beside(cj_path, notes, dry)
    out, report = plan_to_openhod(src, kept, ident, levels, numbers, filed)
    if numbers and now is not None and len(b) == STOCK_SIZE:
        out = give_own_weapons(out, b, record, numbers, kept, filed, now)
    report = [WARNING + n for n in notes] + report
    if out == b[:STOCK_SIZE] and len(b) == STOCK_SIZE:
        return report
    if len(out) == STOCK_SIZE:   # (nothing for an extension area: left to the remap, which moves its numbers)
        return report
    bak = write_with_backup(save, out, dry)
    np = numbers_path(content, xuid)
    if numbers is not None and os.path.isfile(np):
        # (OHMT holds the numbering now; an OpenHoD save has no numbers.json: the start's remap leaves it to the game,
        # and a later to-stock writes a new one)
        if not dry:
            try:   # (first, as in finish_taken_over)
                _lib()[2]._move_aside(np, aside_name(np, 'used'))
            except OSError as e:
                _lib()[2].mark_converted(np, b)
                return report + ['numbers.json could not be set aside (%s): the next start does it' % e,
                                 'save written for OpenHoD (%d bytes)%s' % (len(out), ', original kept as %s' % bak if bak else '')]
        report.append('numbers.json set aside (the save\'s OHMT holds its numbering now)')
    if not dry and os.path.isfile(ext_path):
        try:   # (the save is made: what can't be set aside now is replaced by the next "to stock")
            _lib()[2]._move_aside(ext_path, aside_name(ext_path, 'used'))  # put back: not merged in twice
        except OSError as e:
            report.append('%s could not be set aside (%s)' % (ext_path, e))
    if not dry and levels:
        named = chapter_uuids(ident, numbers)
        try:
            shutil.copy2(cj_path, aside_name(cj_path, 'used'))
            rest = {n: r for n, r in levels.items() if n not in named}
            if rest:
                with open(cj_path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
                    f.write(chapters_json_text(xuid, rest, True))
                _io().replace(cj_path + '.tmp', cj_path)
            else:
                _io().remove(cj_path)
        except OSError:   # (held by another program: "to stock" sets it aside)
            pass
    report.append('save written for OpenHoD (%d bytes)%s' % (len(out), ', original kept as %s' % bak if bak else ''))
    if bak:   # (what the player may want the old save for)
        report = [t + '. The save as it was: %s' % bak if t.startswith(WARNING) and '"Characters from an old save"' in t else t for t in report]
    return report


def show(save):
    with open(save, 'rb') as f:
        b = f.read()
    stock, chunks = split_save(b)
    lines = ['stock block: %d bytes' % len(stock)]
    if chunks is None:
        return lines + ['no extension area (a stock save)']
    for tag, v, flags, data in chunks:
        lines.append('chunk %s v%d%s: %d bytes' % (tag.decode('latin-1'), v, ' required' if flags & 1 else '',
                                                   len(data)))
        if tag == CHUU:
            for e in decode_chuu(data):
                lines.append('  %s: cleared %s, high score %s, best time %s' % (e['uuid'], e['cleared'],
                                                                              e['high_score'], e['best_time']))
        elif tag == OHMT:
            m = decode_ohmt(data)
            lines.append('  written by %s; last chapter %s; selected character %s; %d number(s)'
                         % (m['stamp'], m['last_chapter'], m['selected_character'], len(m['numbers'])))
            for k, n, u in m['numbers']:
                lines.append('  %s %d %s' % (KIND_WORDS[k], n, u))
        elif tag == OHIT:
            for e in decode_ohit(data):
                lines.append('  item %s: byte 0x%02X, mastery %s' % (e['uuid'], e['byte'], e['mastery']))
    return lines


def repair(save, content, xuid, record_path, dry=False):
    """The mastery of mods' items for a save that finish_taken_over handled before it read the old words (tools main of 25 Dec 2026, 02:30 to the
    fix): record_path is the numbers.json.used-* of that start. The larger value wins, nothing else changes -> [report line]."""
    saveremap, saveparts = _lib()[2], _char_libs()[1]
    with open(save, 'rb') as f:
        b = f.read()
    snap = saveremap.load_snapshot(record_path)
    if not is_openhod(b) or not (snap or {}).get('numbers'):
        raise ConvertError('it takes an OpenHoD save and its numbers.json.used- file')
    record = saveremap.known_rows(snap['numbers'])
    out = add_kept(b, [], {}, seats={n: u for u, n in (record.get('character') or {}).items()}, items=_items_of(record), words_only=True)
    was, now = (saveparts.read(x)['items'] for x in (b, out))
    more = [u for u in now if now[u]['mastery'] != was.get(u, {'mastery': 0})['mastery']]
    if not more:
        return ['nothing to repair']
    write_with_backup(save, out, dry)
    return ['the mastery of %d item(s) is back' % len(more)]


def main(argv):
    ap = argparse.ArgumentParser(description='Convert a HoD save between stock and OpenHoD.')
    ap.add_argument('mode', choices=['to-stock', 'to-openhod', 'repair', 'show'])
    ap.add_argument('save')
    ap.add_argument('--content', help='the content root (hodmods\\_save_ext and hodmods\\_chapters live there)')
    ap.add_argument('--xuid', help="the profile's XUID folder name")
    ap.add_argument('--identity', help='hodmods\\identity.txt (chapter number -> UUID)')
    ap.add_argument('--record', help='repair: the numbers.json.used-* file')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args(argv)
    try:
        if a.mode == 'show':
            lines = show(a.save)
        elif a.mode == 'repair':
            if not a.record:
                ap.error('repair needs --record')
            lines = repair(a.save, a.content, a.xuid, a.record, a.dry_run)
        else:
            if not a.content or not a.xuid:
                ap.error('%s needs --content and --xuid' % a.mode)
            fn = to_stock if a.mode == 'to-stock' else to_openhod
            lines = fn(a.save, a.content, a.xuid, a.identity, a.dry_run)
    except (ConvertError, OSError, ValueError) as e:
        print('saveconvert: refused: %s (nothing written)' % e)
        return 1
    for line in lines:
        print('saveconvert: ' + line)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
