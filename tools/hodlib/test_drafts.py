"""hodlib/drafts.py: kept whole or not at all, dropped ones stay dropped. Run: .venv/Scripts/python.exe -I tools/hodlib/test_drafts.py"""
import io
import json
import os
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import drafts  # noqa: E402

N = [0, 0]


def check(what, good):
    N[0 if good else 1] += 1
    print(("ok   " if good else "FAIL ") + what)


def packed(key, t, rest, **more):
    h = json.dumps(dict({"key": key, "name": "Lev el", "id": "ab", "time": t}, **more)).encode()
    return struct.pack("<I", len(h)) + h + rest


def put(b, size=None):
    return drafts.write(io.BytesIO(b), len(b) if size is None else size)


def refuses(f, kind=ValueError):
    try:
        f()
    except kind:
        return True
    return False


def main():
    with tempfile.TemporaryDirectory() as tmp:
        drafts.DIR = os.path.join(tmp, "drafts")
        K, rest = "hod-draft:abc-1", os.urandom(3 << 20) + bytes(40 << 20)
        check("no folder: nothing kept", drafts.listing() == [])
        check("kept", put(packed(K, 100, rest)) and drafts.listing() == [{"key": K, "name": "Lev el", "id": "ab", "time": 100}])
        check("compressed", os.path.getsize(drafts.path_of(K)) < 4 << 20)
        size, pieces = drafts.opened(K)
        check("read back the same", size == len(rest) and b"".join(pieces) == rest)
        b = packed(K, 200, rest)
        check("cut off: the one before stays, nothing else is left", refuses(lambda: put(b[:-9], len(b)), drafts.CutOff) and drafts.listing()[0]["time"] == 100
              and len(os.listdir(drafts.DIR)) == 1)
        drafts.move(K, K + "@100")
        check("moved: listed under the new key", [d["key"] for d in drafts.listing()] == [K + "@100"])
        drafts.drop(K, 300)
        check("sent before the drop: not kept; after it: kept", not put(packed(K, 250, b"x")) and put(packed(K, 301, b"x")) and len(drafts.listing()) == 2)
        drafts.drop(K, 302)
        drafts.drop(K + "@100", 303)
        check("dropped", drafts.listing() == [] and os.listdir(drafts.DIR) == [])
        bad = ["", "x", "hod-draft:", "hod-draft:../a", "hod-draft:a/b", "hod-draft:a\\b", "hod-draft:a\n", "hod-draft:" + "a" * 81, None, 3]
        check("bad keys refused", all(refuses(lambda k=k: drafts.path_of(k)) for k in bad) and all(refuses(lambda k=k: put(packed(k, 400, b"x"))) for k in bad))
        check("bad bodies refused", refuses(lambda: put(b"ab")) and refuses(lambda: put(struct.pack("<I", 1 << 30) + b"x" * 99)) and refuses(lambda: put(struct.pack("<I", 4) + b"null"))
              and refuses(lambda: put(b"", drafts.MAX_BYTES + 1)) and refuses(lambda: put(packed(K, "5", b"x"))))
        os.makedirs(drafts.DIR, exist_ok=True)
        open(os.path.join(drafts.DIR, "hod-draft%3Azz.draft"), "wb").write(b"\x05")
        open(os.path.join(drafts.DIR, "notes.txt"), "w").close()
        check("damaged and strange files are passed over", drafts.listing() == [])
    print("%d passed, %d failed" % tuple(N))
    return 1 if N[1] else 0


sys.exit(main())
