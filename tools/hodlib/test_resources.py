"""Selftest of game mods' resources: the dump readers (hodlib/dumps.py) and the resources folder (hodlib/resources.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_resources.py

Every disc and ROM here is made by the test itself (a tiny ISO 9660 volume as .iso, .bin + .cue and CHD v5 with each
codec, an NDS and a GBA ROM): no game file is needed or stored. When the player's own Symphony of the Night CHDs lie
in the checkout's root (never committed: .gitignore), they are read too. Writes only to a temp folder.
"""
import binascii
import glob
import hashlib
import json
import lzma
import os
import shutil
import struct
import sys
import subprocess
import tempfile
import zipfile
import zlib

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import dumps, hodmod, resources  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, contains=""):
    try:
        fn()
    except exc as e:
        check(contains.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + ": did not raise")


# ---------------------------------------------------------------- a tiny ISO 9660 volume
def iso_volume(files, volume_id="SLUS_00067"):
    """{path: bytes} (one level of folders) -> the volume's 2048-byte sectors (bytes)."""
    sectors = {}
    nxt = [20]

    def alloc(n):
        at = nxt[0]
        nxt[0] += max(1, (n + 2047) // 2048)
        return at

    def record(name, lba, size, is_dir):
        nm = name.encode()
        n = 33 + len(nm) + (1 - len(nm) % 2)
        r = bytearray(n)
        r[0] = n
        struct.pack_into("<I", r, 2, lba)
        struct.pack_into(">I", r, 6, lba)
        struct.pack_into("<I", r, 10, size)
        struct.pack_into(">I", r, 14, size)
        r[25] = 2 if is_dir else 0
        r[32] = len(nm)
        r[33:33 + len(nm)] = nm
        return bytes(r)

    tree = {}
    for p, b in files.items():
        parts = p.split("/")
        tree.setdefault(parts[0] if len(parts) > 1 else "", {})[parts[-1]] = b

    def write_dir(entries, self_lba, parent_lba):
        body = bytearray(record("\0", self_lba, 2048, True) + record("\1", parent_lba, 2048, True))
        for name, (lba, size, is_dir) in sorted(entries.items()):
            body += record(name if is_dir else name + ";1", lba, size, is_dir)
        sectors[self_lba] = bytes(body).ljust(2048, b"\0")

    root_lba = alloc(2048)
    root_entries = {}
    for folder, items in tree.items():
        if folder:
            dl = alloc(2048)
            ents = {}
            for name, b in items.items():
                fl = alloc(len(b))
                for k in range(0, max(1, len(b)), 2048):
                    sectors[fl + k // 2048] = b[k:k + 2048].ljust(2048, b"\0")
                ents[name] = (fl, len(b), False)
            write_dir(ents, dl, root_lba)
            root_entries[folder] = (dl, 2048, True)
        else:
            for name, b in items.items():
                fl = alloc(len(b))
                for k in range(0, max(1, len(b)), 2048):
                    sectors[fl + k // 2048] = b[k:k + 2048].ljust(2048, b"\0")
                root_entries[name] = (fl, len(b), False)
    write_dir(root_entries, root_lba, root_lba)
    pvd = bytearray(2048)
    pvd[0:7] = b"\x01CD001\x01"
    pvd[40:72] = volume_id.encode().ljust(32)
    pvd[156:156 + 34] = record("\0", root_lba, 2048, True)
    sectors[16] = bytes(pvd)
    count = max(sectors) + 1
    return [sectors.get(i, bytes(2048)) for i in range(count)]


def raw_sector(lba, user, mode=2):
    """A 2352-byte raw sector: sync, header, (mode 2 form 1 subheader), user data, EDC/ECC (ECC real, EDC zero)."""
    s = bytearray(2352)
    s[0:12] = dumps.CD_SYNC
    m, sec = divmod(lba + 150, 75)
    mm, ss = divmod(m, 60)
    s[12:15] = bytes(int("%02d" % v, 16) for v in (mm, ss, sec))
    s[15] = mode
    if mode == 2:
        s[24:24 + 2048] = user
    else:
        s[16:16 + 2048] = user
    dumps._ecc_generate(s)
    return bytes(s)


# ---------------------------------------------------------------- a tiny CHD v5 writer (tests only)
class BitsOut:
    def __init__(self):
        self.bits = []

    def write(self, v, n):
        self.bits += [(v >> (n - 1 - i)) & 1 for i in range(n)]

    def data(self):
        b = self.bits + [0] * (-len(self.bits) % 8)
        return bytes(int("".join(map(str, b[i:i + 8])), 2) for i in range(0, len(b), 8))


def cd_hunk_compress(raw, codec, ecc_mask=0):
    """chd_cd_compressor: frames -> ECC flags, base length, base stream, subcode stream. Frames whose bit is set in
    ecc_mask lose their sync and ECC (as when the compressor found them regenerable)."""
    frames = len(raw) // dumps.CD_FRAME
    secs, subs, flags = bytearray(), bytearray(), bytearray((frames + 7) // 8)
    for f in range(frames):
        fr = bytearray(raw[f * dumps.CD_FRAME:(f + 1) * dumps.CD_FRAME])
        if ecc_mask & (1 << f):
            flags[f // 8] |= 1 << (f % 8)
            fr[0:12] = bytes(12)
            fr[0x81C:0x81C + 276] = bytes(276)
        secs += fr[:2352]
        subs += fr[2352:]

    def deflate(b):
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        return c.compress(bytes(b)) + c.flush()
    if codec == b"cdzl":
        base, sub = deflate(secs), deflate(subs)
    elif codec == b"cdlz":
        base = lzma.compress(bytes(secs), format=lzma.FORMAT_RAW, filters=[
            {"id": lzma.FILTER_LZMA1, "dict_size": dumps._lzma_dict_size(len(secs)), "lc": 3, "lp": 0, "pb": 2}])
        sub = deflate(subs)
    else:
        from compression import zstd
        base, sub = zstd.compress(bytes(secs)), zstd.compress(bytes(subs))
    lb = 2 if len(raw) < 65536 else 3
    return bytes(flags) + len(base).to_bytes(lb, "big") + base + sub


def write_chd(path, frames_data, codec=b"cdzl", hunk_frames=4, self_ref=None, parent=False, ecc_mask=0,
              uncompressed=False, damage_hunk=None, track_type="MODE2_RAW"):
    """A CD CHD v5 of the given raw frames (each 2448 bytes). self_ref = (hunk, earlier hunk): stored as a copy."""
    hb = hunk_frames * dumps.CD_FRAME
    data = b"".join(frames_data)
    data += bytes(-len(data) % hb)
    hunks = [data[i:i + hb] for i in range(0, len(data), hb)]
    meta_text = ("TRACK:1 TYPE:%s SUBTYPE:NONE FRAMES:%d PREGAP:0 PGTYPE:MODE1 PGSUB:RW POSTGAP:0" %
                 (track_type, len(frames_data))).encode() + b"\0"
    head_len, meta_off = 124, 124
    meta = b"CHT2" + b"\x01" + len(meta_text).to_bytes(3, "big") + struct.pack(">Q", 0) + meta_text
    body_off = meta_off + len(meta)
    body = bytearray()
    if uncompressed:
        # raw map: 4-byte hunk numbers (units of hunkbytes); hunks stored at hunk-aligned offsets
        map_off = body_off
        first = (map_off + 4 * len(hunks) + hb - 1) // hb
        mp = b"".join(struct.pack(">I", first + i) for i in range(len(hunks)))
        pad = bytes(first * hb - (map_off + len(mp)))
        out = mp + pad + b"".join(hunks)
        codecs = [b"\0\0\0\0"] * 4
    else:
        entries = []
        for i, h in enumerate(hunks):
            if self_ref and i == self_ref[0]:
                entries.append((5, 0, self_ref[1], 0))
                continue
            c = cd_hunk_compress(h, codec, ecc_mask if i == 0 else 0)
            crc = binascii.crc_hqx(h, 0xFFFF)
            if damage_hunk == i:
                crc ^= 1
            entries.append((0, len(c), body_off + len(body), crc))
            body += c
        map_off = body_off + len(body)
        bits = BitsOut()
        for _ in range(16):     # every code 4 bits (a complete tree): escape 1, value 4, repeat 16-3
            pass
        bits.write(1, 4)
        bits.write(4, 4)
        bits.write(13, 4)
        for t, *_ in entries:
            bits.write(t, 4)
        raw = bytearray()
        lengthbits, selfbits = 24, 16
        for t, ln, off, crc in entries:
            if t == 0:
                bits.write(ln, lengthbits)
                bits.write(crc, 16)
                raw += bytes([0]) + ln.to_bytes(3, "big") + off.to_bytes(6, "big") + crc.to_bytes(2, "big")
            else:
                bits.write(off, selfbits)
                raw += bytes([5]) + (0).to_bytes(3, "big") + off.to_bytes(6, "big") + (0).to_bytes(2, "big")
        mdata = bits.data()
        mh = struct.pack(">I", len(mdata)) + body_off.to_bytes(6, "big") + struct.pack(">H", binascii.crc_hqx(bytes(raw), 0xFFFF)) + \
            bytes([lengthbits, selfbits, 0, 0])
        out = bytes(body) + mh + mdata
        codecs = [codec, b"cdzl", b"\0\0\0\0", b"\0\0\0\0"]
    header = bytearray(124)
    header[0:8] = dumps.CHD_TAG
    struct.pack_into(">II", header, 8, head_len, 5)
    for i, c in enumerate(codecs):
        header[16 + 4 * i:20 + 4 * i] = c
    struct.pack_into(">QQQ", header, 32, len(hunks) * hb, map_off, meta_off)
    struct.pack_into(">II", header, 56, hb, dumps.CD_FRAME)
    if parent:
        header[104:124] = b"\x11" * 20
    with open(path, "wb") as f:
        f.write(bytes(header) + meta + out)


def nds_rom(files, game_code="YR9E", title="CASTLEVANIA3"):
    """A tiny NDS ROM: header, a file name table with one folder, a FAT, the files."""
    names = sorted(files)
    folders = sorted({n.split("/")[0] for n in names if "/" in n})
    root_files = [n for n in names if "/" not in n]
    # FNT: main table (root + folders), then sub-tables
    subs, ids, fid = [], {}, 0
    entries_root = bytearray()
    for n in root_files:
        entries_root += bytes([len(n)]) + n.encode()
        ids[n] = fid
        fid += 1
    for k, fo in enumerate(folders):
        entries_root += bytes([0x80 | len(fo)]) + fo.encode() + struct.pack("<H", 0xF001 + k)
    entries_root += b"\0"
    sub_tables = [entries_root]
    firsts = [0]
    for fo in folders:
        t, first = bytearray(), fid
        for n in names:
            if n.startswith(fo + "/"):
                leaf = n.split("/", 1)[1]
                t += bytes([len(leaf)]) + leaf.encode()
                ids[n] = fid
                fid += 1
        sub_tables.append(t + b"\0")
        firsts.append(first)
    main = bytearray()
    off = 8 * len(sub_tables)
    for k, t in enumerate(sub_tables):
        main += struct.pack("<IHH", off, firsts[k], len(sub_tables) if k == 0 else 0xF000)
        off += len(t)
    fnt = bytes(main) + b"".join(sub_tables)
    data_off = 0x4000
    blob, fat = bytearray(), bytearray(8 * fid)
    for n in names:
        s = data_off + len(blob)
        blob += files[n]
        struct.pack_into("<II", fat, 8 * ids[n], s, s + len(files[n]))
        blob += bytes(-len(blob) % 4)
    fnt_off = 0x1000
    fat_off = 0x2000
    rom = bytearray(data_off) + blob
    rom[0:12] = title.encode().ljust(12, b"\0")
    rom[12:16] = game_code.encode()
    struct.pack_into("<IIII", rom, 0x40, fnt_off, len(fnt), fat_off, len(fat))
    rom[fnt_off:fnt_off + len(fnt)] = fnt
    rom[fat_off:fat_off + len(fat)] = fat
    return bytes(rom)


def gba_rom(payload, game_code="AAME", title="DRACULA AGB1"):
    rom = bytearray(0x200) + payload
    rom[0xA0:0xAC] = title.encode().ljust(12, b"\0")
    rom[0xAC:0xB0] = game_code.encode()
    rom[0xB2] = 0x96
    return bytes(rom)


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ---------------------------------------------------------------- tests
def main():
    tmp = tempfile.mkdtemp(prefix="hodres_")
    try:
        run(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


def run(tmp):
    exe = b"PS-X EXE" + bytes(range(256)) * 9
    dra = os.urandom(5000)
    big = os.urandom(70000)
    files = {"SLUS_000.67": exe, "DRA.BIN": dra, "BIN/WEAPON0.BIN": big, "SERVANT/FT_001.BIN": b"servant" * 100}
    secs = iso_volume(files)

    # 1. plain images
    iso = os.path.join(tmp, "disc.iso")
    open(iso, "wb").write(b"".join(secs))
    binp = os.path.join(tmp, "Disc (Track 1).bin")
    open(binp, "wb").write(b"".join(raw_sector(i, s) for i, s in enumerate(secs)))
    cue = os.path.join(tmp, "disc.cue")
    open(cue, "w").write('FILE "Disc (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    bin1 = os.path.join(tmp, "mode1.bin")
    open(bin1, "wb").write(b"".join(raw_sector(i, s, mode=1) for i, s in enumerate(secs)))
    for p, what in ((iso, ".iso"), (binp, ".bin (MODE2/2352)"), (cue, ".cue"), (bin1, ".bin (MODE1/2352)")):
        d = dumps.open_dump(p, "ps1-disc")
        check(d.volume_id == "SLUS_00067" and d.read_file("DRA.BIN") == dra and d.read_file("bin/weapon0.bin") == big
              and d.read_file("SLUS_000.67") == exe, "reads files from a %s" % what)
        d.close()

    # 2. CHD v5: each codec, uncompressed, a self reference, ECC rebuilt, damage, parent
    frames = [raw_sector(i, s) + bytes(range(96)) for i, s in enumerate(secs)]
    for codec in (b"cdzl", b"cdlz", b"cdzs"):
        p = os.path.join(tmp, "disc_%s.chd" % codec.decode())
        write_chd(p, frames, codec=codec)
        d = dumps.open_dump(p, "ps1-disc")
        check(d.volume_id == "SLUS_00067" and d.read_file("DRA.BIN") == dra and d.read_file("BIN/WEAPON0.BIN") == big,
              "reads files from a CHD (%s)" % codec.decode())
        d.close()
    p = os.path.join(tmp, "disc_none.chd")
    write_chd(p, frames, uncompressed=True)
    d = dumps.open_dump(p, "ps1-disc")
    check(d.read_file("BIN/WEAPON0.BIN") == big, "reads an uncompressed CHD")
    d.close()
    # a hunk stored as a copy of another: make two identical hunks (sectors 0-3 and 4-7 are both empty)
    p = os.path.join(tmp, "disc_self.chd")
    write_chd(p, frames, self_ref=(1, 0))
    c = dumps.Chd(p)
    check(c.hunk(1) == c.hunk(0) and c.entries[1][0] == dumps.CT_SELF, "a hunk stored as a copy (COMPRESSION_SELF)")
    c.close()
    # ECC: the compressor dropped sync and ECC of frames 0-3 (bits set); the reader rebuilds them (and the CRC holds)
    p = os.path.join(tmp, "disc_ecc.chd")
    write_chd(p, frames, ecc_mask=0b1111)
    c = dumps.Chd(p)
    check(c.hunk(0) == b"".join(frames[0:4]), "sectors whose ECC the codec dropped are rebuilt exactly")
    c.close()
    p = os.path.join(tmp, "disc_bad.chd")
    write_chd(p, frames, damage_hunk=5)
    d = dumps.open_dump(p, "ps1-disc")
    raises(lambda: [d.src.chd.hunk(i) for i in range(d.src.chd.hunkcount)], dumps.DumpError, "a damaged hunk is refused", "damaged")
    d.close()
    p = os.path.join(tmp, "disc_parent.chd")
    write_chd(p, frames, parent=True)
    raises(lambda: dumps.open_dump(p, "ps1-disc"), dumps.DumpError, "a CHD with a parent is refused", "parent")
    trunc = os.path.join(tmp, "disc_cut.chd")
    open(trunc, "wb").write(open(os.path.join(tmp, "disc_cdzl.chd"), "rb").read()[:3000])
    raises(lambda: dumps.open_dump(trunc, "ps1-disc"), dumps.DumpError, "a cut-short CHD is refused")
    junk = os.path.join(tmp, "junk.iso")
    open(junk, "wb").write(os.urandom(100000))
    raises(lambda: dumps.open_dump(junk, "ps1-disc"), dumps.DumpError, "random bytes are not a disc", "not a PS1 disc")

    # 3. ROMs
    nds = os.path.join(tmp, "ooe.nds")
    so = os.urandom(3000)
    open(nds, "wb").write(nds_rom({"so/p_rbc09.dat": so, "sc2/f_rbc09.dat": b"tex" * 50, "arm9.bin": b"x" * 10}))
    d = dumps.open_dump(nds, "nds-rom")
    check(d.game_code == "YR9E" and d.read_file("so/p_rbc09.dat") == so and d.read_file("SC2/F_RBC09.DAT") == b"tex" * 50,
          "reads files from an NDS ROM")
    raises(lambda: d.read_file("so/missing.dat"), dumps.DumpError, "a missing NDS file is named", "not in the rom")
    d.close()
    loop = bytearray(open(nds, "rb").read())   # (the root folder lists itself as a subfolder: never walked forever)
    fnt_off = struct.unpack_from("<I", loop, 0x40)[0]
    sub = struct.unpack_from("<I", loop, fnt_off)[0]
    loop[fnt_off + sub:fnt_off + sub + 6] = bytes([0x81]) + b"L" + struct.pack("<H", 0xF000) + bytes(2)
    loopp = os.path.join(tmp, "loop.nds")
    open(loopp, "wb").write(loop)
    raises(lambda: dumps.open_dump(loopp, "nds-rom"), dumps.DumpError, "a folder that lists itself is refused", "damaged")
    gba = os.path.join(tmp, "cotm.gba")
    payload = os.urandom(0x2000)
    open(gba, "wb").write(gba_rom(payload))
    d = dumps.open_dump(gba, "gba-rom")
    check(d.game_code == "AAME" and d.read_range(0x200, 16) == payload[:16], "reads ranges from a GBA ROM")
    raises(lambda: d.read_range(0x10000000, 4), dumps.DumpError, "a range past a ROM's end is refused")
    d.close()
    raises(lambda: dumps.open_dump(iso, "gba-rom"), dumps.DumpError, "a disc is not a GBA ROM", "not a GBA ROM")

    # 3b. dumps inside a zip
    def mkzip(name, members, method=zipfile.ZIP_DEFLATED):
        zp = os.path.join(tmp, name)
        with zipfile.ZipFile(zp, "w", method) as z:
            for n, data in members.items():
                if n.endswith("/"):
                    z.writestr(zipfile.ZipInfo(n), b"")
                else:
                    z.writestr(n, data)
        return zp
    nds_b, gba_b = open(nds, "rb").read(), open(gba, "rb").read()
    zt = os.path.join(tmp, "ziptemp")
    zn = mkzip("ooe.zip", {"Readme.txt": b"hi", "info.nfo": b"x", "ooe.sfv": b"y", "roms/": b"", "roms/ooe.nds": nds_b})
    d = dumps.open_dump(zn, "nds-rom", temp_dir=zt)
    check(d.game_code == "YR9E" and d.read_file("so/p_rbc09.dat") == so and d.archive["member"] == "roms/ooe.nds"
          and d.archive["sha256"] == sha(nds_b) and dumps.dump_sha256(d, zn) == sha(nds_b),
          "an NDS ROM in a zip (with extras and a folder) reads; its record names the member and its sha256")
    d.close()
    zg = mkzip("cotm_stored.zip", {"cotm.gba": gba_b}, zipfile.ZIP_STORED)
    d = dumps.open_dump(zg, "gba-rom")
    check(d.game_code == "AAME" and d.read_range(0x200, 16) == payload[:16], "a GBA ROM in a zip (stored) reads")
    d.close()
    for method, mname in ((zipfile.ZIP_BZIP2, "bzip2"), (zipfile.ZIP_LZMA, "LZMA")):
        zg = mkzip("cotm_%s.zip" % mname, {"cotm.gba": gba_b}, method)
        raises(lambda: dumps.open_dump(zg, "gba-rom"), dumps.DumpError, "a %s member is refused" % mname,
               "%s, which the Mod Loader does not read: re-zip it with deflate (the usual zip)" % mname)
    zmac = mkzip("ooe_mac.zip", {"__MACOSX/roms/._ooe.nds": b"\0\5\x16\7", "roms/._ooe.nds": b"\0\5\x16\7",
                                 "roms/ooe.nds": nds_b, "__MACOSX/._roms": b"x"})
    d = dumps.open_dump(zmac, "nds-rom", temp_dir=zt)
    check(d.archive["member"] == "roms/ooe.nds", "macOS extras (__MACOSX/, ._ files) are skipped when choosing the member")
    d.close()
    raises(lambda: dumps.open_dump(zn, "gba-rom"), dumps.DumpError, "a zip without the kind's file says what it holds", ".nds")
    two = mkzip("two.zip", {"a.gba": gba_b, "b.gba": gba_b})
    raises(lambda: dumps.open_dump(two, "gba-rom"), dumps.DumpError, "a zip with two ROMs is refused", "2 .gba roms")
    empty = mkzip("empty.zip", {"readme.txt": b"x"})
    raises(lambda: dumps.open_dump(empty, "nds-rom"), dumps.DumpError, "a zip with no ROM is refused", "no .nds rom")
    enc = bytearray(open(mkzip("enc.zip", {"cotm.gba": gba_b}, zipfile.ZIP_STORED), "rb").read())
    for sig, flag in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):   # (the encrypted flag, in the local and central headers)
        enc[enc.find(sig) + flag] |= 1
    encp = os.path.join(tmp, "enc.zip")
    open(encp, "wb").write(enc)
    raises(lambda: dumps.open_dump(encp, "gba-rom"), dumps.DumpError, "an encrypted zip is refused", "password")
    bomb = mkzip("bomb.zip", {"big.nds": b"\0" * (1 << 20)})
    old = dumps.MAX_ROM_MEMBER
    dumps.MAX_ROM_MEMBER = 1 << 19
    try:
        raises(lambda: dumps.open_dump(bomb, "nds-rom"), dumps.DumpError, "a member larger than the cap is refused before reading", "refused")
    finally:
        dumps.MAX_ROM_MEMBER = old
    lie = bytearray(open(bomb, "rb").read())   # (headers that claim a small size: never more is read)
    struct.pack_into("<I", lie, lie.find(b"PK\x01\x02") + 24, 1000)
    struct.pack_into("<I", lie, 22, 1000)
    liep = os.path.join(tmp, "lie.zip")
    open(liep, "wb").write(lie)
    raises(lambda: dumps.open_dump(liep, "nds-rom"), dumps.DumpError,
           "a member bigger than its header says is refused (zipfile stops at the declared size: its CRC check fires)",
           "big.nds in this zip is damaged (Bad CRC-32")
    short = bytearray(open(bomb, "rb").read())   # (headers that claim more than the member holds)
    struct.pack_into("<I", short, short.find(b"PK\x01\x02") + 24, (1 << 20) + 1000)   # (a size deflate could give)
    struct.pack_into("<I", short, 22, (1 << 20) + 1000)
    shortp = os.path.join(tmp, "short.zip")
    open(shortp, "wb").write(short)
    raises(lambda: dumps.open_dump(shortp, "nds-rom"), dumps.DumpError, "a member smaller than its header says is refused",
           "shorter than its header says")
    # a declared size its compressed bytes cannot produce is refused before anything is allocated
    huge = bytearray(open(bomb, "rb").read())
    struct.pack_into("<I", huge, huge.find(b"PK\x01\x02") + 24, 3 << 20)
    struct.pack_into("<I", huge, 22, 3 << 20)
    hugep = os.path.join(tmp, "huge.zip")
    open(hugep, "wb").write(huge)
    allocs = []
    real_ba = dumps.bytearray if hasattr(dumps, "bytearray") else None
    dumps.bytearray = lambda *a: allocs.append(a) or bytearray(*a)
    try:
        raises(lambda: dumps.open_dump(hugep, "nds-rom"), dumps.DumpError,
               "a deflate member claiming more than 1032:1 of its compressed size is refused", "which cannot be")
    finally:
        if real_ba is None:
            del dumps.bytearray
        else:
            dumps.bytearray = real_ba
    check(not allocs, "... before its buffer is allocated")
    st = bytearray(open(mkzip("stored_lie.zip", {"cotm.gba": gba_b}, zipfile.ZIP_STORED), "rb").read())
    struct.pack_into("<I", st, st.find(b"PK\x01\x02") + 24, len(gba_b) - 16)
    struct.pack_into("<I", st, 22, len(gba_b) - 16)
    stp = os.path.join(tmp, "stored_lie.zip")
    open(stp, "wb").write(st)
    raises(lambda: dumps.open_dump(stp, "gba-rom"), dumps.DumpError,
           "a stored member whose size differs from its compressed size is refused", "which cannot be")
    # zipfile's NotImplementedError (a method or feature it lacks) is a DumpError
    real_rgc = zipfile.ZipFile._RealGetContents
    def nie(*a, **k):
        raise NotImplementedError("a zip feature zipfile lacks")
    zipfile.ZipFile._RealGetContents = nie
    try:
        raises(lambda: dumps.open_dump(zn, "nds-rom"), dumps.DumpError,
               "NotImplementedError opening the zip -> DumpError", "zip feature zipfile lacks")
    finally:
        zipfile.ZipFile._RealGetContents = real_rgc
    real_read = zipfile.ZipExtFile.read
    zipfile.ZipExtFile.read = nie
    try:
        raises(lambda: dumps.open_dump(zn, "nds-rom"), dumps.DumpError,
               "NotImplementedError reading a member -> DumpError", "zip feature zipfile lacks")
    finally:
        zipfile.ZipExtFile.read = real_read
    # a ROM in memory comes in by the data= keyword only: a bytes argument is a path, never ROM data
    g = dumps.GbaRom(data=gba_b)
    check(g.game_code == "AAME" and g.read_range(0xAC, 4) == b"AAME", "GbaRom(data=...) reads a ROM in memory")
    g.close()
    raises(lambda: dumps.GbaRom(gba_b), (OSError, ValueError), "GbaRom(bytes) is taken as a path, not as ROM data")
    raises(lambda: dumps.NdsRom(nds, data=nds_b), TypeError, "a path and data= together are refused", "not both")
    raises(lambda: dumps.NdsRom(), TypeError, "neither a path nor data= is refused", "neither")
    seen = []
    real = zipfile.ZipExtFile.read
    def spy(self, n=-1):
        seen.append(n)
        return real(self, n)
    zipfile.ZipExtFile.read = spy
    try:
        dumps.open_dump(bomb, "nds-rom")
    except dumps.DumpError:
        pass
    finally:
        zipfile.ZipExtFile.read = real
    check(seen and all(0 < n <= dumps.CHUNK for n in seen), "a member is read in chunks of at most 1 MiB (%s)" % seen[:4])
    many = bytearray(open(mkzip("many.zip", {"cotm.gba": gba_b}), "rb").read())
    eocd = many.rfind(b"PK\x05\x06")
    struct.pack_into("<HH", many, eocd + 8, 20000, 20000)
    manyp = os.path.join(tmp, "many.zip")
    open(manyp, "wb").write(many)
    raises(lambda: dumps.open_dump(manyp, "gba-rom"), dumps.DumpError,
           "a zip whose end record lists over 10,000 files is refused before its file list is read", "more than 10000 files")
    old = dumps.MAX_ZIP_DIRECTORY
    dumps.MAX_ZIP_DIRECTORY = 10
    try:
        raises(lambda: dumps.open_dump(zn, "nds-rom"), dumps.DumpError, "a zip with a huge file list is refused", "file list")
    finally:
        dumps.MAX_ZIP_DIRECTORY = old
    z64 = os.path.join(tmp, "z64.zip")
    with zipfile.ZipFile(z64, "w", zipfile.ZIP_DEFLATED) as z:
        with z.open("cotm.gba", "w", force_zip64=True) as f:
            f.write(gba_b)
    check(dumps._zip_counts(z64)[0] == 1, "the member count is read from the end record")

    def with_zip64(src, name, count, size, eocd_count=None, eocd_size=None):
        """src's zip with a zip64 end record + locator before its end record (as zipfile reads them whenever the
        locator is there), counting `count` members in `size` bytes; the plain end record says eocd_*."""
        b = bytearray(open(src, "rb").read())
        e = b.rfind(b"PK\x05\x06")
        cd_size, cd_off = struct.unpack_from("<II", b, e + 12)
        rec = struct.pack("<4sQHHIIQQQQ", b"PK\x06\x06", 44, 45, 45, 0, 0, count, count, size, cd_off)
        loc = struct.pack("<4sIQI", b"PK\x06\x07", 0, e, 1)
        tail = bytearray(b[e:])
        if eocd_count is not None:
            struct.pack_into("<HH", tail, 8, eocd_count, eocd_count)
        if eocd_size is not None:
            struct.pack_into("<I", tail, 12, eocd_size)
        p = os.path.join(tmp, name)
        open(p, "wb").write(bytes(b[:e]) + rec + loc + bytes(tail))
        return p, cd_size
    plain = mkzip("plain.zip", {"cotm.gba": gba_b})
    pb = open(plain, "rb").read()
    cd_size = struct.unpack_from("<I", pb, pb.rfind(b"PK\x05\x06") + 12)[0]
    m64, _ = with_zip64(plain, "m64.zip", 20000, cd_size, eocd_count=1)
    raises(lambda: dumps.open_dump(m64, "gba-rom"), dumps.DumpError,
           "a zip64 record counting 20,000 files is refused although the plain end record says 1",
           "more than 10000 files")
    s64, _ = with_zip64(plain, "s64.zip", 1, cd_size, eocd_size=5)
    old = dumps.MAX_ZIP_DIRECTORY
    dumps.MAX_ZIP_DIRECTORY = cd_size - 1
    try:
        raises(lambda: dumps.open_dump(s64, "gba-rom"), dumps.DumpError,
               "the file list size is the zip64 record's (zipfile's), not the plain end record's", "file list")
    finally:
        dumps.MAX_ZIP_DIRECTORY = old
    ok64, _ = with_zip64(plain, "ok64.zip", 1, cd_size)
    d = dumps.open_dump(ok64, "gba-rom")
    check(d.game_code == "AAME", "a zip with a valid zip64 end record still opens")
    d.close()
    cm = os.path.join(tmp, "comment.zip")
    with zipfile.ZipFile(cm, "w") as z:
        z.writestr("cotm.gba", gba_b)
        z.comment = b"a comment"
    for p in (plain, z64, m64, s64, ok64, cm, zn):
        with open(p, "rb") as f:
            a = dumps._end_record(f)
            b = dumps._end_record_copy(f)
        check(a == b and a is not None, "the end-record search copy agrees with zipfile's on %s (%s)"
              % (os.path.basename(p), a))
    check(hasattr(zipfile, "_EndRecData"), "zipfile._EndRecData exists (else dumps uses its copy of the search)")
    sevenz = os.path.join(tmp, "ooe.7z")
    open(sevenz, "wb").write(b"7z\xbc\xaf\x27\x1c" + bytes(30))
    raises(lambda: dumps.open_dump(sevenz, "nds-rom"), dumps.DumpError, "a 7z says to unzip it or use a .zip", "unzip it")
    binb = open(binp, "rb").read()
    cueb = open(cue, "rb").read()
    zc = mkzip("disc_cue.zip", {"Disc/disc.cue": cueb, "Disc/Disc (Track 1).bin": binb,
                                "Disc/Disc (Track 2).bin": b"\0" * 2352 * 20})
    d = dumps.open_dump(zc, "ps1-disc", temp_dir=zt)
    tmpfile = d._temp
    check(d.volume_id == "SLUS_00067" and d.read_file("DRA.BIN") == dra and d.archive["cue"] == "Disc/disc.cue"
          and d.archive["member"] == "Disc/Disc (Track 1).bin" and d.archive["sha256"] == sha(binb)
          and os.path.dirname(tmpfile) == zt, "a .cue + its .bins in a zip: the data track is read (copied into temp_dir)")
    d.close()
    check(not os.path.exists(tmpfile) and not os.listdir(zt), "the temp copy is deleted when the dump is closed")
    zi = mkzip("disc_iso.zip", {"disc.iso": open(iso, "rb").read(), "disc.txt": b"x"})
    d = dumps.open_dump(zi, "ps1-disc", temp_dir=zt)
    check(d.read_file("BIN/WEAPON0.BIN") == big, "an .iso in a zip reads")
    d.close()
    zch = mkzip("disc_chd.zip", {"disc.chd": open(os.path.join(tmp, "disc_cdzl.chd"), "rb").read()}, zipfile.ZIP_STORED)
    d = dumps.open_dump(zch, "ps1-disc", temp_dir=zt)
    check(d.read_file("DRA.BIN") == dra, "a .chd in a zip reads")
    d.close()
    twob = mkzip("disc_two.zip", {"a.bin": binb, "b.bin": binb})
    raises(lambda: dumps.open_dump(twob, "ps1-disc", temp_dir=zt), dumps.DumpError, "two disc images and no .cue are refused", "add its .cue")
    nocue = mkzip("disc_nobin.zip", {"disc.cue": cueb})
    raises(lambda: dumps.open_dump(nocue, "ps1-disc", temp_dir=zt), dumps.DumpError, "a .cue whose .bin is missing is refused", "not in the zip")
    junkz = mkzip("disc_junk.zip", {"disc.iso": os.urandom(100000)})
    raises(lambda: dumps.open_dump(junkz, "ps1-disc", temp_dir=zt), dumps.DumpError, "random bytes in a zip are not a disc", "not a PS1 disc")
    check(not os.listdir(zt), "no temp copy is left after refusals")
    # progress and stop during a disc copy out of a zip
    calls = []
    oldc = dumps.CHUNK
    dumps.CHUNK = 4096
    try:
        d = dumps.open_dump(zc, "ps1-disc", temp_dir=zt, progress=lambda n, t, m: calls.append((n, t, m)))
        d.close()
        check(len(calls) > 2 and calls[-1] == (len(binb), len(binb), "Disc/Disc (Track 1).bin") and
              all(a[0] < b[0] for a, b in zip(calls, calls[1:])), "a disc copy tells its progress chunk by chunk")
        calls.clear()
        raises(lambda: dumps.open_dump(zc, "ps1-disc", temp_dir=zt, progress=lambda n, t, m: calls.append(n),
                                       cancel=lambda: len(calls) >= 2), dumps.DumpError, "a stop between chunks stops the copy", "stopped")
        check(len(calls) == 2 and not os.listdir(zt), "a stopped copy leaves no temp file")
    finally:
        dumps.CHUNK = oldc
    # a temp copy that cannot be written says so (not "cannot read the file")
    blocker = os.path.join(tmp, "not_a_folder")
    open(blocker, "wb").write(b"x")
    raises(lambda: dumps.open_dump(zc, "ps1-disc", temp_dir=os.path.join(blocker, "t")), dumps.DumpError,
           "an unwritable dump-temp says the temp copy could not be written", "temporary copy of Disc/Disc (Track 1).bin could not be written")
    real_write = os.write
    def full(fd, b):
        raise OSError(28, "No space left on device")
    os.write = full
    try:
        raises(lambda: dumps.open_dump(zc, "ps1-disc", temp_dir=zt), dumps.DumpError,
               "a full disk says the temp copy could not be written", "could not be written in %s (No space left" % zt)
    finally:
        os.write = real_write
    check(not os.listdir(zt), "a failed temp copy is removed")
    # the start-up sweep: every leftover goes (age 0); the per-open sweep keeps recent ones
    left = os.path.join(zt, dumps.TEMP_PREFIX + "left.bin")
    open(left, "wb").write(b"x")
    dumps.sweep_temp(zt)
    check(os.path.exists(left), "the per-open sweep keeps a recent temp copy (it may be in use)")
    dumps.sweep_temp(zt, age=0)
    check(not os.path.exists(left), "the start-up sweep removes a leftover whatever its age")
    ml = open(os.path.join(TOOLS, "modloader", "modloader.py"), encoding="utf-8").read()
    check("sweep_dump_temp()" in ml and 'dumps.sweep_temp(os.path.join(DATA, "dump-temp"), age=0)' in ml,
          "the Mod Loader sweeps <loader data>/dump-temp at start-up")
    # a non-zip .cue: folders and a drive are stripped from its FILE name; an empty name is an error
    cue_drive = os.path.join(tmp, "drive.cue")
    open(cue_drive, "w").write('FILE "C:\\Games\\SOTN\\Disc (Track 1).bin" BINARY\n  TRACK 01 MODE2/2352\n')
    d = dumps.open_dump(cue_drive, "ps1-disc")
    check(d.volume_id == "SLUS_00067", "a .cue naming C:\\...\\file.bin reads the .bin next to it")
    d.close()
    cue_drive2 = os.path.join(tmp, "drive2.cue")
    open(cue_drive2, "w").write('FILE "D:Disc (Track 1).bin" BINARY\n')
    d = dumps.open_dump(cue_drive2, "ps1-disc")
    check(d.volume_id == "SLUS_00067", "a .cue naming D:file.bin (a drive, no folder) reads the .bin next to it")
    d.close()
    cue_empty = os.path.join(tmp, "empty.cue")
    open(cue_empty, "w").write('FILE "" BINARY\nFILE "Disc (Track 1).bin" BINARY\n')
    raises(lambda: dumps.open_dump(cue_empty, "ps1-disc"), dumps.DumpError, "an empty FILE name is an error", "names no file")
    # dumps read without lzma (a Python built without it): only a CHD's LZMA hunks need it
    code = ("import sys; sys.modules['lzma'] = None; sys.path.insert(0, sys.argv[1]); from hodlib import dumps\n"
            "for p, k in zip(sys.argv[2::2], sys.argv[3::2]): dumps.open_dump(p, k, temp_dir=sys.argv[-1]).close()\n"
            "print('ok')")
    out = subprocess.run([sys.executable, "-I", "-c", code, TOOLS, iso, "ps1-disc", zn, "nds-rom", zc, "ps1-disc", zt],
                         capture_output=True, text=True)
    check(out.stdout.strip() == "ok", "dumps read on a Python without lzma (%s)" % (out.stderr.strip()[-200:] or "ok"))

    # 4. the resources block
    block = {"sources": [{"id": "sotn", "label": "Symphony of the Night disc", "kind": "ps1-disc",
                          "accept": [{"id": "usa", "label": "USA (SLUS-00067)", "volume_id": "SLUS_00067",
                                      "files": {"SLUS_000.67": sha(exe)}}]},
                         {"id": "ooe", "label": "Order of Ecclesia", "kind": "nds-rom", "required": False,
                          "accept": [{"id": "usa", "label": "USA", "game_code": "YR9E", "files": {"so/p_rbc09.dat": sha(so)}}]},
                         {"id": "cotm", "label": "Circle of the Moon", "kind": "gba-rom", "required": False,
                          "accept": [{"id": "usa", "label": "USA", "game_code": "AAME", "sha256": sha(open(gba, "rb").read())}]}],
             "files": [{"name": "raw/sotn/DRA.BIN", "from": "sotn", "get": {"path": "DRA.BIN"}, "sha256": sha(dra)},
                       {"name": "raw/sotn/BIN/WEAPON0.BIN", "from": "sotn", "get": {"path": "BIN/WEAPON0.BIN"}, "sha256": sha(big)},
                       {"name": "raw/ooe/so/p_rbc09.dat", "from": "ooe", "get": {"path": "so/p_rbc09.dat"}, "sha256": sha(so)},
                       {"name": "raw/cotm/anim.bin", "from": "cotm", "get": {"offset": "0x200", "size": 64}, "sha256": sha(payload[:64])}]}
    check(resources.parse(block)["sources"][1]["required"] is False, "a valid block parses")
    for bad, what in ((dict(block, files=[dict(block["files"][0], name="raw/../x")]), "a name with .."),
                      (dict(block, files=[dict(block["files"][0], **{"from": "nope"})]), "a file from no source"),
                      (dict(block, make=[{"kind": "x"}]), "converters (not in this loader yet)"),
                      (dict(block, files=[dict(block["files"][0], sha256="00")]), "a bad sha256"),
                      (dict(block, files=[dict(block["files"][0], get={"offset": 0, "size": 4})]), "a range from a disc"),
                      (dict(block, files=[dict(block["files"][0], name="raw/sotn/NUL.bin")]), "a device name"),
                      (dict(block, files=[dict(block["files"][0], name="raw/sotn/x.")]), "a name ending with a dot"),
                      (dict(block, files=[dict(block["files"][0], name="raw/sotn/a"), dict(block["files"][1], name="raw/sotn/a/b")]),
                       "a file that is also a folder")):
        raises(lambda b=bad: resources.parse(b), resources.ResourceError, "refused: " + what)
    check(resources.spec_hash(block) == resources.spec_hash(json.loads(json.dumps(block))), "the spec hash is stable")

    root = os.path.join(tmp, "hodmods")
    os.makedirs(root)
    r = resources.Resources(root, "test-mod", block)
    st = r.status()
    check(not st["ready"] and [s["state"] for s in st["sources"]] == ["missing"] * 3, "nothing taken yet: not ready")
    raises(lambda: r.extract("sotn", gba), resources.ResourceError, "a ROM offered as the disc is named", "not a PS1 disc")
    other = os.path.join(tmp, "other.iso")
    open(other, "wb").write(b"".join(iso_volume(dict(files, **{"SLUS_000.67": b"other exe"}))))
    raises(lambda: r.extract("sotn", other), resources.ResourceError, "a disc with another file is refused, and says so", "not the one")
    seen = []
    st = r.extract("sotn", os.path.join(tmp, "disc_cdlz.chd"), progress=lambda d, t, w: seen.append(w))
    check(st["ready"] and st["sources"][0]["variant"] == "usa" and seen, "taken out of a CHD: ready (optional ones absent)")
    check(open(r.path("raw/sotn/BIN/WEAPON0.BIN"), "rb").read() == big, "the file in the folder is the dump's")
    v1 = r.values()
    check(sorted(v1) == ["res.cotm", "res.ooe", "res.sotn"] and v1["res.ooe"] == v1["res.cotm"] == "absent"
          and len(v1["res.sotn"]) == 12, "values(): what was taken, by hash (absent ones named)")
    r.extract("ooe", nds)
    r.extract("cotm", gba)
    v2 = r.values()
    check(v2["res.sotn"] == v1["res.sotn"] and "absent" not in v2.values(), "optional sources taken too")
    open(r.path("raw/sotn/DRA.BIN"), "r+b").write(b"X")
    check(r.status()["ready"] and not r.status(deep=True)["ready"], "a changed file: the deep check finds it")
    with open(r.path("raw/sotn/DRA.BIN"), "ab") as f:
        f.write(b"more")
    check(r.status()["sources"][0]["state"] == "damaged", "a file of another size: damaged at once")
    r.forget_source("ooe")
    check(r.status()["sources"][1]["state"] == "missing" and not os.path.exists(os.path.join(r.folder, "raw", "ooe", "so", "p_rbc09.dat")),
          "removing a source deletes its files")
    # from zips: the record names the zip member and its sha256; a whole-ROM sha256 is the member's
    r.extract("ooe", zn)
    st = r.extract("cotm", os.path.join(tmp, "cotm_stored.zip"))
    rj = json.load(open(os.path.join(r.folder, "resources.json"), encoding="utf-8"))
    check(st["sources"][1]["state"] == st["sources"][2]["state"] == "ready" and
          rj["sources"]["ooe"]["archive"] == {"zip": "ooe.zip", "member": "roms/ooe.nds", "sha256": sha(nds_b)} and
          rj["sources"]["cotm"]["archive"]["sha256"] == sha(gba_b), "taken out of zips: resources.json names each member")
    rz = resources.Resources(root, "test-zip", block)
    rz.extract("sotn", zc)
    rj = json.load(open(os.path.join(rz.folder, "resources.json"), encoding="utf-8"))
    check(rz.status()["sources"][0]["state"] == "ready" and rj["sources"]["sotn"]["archive"]["cue"] == "Disc/disc.cue",
          "a disc from a cue+bin zip: ready")
    check(not os.listdir(rz.temp_dir) and os.path.dirname(rz.temp_dir) == tmp,
          "its temp copy (in the data folder, beside hodmods) is gone")
    check(".zip" in r.status()["sources"][0]["extensions"], "the page lists .zip as accepted")
    resources.delete_all(root, "test-zip")
    # through the extraction: "Copying X from the zip" progress, and a stop during the copy keeps nothing
    rz = resources.Resources(root, "test-zip2", block)
    whats = []
    oldc = dumps.CHUNK
    dumps.CHUNK = 4096
    try:
        rz.extract("sotn", zc, progress=lambda d_, t, w: whats.append(w))
        check(any(w.startswith("Copying Disc (Track 1).bin from the zip: ") and " MB of " in w for w in whats),
              "the extraction reports the copy out of the zip (%s)" % next((w for w in whats if "Copying" in w), None))
        n = [0]
        def stop_soon():
            n[0] += 1
            return n[0] > 3
        rz2 = resources.Resources(root, "test-zip3", block)
        raises(lambda: rz2.extract("sotn", zc, cancel=stop_soon), resources.ResourceError, "Stop during the copy stops it", "stopped")
        check(n[0] == 5 and not os.listdir(rz2.temp_dir) and rz2.status()["sources"][0]["state"] == "missing",
              "a stop during the copy: checked between chunks (4 checks, then the stop's own), no temp file, nothing "
              "kept (%d checks)" % n[0])
    finally:
        dumps.CHUNK = oldc
    resources.delete_all(root, "test-zip2")
    resources.delete_all(root, "test-zip3")
    # a stopped extraction keeps nothing
    r2 = resources.Resources(root, "test-two", block)
    raises(lambda: r2.extract("sotn", iso, cancel=lambda: True), resources.ResourceError, "stopping keeps nothing", "stopped")
    check(not os.path.isdir(r2.folder) or not os.listdir(r2.folder), "nothing kept after a stop")
    # per-variant hashes: a file only some variants have
    vb = json.loads(json.dumps(block))
    vb["sources"][0]["accept"].append({"id": "jpn", "label": "Japan", "volume_id": "DRACULA_X", "files": {"SLPM_860.23": sha(b"jp")}})
    vb["files"][0]["sha256"] = {"usa": sha(dra), "jpn": sha(b"jpn dra")}
    r3 = resources.Resources(root, "test-three", vb)
    check([(f["name"], h) for f, h in r3.files_for("sotn", "jpn")] == [("raw/sotn/DRA.BIN", sha(b"jpn dra")),
          ("raw/sotn/BIN/WEAPON0.BIN", sha(big))], "a file per variant (and one for all)")
    st = r3.extract("sotn", iso)
    check(st["ready"] and st["sources"][0]["variant"] == "usa", "the variant found is the one recorded")
    # another variant's files: those it has not are deleted
    jp_files = dict(files, **{"SLPM_860.23": b"jp"})
    del jp_files["SLUS_000.67"]
    jp_files["DRA.BIN"] = b"jpn dra"
    jp = os.path.join(tmp, "jp.iso")
    open(jp, "wb").write(b"".join(iso_volume(jp_files, volume_id="DRACULA_X")))
    vb2 = json.loads(json.dumps(vb))
    vb2["files"][1]["sha256"] = {"usa": sha(big)}      # (WEAPON0 only for the USA disc)
    r4 = resources.Resources(root, "test-four", vb2)
    r4.extract("sotn", iso)
    st = r4.extract("sotn", jp)
    check(st["ready"] and st["sources"][0]["variant"] == "jpn" and not os.path.exists(os.path.join(r4.folder, "raw", "sotn", "BIN", "WEAPON0.BIN")),
          "switching variant deletes files the new one has not")
    raises(lambda: r4.path("raw/sotn/BIN/WEAPON0.BIN"), resources.ResourceError, "res: of a file not taken is refused", "not been taken")
    # folders: delete with the mod, sweep the rest
    os.makedirs(os.path.join(root, "gone-mod-RESOURCES-0123456789ab"))
    os.makedirs(os.path.join(root, "test-mod-RESOURCES-0123456789ab.partial-sotn"))
    gone = resources.sweep(root, {"test-mod", "test-two", "test-three", "test-four"})
    check(sorted(gone) == ["gone-mod-RESOURCES-0123456789ab", "test-mod-RESOURCES-0123456789ab.partial-sotn"],
          "the sweep removes a deleted mod's folder and leftovers only")
    check(resources.delete_all(root, "test-mod") == 1 and not os.path.isdir(r.folder), "deleting the mod deletes its files")

    # 5. a .hodmod with resources
    man = {"format": "hodmod", "format_version": 1, "id": "res-test", "uuid": "00000010-0000-4000-8000-000000000010", "version": 1, "title": "Resources test",
           "needs": ["resources"], "resources": block}
    pt = hodmod.Patch(hodmod.build_patch(man))
    check(pt.m["resources"] == block and pt.m["groups"] == [], "a .hodmod with only resources reads")
    raises(lambda: hodmod.build_patch(dict(man, needs=["memory-patch"])), hodmod.PatchError,
           "resources without naming it in needs", "needs")
    raises(lambda: hodmod.build_patch(dict(man, resources=dict(block, make=[1]))), hodmod.PatchError, "a bad block in a .hodmod")

    # 6. the Mod Loader's redirect table (the HoD proxy hands the game the files mods make: HOD_REDIRECTS)
    sys.path.insert(0, os.path.join(TOOLS, "modloader"))
    import hodmods
    mods = hodmods.Mods.__new__(hodmods.Mods)
    mods.built = os.path.join(tmp, "built")
    os.makedirs(mods.built)
    stack = hodmod.Stack(tmp)
    check(mods.write_redirects(stack) is None, "no file made by a mod: no table")
    stack.data = {"data/opd/player/tpf/p_tpf.opd": b"kick" * 10, "data/sound/se_new.xwb": b"bank"}
    table = mods.write_redirects(stack)
    lines = open(table, encoding="utf-8").read().splitlines()
    rows = dict(x.split("	") for x in lines if "	" in x)
    check(lines[0] == "hodredirects 1" and lines[1] == "root game " + os.path.abspath(tmp) and sorted(rows) == sorted(stack.data),
          "the table names its game root and every file")
    check(all(os.path.abspath(v).startswith(os.path.dirname(os.path.abspath(table)) + os.sep) for v in rows.values()),
          "every target lies inside the table's own folder")
    check(all(open(rows[k], "rb").read() == v for k, v in stack.data.items()), "the targets hold the mods' versions")
    old = os.path.dirname(table)
    stack.data = {"data/opd/player/tpf/p_tpf.opd": b"other"}
    table2 = mods.write_redirects(stack)
    check(os.path.dirname(table2) != old and not os.path.isdir(old), "a new set replaces the old one")

    # an official DLC file (dlc:NN/...): served by a content: row from the package's own folder
    dlc_root = os.path.join(tmp, "content")
    os.makedirs(os.path.join(dlc_root, "9CF52007DLC", "000info"))
    open(os.path.join(dlc_root, "9CF52007DLC", "000info", "package02.dat"), "wb").write(b"PackageInfo\r\n")
    os.makedirs(os.path.join(dlc_root, "9CF52007DLC", "data", "stage"))
    open(os.path.join(dlc_root, "9CF52007DLC", "data", "stage", "stage00_03_set_hard.dat"), "wb").write(b"stock")
    os.makedirs(os.path.join(dlc_root, "HoDMod_40", "000info"))
    open(os.path.join(dlc_root, "HoDMod_40", "000info", "package02.dat"), "wb").write(b"x")   # (ours: never official)
    dstack = hodmod.Stack(tmp, None, dlc_root)
    check(dstack.dlc_folder(2) == "9CF52007DLC" and dstack.original("dlc:02/data/stage/stage00_03_set_hard.dat") == b"stock",
          "an official DLC file is read from its installed package")
    dstack.data = {"dlc:02/data/stage/stage00_03_set_hard.dat": b"with the rod", "data/x.dat": b"y"}
    dt = mods.write_redirects(dstack)
    dl = open(dt, encoding="utf-8").read().splitlines()
    row = [x for x in dl if x.startswith("content:")]
    check(("root content " + os.path.abspath(dlc_root)) in dl and len(row) == 1 and
          row[0].startswith("content:9CF52007DLC/data/stage/stage00_03_set_hard.dat	") and
          ":" not in os.path.splitdrive(row[0].split("	")[1])[1], "the table has a content: row (no colon in the built path)")
    raises(lambda: hodmod.build_patch({"format": "hodmod", "format_version": 1, "id": "d", "uuid": "00000011-0000-4000-8000-000000000011", "needs": ["file-overlay"],
                                       "overlays": [{"id": "o", "file": "files/x", "target": "dlc:02/data/stage/x.dat",
                                                     "expect_sha256": "0" * 64, "sha256": "1" * 64}]}, {"files/x": b"z"}),
           hodmod.PatchError, "a carried file can't replace an official DLC file", "table-edit")

    # 7. the player's own Symphony of the Night CHDs, when they are here (never committed)
    own = sorted(glob.glob(os.path.join(ROOT, "*.chd")))
    known = {"SLUS_000.67": "8f3e09b5b607a49aab94a5516ca742a3a1ca93b086d0e91a8067c79faeaeab08",
             "SERVANT/FT_001.BIN": "fa7fccca5feb89e7eeb8e5655d594b0f0ae57c459ee95b178948d95e6bd42151"}
    for p in own:
        try:
            d = dumps.open_dump(p, "ps1-disc")
        except dumps.DumpError as e:
            check(False, "%s: %s" % (os.path.basename(p), e))
            continue
        if d.find("SERVANT/FT_001.BIN") is None:   # (another game, or the Saturn version: it only has to open)
            check(bool(d._list(d.root)), "another disc of yours opens: %s (%s)" % (os.path.basename(p), d.volume_id or "no volume id"))
            continue
        ok = sha(d.read_file("SERVANT/FT_001.BIN")) == known["SERVANT/FT_001.BIN"]
        if d.find("SLUS_000.67"):
            ok = ok and sha(d.read_file("SLUS_000.67")) == known["SLUS_000.67"] and d.volume_id == "SLUS_00067"
        check(ok, "your own disc reads: %s (%s)" % (os.path.basename(p), d.volume_id or "no volume id"))
        d.close()
    if not own:
        print("(no .chd of your own in the checkout's root: skipped)")

    # 8. the player's own zipped ROMs, when they are here (never committed; only read)
    for name, kind in (("Castlevania - Circle of the Moon (USA).zip", "gba-rom"),
                       ("Castlevania - Order of Ecclesia (USA) (En,Fr).zip", "nds-rom")):
        p = os.path.join(ROOT, name)
        if not os.path.isfile(p):
            print("(%s is not in the checkout's root: skipped)" % name)
            continue
        try:
            d = dumps.open_dump(p, kind)
        except dumps.DumpError as e:
            check(False, "%s: %s" % (name, e))
            continue
        check(bool(d.game_code), "your own zip reads as %s: %s, game code %s, title %s, member %s (sha256 %s...)" % (
            kind, name, d.game_code, d.title, d.archive["member"], d.archive["sha256"][:16]))
        d.close()


if __name__ == "__main__":
    sys.exit(main())
