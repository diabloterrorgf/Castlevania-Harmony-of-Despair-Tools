"""OpenHoD shader pre-compile seed: what a player's very first start needs to build the game's pipelines.

A seed ships no game data (HoD Tools docs/research/OPENHOD_SHADER_PRECOMPILE.md section 5). It is three files in
<exe>/shader_seed, made here from recordings (<cache>/shaders/shareable/58410A7A.*, written by the SDK as the game runs):

  58410A7A.rtv.d3d12.xpso, 58410A7A.rov.d3d12.xpso   pipeline descriptions: shader hashes and render state. The rov
      file (Intel cards) is worked out from the rtv one: that path keeps the fields it does not use at zero.
  58410A7A.shaders.txt   how to get each vertex shader those descriptions name from the player's own files: the program
      in shader.arc and the vertex layout the game fills in, or the place in the game's executable. The game reads it
      in src/hod/shader_list.h and uses a shader only when its hash is the one named.

.xpso: 12-byte header {u32 'XEPS', u32 'DXRT' (rtv) or 'DXRO' (rov), u32 big-endian version}, then 76-byte records
{u64 XXH3 of the description, 68-byte description}. The version must be the one the SDK reads (kVersion), else the game
skips the seed and the fork's scripts/build.py refuses to ship it. Recordings of another version are refused: since the
SDK on ReXGlue 0.15 (0x404C241F) a pipeline is keyed on draw state older recordings did not keep (flat interpolators,
the vertex index and perspective division bits, back-face stencil masks, the rov path's sample count and formats), so
they do not convert; record again with a build on the SDK.

  py -3 -I tools/recompfork/shader_seed.py build OUT_DIR --arc SHADER.ARC --image DEFAULT_IMAGE.BIN REC_DIR [...]
      (REC_DIR: a folder with a 58410A7A.rtv.d3d12.xpso and its 58410A7A.xsh, also with the name a Game-sense run's
       logs folder gives them; with a seed in place a recording holds only what the seed lacked, so give the folders the
       last seed was made from too, or the seed's own folder with their .xsh. The image is the unpacked default.xex with
       title update 2, work/re/default_image.bin)
  py -3 -I tools/recompfork/shader_seed.py --check FILE.xpso [...]
  py -3 -I tools/recompfork/shader_seed.py --self-test
"""
import argparse
import os
import struct
import sys
import tempfile
import zlib

MAGIC = b"XEPS"
APIS = {b"DXRT": "rtv", b"DXRO": "rov"}
HEADER = 12
RECORD = 76
TITLE = "58410A7A"
# kD3D12PipelineSeedVersion and kD3D12PipelineSeedRecordSize of the SDK the fork pins (rexglue-sdk
# include/rex/gpu/shader_precompile.h): PipelineDescription::kVersion + DXBCShaderTranslator::Modification::kVersion
# (pipeline_storage::CombineVersions, a sum since 0.15).
kVersion = 0x404C241F
IMAGE_BASE = 0x82000000
LIST_HEAD = "openhod-shader-list 1"


class SeedError(ValueError):
    pass


# ---- XXH3 (64 bit) of one 64-byte description

_SECRET = bytes.fromhex("b8fe6c3923a44bbe7c01812cf721ad1cded46de9839097db7240a4a4b7b3671f"
                        "cb79e64eccc0e578825ad07dccff7221b8084674f743248ee03590e6813a264c"
                        "3c2852bb91c300cb88d0658b1b532ea371644897a20df94e3819ef46a9deacd8"
                        "a8fa763fe39c343ff9dcbbc7c70b4f1d8a51e04bcdb45931c89f7ec9d9787364")
_M64 = (1 << 64) - 1


def xxh3_64(data):
    """XXH3_64bits (seed 0) of 17 to 128 bytes, the library's XXH3_len_17to128_64b."""
    n = len(data)
    if not 16 < n <= 128:
        raise SeedError("XXH3 here takes 17 to 128 bytes, not %d" % n)

    def mix(at, k):
        lo, hi = struct.unpack_from("<2Q", data, at)
        s0, s1 = struct.unpack_from("<2Q", _SECRET, k)
        p = (lo ^ s0) * (hi ^ s1)
        return (p & _M64) ^ (p >> 64)

    acc = n * 0x9E3779B185EBCA87
    if n > 32:
        if n > 64:
            if n > 96:
                acc += mix(48, 96) + mix(n - 64, 112)
            acc += mix(32, 64) + mix(n - 48, 80)
        acc += mix(16, 32) + mix(n - 32, 48)
    acc = (acc + mix(0, 0) + mix(n - 16, 16)) & _M64
    acc ^= acc >> 37
    acc = acc * 0x165667919E3779F9 & _M64
    return acc ^ (acc >> 32)


# ---- pipeline descriptions

# u64 vertex hash, vertex modification, pixel hash, pixel modification, i32 depth bias, f32 slope, 2 state words, the
# back-face stencil masks' word, 4 render targets (rexglue-sdk PipelineDescription)
DESC = struct.Struct("<4Qif3I4I")


def read(path):
    """(api bytes, version, [records]) of one file; a cut last record is dropped (the storage writer may be cut)."""
    data = open(path, "rb").read()
    if len(data) < HEADER or data[:4] != MAGIC or data[4:8] not in APIS:
        raise SeedError("%s: not a Direct3D 12 pipeline description file" % path)
    version = struct.unpack(">I", data[8:12])[0]
    body = data[HEADER:]
    records = [body[i:i + RECORD] for i in range(0, len(body) - len(body) % RECORD, RECORD)]
    return data[4:8], version, records


def record(desc):
    return struct.pack("<Q", xxh3_64(desc)) + desc


# The pixel shader modification bits both paths fill alike (rexglue-sdk dxbc_translator.h Modification::pixel and
# pixel_rtv): interpolators, parameter generation, register count (0-45) and the flat interpolators (62, 63).
PIXEL_SHARED = (1 << 46) - 1 | 3 << 62
NO_BLEND = 1 << 5 | 1 << 16   # (a render target's factors and operations: ONE, ZERO, ADD for colour and alpha)


def rov_of(desc):
    """The same draw's descriptions on the rasterizer-ordered-view path (Intel cards): one, or two when the rtv path
    hid the draw's sample count. Worked out from the rtv one as the SDK's GetCurrentPixelShaderModification and
    draw_state::GetInterlockPixelShaderSpecialization do: the pixel shader is made for the guest sample count
    (Modification::SetROVMSAASamples), the formats of render targets 0-2 it writes (SetROVColorFormat), whether depth and
    stencil are off and whether no render target it writes blends. The rtv description keeps the bound host format;
    the rtv path binds some guest formats as another (the _AS_ formats, gamma where it has no gamma target), whose rov
    pipelines a recording on the rov path would show."""
    vs, vm, ps, pm, _, _, w1, _, _, *rts = DESC.unpack(desc)
    msaa = w1 >> 11 & 3
    depth_off = w1 >> 14 & 7 == 7 and not w1 >> 17 & 3   # depth test ALWAYS (or none), no depth write, no stencil
    guest = [msaa]
    # The rtv path writes 1x for a draw with no colour target and no depth or stencil in use (Direct3D 12 needs 1 when
    # nothing is bound; SDK pipeline_cache.cpp GetCurrentStateDescription); the rov path keeps the surface's count,
    # 1x or 4x (run fork_shader_seed_20261221-024703: a depth-only draw recorded at 4x on rov).
    if msaa == 0 and not any(rt & 1 for rt in rts) and depth_off:
        guest.append(2)
    rov_pm = 0
    if ps:
        rov_pm = pm & PIXEL_SHARED | depth_off << 48
        no_blend = True
        for i, rt in enumerate(rts):
            if not rt & 1 or not rt >> 27 & 15:
                continue   # (not bound, or nothing of it written: the shader skips it at run time)
            if i < 3:
                rov_pm |= ((rt >> 1 & 15) ^ 8) << (49 + 4 * i)   # Modification::EncodeROVColorFormat
            if rt & 0x07FFFFE0 != NO_BLEND:
                no_blend = False
        rov_pm |= no_blend << 61
    # The pipeline is made for the host count: 2x is drawn as 4x.
    return [DESC.pack(vs, vm, ps, rov_pm | (c + 1) << 46 if ps else 0, 0, 0.0, w1 & 0x7FF | (2 if c == 1 else c) << 11,
                      0, 0, 0, 0, 0, 0) for c in guest]


def merge(paths, notes=None):
    """The descriptions of the inputs (rtv) in order, duplicates dropped."""
    out = {}
    for p in paths:
        api, version, records = read(p)
        if APIS[api] != "rtv":
            raise SeedError("%s: a recording of the %s path; record with the rtv path" % (p, APIS[api]))
        if version != kVersion:
            raise SeedError("%s: storage version %08X, the SDK reads %08X (its records do not convert: record again with "
                            "a build on the current SDK)" % (p, version, kVersion))
        for r in records:
            desc = r[8:]
            if record(desc) != r:
                raise SeedError("%s: damaged (a description's hash is wrong)" % p)
            out[desc] = True
    if not out:
        raise SeedError("no pipeline descriptions in the recordings")
    return list(out)


def write(out_dir, api, descs):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "%s.%s.d3d12.xpso" % (TITLE, APIS[api]))
    with open(path + ".tmp", "wb") as f:
        f.write(MAGIC + api + struct.pack(">I", kVersion))
        for d in descs:
            f.write(record(d))
    os.replace(path + ".tmp", path)
    return path


# ---- shaders

def be32(b, at):
    return struct.unpack_from(">I", b, at)[0]


def read_xsh(path):
    """{hash: (is pixel, microcode)} of a recorded .xsh."""
    b = open(path, "rb").read()
    out, p = {}, 8
    if b[:4] != b"XESH":
        raise SeedError("%s: not a shader storage file" % path)
    while p + 12 <= len(b):
        h, w = struct.unpack_from("<QI", b, p)
        n = (w & 0x7FFFFFFF) * 4
        if p + 12 + n > len(b):
            break
        out[h] = (bool(w >> 31), b[p + 12:p + 12 + n])
        p += 12 + n
    return out


def read_gsp(raw):
    """[(is pixel, microcode)] of one .gsp, without the constants some blobs keep before the code (shader_arc.h)."""
    out = []
    for at in range(4, len(raw) - 27, 4):
        if be32(raw, at) not in (0x102A1101, 0x102A1100):
            continue
        start, size, info = be32(raw, at + 4), be32(raw, at + 8), be32(raw, at + 24)
        if not size or size % 4 or start % 4 or at + start + size > len(raw):
            continue
        if info + 8 <= start:
            skip, length = be32(raw, at + info), be32(raw, at + info + 4)
            if length and skip % 4 == 0 and skip + length == size:
                start, size = start + skip, length
        out.append((be32(raw, at) == 0x102A1100, raw[at + start:at + start + size]))
    return out


def read_arc(path):
    """{program name: [(is pixel, microcode)]} of the player's shader.arc."""
    b = open(path, "rb").read()
    if len(b) < 16 or be32(b, 0) != 0x19751120:
        raise SeedError("%s: not a shader archive" % path)
    out = {}
    for i in range(be32(b, 8)):
        name, data, size, stored = struct.unpack_from(">4I", b, 16 + i * 16)
        raw = b[data:data + stored]
        if stored != size:
            raw = zlib.decompress(raw)
        name = b[name:b.index(b"\0", name)].decode("ascii")
        if name.endswith(".gsp"):
            out[name] = read_gsp(raw)
    return out


# The bits of a vertex fetch instruction the game sets from its vertex layout (rex/xenos/ucode.h): the prefetch count;
# the destination swizzle, signed, integer, format, exponent, mini fetch; the stride and offset in dwords.
FETCH_MASKS = (0x38000000, 0x7F3F3FFF, 0x7FFFFFFF)


def layout_of(code, recorded):
    """The vertex layout that turns the archive's `code` into the `recorded` one: [(dword, 3 words)], or None."""
    if len(code) != len(recorded):
        return None
    a = struct.unpack(">%dI" % (len(code) // 4), code)
    b = struct.unpack(">%dI" % (len(code) // 4), recorded)
    out = []
    for i in range(0, len(a) - 2, 3):
        if a[i:i + 3] == b[i:i + 3]:
            continue
        if a[i] & 0x1F or not a[i] >> 19 & 1:   # not a vertex fetch
            return None
        if any((x ^ y) & ~m & 0xFFFFFFFF for x, y, m in zip(a[i:i + 3], b[i:i + 3], FETCH_MASKS)):
            return None
        out.append((i, b[i:i + 3]))
    if a[len(a) // 3 * 3:] != b[len(a) // 3 * 3:]:
        return None
    return out


def fetch_text(at, words):
    """dword:prefetch:swizzle:signed:integer:format:exponent:mini:stride:offset, all hexadecimal."""
    w0, w1, w2 = words
    return ":".join("%X" % v for v in (at, w0 >> 27 & 7, w1 & 0xFFF, w1 >> 12 & 1, w1 >> 13 & 1, w1 >> 16 & 63,
                                       w1 >> 24 & 63, w1 >> 30 & 1, w2 & 0xFF, w2 >> 8 & 0x7FFFFF))


def shader_line(h, code, programs, image):
    """The list's line for a recorded vertex shader, or None when the player's files do not hold it."""
    for name, shaders in programs.items():
        vertex = [c for pixel, c in shaders if not pixel]
        for index, c in enumerate(vertex):
            layout = layout_of(c, code)
            if layout is not None:
                return " ".join(["arc", "%016X" % h, name, str(index)] + [fetch_text(*f) for f in layout])
    at = image.find(code)
    while at >= 0 and at % 4:
        at = image.find(code, at + 1)
    return None if at < 0 else "exe %016X %08X %X" % (h, IMAGE_BASE + at, len(code))


def make_list(descs, recorded, programs, image):
    """(list lines, the descriptions whose shaders all come from the player's files, notes)."""
    pixel = {c for shaders in programs.values() for is_pixel, c in shaders if is_pixel}
    lines, kept, notes = {}, [], {}
    for d in descs:
        vs, _, ps, *_ = DESC.unpack(d)
        for h, is_pixel in ((vs, False), (ps, True)):
            if not h or h in lines or h in notes:
                continue
            kind, code = recorded.get(h, (None, None))
            if code is None:
                notes[h] = "shader %016X is in no .xsh of the recordings" % h
            elif kind != is_pixel:
                notes[h] = "shader %016X is recorded as the other kind" % h
            elif is_pixel:
                if code in pixel:
                    lines[h] = None   # read from the archive as it is
                else:
                    notes[h] = "pixel shader %016X (%d bytes) is not in shader.arc" % (h, len(code))
            else:
                line = shader_line(h, code, programs, image)
                if line:
                    lines[h] = line
                else:
                    notes[h] = "vertex shader %016X (%d bytes) is in neither file" % (h, len(code))
        if vs in lines and (not ps or ps in lines):
            kept.append(d)
    return sorted(v for v in lines.values() if v), kept, list(notes.values())


def recordings(folder, end):
    """The folder's files named `end`, or <prefix>_`end` (Game-sense keep_logs)."""
    found = sorted(f for f in os.listdir(folder) if f == end or f.endswith("_" + end))
    if not found:
        raise SeedError("%s: no %s" % (folder, end))
    return [os.path.join(folder, f) for f in found]


def build(out_dir, rec_dirs, arc, image):
    notes = []
    descs = merge([p for r in rec_dirs for p in recordings(r, TITLE + ".rtv.d3d12.xpso")], notes)
    recorded = {}
    for r in rec_dirs:
        for p in recordings(r, TITLE + ".xsh"):
            recorded.update(read_xsh(p))
    programs = read_arc(arc)
    lines, kept, more = make_list(descs, recorded, programs, open(image, "rb").read())
    notes += more
    if not kept:
        raise SeedError("no pipeline's shaders could be found in the game's files")
    write(out_dir, b"DXRT", kept)
    rov = list(dict.fromkeys(r for d in kept for r in rov_of(d)))
    write(out_dir, b"DXRO", rov)
    text = "\n".join([LIST_HEAD,
                      "# Where the game's files hold the vertex shaders the pipeline descriptions name. No shader code.",
                      "# arc HASH PROGRAM NUMBER dword:prefetch:swizzle:signed:integer:format:exponent:mini:stride:offset ...",
                      "# exe HASH ADDRESS SIZE"] + lines) + "\n"
    path = os.path.join(out_dir, TITLE + ".shaders.txt")
    with open(path + ".tmp", "w", encoding="ascii", newline="\n") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    used = {h for d in kept for h in (DESC.unpack(d)[0], DESC.unpack(d)[2])}
    codes = {recorded[h] for h in used if h}
    idle = sorted(n for n, s in programs.items() if not any(x in codes for x in s if x[0]))
    return len(descs), len(kept), len(rov), len(lines), notes, idle


def check(path):
    api, v, records = read(path)
    unique = len(set(records))
    ok = v == kVersion and all(record(r[8:]) == r for r in records)
    print("%s: %s, version %08X%s, %d pipelines (%d unique)" % (
        path, APIS[api], v, "" if ok else " (NOT %08X, or damaged: the game skips it)" % kVersion, len(records), unique))
    return ok


# ---- self-test (made-up shaders, no game data)

def self_test():
    fails = []

    def expect(c, what):
        print(("ok   " if c else "FAIL ") + what)
        if not c:
            fails.append(what)

    def refused(fn, what):
        try:
            fn()
            expect(False, what)
        except SeedError:
            expect(True, what)

    expect(xxh3_64(bytes(range(64))) == XXH3_OF_0_TO_63, "XXH3 of 64 bytes (the library's value)")
    expect(xxh3_64(bytes(range(68))) == XXH3_OF_0_TO_67, "XXH3 of 68 bytes, a description (the library's value)")
    expect(DESC.size + 8 == RECORD, "a record is the hash and a description")

    def words(*w):
        return struct.pack(">%dI" % len(w), *w)

    fetch = (0x05F82000, 0x00000688, 0)
    filled = (0x15F82000, 0x403F3B01, 0x103)
    alu = (0xC80F8001, 0x00A00000, 0xA000FE00)
    vs_file, vs_game = words(*alu, *fetch, *alu), words(*alu, *filled, *alu)
    exe_vs, ps = words(*alu, *alu), words(1, 2, 3, 4)

    def blob(kind, code, const=b""):
        info = struct.pack(">2I", len(const), len(code))
        return struct.pack(">7I", kind, 36, len(const) + len(code), 0, 28, 0, 28) + info + const + code

    gsp = b"GSPX" + blob(0x102A1101, vs_file) + blob(0x102A1100, ps, b"\0" * 64)
    expect(read_gsp(gsp) == [(False, vs_file), (True, ps)], "the constants before a blob's code are left out")
    packed = zlib.compress(gsp)
    name = b"data/shader/t.gsp\0"
    arc = struct.pack(">8I", 0x19751120, 1, 1, 0, 32, 32 + len(name), len(gsp), len(packed)) + name + packed
    image = b"\xEE" * 8 + exe_vs

    def desc(v, p, rt=0x78010A81, pm=0x400000000001, w1=0x1C634, rts=(0, 0, 0)):
        return DESC.pack(v, 1, p, pm, 3, 1.5, w1, 7, 0x707, rt, *rts)

    with tempfile.TemporaryDirectory() as td:
        def rec(sub, descs, version=kVersion, api=b"DXRT", tail=b""):
            d = os.path.join(td, sub)
            os.makedirs(d)
            with open(os.path.join(d, TITLE + ".rtv.d3d12.xpso"), "wb") as f:
                f.write(MAGIC + api + struct.pack(">I", version) + b"".join(record(x) for x in descs) + tail)
            with open(os.path.join(d, TITLE + ".xsh"), "wb") as f:
                f.write(b"XESH" + struct.pack(">I", 0x20201219))
                for h, (p, c) in {1: (0, vs_game), 2: (1, ps), 3: (0, exe_vs), 4: (1, words(9, 9))}.items():
                    f.write(struct.pack("<QI", h, len(c) // 4 | p << 31) + c)
            return d

        arc_path, image_path = os.path.join(td, "shader.arc"), os.path.join(td, "image.bin")
        open(arc_path, "wb").write(arc)
        open(image_path, "wb").write(image)
        out = os.path.join(td, "seed")
        a = rec("a", [desc(1, 2), desc(3, 0)])
        constant = desc(1, 2, rt=0x78010A81 & ~(15 << 5) | 10 << 5)
        maximum = desc(1, 2, rt=0x7B010A81)
        b = rec("b", [desc(1, 2), desc(1, 4), desc(9, 2), constant, maximum], tail=b"\0" * 10)
        total, kept, rov, lines, notes, idle = build(out, [a, b], arc_path, image_path)
        expect((total, kept, rov, lines) == (6, 4, 2, 2), "duplicates, a cut tail, shaders no file holds left out")
        expect(len(notes) == 2, "each thing left out is named")
        expect(idle == [], "no unused program")
        rtv = os.path.join(out, TITLE + ".rtv.d3d12.xpso")
        expect(read(rtv) == (b"DXRT", kVersion, [record(desc(1, 2)), record(desc(3, 0)), record(constant),
                                                  record(maximum)]), "the written seed reads back")
        expect(open(rtv, "rb").read()[8:12] == struct.pack(">I", kVersion), "version big-endian")
        api, _, r = read(os.path.join(out, TITLE + ".rov.d3d12.xpso"))
        # (interpolator 0; 1x as 1 + 1x; depth and stencil off; RT0 k_8_8_8_8 as 0 ^ 8; RT0 blends)
        expect(api == b"DXRO" and DESC.unpack(r[0][8:]) == (1, 1, 2, 1 | 1 << 46 | 1 << 48 | 8 << 49, 0, 0.0, 0x634, 0,
                                                            0, 0, 0, 0, 0),
               "the rov description: the pixel shader made for the sample count, depth off and RT0's format")
        expect(DESC.unpack(r[1][8:])[3] == 0, "rov: no pixel shader, no pixel modification")
        flat = DESC.unpack(rov_of(desc(1, 2, pm=0x400000000001 | 0xF << 48 | 3 << 62))[0])[3]
        expect(flat >> 62 == 3 and not flat >> 49 & 0x7FF ^ 8, "rov: the flat interpolators kept, premultiply bits not")
        plain = 0x78010A81 & ~0x07FFFFE0 | NO_BLEND
        expect(DESC.unpack(rov_of(desc(1, 2, rt=plain))[0])[3] >> 61 & 1 == 1, "rov: no blending")
        expect(DESC.unpack(rov_of(desc(1, 2, rt=plain, rts=(0, 0, 0x78010A81)))[0])[3] >> 61 & 1 == 0,
               "rov: RT3 blends")
        four = DESC.unpack(rov_of(desc(1, 2, rts=(0x7801000D, 0x00010A85, 0x7801000B)))[0])[3]
        expect([four >> s & 15 for s in (49, 53, 57)] == [8, 8 ^ 6, 0],
               "rov: the formats of RT0-RT2 it writes, RT1 k_16_16_16_16 (6), RT2 not written")
        expect([DESC.unpack(x)[3] >> 46 & 3 for x in rov_of(desc(1, 2, w1=0x1C634 | 1 << 11))] == [2],
               "rov: the pixel shader of a 2x draw is made for 2x")
        expect([DESC.unpack(x)[6] for x in rov_of(desc(1, 2, w1=0x1C634 | 1 << 11))] == [0x634 & 0x7FF | 2 << 11],
               "rov: 2x becomes 4x")
        expect([DESC.unpack(x)[6] for x in rov_of(desc(1, 0, rt=0, w1=0x1C010))] == [0x010, 0x010 | 2 << 11],
               "rov: a draw with nothing bound on rtv (written as 1x) is seeded at 1x and 4x")
        expect(len(rov_of(desc(1, 0, rt=0, w1=0x1C010 | 1 << 17))) == 1, "rov: a depth write means the count is real")
        expect(len(rov_of(desc(1, 0, rt=0, w1=0x10010))) == 1, "rov: a depth test means the count is real")
        text = open(os.path.join(out, TITLE + ".shaders.txt"), "rb").read().decode()
        expect(text.startswith(LIST_HEAD + "\n") and "\r" not in text, "the list's first line")
        expect("arc 0000000000000001 data/shader/t.gsp 0 3:2:B01:1:1:3F:0:1:3:1\n" in text, "a vertex layout's line")
        expect("exe 0000000000000003 82000008 18\n" in text, "a shader of the executable")
        expect(check(rtv), "--check passes the seed")
        older = rec("e", [desc(1, 2)], version=0x20261207)
        expect(not check(os.path.join(older, TITLE + ".rtv.d3d12.xpso")), "--check tells an older version")
        refused(lambda: build(out, [older], arc_path, image_path), "a recording of the version before 0.15 refused")
        os.rename(os.path.join(b, TITLE + ".xsh"), os.path.join(b, "user_cache_" + TITLE + ".xsh"))
        expect(build(out, [a, b], arc_path, image_path)[1] == 4, "a Game-sense logs folder's names")
        refused(lambda: recordings(out, TITLE + ".xsh"), "a folder without a recording refused")
        refused(lambda: build(out, [rec("c", [desc(1, 2)], version=0x20260101)], arc_path, image_path),
                "an unknown storage version refused")
        refused(lambda: build(out, [rec("d", [desc(1, 2)], api=b"DXRO")], arc_path, image_path), "a rov recording refused")
        refused(lambda: read(arc_path), "another file refused")
        bad = os.path.join(a, TITLE + ".rtv.d3d12.xpso")
        raw = bytearray(open(bad, "rb").read())
        raw[-1] ^= 1
        open(bad, "wb").write(raw)
        refused(lambda: merge([bad]), "a damaged description refused")
    print("%d failure(s)" % len(fails))
    return 1 if fails else 0


# XXH3_64bits of the bytes 0..63 and 0..67 (the same function gives every hash the SDK recorded)
XXH3_OF_0_TO_63 = 0x6187EB9089B0ED55
XXH3_OF_0_TO_67 = 0xEE013F389C00E3B3


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", nargs="+", metavar="FILE")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--arc", help="the game's data/arc/shader.arc")
    ap.add_argument("--image", help="the unpacked default.xex (title update 2)")
    ap.add_argument("args", nargs="*", help="build OUT_DIR REC_DIR [REC_DIR ...]")
    a = ap.parse_intermixed_args(argv)
    if a.self_test:
        return self_test()
    try:
        if a.check:
            return 0 if all([check(p) for p in a.check]) else 1
        if len(a.args) >= 3 and a.args[0] == "build" and a.arc and a.image:
            total, kept, rov, lines, notes, idle = build(a.args[1], a.args[2:], a.arc, a.image)
            for n in notes:
                print("note: " + n)
            print("%s: %d of %d recorded pipelines (%d for the rov path), %d vertex shaders listed"
                  % (a.args[1], kept, total, rov, lines))
            print("programs of shader.arc in no pipeline: " + (", ".join(
                n.rsplit("/", 1)[-1][:-4] for n in idle) or "none"))
            return 0
    except (SeedError, OSError) as e:
        print("error: %s" % e)
        return 1
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
