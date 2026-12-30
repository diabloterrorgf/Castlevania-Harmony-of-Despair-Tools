"""The title update 2 image of a player module (dev tool for test_groups.py; nothing of the game is kept).

The game patches six base player modules when it loads them (data/player_dll/<module>.dllp, a delta XEX): the code that runs
is not the plain .dll's. patched(module bytes, patch bytes, plain image) applies the patch the way the SDK does
(filesystem/xex.cpp ApplyHeaderDelta / ApplyImageDelta, lzx.cpp LZXApplyDelta): a delta of the header, which gives the
new image key, then blocks of LZX deltas over the image, each block with its SHA-1. The key check and the hashes say that
the patch is this module's and whole; that the result is right shows in its code (test_groups.py finds every function).
"""
import hashlib
import struct

RETAIL_KEY = bytes.fromhex("20B185A59D28FDC340583FBB0896BF91")
FORMAT_INFO, DELTA_DESCRIPTOR = 0x3FF, 0x5FF   # (optional header keys)
SLOTS = {15: 30, 16: 32, 17: 34, 18: 36, 19: 38, 20: 42, 21: 50}   # (LZX position slots by window bits)


class PatchError(ValueError):
    pass


def u32(b, at):
    return struct.unpack_from(">I", b, at)[0]


# ---------------------------------------------------------------- AES-128-CBC decryption

def _tables():
    sbox, p, q = [0] * 256, 1, 1
    while True:
        p ^= (p << 1 & 0xFF) ^ (0x1B if p & 0x80 else 0)
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        sbox[p] = (x ^ 0x63) & 0xFF
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


def _mul(a, b):
    r = 0
    while b:
        r ^= a if b & 1 else 0
        a = (a << 1 & 0xFF) ^ (0x1B if a & 0x80 else 0)
        b >>= 1
    return r


SBOX, INV = _tables()
M9, M11, M13, M14 = ([_mul(i, k) for i in range(256)] for k in (9, 11, 13, 14))


def decrypt(key, data):
    """AES-128-CBC with a zero IV; a tail shorter than 16 bytes is dropped."""
    w, rcon = [list(key[i:i + 4]) for i in range(0, 16, 4)], 1
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [SBOX[x] for x in t[1:] + t[:1]]
            t[0] ^= rcon
            rcon = _mul(rcon, 2)
        w.append([a ^ b for a, b in zip(w[i - 4], t)])
    rk = [sum(w[4 * r:4 * r + 4], []) for r in range(11)]
    back = [(i - 4 * (i % 4)) % 16 for i in range(16)]   # (the inverse row shift)
    out, chain = bytearray(), bytes(16)
    for at in range(0, len(data) & ~15, 16):
        c = data[at:at + 16]
        s = [a ^ b for a, b in zip(c, rk[10])]
        for r in range(9, -1, -1):
            s = [INV[s[back[i]]] ^ rk[r][i] for i in range(16)]
            if r:
                m = []
                for k in range(0, 16, 4):
                    a, b, d, e = s[k:k + 4]
                    m += [M14[a] ^ M11[b] ^ M13[d] ^ M9[e], M9[a] ^ M14[b] ^ M11[d] ^ M13[e],
                          M13[a] ^ M9[b] ^ M14[d] ^ M11[e], M11[a] ^ M13[b] ^ M9[d] ^ M14[e]]
                s = m
        out += bytes(a ^ b for a, b in zip(s, chain))
        chain = c
    return bytes(out)


# ---------------------------------------------------------------- LZX with reference data

class _Bits:
    def __init__(self, b):
        self.b, self.at, self.v, self.n = b, 0, 0, 0

    def need(self, n):
        while self.n < n:
            if self.at > len(self.b) + 4:
                raise PatchError("LZX: the block ends early")
            x = self.b[self.at:self.at + 2].ljust(2, b"\0")
            self.v, self.n, self.at = self.v << 16 | x[1] << 8 | x[0], self.n + 16, self.at + 2

    def get(self, n):
        self.need(n)
        self.n -= n
        r = self.v >> self.n
        self.v &= (1 << self.n) - 1
        return r

    def align(self):
        """To the next 16-bit word."""
        self.get(self.n % 16)


def _tree(lens):
    """{(length, code): symbol} of canonical Huffman code lengths."""
    out, code = {}, 0
    for n in range(1, 17):
        code <<= 1
        for s, x in enumerate(lens):
            if x == n:
                out[n, code] = s
                code += 1
    return out


def _sym(bits, tree):
    code = 0
    for n in range(1, 17):
        code = code << 1 | bits.get(1)
        if (n, code) in tree:
            return tree[n, code]
    raise PatchError("LZX: a code no symbol has")


def _lengths(bits, lens, a, b):
    pre = _tree([bits.get(4) for _ in range(20)])
    while a < b:
        z = _sym(bits, pre)
        if z in (17, 18):
            n, v = (bits.get(4) + 4, 0) if z == 17 else (bits.get(5) + 20, 0)
        elif z == 19:
            n = bits.get(1) + 4
            v = (lens[a] - _sym(bits, pre)) % 17
        else:
            n, v = 1, (lens[a] - z) % 17
        for a in range(a, a + n):
            if a < len(lens):
                lens[a] = v
        a += 1


def lzx(data, size, window, ref):
    """`size` bytes decoded from `data`, matches reaching back into `ref` (and the zeros before it)."""
    if window & (window - 1) or window.bit_length() - 1 not in SLOTS or len(ref) > window:
        raise PatchError("LZX: window 0x%X" % window)
    slots = SLOTS[window.bit_length() - 1]
    extra = [0 if s < 4 else min(s // 2 - 1, 17) for s in range(slots)]
    base = [sum(1 << e for e in extra[:s]) for s in range(slots)]
    bits, out = _Bits(data), bytearray(window - len(ref)) + bytearray(ref)
    start, recent = len(out), [1, 1, 1]
    main, length, left, kind = [0] * (256 + 8 * slots), [0] * 249, 0, 0
    if bits.get(1):
        raise PatchError("LZX: x86 call translation (no module has it)")
    while len(out) - start < size:
        frame = min(start + size, start + ((len(out) - start) // 0x8000 + 1) * 0x8000)
        while len(out) < frame:
            if not left:
                kind, left = bits.get(3), bits.get(24)
                if kind not in (1, 2, 3) or not left:
                    raise PatchError("LZX: block type %d, %d bytes" % (kind, left))
                if kind == 3:
                    bits.get(bits.n % 16 or 16 if bits.n else 16)   # (1-16 padding bits)
                    at = bits.at - bits.n // 8
                    recent = list(struct.unpack_from("<III", data, at))
                    bits.at, bits.v, bits.n, raw = at + 12, 0, 0, left
                else:
                    aligned = _tree([bits.get(3) for _ in range(8)]) if kind == 2 else None
                    _lengths(bits, main, 0, 256)
                    _lengths(bits, main, 256, len(main))
                    _lengths(bits, length, 0, 249)
                    tmain, tlen = _tree(main), _tree(length)
            if kind == 3:
                n = min(left, frame - len(out))
                if bits.at + n > len(data):
                    raise PatchError("LZX: the block ends early")
                out += data[bits.at:bits.at + n]
                bits.at += n
                left -= n
                if not left and raw & 1:
                    bits.at += 1
                continue
            s = _sym(bits, tmain)
            if s < 256:
                out.append(s)
                left -= 1
                continue
            s -= 256
            n = (s & 7) + 2 + (_sym(bits, tlen) if s & 7 == 7 else 0)
            slot = s >> 3
            if slot < 3:
                off = recent[slot]
                recent[slot], recent[0] = recent[0], off
            else:
                e = extra[slot]
                if kind == 2 and e >= 3:
                    v = bits.get(e - 3) << 3
                    v += _sym(bits, aligned)
                else:
                    v = bits.get(e)
                off = base[slot] + v - 2
                recent = [off] + recent[:2]
            if not 0 < off <= len(out) or n > left:
                raise PatchError("LZX: a match at -%d, %d bytes, %d left" % (off, n, left))
            for _ in range(n):
                out.append(out[-off])
            left -= n
        if kind != 3 and bits.n % 16:   # (every 32 KB frame starts on a 16-bit word)
            bits.align()
    if len(out) - start != size:
        raise PatchError("LZX: %d bytes, expected %d" % (len(out) - start, size))
    return bytes(out[start:])


def _apply(delta, window, image):
    """One run of delta entries {old u32, new u32, length u16, packed u16, data} over image (a bytearray)."""
    at = 0
    while at + 12 <= len(delta):
        old, new, n, packed = struct.unpack_from(">IIHH", delta, at)
        if not (old or new or n or packed):
            return
        at += 12
        if packed > 1 and at + packed > len(delta):
            raise PatchError("a delta ends early")
        if new + n > len(image) or (packed and old + n > len(image)):
            raise PatchError("a delta outside the image")
        if packed == 0:
            image[new:new + n] = bytes(n)
        elif packed == 1:
            image[new:new + n] = image[old:old + n]
        else:
            image[new:new + n] = lzx(delta[at:at + packed], n, window, bytes(image[old:old + n]))
            at += packed


# ---------------------------------------------------------------- the two files

def _header(xex):
    """(the header's bytes, {optional header key: its value})."""
    if xex[:4] != b"XEX2":
        raise PatchError("not an XEX2 file")
    return xex[:u32(xex, 8)], {u32(xex, 0x18 + 8 * i): u32(xex, 0x1C + 8 * i) for i in range(u32(xex, 0x14))}


def _file_key(header):
    return header[u32(header, 0x10) + 0x150:][:16]   # (XEX2 security info: size, image size, RSA signature, ..., key)


def patched(xex, dllp, image):
    """The image of the module `xex` (bytes; `image`: its plain unpacked image) with the patch `dllp` applied."""
    head, _ = _header(xex)
    phead, popt = _header(dllp)
    if not u32(dllp, 4) & 0x70 or DELTA_DESCRIPTOR not in popt or FORMAT_INFO not in popt:
        raise PatchError("not a delta patch")
    d, f = popt[DELTA_DESCRIPTOR], popt[FORMAT_INFO]
    encryption, window = struct.unpack_from(">H", dllp, f + 4)[0], u32(dllp, f + 8)
    size, src, n, dst = (u32(dllp, d + o) for o in (0x30, 0x34, 0x38, 0x3C))
    old_key = decrypt(RETAIL_KEY, _file_key(head))
    new = bytearray(head).ljust(max(size, len(head)), b"\0")
    if src:
        new[dst:dst + n] = bytes(new[src:src + n])
    target = size or dst + n
    new[target:] = bytes(len(new) - target)
    _apply(phead[d + 0x4C:d + u32(dllp, d)], window, new)
    key = decrypt(RETAIL_KEY, _file_key(bytes(new)))
    if decrypt(key, dllp[d + 0x20:d + 0x30]) != old_key:
        raise PatchError("the patch is not for this module")
    data = dllp[len(phead):]
    if encryption:
        data = decrypt(decrypt(key, _file_key(phead)), data)
    out = bytearray(image)
    src, n, dst = (u32(dllp, d + o) for o in (0x40, 0x44, 0x48))
    if src:
        out[dst:dst + n] = bytes(out[src:src + n])
    if dst + n < len(out):
        out[dst + n:] = bytes(len(out) - dst - n)
    at, block, digest = 0, u32(dllp, f + 12), dllp[f + 16:f + 36]
    while block:
        b = data[at:at + block]
        if len(b) != block or hashlib.sha1(b).digest() != digest:
            raise PatchError("a block's hash is wrong")
        _apply(b[24:], window, out)
        at, block, digest = at + block, u32(b, 0), b[4:24]
    return bytes(out)
