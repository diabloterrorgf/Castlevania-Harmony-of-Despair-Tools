"""Does a file hold bytes of the game? publish_snapshot.py asks before anything is committed.

Compared are the bytes of every binary file, and the numbers written in every text file (arrays of bytes, words of machine code), with
the game's own files: its unpacked programs (default.xex and each DLL, by tools/bin/hodxex) and everything else in an assets folder.
Found is a stretch of MIN bytes or more in a row. Shorter ones say nothing: the first bytes of every PNG and JPEG, the C runtime's and the
Xbox SDK's little tables and lists of numbers are in the game too (looked at one by one in December 2026, all under 78). Even fillings and
plain counting don't count either."""
import os
import re
import subprocess
import tempfile

import numpy as np

MIN = 80
_WORDS = re.compile(rb"0[xX][0-9A-Fa-f]+|(?<![\w.])\d{1,3}(?![\w.])")
_PACKED = re.compile(rb"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}){24,}(?![0-9A-Fa-f])")


def streams(data):
    """The byte strings a file holds: itself when it is binary; for a text its numbers, as bytes and as 32-bit words."""
    if b"\0" in data[:8192]:
        return [data]
    small, words, big = bytearray(), bytearray(), bytearray()
    for m in _WORDS.finditer(data):
        t = m[0]
        n = int(t, 16 if t[:2] in (b"0x", b"0X") else 10)
        if n < 256:
            small.append(n)
        if n < 1 << 32 and (len(t) == 10 or n >= 256):
            words += n.to_bytes(4, "big")
            if n >= 0x10000:
                big += n.to_bytes(4, "big")
    return [bytes(small), bytes(words), bytes(big)] + [bytes.fromhex(m[0].decode()) for m in _PACKED.finditer(data)]


def _keys(b, step):
    a = np.frombuffer(b, np.uint8)
    n = len(a) - 7
    if n <= 0:
        return np.zeros(0, np.uint64)
    if step == 8:
        return np.frombuffer(b[:len(b) // 8 * 8], "<u8")
    return np.lib.stride_tricks.sliding_window_view(a, 8).copy().view("<u8").ravel()


def _plain(piece):
    """An even filling (few different bytes, or mostly one) or plain counting (1, 2, 3 ... as in any table of numbers), also with one and the
    same byte between (65 4 66 4 67 4 ...: pictures that each show for 4 ticks; letters in two bytes)."""
    kinds = set(piece)
    if len(kinds) < 8 or max(map(piece.count, kinds)) > 0.6 * len(piece):
        return True
    a = np.frombuffer(piece, np.uint8)
    if any(len(set(x.tolist())) == 1 and np.all(np.diff(y) == 1) for x, y in ((a[::2], a[1::2]), (a[1::2], a[::2]))):
        return True
    return bool(np.mean(np.diff(a) == 1) > 0.8 or len(a) >= 16 and np.mean(a[4:] - a[:-4] <= 1) > 0.8)


def game_files(assets, hodxex):
    """Yields (name, bytes): each file of the assets folder, and each program in it unpacked."""
    with tempfile.TemporaryDirectory() as d:
        for base, _, files in os.walk(assets):
            for f in files:
                p = os.path.join(base, f)
                rel = os.path.relpath(p, assets).replace("\\", "/")
                with open(p, "rb") as h:
                    data = h.read()
                if data[:4] == b"XEX2" and not f.lower().endswith("p"):   # (.xexp, .dllp: a title update's patches, compared as they are)
                    out = os.path.join(d, "image.bin")
                    subprocess.run([hodxex, p, out], check=True, capture_output=True)
                    with open(out, "rb") as h:
                        yield rel + " (unpacked)", h.read()
                    os.remove(out)
                elif len(data) >= MIN:
                    yield rel, data


def scan(files, game, known={}):
    """files: {name: bytes} of what is to be published; game: pairs of (name, bytes) -> [(file, bytes in a row, the game's file)]
    known: {file: a stretch that was looked at}: for such a file the search goes on until it finds a longer one."""
    held, keys, where = [], [], []
    for name, data in files.items():
        for s in streams(data):
            if len(s) >= MIN:
                k = _keys(s, 1)
                keys.append(k)
                where.append(np.full(len(k), len(held), np.uint32))
                held.append((name, s))
    if not held:
        return []
    keys, at = np.concatenate(keys), np.concatenate([np.arange(len(k), dtype=np.uint32) for k in keys])
    where = np.concatenate(where)
    order = np.argsort(keys, kind="stable")
    keys, at, where = keys[order], at[order], where[order]
    best = {}
    for gname, data in game:
        g = _keys(data, 8)
        i = np.searchsorted(keys, g)
        i[i == len(keys)] = 0
        same = keys[i] == g
        need = MIN // 8 - 1   # (so many whole eights are in every stretch that counts)
        if len(same) < need:
            continue
        for hit in np.nonzero(np.convolve(same, np.ones(need, np.int32), "valid") == need)[0]:
            gp = int(hit) * 8
            if _plain(data[gp:gp + need * 8]):
                continue
            j = int(i[hit])
            for j in range(j, min(j + 500, len(keys))):   # (the same eight bytes can stand in several files)
                if keys[j] != g[hit]:
                    break
                name, s = held[where[j]]
                a, b, sp = 0, 8, int(at[j])
                if best.get(name, (0,))[0] >= max(256, known.get(name, 0) + 1):
                    continue
                while a < sp and a < gp and s[sp - a - 1] == data[gp - a - 1]:
                    a += 1
                while sp + b < len(s) and gp + b < len(data) and s[sp + b] == data[gp + b]:
                    b += 1
                if a + b >= MIN and a + b > best.get(name, (0,))[0] and not _plain(s[sp - a:sp + b]):
                    best[name] = (a + b, gname)
    return sorted((n, k, g) for n, (k, g) in best.items())
