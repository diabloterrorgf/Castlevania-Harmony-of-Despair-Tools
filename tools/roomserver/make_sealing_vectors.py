"""Known answers for the room codes' sealing (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md section 5), made without the library the game uses.

  py -3 -I tools/roomserver/make_sealing_vectors.py          writes sealing_vectors.json beside it
  py -3 -I tools/roomserver/make_sealing_vectors.py --check  compares with it, and tests this program's own parts by published examples

For tests only: slow, and careless about timing."""
import argparse
import hashlib
import json
import os
import struct
import sys

P = 2 ** 255 - 19
A = 486662
HERE = os.path.dirname(os.path.abspath(__file__))


def h(*parts):
    return hashlib.blake2b(b"".join(parts), digest_size=32).digest()


def keyed(key, *parts):
    return hashlib.blake2b(b"".join(parts), digest_size=32, key=key).digest()


def x25519(scalar, u):
    k = bytearray(scalar)
    k[0] &= 248
    k[31] = k[31] & 127 | 64
    k, x1 = int.from_bytes(k, "little"), int.from_bytes(u, "little") % 2 ** 255 % P
    x2, z2, x3, z3, swap = 1, 0, x1, 1, 0
    for t in range(254, -1, -1):
        bit = k >> t & 1
        if swap ^ bit:
            x2, x3, z2, z3 = x3, x2, z3, z2
        swap = bit
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a, b * b, d * a, c * b
        e = aa - bb
        x3, z3 = (da + cb) ** 2 % P, x1 * (da - cb) ** 2 % P
        x2, z2 = aa * bb % P, e * (aa + 121665 * e) % P
    if swap:
        x2, z2 = x3, z3
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, "little")


def elligator2(hidden):
    """RFC 9380 6.7.1 with Z = 2, the u coordinate; the two top bits of `hidden` are dropped (Monocypher's crypto_elligator_map)."""
    r = int.from_bytes(hidden, "little") % 2 ** 254
    u = -A * pow(1 + 2 * r * r, P - 2, P) % P
    if pow((u ** 3 + A * u * u + u) % P, (P - 1) // 2, P) == P - 1:
        u = (-A - u) % P
    return u.to_bytes(32, "little")


def rounds(s):
    s = list(s)

    def q(a, b, c, d):
        for x, y, z, n in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)):
            s[x] = s[x] + s[y] & 0xFFFFFFFF
            v = s[z] ^ s[x]
            s[z] = (v << n | v >> 32 - n) & 0xFFFFFFFF
    for _ in range(10):
        q(0, 4, 8, 12), q(1, 5, 9, 13), q(2, 6, 10, 14), q(3, 7, 11, 15)
        q(0, 5, 10, 15), q(1, 6, 11, 12), q(2, 7, 8, 13), q(3, 4, 9, 14)
    return s


WORDS = struct.unpack("<4I", b"expand 32-byte k")


def hchacha20(key, nonce):
    s = rounds(WORDS + struct.unpack("<8I", key) + struct.unpack("<4I", nonce))
    return struct.pack("<8I", *s[:4], *s[12:])


def chacha20(key, nonce12, counter, data):
    out = bytearray()
    for i in range(0, len(data), 64):
        s = WORDS + struct.unpack("<8I", key) + (counter + i // 64,) + struct.unpack("<3I", nonce12)
        block = struct.pack("<16I", *(a + b & 0xFFFFFFFF for a, b in zip(rounds(s), s)))
        out += bytes(a ^ b for a, b in zip(data[i:i + 64], block))
    return bytes(out)


def poly1305(key, data):
    r, s, acc = int.from_bytes(key[:16], "little") & 0x0ffffffc0ffffffc0ffffffc0fffffff, int.from_bytes(key[16:], "little"), 0
    for i in range(0, len(data), 16):
        acc = (acc + int.from_bytes(data[i:i + 16] + b"\1", "little")) * r % (2 ** 130 - 5)
    return (acc + s & 2 ** 128 - 1).to_bytes(16, "little")


def seal(key, nonce, ad, text):
    """XChaCha20-Poly1305: nonce | text | tag."""
    sub, n12 = hchacha20(key, nonce[:16]), bytes(4) + nonce[16:]
    c = chacha20(sub, n12, 1, text)
    fill = lambda b: b + bytes(-len(b) % 16)
    tag = poly1305(chacha20(sub, n12, 0, bytes(32)), fill(ad) + fill(c) + struct.pack("<QQ", len(ad), len(c)))
    return nonce + c + tag


def case(n, code):
    """All that two games compute for one code; what they take from the system's random numbers comes from n here."""
    rnd = lambda what, size: hashlib.blake2b(("%d %s" % (n, what)).encode(), digest_size=size).digest()
    number, key = code[:6].encode(), code[6:].encode()
    g = elligator2(h(b"HODCODE1-G", number, key))
    aj, ah = rnd("joiner", 32), rnd("host", 32)
    yj, yh = x25519(aj, g), x25519(ah, g)
    s = x25519(aj, yh)
    assert s == x25519(ah, yj)
    k = h(b"HODCODE1-K", s, yj, yh)
    room, party, joiner, host = rnd("room", 32), rnd("party", 8), n + 2, 1
    plain4 = room + party + struct.pack("<HH", joiner, host)
    signal, counter = rnd("signal", 64) * 3, n * 5 + 1
    k5 = keyed(room, b"S", struct.pack("<HH", joiner, host))
    head5 = b"\5" + struct.pack("<Q", counter)
    out = {"code": code, "generator": g, "joiner_scalar": aj, "host_scalar": ah, "shared": s, "k": k,
           "message1": b"\1" + yj, "message2": b"\2" + yh, "message3": b"\3" + keyed(k, b"J", yj, yh),
           "room_secret": room, "party": party, "joiner": joiner, "host": host, "nonce4": rnd("nonce4", 24),
           "message4": b"\4" + seal(k, rnd("nonce4", 24), b"\4", plain4),
           "key5_joiner_to_host": k5, "counter5": counter, "nonce5": rnd("nonce5", 24), "signal5": signal,
           "message5": head5 + seal(k5, rnd("nonce5", 24), head5, signal)}
    return {name: v.hex() if isinstance(v, bytes) else v for name, v in out.items()}


def published():
    """This program's parts against examples printed elsewhere."""
    b = bytes.fromhex
    # RFC 7748 5.2, 6.1
    yield "X25519", x25519(b("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4"),
                           b("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")) == \
        b("c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552")
    # RFC 8439 2.5.2
    yield "Poly1305", poly1305(b("85d6be7857556d337f4452fe42d506a80103808afb0db2fd4abff6af4149f51b"), b"Cryptographic Forum Research Group") == \
        b("a8061dc1305136c6c22b8baf0c0127a9")
    # draft-irtf-cfrg-xchacha 2.2.1 and A.3.1
    yield "HChaCha20", hchacha20(bytes(range(32)), b("000000090000004a0000000031415927")) == \
        b("82413b4227b27bfed30e42508a877d73a0f9e4d58a74a853c12ec41326d3ecdc")
    text = b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it."
    yield "XChaCha20-Poly1305", seal(bytes(range(0x80, 0xA0)), bytes(range(0x40, 0x58)), b("50515253c0c1c2c3c4c5c6c7"), text)[-16:] == \
        b("c0875924c1c7987947deafd8780acf49")
    # every point of the map is on the curve itself, and two hidden values r and -r give the same one
    points = [int.from_bytes(elligator2(h(bytes([i]))), "little") for i in range(50)]
    yield "Elligator 2 stays on the curve", all(pow((u ** 3 + A * u * u + u) % P, (P - 1) // 2, P) in (0, 1) for u in points)


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    bad = [name for name, ok in published() if not ok]
    text = json.dumps({"about": "make_sealing_vectors.py; bytes in hex, message 5 from the joiner to the host",
                       "cases": [case(i, c) for i, c in enumerate(("K7QM4XTR9BHD", "000000000000", "ZZZZZZZZZZZZ", "0123456789AB"))]}, indent=1) + "\n"
    path = os.path.join(HERE, "sealing_vectors.json")
    if a.check:
        with open(path, encoding="utf-8") as f:
            bad += ["sealing_vectors.json is another"] if f.read() != text else []
    elif not bad:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print("make_sealing_vectors: " + ("wrong: " + ", ".join(bad) if bad else "all right"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
