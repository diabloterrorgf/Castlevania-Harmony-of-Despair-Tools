"""DDS textures as shipped in HoD (standard little-endian DDS header, Xbox 360 payload).

Formats seen in the game data:
  32-bit A8R8G8B8  stage fg/bg layers, 2 mip levels   (pixel bytes stored A,R,G,B)
  16-bit A1R5G5B5  minimaps map00_NN.dds              (big-endian 16-bit words)
  DXT1 / DXT3      far backgrounds, DLC stage layers  (big-endian 16-bit words)

decode() returns an RGBA uint8 array (top mip). encode_argb() writes a 32-bit texture
in the same layout the stage arcs use.
"""
import struct

import numpy as np

DDSD_CAPS, DDSD_HEIGHT, DDSD_WIDTH, DDSD_PITCH = 0x1, 0x2, 0x4, 0x8
DDSD_PIXELFORMAT, DDSD_MIPMAPCOUNT, DDSD_LINEARSIZE = 0x1000, 0x20000, 0x80000


def header(blob):
    if blob[:4] != b"DDS ":
        raise ValueError("not a DDS")
    f = struct.unpack_from("<31I", blob, 4)
    return {
        "flags": f[1], "height": f[2], "width": f[3], "pitch": f[4], "mips": max(1, f[6]),
        "pf_flags": f[19], "fourcc": blob[84:88], "bits": f[21],
        "masks": f[22:26], "caps": f[26],
    }


def _swap16(raw):
    return np.frombuffer(raw, ">u2").astype("<u2").tobytes()


def _rgb565(c):
    r = ((c >> 11) & 31) * 255 // 31
    g = ((c >> 5) & 63) * 255 // 63
    b = (c & 31) * 255 // 31
    return np.stack([r, g, b], -1).astype(np.int32)


def _decode_dxt(raw, w, h, kind):
    bw, bh = (w + 3) // 4, (h + 3) // 4
    bsize = 8 if kind == "DXT1" else 16
    blocks = np.frombuffer(raw[:bw * bh * bsize], np.uint8).reshape(bh * bw, bsize)
    col = blocks[:, -8:]
    c0 = col[:, 0].astype(np.int32) | (col[:, 1].astype(np.int32) << 8)
    c1 = col[:, 2].astype(np.int32) | (col[:, 3].astype(np.int32) << 8)
    p0, p1 = _rgb565(c0), _rgb565(c1)
    four = (c0 > c1) | (kind != "DXT1")
    p2 = np.where(four[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    p3 = np.where(four[:, None], (p0 + 2 * p1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], 1)  # n,4,3
    idx = np.unpackbits(col[:, 4:8][:, :, None], axis=2, bitorder="little").reshape(-1, 4, 4, 2)
    idx = (idx[..., 0] | (idx[..., 1] << 1)).reshape(-1, 16)
    rgb = np.take_along_axis(pal, idx[:, :, None].repeat(3, 2), 1)
    alpha = np.full((len(blocks), 16), 255, np.int32)
    if kind == "DXT1":
        alpha = np.where((~four[:, None]) & (idx == 3), 0, 255)
    elif kind == "DXT3":
        a = blocks[:, :8]
        alpha = np.stack([a & 15, a >> 4], -1).reshape(-1, 16).astype(np.int32) * 17
    elif kind == "DXT5":
        a0, a1 = blocks[:, 0].astype(np.int32), blocks[:, 1].astype(np.int32)
        bits = np.unpackbits(blocks[:, 2:8][:, :, None], axis=2, bitorder="little").reshape(-1, 48)
        ai = (bits.reshape(-1, 16, 3) * [1, 2, 4]).sum(-1)
        table = np.zeros((len(blocks), 8), np.int32)
        table[:, 0], table[:, 1] = a0, a1
        eight = a0 > a1
        for i in range(2, 8):
            table[:, i] = np.where(eight, ((8 - i) * a0 + (i - 1) * a1) // 7,
                                   ((6 - i) * a0 + (i - 1) * a1) // 5 if i < 6 else (0 if i == 6 else 255))
        alpha = np.take_along_axis(table, ai, 1)
    px = np.concatenate([rgb, alpha[:, :, None]], 2).astype(np.uint8)
    img = px.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(bh * 4, bw * 4, 4)
    return img[:h, :w]


def decode(blob):
    hd = header(blob)
    w, h = hd["width"], hd["height"]
    raw = blob[128:]
    fourcc = hd["fourcc"]
    if fourcc in (b"DXT1", b"DXT3", b"DXT5"):
        return _decode_dxt(_swap16(raw[:((w + 3) // 4) * ((h + 3) // 4) * (8 if fourcc == b"DXT1" else 16)]),
                           w, h, fourcc.decode())
    if hd["bits"] == 32:
        a = np.frombuffer(raw, np.uint8, w * h * 4).reshape(h, w, 4)
        return a[:, :, [1, 2, 3, 0]].copy()
    if hd["bits"] == 16:
        pitch = hd["pitch"] // h if hd["pitch"] >= w * 2 * h else w * 2
        rows = np.frombuffer(raw, ">u2", (pitch // 2) * h).reshape(h, pitch // 2)[:, :w].astype(np.int32)
        rm, gm, bm, am = hd["masks"]
        out = np.zeros((h, w, 4), np.uint8)
        for i, m in enumerate((rm, gm, bm, am)):
            if m:
                shift = (m & -m).bit_length() - 1
                out[..., i] = ((rows & m) >> shift) * 255 // (m >> shift)
            else:
                out[..., i] = 255
        return out
    raise NotImplementedError("unsupported DDS %r %d-bit" % (fourcc, hd["bits"]))


def encode_dxt1(rgba):
    """Opaque DXT1, single level, Xbox 360 word order (the format of the shipped *_far.dds).

    Per 4x4 block the endpoints are the block's extreme colours along its luminance axis;
    each pixel takes the nearest of the four interpolated colours.
    In strips: the background of a large level (5632 x 5632) took 4 GB in one go, and Android ended the app's Mod Loader.
    """
    h, w = rgba.shape[:2]
    H, W = (h + 3) // 4 * 4, (w + 3) // 4 * 4
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    struct.pack_into("<7I", hdr, 4, 124, DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PIXELFORMAT, H, W, 0, 0, 0)
    struct.pack_into("<3I", hdr, 76, 32, 0x4, 0)
    hdr[84:88] = b"DXT1"
    struct.pack_into("<I", hdr, 108, 0x1000)
    return bytes(hdr) + b"".join(_dxt1_blocks(rgba[y:y + DXT1_STRIP]) for y in range(0, h, DXT1_STRIP))


DXT1_STRIP = 128   # (rows of pixels, whole blocks: no block needs its neighbours)


def _dxt1_blocks(rgba):
    """encode_dxt1's blocks of one strip."""
    h, w = rgba.shape[:2]
    H, W = (h + 3) // 4 * 4, (w + 3) // 4 * 4
    img = np.zeros((H, W, 3), np.int32)
    img[:h, :w] = rgba[..., :3]
    img[h:, :w] = img[h - 1:h, :w]
    img[:, w:] = img[:, w - 1:w]
    blocks = img.reshape(H // 4, 4, W // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    lum = blocks @ np.array([299, 587, 114])
    hi = blocks[np.arange(len(blocks)), lum.argmax(1)]
    lo = blocks[np.arange(len(blocks)), lum.argmin(1)]

    def to565(c):
        return (c[:, 0] >> 3) << 11 | (c[:, 1] >> 2) << 5 | (c[:, 2] >> 3)

    c0, c1 = to565(hi), to565(lo)
    swap = c0 < c1
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    same = c0 == c1
    c0 = np.where(same & (c0 < 0xFFFF), c0 + 1, c0)   # keep 4-colour (opaque) mode
    p0, p1 = _rgb565(c0), _rgb565(c1)
    pal = np.stack([p0, p1, (2 * p0 + p1) // 3, (p0 + 2 * p1) // 3], 1)          # n,4,3
    dist = ((blocks[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)             # n,16,4
    idx = dist.argmin(-1).astype(np.uint32)
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    out = np.zeros((len(blocks), 4), ">u2")        # 16-bit words, big-endian on the 360
    out[:, 0], out[:, 1] = c0, c1
    out[:, 2], out[:, 3] = bits & 0xFFFF, bits >> 16
    return out.tobytes()


def argb_header(w, h, mips):
    """The 128 bytes before the pixels of a 32-bit A8R8G8B8 DDS with `mips` levels, as the stage layers have them."""
    flags = DDSD_CAPS | DDSD_HEIGHT | DDSD_WIDTH | DDSD_PIXELFORMAT | (DDSD_MIPMAPCOUNT if mips > 1 else 0)
    caps = 0x1000 | (0x400008 if mips > 1 else 0)
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    struct.pack_into("<7I", hdr, 4, 124, flags, h, w, 0, 0, mips)
    struct.pack_into("<8I", hdr, 76, 32, 0x41, 0, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    struct.pack_into("<I", hdr, 108, caps)
    return bytes(hdr)


def encode_argb(rgba, mips=2):
    """32-bit A8R8G8B8 DDS with `mips` levels (box-filtered), laid out like the stage layers."""
    h, w = rgba.shape[:2]
    levels = [rgba]
    for _ in range(mips - 1):
        p = levels[-1]
        ph, pw = p.shape[0] // 2 * 2, p.shape[1] // 2 * 2
        q = p[:ph, :pw].astype(np.uint16)
        levels.append(((q[0::2, 0::2] + q[1::2, 0::2] + q[0::2, 1::2] + q[1::2, 1::2]) // 4).astype(np.uint8))
    body = b"".join(l[:, :, [3, 0, 1, 2]].tobytes() for l in levels)
    return argb_header(w, h, mips) + body
