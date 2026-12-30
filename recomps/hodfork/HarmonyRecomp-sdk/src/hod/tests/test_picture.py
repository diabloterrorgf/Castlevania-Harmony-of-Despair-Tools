"""Reads the PNG test_picture.exe wrote back with Python's own zlib: test_picture.py OUT_DIR."""
import os
import struct
import sys
import zlib

data = open(os.path.join(sys.argv[1], "pictures", "two.png"), "rb").read()
assert data[:8] == b"\x89PNG\r\n\x1a\n"
at, chunks = 8, {}
while at < len(data):
    n, kind = struct.unpack(">I4s", data[at:at + 8])
    body = data[at + 8:at + 8 + n]
    assert struct.unpack(">I", data[at + 8 + n:at + 12 + n])[0] == zlib.crc32(kind + body), kind
    chunks[kind] = body
    at += 12 + n
assert list(chunks) == [b"IHDR", b"tEXt", b"IDAT", b"IEND"] and at == len(data)
assert chunks[b"IHDR"] == struct.pack(">IIBBBBB", 211, 200, 16, 2, 0, 0, 0)
assert chunks[b"tEXt"] == b"openhod\0driver=vulkan bits=8"
raw = zlib.decompress(chunks[b"IDAT"])
row = 211 * 6 + 1
assert len(raw) == row * 200
for y in range(200):
    assert raw[y * row] == 0
    px = struct.unpack(">%dH" % (211 * 3), raw[y * row + 1:(y + 1) * row])
    want = [v for x in range(211) for v in (x * 4, y * 5, x * y % 1024)]
    assert [v >> 6 for v in px] == want and all(v & 63 == (v >> 6) >> 4 for v in px), y
print("test_picture.py: ok")
