"""FMOD FSB5 Vorbis samples rebuilt as Ogg Vorbis files (pure Python), for ffmpeg to decode: Gestalt's AudioClips
(hodlib/pcgames.py), and any other FSB5 bank later. docs/research/ROM_ART_RECIPES.md section 16.

FSB5 keeps a Vorbis sample as its audio packets only (each a u16 size and its bytes) and names its setup header by a
CRC-32 in the sample's chunk 11; the three Vorbis headers are left out. They are put back here: the id header from
the sample's channels and rate (FMOD's block sizes are always 256 and 2048), a comment header with no comments, and
the setup header from FMOD's table of them (fsb5/vorbis_headers.bin: python-fsb5's table, MIT license, credited in
fsb5/LICENSE.txt). Each audio packet gets the granule position Vorbis gives it (from its block size and the one
before), the last one the sample's own length when that is shorter (the decoder then drops the padding at the end),
and the packets go into Ogg pages, the first audio packet on a page of its own (granule 0: ffmpeg, reading a page
where every audio packet is, counts the first as 128 samples long and cuts that much off the end otherwise).

The block size of a packet is read from the setup header's modes, which are at its end: they are found by reading it
backward from the framing bit (as ffmpeg's Vorbis parser and liboggz do), so the codebooks before them need not be
parsed. Everything read from a bank is checked before it is used (banks are untrusted input).
"""
import os
import struct
import zlib

TABLE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fsb5", "vorbis_headers.bin")
BLOCKS = (256, 2048)       # (FMOD's Vorbis encoder: short and long block sizes)
VENDOR = b"HoD Tools FSB5 rebuild"
PAGE_BODY = 4096           # (a page is closed once its body reaches this, as libogg's ogg_stream_pageout does)
MAX_OUT = 64 << 20

_table = None


class Fsb5VorbisError(ValueError):
    pass


def _need(ok, msg):
    if not ok:
        raise Fsb5VorbisError(msg)


def table():
    """{crc32: setup header bytes} from fsb5/vorbis_headers.bin, read once."""
    global _table
    if _table is None:
        try:
            with open(TABLE_FILE, "rb") as f:
                raw = f.read()
        except OSError as e:
            raise Fsb5VorbisError("FMOD's table of Vorbis setup headers (tools/hodlib/fsb5/vorbis_headers.bin) "
                                  "can't be read: %s" % e) from None
        _need(len(raw) >= 20 and raw[:8] == b"HODFSB5V", "fsb5/vorbis_headers.bin is not the table")
        ver, count, crc = struct.unpack_from("<III", raw, 8)
        _need(ver == 1, "fsb5/vorbis_headers.bin: version %d is not read" % ver)
        try:
            packed = zlib.decompress(raw[20:])
        except zlib.error:
            packed = b""
        _need(zlib.crc32(packed) == crc, "fsb5/vorbis_headers.bin is damaged")
        out, at = {}, 0
        while at < len(packed):
            _need(at + 8 <= len(packed), "fsb5/vorbis_headers.bin is damaged")
            key, n = struct.unpack_from("<II", packed, at)
            _need(at + 8 + n <= len(packed), "fsb5/vorbis_headers.bin is damaged")
            out[key] = packed[at + 8:at + 8 + n]
            at += 8 + n
        _need(len(out) == count, "fsb5/vorbis_headers.bin is damaged")
        _table = out
    return _table


def setup_modes(setup):
    """The block flags (0 short, 1 long) of a Vorbis setup header's modes, read backward from its end."""
    _need(len(setup) > 16 and setup[:7] == b"\x05vorbis", "not a Vorbis setup header")
    total = len(setup) * 8

    def bit(i):   # (the i-th bit read backward from the end: its last byte's top bit first)
        b = len(setup) - 1 - (i >> 3)
        return (setup[b] >> (7 - (i & 7))) & 1

    def bits(i, n):   # (a field read backward: its top bit first)
        v = 0
        for k in range(n):
            v = (v << 1) | bit(i + k)
        return v

    pos = 0
    while pos < total - 97 and not bit(pos):
        pos += 1
    _need(pos < total - 97, "a Vorbis setup header without its framing bit")
    framing = pos + 1
    pos, count, found = framing, 0, 0
    while total - pos >= 97:
        if bits(pos, 8) > 63 or bits(pos + 8, 16) or bits(pos + 24, 16):
            break
        pos += 41
        count += 1
        if count > 64:
            break
        if bits(pos, 6) + 1 == count:
            found = count
    _need(found, "a Vorbis setup header whose modes were not found")
    flags = [0] * found
    pos = framing
    for m in range(found - 1, -1, -1):
        flags[m] = bit(pos + 40)
        pos += 41
    return flags


def id_header(channels, rate):
    return (b"\x01vorbis" + struct.pack("<IBIiii", 0, channels, rate, 0, 0, 0)
            + bytes([(BLOCKS[1].bit_length() - 1) << 4 | (BLOCKS[0].bit_length() - 1), 1]))


def comment_header():
    return b"\x03vorbis" + struct.pack("<I", len(VENDOR)) + VENDOR + struct.pack("<I", 0) + b"\x01"


def _crc_table():
    t = []
    for i in range(256):
        r = i << 24
        for _ in range(8):
            r = ((r << 1) ^ 0x04C11DB7) if r & 0x80000000 else (r << 1)
        t.append(r & 0xFFFFFFFF)
    return t


_CRC = _crc_table()


def ogg_crc(data):
    c = 0
    for b in data:
        c = ((c << 8) & 0xFFFFFFFF) ^ _CRC[((c >> 24) ^ b) & 0xFF]
    return c


def ogg_pages(packets, serial=1):
    """Ogg pages of one logical stream: packets is a list of (bytes, granule position or None, own page). A packet
    with own page starts and ends a page of its own (Vorbis's id header; the other two headers share the next)."""
    pages = []   # [flags, granule, segments, body]
    segs, body, gran, cont = [], bytearray(), -1, False

    def close():
        nonlocal segs, body, gran
        pages.append([1 if cont_now[0] else 0, gran, segs, bytes(body)])
        segs, body, gran = [], bytearray(), -1

    cont_now = [False]
    for data, g, own in packets:
        if own and segs:
            close()
            cont_now[0] = False
        lace = [255] * (len(data) // 255) + [len(data) % 255]
        at = 0
        for i, n in enumerate(lace):
            if not segs:
                cont_now[0] = cont
            segs.append(n)
            body += data[at:at + n]
            at += n
            last = i == len(lace) - 1
            if last:
                gran = g if g is not None else gran
            cont = not last
            if len(segs) == 255:
                close()
        if segs and (own or len(body) >= PAGE_BODY):
            close()
    if segs:
        close()
    _need(pages, "no packets")
    pages[0][0] |= 2
    pages[-1][0] |= 4
    out = bytearray()
    for seq, (flags, g, s, b) in enumerate(pages):
        head = (b"OggS" + struct.pack("<BBqIII", 0, flags, g, serial, seq, 0) + bytes([len(s)]) + bytes(s))
        page = bytearray(head + b)
        struct.pack_into("<I", page, 22, ogg_crc(page))
        out += page
        _need(len(out) <= MAX_OUT, "over %d MB as Ogg" % (MAX_OUT >> 20))
    return bytes(out)


def rebuild(channels, rate, crc, data, samples=0, what="the sample"):
    """An Ogg Vorbis file of an FSB5 Vorbis sample: its channels, rate, setup header CRC-32 (chunk 11), its data
    (u16 size + packet, ...; a size 0 or the end stops it) and its length in samples (0: not known)."""
    _need(1 <= channels <= 8 and 1000 <= rate <= 192000, "%s: %d channels at %d Hz" % (what, channels, rate))
    setup = table().get(crc)
    _need(setup is not None, "%s: its Vorbis setup header (CRC-32 %08X) is not in FMOD's table "
                             "(tools/hodlib/fsb5/vorbis_headers.bin)" % (what, crc))
    flags = setup_modes(setup)
    modebits = (len(flags) - 1).bit_length()
    packets = [(id_header(channels, rate), 0, True), (comment_header(), None, False), (setup, 0, False)]
    at, gran, prev, audio = 0, 0, 0, []
    while at + 2 <= len(data):
        n = struct.unpack_from("<H", data, at)[0]
        if not n:
            break
        _need(at + 2 + n <= len(data), "%s: damaged (a Vorbis packet runs past its data)" % what)
        p = data[at + 2:at + 2 + n]
        at += 2 + n
        _need(not p[0] & 1, "%s: damaged (a Vorbis packet that is not audio)" % what)
        mode = (p[0] >> 1) & ((1 << modebits) - 1)
        _need(mode < len(flags), "%s: damaged (a Vorbis packet's mode %d of %d)" % (what, mode, len(flags)))
        size = BLOCKS[flags[mode]]
        gran = gran + (size + prev) // 4 if prev else 0
        prev = size
        audio.append([p, gran, not audio])
    _need(audio, "%s has no Vorbis packets" % what)
    if 0 < samples < audio[-1][1]:
        audio[-1][1] = samples
    return ogg_pages(packets + [tuple(a) for a in audio])
