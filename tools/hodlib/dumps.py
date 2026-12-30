"""Reading the player's own game dumps: a PS1 disc (.iso, .cue/.bin or .chd), an NDS ROM (.nds), a GBA ROM (.gba) and
a PC-98 hard-disk image (.hdi or .nhd).

Game mods with a "resources" block (hodlib/resources.py) take a few files out of a dump the player owns, so the mod
itself holds none of that game's data. Everything here only reads: a dump is never changed, nothing is run, and every
size and offset read from a file is checked before it is used (a dump is untrusted input).

  open_dump(path, kind, temp_dir=None, progress=None, cancel=None) -> a Dump: .kind, .label (what was found, for messages), .ident {volume_id | game_code, ...},
                           .read_file(path) -> bytes, .read_range(offset, size) -> bytes (ROMs), .close()

PS1 discs: the data track's ISO 9660 file system, from
  .iso   2048-byte sectors (user data only)
  .bin   the first data track, 2352-byte raw sectors (MODE1 or MODE2 form 1), or 2048
  .cue   its first FILE line names the .bin (only the first track is read: the data track)
  .chd   MAME's compressed disc (v5, made by chdman createcd): a pure-Python reader (class Chd below), after MAME's
         src/lib/util/chd.cpp, chdcodec.cpp, huffman.cpp and cdrom.cpp (BSD-3-Clause, Aaron Giles and the MAME team).
         Codecs: cdzl (deflate), cdlz (LZMA), cdzs (zstd), plus zlib/lzma/zstd and uncompressed hunks. cdfl (FLAC) is
         only used by chdman for audio hunks, which no mod reads: such a hunk is refused with a message if one is ever
         asked for. A CHD with a parent (a diff file) is refused.
NDS ROMs: the NitroFS file system (FNT/FAT), game code at 0x0C. GBA ROMs: byte ranges, game code at 0xAC.
PC-98 hard-disk images: the first MS-DOS FAT12/FAT16 partition's files by path (class Pc98Hdi); no game code, so a
release is told by its files' sha256 (resources.py). Read into memory like a ROM when picked inside a zip.
DxLib games on the PC (dxlib-game: Rosenkreuzstilette, Freudenstachel): the player picks the game's .exe and its
install folder is read, files by path and on into the game's DxLib archives (hodlib/dxlib.py); no game code, as a
PC-98 disk; never from a zip.
GameMaker and Unity games on the PC (pc-game: Touhou Luna Nights, Gestalt: Steam & Cinder): the same, the engine
told by what is next to the program (data.win, or a <name>_Data folder); paths go on into data.win or a Unity
.assets file and give the art as frames (hodlib/pcgames.py).
PC games whose art is plain files (png-game: Cave Story+, La-Mulana): the player picks the game's .exe and its install
folder is read, files by path (hodlib/cavestory_lamulana.py); no game code; never from a zip.
Inti Creates games on the PC (inti-game: Bloodstained: Curse of the Moon 1 and 2, Grim Guardians: Demon Purge, Gal
Guardians: Servants of the Dark): the player picks the game's .exe and
its data folder is read, a file by the game's name for it, decrypted and unpacked (hodlib/inti.py); no game code;
never from a zip.
Konami's Steam Castlevania collections (Advance, Anniversary, Dominus): for a gba-rom, nes-rom or nds-rom source the
player may pick a collection's game.exe; the games it holds are read in memory (hodlib/m2collection.py, never written
to) and resources.identify takes the first one a mod accepts (_Collection.candidates). A Dominus game is its NitroFS
files by path (CollectionNds); its program code (ftc/) is not in the collection.
J2ME phone games (j2me-jar: Castlevania: Order of Shadows): the player picks the game's .jar, or a .zip holding one or
more .jar files; hodlib/j2me.py opens either itself (a .jar is a zip: it is not handed to open_zip below), reads its
numbered resources by name and gives game code OOS-J2ME (the build told by the .jar's sha256).

Any of them may also be picked inside a .zip (open_zip below): the zip must hold exactly one member with the kind's
extension (folders and extras such as .txt/.nfo/.sfv are ignored), or for a PS1 disc one .cue and the .bin it names.
Members are stored or deflate (the usual zip; bzip2 and LZMA are refused); an encrypted zip is refused, the member
count and file list size are checked from the zip's end record (found the way zipfile finds it, zip64's included)
before its file list is read, and a member's size is checked before it is read (no zip bombs): its declared size
within the cap and possible from its compressed size (stored: equal; deflate: at most 1032:1), then read in 1 MiB
chunks up to that size, and one that holds more or less is refused.
macOS extras (__MACOSX/ folders, "._" files) are ignored. A ROM member is read into memory; a disc member is copied
once into a temporary file in temp_dir (the Mod Loader's own data folder, swept at its start-up), deleted when the dump
is closed; progress(done, total, member) is told as it goes and cancel() returning True stops it. Names inside the
zip are only matched, never used as paths. The opened dump's .archive is {zip, member, sha256 (of the member), cue}.
7z and RAR are not read (Python has no reader for them): the message says to unzip it or use a .zip.
"""
import binascii
import hashlib
import ntpath
import os
import re
import struct
import tempfile
import time
import zipfile
import zlib

MAX_FILE = 64 << 20          # the largest single file a mod may take out of a dump
MAX_DIR_ENTRIES = 20000      # (an ISO directory tree or a NitroFS table larger than this is not a real game)
USER = 2048                  # user data in a CD sector


class DumpError(ValueError):
    """A dump that is not the expected kind, is damaged, or uses something this reader does not support."""


# ================================================================ CHD (MAME compressed hunks of data), version 5

CHD_TAG = b"MComprHD"
CD_FRAME = 2352 + 96          # a CD frame in a CHD: the raw sector, then its subcode
CD_SYNC = bytes([0x00] + [0xFF] * 10 + [0x00])
CHD_CODECS = {b"zlib", b"lzma", b"zstd", b"cdzl", b"cdlz", b"cdzs", b"cdfl", b"huff", b"flac"}
CT_NONE, CT_SELF, CT_PARENT = 4, 5, 6
CT_RLE_SMALL, CT_RLE_LARGE, CT_SELF_0, CT_SELF_1, CT_PARENT_SELF, CT_PARENT_0, CT_PARENT_1 = range(7, 14)


class _Bits:
    """MSB-first bit reader (MAME bitstream_in): reading past the end gives zero bits; overflow() tells."""

    def __init__(self, data):
        self.data, self.pos = data, 0      # pos in bits

    def peek(self, n):
        v = 0
        for i in range(n):
            p = self.pos + i
            byte = self.data[p >> 3] if (p >> 3) < len(self.data) else 0
            v = (v << 1) | ((byte >> (7 - (p & 7))) & 1)
        return v

    def read(self, n):
        v = self.peek(n)
        self.pos += n
        return v

    def overflow(self):
        return self.pos > len(self.data) * 8


class _Huffman:
    """MAME huffman_decoder<numcodes, maxbits> with import_tree_rle (the map's compression types: 16 codes, 8 bits)."""

    def __init__(self, numcodes, maxbits):
        self.numcodes, self.maxbits = numcodes, maxbits

    def import_tree_rle(self, bits):
        numbits = 5 if self.maxbits >= 16 else 4 if self.maxbits >= 8 else 3
        lengths = []
        while len(lengths) < self.numcodes:
            nb = bits.read(numbits)
            if nb != 1:
                lengths.append(nb)
                continue
            nb = bits.read(numbits)
            if nb == 1:
                lengths.append(1)
            else:
                lengths.extend([nb] * (bits.read(numbits) + 3))
        if len(lengths) != self.numcodes:
            raise DumpError("CHD map: damaged code table")
        # canonical codes (assign_canonical_codes)
        histo = [0] * 33
        for n in lengths:
            if n > self.maxbits:
                raise DumpError("CHD map: damaged code table")
            histo[n] += 1
        start = 0
        for n in range(32, 0, -1):
            nxt = (start + histo[n]) >> 1
            if n != 1 and nxt * 2 != start + histo[n]:
                raise DumpError("CHD map: damaged code table")
            histo[n], start = start, nxt
        self.lookup = [None] * (1 << self.maxbits)
        for code, n in enumerate(lengths):
            if n > 0:
                c = histo[n]
                histo[n] += 1
                shift = self.maxbits - n
                for i in range(c << shift, (c + 1) << shift):
                    self.lookup[i] = (code, n)
        if bits.overflow():
            raise DumpError("CHD map: truncated")

    def decode(self, bits):
        hit = self.lookup[bits.peek(self.maxbits)]
        if hit is None:
            raise DumpError("CHD map: damaged data")
        bits.pos += hit[1]
        return hit[0]


def _lzma_dict_size(hunkbytes):
    """The dictionary size MAME's LZMA codec uses (LzmaEncProps_Normalize, level 6 = 32 MiB, reduced to the hunk)."""
    d = 1 << 25
    if d > hunkbytes:
        for i in range(11, 31):
            if hunkbytes <= 2 << i:
                return 2 << i
            if hunkbytes <= 3 << i:
                return 3 << i
    return d


def _inflate(src, n):
    try:
        out = zlib.decompressobj(-15).decompress(src, n)
    except zlib.error as e:
        raise DumpError("CHD: damaged deflate hunk (%s)" % e) from None
    if len(out) != n:
        raise DumpError("CHD: a hunk did not decompress to its size (deflate)")
    return out


def _unlzma(src, n, hunkbytes):
    import lzma
    filt = [{"id": lzma.FILTER_LZMA1, "dict_size": _lzma_dict_size(hunkbytes), "lc": 3, "lp": 0, "pb": 2}]
    try:
        out = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=filt).decompress(src, n)
    except lzma.LZMAError as e:
        raise DumpError("CHD: damaged LZMA hunk (%s)" % e) from None
    if len(out) != n:
        raise DumpError("CHD: a hunk did not decompress to its size (LZMA)")
    return out


def _unzstd(src, n):
    try:
        from compression import zstd
    except ImportError:
        raise DumpError("this .chd is packed with zstd, which can't be read here: use the disc's .bin, or a .chd made with chdman's usual settings") from None
    try:
        out = zstd.ZstdDecompressor().decompress(src, max_length=n)
    except zstd.ZstdError as e:
        raise DumpError("CHD: damaged zstd hunk (%s)" % e) from None
    if len(out) != n:
        raise DumpError("CHD: a hunk did not decompress to its size (zstd)")
    return out


# CD-ROM ECC (P and Q parity), to rebuild the sectors whose ECC the CD codecs dropped (cdrom.cpp ecc_generate).
_ECC_F = [((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF for i in range(256)]
_ECC_B = [0] * 256
for _i in range(256):
    _ECC_B[_i ^ _ECC_F[_i]] = _i
_P_OFF = [[b + 86 * k for k in range(24)] for b in range(86)]
_Q_OFF = [[2 * ((44 * k + 43 * (b >> 1)) % 1118) + (b & 1) for k in range(43)] for b in range(52)]


def _ecc_generate(sector):
    """sector: a bytearray of 2352 bytes; writes its P (0x81C) and Q (0x8C8) parity in place."""
    mode2 = sector[15] == 2

    def src(off):
        return 0 if (mode2 and off < 4) else sector[12 + off]

    for rows, base, nbytes in ((_P_OFF, 0x81C, 86), (_Q_OFF, 0x81C + 172, 52)):
        for b, row in enumerate(rows):
            v1 = v2 = 0
            for off in row:
                x = src(off)
                v1 ^= x
                v2 ^= x
                v1 = _ECC_F[v1]
            v1 = _ECC_B[_ECC_F[v1] ^ v2]
            v2 ^= v1
            sector[base + b] = v1
            sector[base + nbytes + b] = v2


class Chd:
    """A CHD v5 file, read-only: its hunks (each checked against the map's CRC16) and its metadata."""

    def __init__(self, path):
        self.f = open(path, "rb")
        try:
            self._open()
        except BaseException:
            self.f.close()
            raise

    def close(self):
        self.f.close()

    def _read(self, off, n):
        self.f.seek(off)
        b = self.f.read(n)
        if len(b) != n:
            raise DumpError("CHD: the file ends early (damaged or cut short)")
        return b

    def _open(self):
        h = self.f.read(124)
        if len(h) < 16 or h[:8] != CHD_TAG:
            raise DumpError("not a CHD file")
        length, version = struct.unpack(">II", h[8:16])
        if version != 5:
            raise DumpError("this CHD is version %d; only version 5 (chdman from 2012 on) is supported: "
                            "re-make it with chdman" % version)
        if length != 124 or len(h) != 124:
            raise DumpError("CHD: damaged header")
        self.codecs = [h[16 + 4 * i:20 + 4 * i] for i in range(4)]
        self.logical, self.mapoffset, self.metaoffset = struct.unpack(">QQQ", h[32:56])
        self.hunkbytes, self.unitbytes = struct.unpack(">II", h[56:64])
        self.raw_sha1, self.sha1, self.parent_sha1 = h[64:84], h[84:104], h[104:124]
        if any(self.parent_sha1):
            raise DumpError("this CHD needs a parent CHD file, which is not supported: make a stand-alone one with "
                            "chdman (chdman copy -i <this file> -ip <its parent> -o new.chd)")
        if not (0 < self.hunkbytes <= (4 << 20)) or not (0 < self.unitbytes <= self.hunkbytes) or \
                self.hunkbytes % self.unitbytes or self.logical > (1 << 40):
            raise DumpError("CHD: damaged header")
        for c in self.codecs:
            if c != b"\0\0\0\0" and c not in CHD_CODECS:
                raise DumpError("CHD: unknown compression %r" % c.decode("latin-1"))
        self.hunkcount = (self.logical + self.hunkbytes - 1) // self.hunkbytes
        if self.hunkcount > (1 << 19):   # (a CD is ~45,000 hunks, ~360,000 with one frame per hunk: no more)
            raise DumpError("CHD: too large")
        self.size = os.fstat(self.f.fileno()).st_size
        self._map()
        self._cache = {}

    def _map(self):
        """self.entries[hunk] = (type, length, offset, crc16) (decompress_v5_map; or the raw map of an uncompressed
        CHD: 4-byte hunk numbers, 0 = a hunk of zeros)."""
        n = self.hunkcount
        if self.codecs[0] == b"\0\0\0\0":
            raw = self._read(self.mapoffset, 4 * n)
            self.entries = []
            for i in range(n):
                v = struct.unpack_from(">I", raw, 4 * i)[0]
                self.entries.append(("zero", 0, 0, None) if v == 0 else (CT_NONE, self.hunkbytes, v * self.hunkbytes, None))
            return
        hdr = self._read(self.mapoffset, 16)
        mapbytes = struct.unpack(">I", hdr[0:4])[0]
        firstoffs = int.from_bytes(hdr[4:10], "big")
        mapcrc = struct.unpack(">H", hdr[10:12])[0]
        lengthbits, selfbits, parentbits = hdr[12], hdr[13], hdr[14]
        if mapbytes > min(self.size, self.hunkcount * 16 + 65536) or lengthbits > 32 or selfbits > 32 or parentbits > 48:
            raise DumpError("CHD: damaged map")
        bits = _Bits(self._read(self.mapoffset + 16, mapbytes))
        dec = _Huffman(16, 8)
        dec.import_tree_rle(bits)
        types, last, rep = [], 0, 0
        for _ in range(n):
            if rep > 0:
                types.append(last)
                rep -= 1
                continue
            v = dec.decode(bits)
            if v == CT_RLE_SMALL:
                types.append(last)
                rep = 2 + dec.decode(bits)
            elif v == CT_RLE_LARGE:
                types.append(last)
                rep = 2 + 16 + (dec.decode(bits) << 4)
                rep += dec.decode(bits)
            else:
                types.append(v)
                last = v
        cur, last_self, last_parent = firstoffs, 0, 0
        raw = bytearray()
        self.entries = []
        for hunk, t in enumerate(types):
            offset, length, crc = cur, 0, 0
            if t in (0, 1, 2, 3):
                length = bits.read(lengthbits)
                cur += length
                crc = bits.read(16)
            elif t == CT_NONE:
                length = self.hunkbytes
                cur += length
                crc = bits.read(16)
            elif t == CT_SELF:
                last_self = offset = bits.read(selfbits)
            elif t == CT_PARENT:
                offset = last_parent = bits.read(parentbits)
            elif t in (CT_SELF_0, CT_SELF_1):
                if t == CT_SELF_1:
                    last_self += 1
                t, offset = CT_SELF, last_self
            elif t == CT_PARENT_SELF:
                t = CT_PARENT
                offset = last_parent = hunk * self.hunkbytes // self.unitbytes
            elif t in (CT_PARENT_0, CT_PARENT_1):
                if t == CT_PARENT_1:
                    last_parent += self.hunkbytes // self.unitbytes
                t, offset = CT_PARENT, last_parent
            else:
                raise DumpError("CHD: damaged map (type %d)" % t)
            if length > 0xFFFFFF or offset >= 1 << 48:
                raise DumpError("CHD: damaged map")
            raw += bytes([t]) + length.to_bytes(3, "big") + offset.to_bytes(6, "big") + crc.to_bytes(2, "big")
            self.entries.append((t, length, offset, crc))
        if bits.overflow():
            raise DumpError("CHD: damaged map (truncated)")
        if binascii.crc_hqx(bytes(raw), 0xFFFF) != mapcrc:
            raise DumpError("CHD: damaged map (its checksum does not match)")

    def hunk(self, i, _depth=0):
        """Hunk i, decompressed and checked (a small cache keeps the last few)."""
        if not 0 <= i < self.hunkcount:
            raise DumpError("CHD: read past the end of the disc")
        if i in self._cache:
            return self._cache[i]
        t, length, offset, crc = self.entries[i]
        if t == "zero":
            data = bytes(self.hunkbytes)
        elif t == CT_SELF:
            if _depth > 4 or offset >= self.hunkcount or offset == i:
                raise DumpError("CHD: damaged map (a hunk refers to itself)")
            data = self.hunk(offset, _depth + 1)
        elif t == CT_PARENT:
            raise DumpError("this CHD needs a parent CHD file, which is not supported")
        else:
            if offset + length > self.size:
                raise DumpError("CHD: a hunk lies past the end of the file (cut short?)")
            src = self._read(offset, length)
            data = src if t == CT_NONE else self._decompress(self.codecs[t], src)
            if crc is not None and binascii.crc_hqx(data, 0xFFFF) != crc:
                raise DumpError("CHD: hunk %d is damaged (its checksum does not match)" % i)
        if len(self._cache) >= 16:
            self._cache.pop(next(iter(self._cache)))
        self._cache[i] = data
        return data

    def _decompress(self, codec, src):
        n = self.hunkbytes
        if codec == b"zlib":
            return _inflate(src, n)
        if codec == b"lzma":
            return _unlzma(src, n, n)
        if codec == b"zstd":
            return _unzstd(src, n)
        if codec in (b"cdzl", b"cdlz", b"cdzs"):
            return self._cd(codec, src)
        if codec == b"cdfl":
            raise DumpError("this CHD stores part of its data track as FLAC audio, which this reader does not "
                            "support: re-make it with chdman createcd (its default codecs), or use the .cue/.bin")
        raise DumpError("CHD: compression %s is not supported for discs" % codec.decode("latin-1"))

    def _cd(self, codec, src):
        """chd_cd_decompressor: ECC flags, base length, the sector data (base codec), then the subcode (deflate,
        or zstd for cdzs); sectors flagged get their sync header and ECC rebuilt."""
        n = self.hunkbytes
        if n % CD_FRAME:
            raise DumpError("CHD: not a CD (hunk size %d)" % n)
        frames = n // CD_FRAME
        len_bytes = 2 if n < 65536 else 3
        ecc_bytes = (frames + 7) // 8
        head = ecc_bytes + len_bytes
        if len(src) < head:
            raise DumpError("CHD: damaged CD hunk")
        base_len = int.from_bytes(src[ecc_bytes:head], "big")
        if head + base_len > len(src):
            raise DumpError("CHD: damaged CD hunk")
        base, sub = src[head:head + base_len], src[head + base_len:]
        nsec, nsub = frames * 2352, frames * 96
        if codec == b"cdzl":
            secdata, subdata = _inflate(base, nsec), _inflate(sub, nsub)
        elif codec == b"cdlz":
            secdata, subdata = _unlzma(base, nsec, nsec), _inflate(sub, nsub)
        else:
            secdata, subdata = _unzstd(base, nsec), _unzstd(sub, nsub)
        out = bytearray()
        for fr in range(frames):
            sector = bytearray(secdata[fr * 2352:(fr + 1) * 2352])
            if src[fr // 8] & (1 << (fr % 8)):
                sector[0:12] = CD_SYNC
                _ecc_generate(sector)
            out += sector + subdata[fr * 96:(fr + 1) * 96]
        return bytes(out)

    def metadata(self):
        """[(tag bytes, data bytes)] in file order (at most 256 entries)."""
        out, off, seen = [], self.metaoffset, set()
        while off and len(out) < 256:
            if off in seen or off + 16 > self.size:
                raise DumpError("CHD: damaged metadata")
            seen.add(off)
            h = self._read(off, 16)
            tag, length, nxt = h[0:4], int.from_bytes(h[5:8], "big"), struct.unpack(">Q", h[8:16])[0]
            out.append((tag, self._read(off + 16, length) if length <= (64 << 10) else b""))   # (track lists are small)
            off = nxt
        return out

    def cd_tracks(self):
        """[{track, type, frames, pregap, pgtype}] from the CHT2 (or CHTR) metadata."""
        tracks = []
        for tag, data in self.metadata():
            if tag in (b"CHT2", b"CHTR"):
                fields = dict(p.split(":", 1) for p in data.rstrip(b"\0").decode("ascii", "replace").split() if ":" in p)
                try:
                    tracks.append({"track": int(fields.get("TRACK", 0)), "type": fields.get("TYPE", ""),
                                   "frames": int(fields.get("FRAMES", 0)), "pregap": int(fields.get("PREGAP", 0)),
                                   "pgtype": fields.get("PGTYPE", "")})
                except ValueError:
                    raise DumpError("CHD: damaged track list") from None
        return sorted(tracks, key=lambda t: t["track"])


# ================================================================ PS1 discs (ISO 9660 over CD sectors)

class _FileSectors:
    """Sectors of a plain image: stride 2048 (user data) or 2352 (raw), user data at `offset` in each."""

    def __init__(self, path, stride, offset):
        self.f, self.stride, self.offset = open(path, "rb"), stride, offset
        self.count = os.fstat(self.f.fileno()).st_size // stride

    def user(self, lba):
        if not 0 <= lba < self.count:
            raise DumpError("the disc image ends early (sector %d of %d)" % (lba, self.count))
        self.f.seek(lba * self.stride + self.offset)
        d = self.f.read(USER)
        if len(d) != USER:
            raise DumpError("the disc image ends early")
        return d

    def close(self):
        self.f.close()


class _ChdSectors:
    """Sectors of a CHD CD's first track: each frame is 2448 bytes; user data at `offset` in the frame."""

    def __init__(self, chd, first_frame, frames, offset):
        self.chd, self.first, self.count, self.offset = chd, first_frame, frames, offset
        self.per_hunk = chd.hunkbytes // CD_FRAME

    def user(self, lba):
        if not 0 <= lba < self.count:
            raise DumpError("the disc ends early (sector %d of %d)" % (lba, self.count))
        fr = self.first + lba
        h = self.chd.hunk(fr // self.per_hunk)
        at = (fr % self.per_hunk) * CD_FRAME + self.offset
        return h[at:at + USER]

    def close(self):
        self.chd.close()


def _is_pvd(d):
    return len(d) == USER and d[:7] == b"\x01CD001\x01"


def _cue_bin(path):
    """The first FILE of a cue sheet (the data track), next to the .cue."""
    try:
        text = open(path, "rb").read(1 << 16).decode("utf-8", "replace")
    except OSError as e:
        raise DumpError("cannot read the cue sheet (%s)" % e) from None
    name = _cue_first_name(text)
    full = os.path.join(os.path.dirname(os.path.abspath(path)), name)
    if not os.path.isfile(full):
        raise DumpError("the cue sheet names %s, which is not next to it" % name)
    return full


def _cue_first_name(text):
    """The file name (no folders) of a cue sheet's first FILE line."""
    for line in text.splitlines():
        s = line.strip()
        if s.upper().startswith("FILE"):
            name = s[4:].strip()
            if name.startswith('"') and '"' in name[1:]:
                name = name[1:name.index('"', 1)]
            else:
                name = name.rsplit(None, 1)[0] if len(name.split()) > 1 else name
            name = ntpath.basename(name)   # (no folder and no drive, either slash)
            if not name:
                raise DumpError("the cue sheet's first FILE line names no file")
            return name
    raise DumpError("the cue sheet names no FILE")


def _open_sectors(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".cue":
        path = _cue_bin(path)
        ext = os.path.splitext(path)[1].lower()
    with open(path, "rb") as f:
        head = f.read(8)
    if head == CHD_TAG:
        chd = Chd(path)
        try:
            tracks = chd.cd_tracks()
            if not tracks:
                raise DumpError("this CHD is not a CD (made with chdman createcd)")
            t = tracks[0]
            first = t["pregap"] if t["pgtype"].upper().startswith("V") else 0   # (a pregap stored in the track)
            per = chd.hunkbytes // CD_FRAME
            if not per:
                raise DumpError("this CHD is not a CD")
            total = chd.hunkcount * per
            count = min(t["frames"] - first, total - first)
            if count <= 16:
                raise DumpError("this CHD's first track is too short to be a data track")
            for off in (16, 24, 0, 8):
                src = _ChdSectors(chd, first, count, off)
                try:
                    if _is_pvd(src.user(16)):
                        return src
                except DumpError:
                    continue
            raise DumpError("this CHD's first track is not a data track (no ISO 9660 file system)")
        except BaseException:
            chd.close()
            raise
    for stride, off in ((2048, 0), (2352, 24), (2352, 16)):
        src = _FileSectors(path, stride, off)
        try:
            if src.count > 16 and _is_pvd(src.user(16)):
                return src
        except DumpError:
            pass
        src.close()
    raise DumpError("not a PS1 disc image this reader knows (.iso, .cue/.bin with the data track first, or .chd)")


class Ps1Disc:
    """A PS1 disc: its ISO 9660 volume id and files."""
    kind = "ps1-disc"

    def __init__(self, path):
        self.src = _open_sectors(path)
        try:
            pvd = self.src.user(16)
            self.volume_id = pvd[40:72].decode("ascii", "replace").strip()
            self.ident = {"volume_id": self.volume_id}
            self.label = "a PS1 disc (%s)" % (self.volume_id or "no volume id")
            self.root = self._record(pvd, 156)
            if not self.root or not self.root["dir"]:
                raise DumpError("damaged ISO 9660 root")
            self._dirs = {}
            self._count = 0
        except BaseException:
            self.src.close()
            raise

    def close(self):
        self.src.close()

    @staticmethod
    def _record(buf, at):
        n = buf[at] if at < len(buf) else 0
        if n < 34 or at + n > len(buf):
            return None
        lba, size = struct.unpack_from("<I", buf, at + 2)[0], struct.unpack_from("<I", buf, at + 10)[0]
        nlen = buf[at + 32]
        if 33 + nlen > n:
            return None
        name = buf[at + 33:at + 33 + nlen]
        return {"name": name.decode("ascii", "replace").split(";")[0].rstrip("."), "raw": name, "lba": lba,
                "size": size, "dir": bool(buf[at + 25] & 2), "len": n}

    def _read(self, lba, size):
        if size > MAX_FILE:
            raise DumpError("a file on the disc is larger than %d MB" % (MAX_FILE >> 20))
        out = bytearray()
        while len(out) < size:
            out += self.src.user(lba)
            lba += 1
        return bytes(out[:size])

    def _list(self, rec):
        key = rec["lba"]
        if key in self._dirs:
            return self._dirs[key]
        if rec["size"] > (4 << 20):
            raise DumpError("damaged ISO 9660 directory")
        data = self._read(rec["lba"], rec["size"])
        entries, at = {}, 0
        while at < len(data):
            if data[at] == 0:
                at = (at // USER + 1) * USER     # (records never cross a sector: the rest of it is padding)
                continue
            r = self._record(data, at)
            if r is None:
                break
            at += r["len"]
            if r["raw"] in (b"\0", b"\1"):
                continue
            entries[r["name"].upper()] = r
            self._count += 1
            if self._count > MAX_DIR_ENTRIES:
                raise DumpError("damaged ISO 9660 file system (too many entries)")
        self._dirs[key] = entries
        return entries

    def find(self, path):
        rec = self.root
        for part in [p for p in path.replace("\\", "/").split("/") if p]:
            if not rec["dir"]:
                return None
            rec = self._list(rec).get(part.upper())
            if rec is None:
                return None
        return rec

    def read_file(self, path):
        rec = self.find(path)
        if rec is None or rec["dir"]:
            raise DumpError("%s is not on the disc" % path)
        return self._read(rec["lba"], rec["size"])

    def read_range(self, offset, size):
        raise DumpError("a disc is read by file, not by offset")


# ================================================================ NDS and GBA ROMs

class _Rom:
    def __init__(self, path=None, *, data=None):
        """A ROM file at path, or data= a ROM already in memory (one read out of a zip: read in place, never
        copied); exactly one of them."""
        self._data = None
        if (path is None) == (data is None):
            raise TypeError("a ROM takes a path or data=, not both or neither")
        if data is not None:
            if not isinstance(data, (bytes, bytearray)):
                raise TypeError("ROM data= must be bytes or a bytearray")
            self.f, self._data, self.size = None, data, len(data)
            return
        self.f = open(path, "rb")
        self.size = os.fstat(self.f.fileno()).st_size

    def close(self):
        if self.f:
            self.f.close()
        self._data = None

    def read_range(self, offset, size):
        if offset < 0 or size < 0 or size > MAX_FILE or offset + size > self.size:
            raise DumpError("the ROM has no bytes %#x-%#x (it is %#x bytes)" % (offset, offset + size, self.size))
        if self._data is not None:
            return bytes(self._data[offset:offset + size])
        self.f.seek(offset)
        return self.f.read(size)


class NdsRom(_Rom):
    kind = "nds-rom"

    def __init__(self, path=None, *, data=None):
        super().__init__(path, data=data)
        try:
            h = self.read_range(0, 0x60) if self.size >= 0x200 else b""
            if len(h) < 0x60:
                raise DumpError("not an NDS ROM (too small)")
            self.title = h[0:12].rstrip(b"\0").decode("ascii", "replace")
            self.game_code = h[12:16].decode("ascii", "replace")
            self.fnt_off, self.fnt_size, self.fat_off, self.fat_size = struct.unpack_from("<IIII", h, 0x40)
            self.arm9_off, self.arm9_size = struct.unpack_from("<I", h, 0x20)[0], struct.unpack_from("<I", h, 0x2C)[0]
            self.y9_off, self.y9_size = struct.unpack_from("<II", h, 0x50)
            if self.fnt_off + self.fnt_size > self.size or self.fat_off + self.fat_size > self.size or \
                    self.fnt_size < 8 or self.fat_size % 8:
                raise DumpError("not an NDS ROM (its file tables are outside the file)")
            self.ident = {"game_code": self.game_code, "title": self.title}
            self.label = "an NDS ROM (%s, %s)" % (self.title or "?", self.game_code)
            self._fnt = self.read_range(self.fnt_off, self.fnt_size)
            self._fat = self.read_range(self.fat_off, self.fat_size)
            self.files = {}
            self._seen = set()
            self._walk(0xF000, "", 0)
        except BaseException:
            self.close()
            raise

    def _walk(self, dir_id, prefix, depth):
        if depth > 32 or dir_id in self._seen or len(self._seen) > 4096:   # (each folder once: no loops)
            raise DumpError("damaged NDS file table")
        self._seen.add(dir_id)
        d = self._fnt
        base = (dir_id & 0xFFF) * 8
        if base + 8 > len(d):
            raise DumpError("damaged NDS file table")
        sub, fid, _ = struct.unpack_from("<IHH", d, base)
        p = sub
        while True:
            if p >= len(d):
                raise DumpError("damaged NDS file table")
            t = d[p]
            p += 1
            if t == 0:
                break
            n = t & 0x7F
            name = d[p:p + n].decode("latin-1")
            p += n
            if t & 0x80:
                if p + 2 > len(d):
                    raise DumpError("damaged NDS file table")
                self._walk(struct.unpack_from("<H", d, p)[0], prefix + name + "/", depth + 1)
                p += 2
            else:
                self.files[(prefix + name).lower()] = fid
                fid += 1
            self._entries = getattr(self, "_entries", 0) + 1   # (every entry read counts, repeated names too)
            if len(self.files) > MAX_DIR_ENTRIES or self._entries > MAX_DIR_ENTRIES:
                raise DumpError("damaged NDS file table (too many files)")

    # (the code files no folder names, by DSVEdit's names in its ftc/ folder: the arm9, its overlay table and each
    # overlay; a real file of the same name wins. romart's ds-sprite reads sprites kept in the game's code)
    FTC_RE = re.compile(r"ftc/(arm9\.bin|arm9_overlay_table\.bin|overlay9_(\d{1,3}))\Z")

    def _ftc(self, key):
        m = self.FTC_RE.match(key)
        if m is None:
            return None
        if m.group(1) == "arm9.bin":
            return self.read_range(self.arm9_off, self.arm9_size)
        if self.y9_size % 32 or self.y9_size > 0x10000:
            raise DumpError("damaged NDS overlay table")
        y9 = self.read_range(self.y9_off, self.y9_size)
        if m.group(2) is None:
            return y9
        for i in range(0, len(y9), 32):
            oid, fid = struct.unpack_from("<I", y9, i)[0], struct.unpack_from("<I", y9, i + 24)[0]
            if oid == int(m.group(2)):
                if fid * 8 + 8 > len(self._fat):
                    raise DumpError("damaged NDS overlay table")
                s, e = struct.unpack_from("<II", self._fat, fid * 8)
                if e < s:
                    raise DumpError("damaged NDS file table")
                return self.read_range(s, e - s)
        raise DumpError("%s is not in the ROM" % key)

    def read_file(self, path):
        key = path.replace("\\", "/").strip("/").lower()
        fid = self.files.get(key)
        if fid is None:
            data = self._ftc(key)
            if data is not None:
                return data
        if fid is None or fid * 8 + 8 > len(self._fat):
            raise DumpError("%s is not in the ROM" % path)
        s, e = struct.unpack_from("<II", self._fat, fid * 8)
        if e < s:
            raise DumpError("damaged NDS file table")
        return self.read_range(s, e - s)


class GbaRom(_Rom):
    kind = "gba-rom"

    def __init__(self, path=None, *, data=None):
        super().__init__(path, data=data)
        try:
            h = self.read_range(0, 0xC0) if self.size >= 0xC0 else b""
            if len(h) < 0xC0 or h[0xB2] != 0x96:      # (the header's fixed value)
                raise DumpError("not a GBA ROM")
            self.title = h[0xA0:0xAC].rstrip(b"\0").decode("ascii", "replace")
            self.game_code = h[0xAC:0xB0].decode("ascii", "replace")
            self.ident = {"game_code": self.game_code, "title": self.title}
            from . import gba_art   # (a Castlevania release by name: "Castlevania: Aria of Sorrow (Europe, A2CP)")
            known = gba_art.label(self.game_code)
            self.label = "a GBA ROM (%s)" % known if known else "a GBA ROM (%s, %s)" % (self.title or "?", self.game_code)
        except BaseException:
            self.close()
            raise

    def read_file(self, path):
        raise DumpError("a GBA ROM is read by offset, not by file")


# ================================================================ NES ROMs

# (the NES releases whose readers are written: the sha1 of a dump's body, its PRG then CHR without the iNES header,
# -> its game code, name, body size and capability; hodlib/nes_gfx.py, docs/research/ROM_ART_RECIPES.md section 14)
NES_GAMES = {
    "3dcb69a8c861c041aeb56c04e39adf6d332eda3a": {"code": "NES-CV1-USA", "name": "Castlevania (NES, USA, Rev A)",
                                                 "size": 0x20000, "capability": "cv1-convert"},
    "2447d6133573f7ed2cc49dc95b3130427bd4dc35": {"code": "NES-CV2-USA", "name": "Castlevania II: Simon's Quest (NES, USA)",
                                                 "size": 0x40000, "capability": "cv2-convert"},
    "23c4dafcc17fa75e8d682931702277659cd59735": {"code": "NES-CV3-USA",
                                                 "name": "Castlevania III: Dracula's Curse (NES, USA)",
                                                 "size": 0x60000, "capability": "cv3-convert"},
}
# (the Castlevania Anniversary Collection's copies of the same three games (hodlib/m2collection.py): the USA body with
# a few bytes patched, by the sha1 of the body -> the USA release's code, and where it differs from that dump (merged
# to 256-byte gaps): a recipe's own offsets must stay out of those (nes_gfx.Sprites))
NES_COLLECTION = {
    "c81d886de41b38d2f667c83a11f5a32a47f03365": {
        "code": "NES-CV1-USA", "name": "Castlevania (NES, USA, the collection's patched copy)", "size": 0x20000,
        "capability": "cv1-convert",
        "differs": ((0x1400E, 0x15A1E), (0x1806A, 0x181E6), (0x1832A, 0x18DC1), (0x1917B, 0x1917C), (0x1936A, 0x193B9),
                    (0x1979A, 0x19CC8), (0x19E92, 0x1A4C4), (0x1A63F, 0x1AA4D), (0x1AE8D, 0x1AEA8), (0x1B097, 0x1B0C0),
                    (0x1B7EB, 0x1B99D), (0x1C015, 0x1FFFF))},
    "feb9cf4973fc1268b078e333589082fd2e36e266": {
        "code": "NES-CV2-USA", "name": "Castlevania II: Simon's Quest (NES, USA, the collection's patched copy)",
        "size": 0x40000, "capability": "cv2-convert", "differs": ((0x10184, 0x101AA),)},
    "699b58a61d8affa9e764bee2e72f34bc53c66d4d": {
        "code": "NES-CV3-USA", "name": "Castlevania III: Dracula's Curse (NES, USA, the collection's patched copy)",
        "size": 0x60000, "capability": "cv3-convert",
        "differs": ((0xF16, 0xF17), (0xB67D, 0xB6A3), (0x2E1E9, 0x2E1EA), (0x32220, 0x323FD), (0x33680, 0x3369A))},
}
NES_MAGIC = b"NES\x1a"


class NesRom(_Rom):
    """An iNES ROM (.nes): a 16-byte header (PRG size in 16 KB units at 4, CHR in 8 KB at 5, a 512-byte trainer when
    bit 2 of byte 6 is set; NES 2.0 headers' upper size bits at 9), then the body: PRG, then CHR. Offsets are into
    the body, so a copy with another header (or a trainer) reads the same; the game code comes from the body's sha1
    (NES_GAMES), "" when it is no release the loader knows."""
    kind = "nes-rom"

    def __init__(self, path=None, *, data=None):
        super().__init__(path, data=data)
        try:
            h = _Rom.read_range(self, 0, 16) if self.size >= 16 else b""
            if len(h) < 16 or h[:4] != NES_MAGIC:
                raise DumpError("not an NES ROM (no iNES header)")
            prg, chr_ = h[4], h[5]
            if h[7] & 0x0C == 0x08:   # (NES 2.0: the size bytes' upper nibbles)
                prg |= (h[9] & 0x0F) << 8
                chr_ |= (h[9] >> 4) << 8
            self.base = 16 + (512 if h[6] & 4 else 0)
            self.body_size = prg * 0x4000 + chr_ * 0x2000
            self.mapper = (h[6] >> 4) | (h[7] & 0xF0)
            if not prg or self.base + self.body_size > self.size:
                raise DumpError("not an NES ROM (its header names more data than the file holds)")
            import hashlib
            s1 = hashlib.sha1()
            for at in range(0, self.body_size, CHUNK):
                s1.update(_Rom.read_range(self, self.base + at, min(CHUNK, self.body_size - at)))
            g = NES_GAMES.get(s1.hexdigest()) or NES_COLLECTION.get(s1.hexdigest())
            if g and g["size"] != self.body_size:
                g = None
            self.game_code = g["code"] if g else ""
            self.title = g["name"] if g else ""
            self.ident = {"game_code": self.game_code, "title": self.title}
            self.label = "an NES ROM (%s)" % (self.title if g else "mapper %d, %d KB, not a release the Mod Loader "
                                              "knows: it reads the USA dumps of %s; Japanese and other releases are "
                                              "not supported" % (self.mapper, self.body_size >> 10, ", ".join(
                                                  x["name"].replace(" (NES, USA, Rev A)", " (Rev A)").replace(
                                                      " (NES, USA)", "") for x in NES_GAMES.values())))
        except BaseException:
            self.close()
            raise

    def read_range(self, offset, size):
        if offset < 0 or size < 0 or offset + size > self.body_size:
            raise DumpError("the ROM has no bytes %#x-%#x (its body is %#x bytes)" % (offset, offset + size,
                                                                                     self.body_size))
        return _Rom.read_range(self, self.base + offset, size)

    def content_sha256(self):
        """sha256 of the body (PRG and CHR, no header): what an accept entry's sha256 is for an NES ROM."""
        import hashlib
        h = hashlib.sha256()
        for at in range(0, self.body_size, CHUNK):
            h.update(self.read_range(at, min(CHUNK, self.body_size - at)))
        return h.hexdigest()

    def read_file(self, path):
        raise DumpError("an NES ROM is read by offset, not by file")


# ================================================================ PC-98 hard-disk images

NHD_TAG = b"T98HDDIMAGE.R0\0"
FAT_PART_IDS = (0x01, 0x11, 0x21, 0x31, 0x44)    # (PC-98 partition system ids of MS-DOS FAT partitions, low 7 bits)


class Pc98Hdi(_Rom):
    """A PC-98 hard-disk image: Anex86's .hdi (32-byte header: type, header size, data size, sector size, sectors,
    heads, cylinders) or T98-Next's .nhd ("T98HDDIMAGE.R0" header), then the disk: sector 0 the IPL, sector 1 the
    PC-98 partition table (32-byte entries: mid, sid, 2 unused, IPL sector/head/cylinder, start sector, head,
    cylinder (16-bit), end sector, head, cylinder, 16-byte name). Files come from the first partition holding an
    MS-DOS FAT12 or FAT16 file system (its boot sector's BPB; PC-98 FAT uses 1024-byte logical sectors). A PC-98
    disk has no game code: an accept entry tells a release by its files' sha256 only."""
    kind = "pc98-hdi"
    codeless = True

    def __init__(self, path=None, *, data=None):
        super().__init__(path, data=data)
        try:
            self._open()
        except BaseException:
            self.close()
            raise

    def _open(self):
        h = self.read_range(0, 0x120) if self.size >= 0x120 else b""
        if len(h) < 0x120:
            raise DumpError("not a PC-98 hard-disk image (too small)")
        if h[:15] == NHD_TAG:
            hsize, cyl, heads, secs, ssize = struct.unpack_from("<IIHHH", h, 0x110)   # (Neko Project II's NHDHDR)
            fmt = "an NHD"
        else:
            _, _, hsize, dsize, ssize, secs, heads, cyl = struct.unpack_from("<8I", h, 0)
            if dsize != ssize * secs * heads * cyl:
                raise DumpError("not a PC-98 hard-disk image (.hdi or .nhd)")
            fmt = "an HDI"
        if ssize not in (256, 512, 1024, 2048) or not 0 < secs < 256 or not 0 < heads < 256 or \
                not 0 < cyl < 65536 or not 0x20 <= hsize <= (1 << 20):
            raise DumpError("not a PC-98 hard-disk image (its geometry is impossible)")
        if hsize + ssize * 2 > self.size:
            raise DumpError("the hard-disk image ends early")
        self.base, self.ssize, self.geom = hsize, ssize, (cyl, heads, secs)
        table = self.read_range(hsize + ssize, ssize)
        self.partition = None
        for at in range(0, min(ssize, 16 * 32), 32):
            mid, sid = table[at], table[at + 1]
            if not mid or (sid & 0x7F) not in FAT_PART_IDS:
                continue
            s_sec, s_head, s_cyl = table[at + 8], table[at + 9], struct.unpack_from("<H", table, at + 10)[0]
            lba = (s_cyl * heads + s_head) * secs + s_sec
            name = table[at + 16:at + 32].decode("cp932", "replace").rstrip(" \0")
            try:
                self._fat(hsize + lba * ssize)
            except DumpError:
                continue
            self.partition = name
            break
        if self.partition is None:
            raise DumpError("no MS-DOS (FAT12/FAT16) partition on this PC-98 hard-disk image")
        self.ident = {"partition": self.partition}
        self.label = "a PC-98 hard-disk image (%s, partition %r)" % (fmt, self.partition or "?")
        self._dirs = {}
        self._count = 0

    def _fat(self, at):
        b = self.read_range(at, 64)
        bps, spc, res, nfat, roots, tot16, _, spf, _, _, _, tot32 = struct.unpack_from("<HBHBHHBHHHII", b, 11)
        if b[0] not in (0xEB, 0xE9) or bps not in (256, 512, 1024, 2048) or spc not in (1, 2, 4, 8, 16, 32, 64) or \
                not res or nfat not in (1, 2) or not spf or not roots or roots % (bps // 32):
            raise DumpError("no FAT boot sector")
        total = tot16 or tot32
        root_at = at + (res + nfat * spf) * bps
        data_at = root_at + roots * 32
        clusters = (total - res - nfat * spf - roots * 32 // bps) // spc
        if clusters < 1 or data_at > self.size:
            raise DumpError("damaged FAT boot sector")
        self.bps, self.spc, self.cluster = bps, spc, bps * spc
        self.fat16 = clusters >= 4085
        self.clusters = clusters
        self.fat_table = self.read_range(at + res * bps, spf * bps)
        self.root_at, self.roots, self.data_at = root_at, roots, data_at

    def _next(self, c):
        if self.fat16:
            if 2 * c + 2 > len(self.fat_table):
                raise DumpError("damaged FAT")
            return struct.unpack_from("<H", self.fat_table, 2 * c)[0]
        at = c + c // 2
        if at + 2 > len(self.fat_table):
            raise DumpError("damaged FAT")
        v = struct.unpack_from("<H", self.fat_table, at)[0]
        return v >> 4 if c & 1 else v & 0xFFF

    def _chain(self, first, size=None):
        out, c, seen = bytearray(), first, set()
        end = 0xFFF8 if self.fat16 else 0xFF8
        while 2 <= c < end and (size is None or len(out) < size):
            if c in seen or c >= self.clusters + 2:
                raise DumpError("damaged FAT (a cluster chain loops or leaves the disk)")
            seen.add(c)
            out += self.read_range(self.data_at + (c - 2) * self.cluster, self.cluster)
            if len(out) > MAX_FILE + self.cluster:
                raise DumpError("a file on the disk is larger than %d MB" % (MAX_FILE >> 20))
            c = self._next(c)
        if size is not None and len(out) < size:
            raise DumpError("damaged FAT (a file's clusters end early)")
        return bytes(out if size is None else out[:size])

    def _list(self, rec):
        key = rec["cluster"] if rec else 0
        if key in self._dirs:
            return self._dirs[key]
        raw = self.read_range(self.root_at, self.roots * 32) if rec is None else self._chain(rec["cluster"])
        entries = {}
        for at in range(0, len(raw) - 31, 32):
            e = raw[at:at + 32]
            if e[0] == 0:
                break
            attr = e[11]
            if e[0] == 0xE5 or attr & 0x08 or attr == 0x0F:     # (deleted, volume label, long-name parts)
                continue
            base = (b"\xE5" + e[1:8] if e[0] == 0x05 else e[0:8]).rstrip(b" ")
            ext = e[8:11].rstrip(b" ")
            if base in (b".", b".."):
                continue
            name = (base + (b"." + ext if ext else b"")).decode("cp932", "replace").upper()
            entries[name] = {"dir": bool(attr & 0x10), "cluster": struct.unpack_from("<H", e, 26)[0],
                             "size": struct.unpack_from("<I", e, 28)[0]}
            self._count += 1
            if self._count > MAX_DIR_ENTRIES:
                raise DumpError("damaged FAT file system (too many entries)")
        self._dirs[key] = entries
        return entries

    def find(self, path):
        rec, depth = None, 0
        for part in [p for p in path.replace("\\", "/").split("/") if p]:
            if rec is not None and not rec["dir"]:
                return None
            depth += 1
            if depth > 32:
                return None
            rec = self._list(rec).get(part.upper())
            if rec is None:
                return None
        return rec

    def search(self, path, limit=64):
        """Every path on the disk that ends with `path` (a file's name, or name with its last folders), root first,
        then folder by folder (breadth first): for a file whose folder isn't known. At most `limit` results."""
        parts = [p.upper() for p in path.replace("\\", "/").split("/") if p]
        if not parts:
            return []
        out, queue, seen = [], [("", None, 0)], set()
        while queue and len(out) < limit:
            prefix, rec, depth = queue.pop(0)
            hit = self.find(prefix + "/".join(parts))
            if hit is not None and not hit["dir"]:
                out.append(prefix + "/".join(parts))
            if depth >= 32:
                continue
            for name, sub in self._list(rec).items():
                if sub["dir"] and sub["cluster"] not in seen:
                    seen.add(sub["cluster"])
                    queue.append((prefix + name + "/", sub, depth + 1))
        return out

    def listing(self, folder=""):
        """{NAME: {dir, size}} of a folder ("" the root)."""
        rec = self.find(folder) if folder.strip("/\\") else None
        if folder.strip("/\\") and (rec is None or not rec["dir"]):
            raise DumpError("%s is not a folder on the disk" % folder)
        return {k: {"dir": v["dir"], "size": v["size"]} for k, v in self._list(rec).items()}

    def read_file(self, path):
        rec = self.find(path)
        if rec is None or rec["dir"]:
            raise DumpError("%s is not on the disk" % path)
        if rec["size"] > MAX_FILE:
            raise DumpError("a file on the disk is larger than %d MB" % (MAX_FILE >> 20))
        return self._chain(rec["cluster"], rec["size"]) if rec["size"] else b""


def _dxlib_game(path):
    """A DxLib game's install folder, from its program (hodlib/dxlib.py)."""
    from . import dxlib
    try:
        return dxlib.Game(path)
    except dxlib.DxlibError as e:
        raise DumpError(str(e)) from None


def _inti_game(path):
    """An Inti Creates game's install folder, from its program (hodlib/inti.py)."""
    from . import inti
    return inti.Game(path)


def _j2me_jar(path=None, *, data=None):
    """A J2ME game's .jar, or a .zip holding it (hodlib/j2me.py: Castlevania: Order of Shadows)."""
    from . import j2me
    return j2me.Jar(path, data=data)


# ================================================================ Steam collections

COLLECTION_KINDS = ("gba-rom", "nes-rom", "nds-rom")    # (kinds a collection's game.exe may be picked for)


class CollectionNds:
    """A Dominus Collection game (hodlib/m2collection.py): its NitroFS files by path, read from alldata.bin; game
    code and title its USA cartridge's (the files are byte for byte that release's but a few dozen, which each file's
    sha256 check tells). A cartridge ROM range (a recipe's palette list in the game's code) is found by its bytes: the
    mod's sha256 of the range, looked for among the palette lists the collection keeps (read_range with sha)."""
    kind = "nds-rom"
    ranges_by_content = True

    def __init__(self, coll, member):
        self.files = coll.ds_files(member.name)
        self.game_code, self.title, self.where = member.code, member.label, coll.name
        self.ident = {"game_code": self.game_code, "title": self.title}
        self.label = "%s (%s), in the %s" % (member.label, member.code, coll.name)
        self._coll, self._dra, self._pals = coll, member.name, None
        self.f = open(os.path.join(coll.folder, "alldata.bin"), "rb")

    def close(self):
        if self.f:
            self.f.close()
            self.f = None

    def content_sha256(self):
        return ""    # (no cartridge image: an accept entry's whole-ROM sha256 never matches; its files' do)

    def read_range(self, offset, size, sha=None):
        """The cartridge's bytes offset..offset+size, found by their sha256 (sha) among the collection's palette
        lists; refused without a sha (a range is not where the cartridge has it) or when no palette list holds it."""
        if sha is None:
            raise DumpError("a DS game in a collection is read by file: a ROM range is found by its sha256")
        if not 0 < size <= MAX_FILE:
            raise DumpError("a ROM range of %d bytes" % size)
        if self._pals is None:
            try:
                self._pals = self._coll.ds_palettes(self._dra)
            except self._coll.error as e:
                raise DumpError(str(e)) from None
        for _name, at, data in self._pals:
            for o in range(at, min(at + 4096, len(data) - size + 1), 2):   # (the list and up to 4 KB into it)
                if hashlib.sha256(data[o:o + size]).hexdigest() == sha:
                    return data[o:o + size]
        raise DumpError("bytes 0x%X-0x%X of the cartridge are not among the %s's palette lists (this recipe reads "
                        "the game's code there, which the collection does not hold: it needs the cartridge ROM)" % (
                            offset, offset + size, self.where))

    def read_file(self, path):
        key = path.replace("\\", "/").strip("/").lower()
        if key not in self.files:
            if NdsRom.FTC_RE.match(key):
                raise DumpError("%s is the game's program code, which the %s does not hold (it runs the game as PC "
                                "code): this recipe needs the cartridge ROM" % (key, self.where))
            raise DumpError("%s is not in %s" % (path, self.label))
        off, size = self.files[key]
        if size > MAX_FILE:
            raise DumpError("a file in the collection is larger than %d MB" % (MAX_FILE >> 20))
        if self.f is None:
            raise DumpError("the collection was closed")
        self.f.seek(off)
        data = self.f.read(size)
        if len(data) != size:
            raise DumpError("the collection's alldata.bin ends inside %s" % path)
        return data


class _Collection:
    """A collection's game.exe opened for a ROM kind: .label, .collection (True), .games (each held game's label),
    candidates(codes): its games of that kind, opened one at a time (only those whose game code is in codes when the
    code is known before the game is read: a GBA ROM's header, a DS game's; an NES ROM's comes from its body)."""
    collection = True

    def __init__(self, path, kind):
        from . import m2collection as m2
        self.kind, self._m2 = kind, m2
        self.coll = m2.Collection(path)
        self._members = self.coll.members(kind)
        self.games = [m.label for m in self._members]
        self.skipped = []
        self.label = "the %s" % self.coll.name
        self.ident = {}
        if not self._members:
            raise DumpError("the %s holds no %s this loader reads%s" % (self.coll.name, {
                "gba-rom": "GBA ROM", "nes-rom": "NES ROM", "nds-rom": "DS game"}[kind], COLLECTION_HINT))

    def candidates(self, codes=None):
        for m in self._members:
            if codes and m.code and m.code not in codes:
                continue
            try:
                if self.kind == "nds-rom":
                    d = CollectionNds(self.coll, m)
                else:
                    data = m.read()
                    d = KINDS[self.kind](data=data)
                    if self.kind == "gba-rom":   # (the whole ROM's sha256: an accept entry's check)
                        d.content_sha256 = (lambda b=data: hashlib.sha256(b).hexdigest())
                    d.label = "%s, in the %s" % (d.label, self.coll.name)
            except (self._m2.CollectionError, DumpError) as e:   # (one damaged game: the others are still tried)
                self.skipped.append("%s (%s)" % (m.label, e))
                continue
            yield d

    def read_file(self, path):
        raise DumpError("a collection is read through the games it holds")

    def read_range(self, offset, size):
        raise DumpError("a collection is read through the games it holds")

    def close(self):
        pass


COLLECTION_HINT = (" (the Advance Collection holds the GBA games, the Anniversary Collection the NES ones, the Dominus "
                   "Collection the DS ones)")


def _open_collection(path, kind):
    from . import m2collection as m2
    if not m2.is_collection(path):
        raise DumpError("this program is not a Castlevania collection's game.exe (no windata\\alldata.psb.m beside "
                        "it): choose the %s ROM, a .zip holding it, or the game.exe of the Castlevania Advance, "
                        "Anniversary or Dominus Collection in its Steam folder" % {
                            "gba-rom": "GBA", "nes-rom": "NES", "nds-rom": "NDS"}[kind])
    try:
        return _Collection(path, kind)
    except m2.CollectionError as e:
        raise DumpError(str(e)) from None


def _png_game(path):
    """A PC game's install folder whose art is plain files, from its program (hodlib/cavestory_lamulana.py)."""
    from . import cavestory_lamulana as cslm
    try:
        return cslm.Game(path)
    except cslm.PngGameError as e:
        raise DumpError(str(e)) from None


def _pc_game(path):
    """A GameMaker or Unity game's install folder, from its program (hodlib/pcgames.py)."""
    from . import pcgames
    try:
        return pcgames.Game(path)
    except pcgames.PcGameError as e:
        raise DumpError(str(e)) from None


KINDS = {"ps1-disc": Ps1Disc, "nds-rom": NdsRom, "gba-rom": GbaRom, "pc98-hdi": Pc98Hdi, "nes-rom": NesRom,
         "dxlib-game": _dxlib_game, "png-game": _png_game,
         "inti-game": _inti_game, "pc-game": _pc_game, "j2me-jar": _j2me_jar}
EXTENSIONS = {"ps1-disc": (".iso", ".bin", ".cue", ".chd"), "nds-rom": (".nds",), "gba-rom": (".gba",),
              "pc98-hdi": (".hdi", ".nhd"), "nes-rom": (".nes",), "dxlib-game": (".exe",), "png-game": (".exe",),
              "inti-game": (".exe",), "pc-game": (".exe",), "j2me-jar": (".jar",)}
FOLDER_KINDS = ("dxlib-game", "png-game", "inti-game",
                "pc-game")   # (a game's install folder, from its program: never picked inside a zip)


ARCHIVE_EXTENSIONS = (".zip",)
MAX_ROM_MEMBER = 512 << 20     # the largest ROM read out of a zip (into memory): the largest NDS cartridge
MAX_DISC_MEMBER = 1 << 30      # the largest disc image copied out of a zip (a CD holds about 900 MB)
MAX_ZIP_MEMBERS = 10000
MAX_ZIP_DIRECTORY = 4 << 20    # the largest file list (central directory) read: 10,000 names fit many times over
ZIP_METHODS = {zipfile.ZIP_STORED: "stored", zipfile.ZIP_DEFLATED: "deflate"}
_REFUSED_METHODS = {12: "bzip2", 14: "LZMA", 93: "zstd", 95: "xz", 98: "PPMd", 9: "deflate64"}
CHUNK = 1 << 20                # a zip member is read this much at a time
DEFLATE_MAX_RATIO = 1032       # deflate's best case: 258 bytes per 2-bit match code (1032:1)
DEFLATE_SLACK = 1024           # (headroom for tiny members: block headers, an empty stream)
TEMP_PREFIX = "hod-dump-"
_OTHER_ARCHIVES = {b"7z\xbc\xaf\x27\x1c": "7z", b"Rar!\x1a\x07": "RAR"}


def pick_extensions(kind):
    """What the player may pick for a kind: its own extensions and a .zip holding one (a game's folder: its program
    in its install folder only)."""
    return tuple(EXTENSIONS[kind]) + (() if kind in FOLDER_KINDS else ARCHIVE_EXTENSIONS) + \
        ((".exe",) if kind in COLLECTION_KINDS else ())   # (a Steam collection's game.exe)


class _Zipped:
    """A dump opened from a zip member: the inner dump's attributes, plus .archive; close() deletes the temp copy."""

    def __init__(self, inner, archive, temp=None):
        self._inner, self.archive, self._temp = inner, archive, temp

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def close(self):
        try:
            self._inner.close()
        finally:
            _remove(self._temp)
            self._temp = None


def _remove(p):
    if p:
        try:
            os.remove(p)
        except OSError:
            pass


def sweep_temp(folder, age=6 * 3600):
    """Temp copies left by a run that ended without closing its dump (older than `age`: never one in use; the Mod
    Loader's start-up passes 0, when no job can be running)."""
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for n in names:
        p = os.path.join(folder, n)
        try:
            if n.startswith(TEMP_PREFIX) and os.path.isfile(p) and (age <= 0 or time.time() - os.path.getmtime(p) > age):
                os.remove(p)
        except OSError:
            pass


_sweep_temp = sweep_temp


def _zip_member(zf, info, cap, what):
    """Open a member for reading after the checks: not encrypted, a method zipfile reads, its size within cap."""
    if info.flag_bits & 0x1:
        raise DumpError("this zip is password-protected (encrypted): unzip it yourself and choose the file inside")
    if info.compress_type not in ZIP_METHODS:
        raise DumpError("%s in this zip is compressed with %s, which the Mod Loader does not read: re-zip it with "
                        "deflate (the usual zip), or unzip it" % (
                            what, _REFUSED_METHODS.get(info.compress_type, "zip method %d" % info.compress_type)))
    if info.file_size > cap:
        raise DumpError("%s in this zip is %d MB, more than the %d MB a %s can be: refused" % (
            what, info.file_size >> 20, cap >> 20, "ROM" if cap == MAX_ROM_MEMBER else "disc image"))
    if info.compress_type == zipfile.ZIP_STORED and info.compress_size != info.file_size or \
            info.compress_type == zipfile.ZIP_DEFLATED and \
            info.file_size > info.compress_size * DEFLATE_MAX_RATIO + DEFLATE_SLACK:
        raise DumpError("%s in this zip claims %d bytes from %d %s bytes, which cannot be: damaged zip" % (
            what, info.file_size, info.compress_size, ZIP_METHODS[info.compress_type]))
    try:
        return zf.open(info)
    except (NotImplementedError, RuntimeError) as e:
        raise DumpError("cannot read %s in this zip (%s): unzip it and choose the file inside" % (what, e)) from None


def _pump(zf, info, cap, what, put, progress=None, cancel=None):
    """Read a member in CHUNK pieces up to its declared size (after _zip_member's checks), handing each to
    put(offset, chunk): one that yields more or fewer bytes than declared is refused, and no more than a chunk is
    ever read past what put keeps. cancel() returning True between chunks stops it ("stopped")."""
    size, n = info.file_size, 0
    try:
        with _zip_member(zf, info, cap, what) as f:
            while n < size:
                if cancel and cancel():
                    raise DumpError("stopped")
                b = f.read(min(CHUNK, size - n))
                if not b:
                    raise DumpError("%s in this zip is shorter than its header says: damaged zip" % what)
                put(n, b)
                n += len(b)
                if progress:
                    progress(n, size, what)
            if f.read(1):
                raise DumpError("%s in this zip is larger than its header says: damaged zip" % what)
    except (zipfile.BadZipFile, EOFError, zlib.error) as e:   # (zipfile's own checks: a bad CRC, a cut-off member)
        raise DumpError("%s in this zip is damaged (%s): damaged zip" % (what, str(e) or type(e).__name__)) from None
    except NotImplementedError as e:
        raise DumpError("cannot read %s in this zip (%s): unzip it and choose the file inside" % (what, e)) from None


def _read_member(zf, info, cap, what, progress=None, cancel=None):
    """A member's bytes, read into one buffer of its declared size (a bytearray)."""
    _zip_member(zf, info, cap, what).close()   # (the checks first: nothing is allocated for a refused member)
    buf = bytearray(info.file_size)

    def put(at, b):
        buf[at:at + len(b)] = b
    _pump(zf, info, cap, what, put, progress, cancel)
    return buf


def _temp_error(what, folder, e):
    return DumpError("the temporary copy of %s could not be written in %s (%s): free some disk space there, or unzip "
                     "it yourself and choose the file inside" % (what, folder, e.strerror or e))


def _copy_member(zf, info, cap, what, folder, suffix, progress=None, cancel=None):
    """Copy a member into a new temp file in folder, chunk by chunk -> (path, sha256 of the member)."""
    _zip_member(zf, info, cap, what).close()   # (the checks first: nothing is created for a refused member)
    try:
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=TEMP_PREFIX, suffix=suffix, dir=folder)
    except OSError as e:
        raise _temp_error(what, folder, e) from None
    h = hashlib.sha256()

    def put(at, b):
        h.update(b)
        mv = memoryview(b)
        try:
            while mv:
                mv = mv[os.write(fd, mv):]
        except OSError as e:
            raise _temp_error(what, folder, e) from None
    try:
        try:
            _pump(zf, info, cap, what, put, progress, cancel)
        finally:
            os.close(fd)
        return tmp, h.hexdigest()
    except BaseException:
        _remove(tmp)
        raise


def _ext(name):
    return os.path.splitext(name)[1].lower()


def _apple_double(name):
    """macOS's extras in a zip: anything under a __MACOSX/ folder, and "._" files (resource forks)."""
    parts = name.replace("\\", "/").split("/")
    return any(p.lower() == "__macosx" for p in parts[:-1]) or parts[-1].startswith("._")


def _end_record(f):
    """zipfile's own end-record search (zipfile._EndRecData: the record at the very end when the comment is empty,
    else the last one in the final 64 KiB, then the zip64 record whenever its locator is there), so the counts
    checked are the ones zipfile then uses. A copy of that search stands in should a Python lack the function."""
    find = getattr(zipfile, "_EndRecData", None)
    if find is not None:
        rec = find(f)
        return None if rec is None else (rec[zipfile._ECD_ENTRIES_TOTAL], rec[zipfile._ECD_SIZE])
    return _end_record_copy(f)


def _end_record_copy(f):
    """The same search as zipfile._EndRecData / _EndRecData64 -> (member count, file list size) or None."""
    f.seek(0, 2)
    filesize = f.tell()
    if filesize < 22:
        return None
    f.seek(filesize - 22)
    data = f.read(22)
    if data[:4] == b"PK\x05\x06" and data[-2:] == b"\0\0":
        at = filesize - 22
    else:
        start = max(filesize - 0xFFFF - 22, 0)
        f.seek(start)
        data = f.read(0xFFFF + 22)
        i = data.rfind(b"PK\x05\x06")
        if i < 0 or len(data) - i < 22:
            return None
        at = start + i
        data = data[i:i + 22]
    count, size = struct.unpack_from("<H", data, 10)[0], struct.unpack_from("<I", data, 12)[0]
    loc = at - 20
    if loc < 0:
        return count, size
    f.seek(loc)
    sig, diskno, reloff, disks = struct.unpack("<4sIQI", f.read(20))
    if sig != b"PK\x06\x07":
        return count, size
    if diskno != 0 or disks > 1:
        raise zipfile.BadZipFile("zipfiles that span multiple disks are not supported")
    rec_at = loc - 56
    if reloff > rec_at:
        raise zipfile.BadZipFile("Corrupt zip64 end of central directory locator")
    f.seek(reloff)
    extra = rec_at - reloff
    rec = f.read(56)
    if not rec.startswith(b"PK\x06\x06") and reloff != rec_at:
        f.seek(rec_at)
        extra = 0
        rec = f.read(56)
    if len(rec) != 56 or not rec.startswith(b"PK\x06\x06"):
        raise zipfile.BadZipFile("Zip64 end of central directory record not found")
    sz, = struct.unpack_from("<Q", rec, 4)
    count, size, diroffset = struct.unpack_from("<QQQ", rec, 32)
    if diroffset + size != reloff or sz + 12 != 56 + extra:
        raise zipfile.BadZipFile("Corrupt zip64 end of central directory record")
    return count, size


def _zip_counts(path):
    """(member count, file list size) from a zip's end record (zip64's whenever present), read before zipfile reads
    the file list; None when it cannot be found (zipfile then says what is wrong)."""
    with open(path, "rb") as f:
        return _end_record(f)


def _choose_member(zf, kind):
    """The member to read for kind -> (info, cue info or None); refuses none or several with a message."""
    infos = zf.infolist()
    if len(infos) > MAX_ZIP_MEMBERS:
        raise DumpError("this zip holds more than %d files: not a game's zip" % MAX_ZIP_MEMBERS)
    files = [i for i in infos if not i.is_dir() and not _apple_double(i.filename)]
    exts = EXTENSIONS[kind]
    what = {"ps1-disc": "PS1 disc image", "nds-rom": ".nds ROM", "gba-rom": ".gba ROM",
            "pc98-hdi": "PC-98 hard-disk image", "nes-rom": ".nes ROM"}[kind]
    cue = None
    if kind == "ps1-disc":
        cues = [i for i in files if _ext(i.filename) == ".cue"]
        if len(cues) > 1:
            raise DumpError("this zip holds %d cue sheets (%s): keep one disc per zip" % (
                len(cues), ", ".join(i.filename for i in cues[:4])))
        if cues:
            cue = cues[0]
            if cue.file_size > (1 << 16):
                raise DumpError("the cue sheet in this zip is too large to be one")
            text = _read_member(zf, cue, 1 << 16, cue.filename).decode("utf-8", "replace")
            name = _cue_first_name(text)
            found = [i for i in files if i.filename.replace("\\", "/").rsplit("/", 1)[-1].lower() == name.lower()
                     and _ext(i.filename) != ".cue"]
            if len(found) != 1:
                raise DumpError("the cue sheet in this zip names %s, which %s" % (
                    name, "is not in the zip" if not found else "the zip holds more than once"))
            return found[0], cue
    cands = [i for i in files if _ext(i.filename) in exts]
    if len(cands) == 1:
        return cands[0], None
    if not cands:
        others = sorted({_ext(i.filename) or "(no extension)" for i in files})
        raise DumpError("this zip holds no %s (%s): choose a zip with one inside" % (
            what, "it holds " + " ".join(others[:8]) + " files" if others else "it is empty"))
    raise DumpError("this zip holds %d %ss (%s%s): keep one per zip%s" % (
        len(cands), what, ", ".join(i.filename for i in cands[:4]), ", ..." if len(cands) > 4 else "",
        " or add its .cue" if kind == "ps1-disc" else ""))


def open_zip(path, kind, temp_dir=None, progress=None, cancel=None):
    """A dump inside a zip (see the module's notes) -> a dump with .archive."""
    try:
        counts = _zip_counts(path)
    except zipfile.BadZipFile as e:
        raise DumpError("not a zip this reader can open (%s)" % e) from None
    if counts and counts[0] > MAX_ZIP_MEMBERS:
        raise DumpError("this zip holds more than %d files: not a game's zip" % MAX_ZIP_MEMBERS)
    if counts and counts[1] > MAX_ZIP_DIRECTORY:
        raise DumpError("this zip's file list is %d MB, too large for a game's zip" % (counts[1] >> 20))
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, NotImplementedError) as e:
        raise DumpError("not a zip this reader can open (%s)" % e) from None
    with zf:
        info, cue = _choose_member(zf, kind)
        arch = {"zip": os.path.basename(path), "member": info.filename, "cue": cue.filename if cue else None}
        if kind != "ps1-disc":
            data = _read_member(zf, info, MAX_ROM_MEMBER, info.filename, progress, cancel)
            arch["sha256"] = hashlib.sha256(data).hexdigest()
            return _Zipped(KINDS[kind](data=data), arch)
        folder = temp_dir or tempfile.gettempdir()
        _sweep_temp(folder)
        suffix = _ext(info.filename) if _ext(info.filename) in (".iso", ".bin", ".chd") else ".bin"
        tmp, arch["sha256"] = _copy_member(zf, info, MAX_DISC_MEMBER, info.filename, folder, suffix, progress,
                                           cancel)
    try:
        return _Zipped(Ps1Disc(tmp), arch, tmp)
    except BaseException:
        _remove(tmp)
        raise


def unpacked_rom(path, kind, folder, progress=None, cancel=None):
    """The one ROM or disc image of this kind in a zip, copied into folder piece by piece (open_dump holds a ROM in memory) -> its path; None: the
    file is no zip, or it is read as it is (a phone game's .jar is a zip itself, and j2me.Jar looks into a zip of them)."""
    if kind == "j2me-jar":
        return None
    with open(path, "rb") as f:
        if not f.read(4).startswith(b"PK\x03\x04"):
            return None
    try:
        counts = _zip_counts(path)
        if counts and (counts[0] > MAX_ZIP_MEMBERS or counts[1] > MAX_ZIP_DIRECTORY):
            raise DumpError("this zip holds too many files: not a game's zip")
        with zipfile.ZipFile(path) as zf:
            info, _cue = _choose_member(zf, kind)
            return _copy_member(zf, info, MAX_DISC_MEMBER if kind == "ps1-disc" else MAX_ROM_MEMBER, "the disc image" if kind == "ps1-disc" else "the ROM",
                                folder, ".rom", progress, cancel)[0]
    except (zipfile.BadZipFile, NotImplementedError, zlib.error, EOFError) as e:
        raise DumpError("not a zip this reader can open (%s)" % e) from None


def open_dump(path, kind, temp_dir=None, progress=None, cancel=None):
    """The dump at path, read as `kind` (ps1-disc, nds-rom, gba-rom, pc98-hdi, nes-rom), or inside a zip there (temp_dir: where a disc
    image is copied while it is read; progress(done bytes, total bytes, member) is told as a member is read, and
    cancel() returning True between chunks stops it with "stopped"); raises DumpError with what was found."""
    if kind not in KINDS:
        raise DumpError("unknown dump kind %r" % kind)
    if not os.path.isfile(path):
        raise DumpError("there is no file there")
    try:
        with open(path, "rb") as f:
            head = f.read(8)
        other = next((v for k, v in _OTHER_ARCHIVES.items() if head.startswith(k)), None) or \
            {".7z": "7z", ".rar": "RAR"}.get(_ext(path))
        if other:
            raise DumpError("this is a %s archive, which the Mod Loader cannot read: unzip it (or re-pack it as a "
                            ".zip) and choose that" % other)
        if kind in COLLECTION_KINDS and _ext(path) == ".exe":
            return _open_collection(path, kind)
        if kind == "j2me-jar":   # (a .jar is itself a zip; j2me.Jar opens a .jar or a .zip of them)
            return KINDS[kind](path)
        if _ext(path) in ARCHIVE_EXTENSIONS or head.startswith(b"PK\x03\x04"):
            if kind in FOLDER_KINDS:
                raise DumpError("choose the game's program (its .exe) in the folder where the game is installed, not "
                                "an archive")
            return open_zip(path, kind, temp_dir, progress, cancel)
        return KINDS[kind](path)
    except OSError as e:
        raise DumpError("cannot read the file (%s)" % e) from None
    except DumpError:
        raise
    except (ValueError, IndexError, struct.error, UnicodeError, OverflowError, MemoryError, zlib.error,
            EOFError, zipfile.BadZipFile, NotImplementedError) as e:
        raise DumpError("damaged or not %s (%s)" % (kind, e)) from None


def dump_sha256(d, path):
    """sha256 of the whole dump: the zip member's when it came from a zip, else the file's."""
    content = getattr(d, "content_sha256", None)   # (an NES ROM: its body's, the header not counted)
    if content:
        return content()
    arch = getattr(d, "archive", None)
    return arch["sha256"] if arch else file_sha256(path)


def file_sha256(path, limit=None):
    """sha256 of a whole file (ROM checks)."""
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()
