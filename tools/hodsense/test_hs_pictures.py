"""Offline test of hs_pictures.py: python -I tools/hodsense/test_hs_pictures.py"""
import contextlib
import io
import os
import struct
import sys
import tempfile
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hodsense  # noqa: E402
import hs_pictures as hp  # noqa: E402

F = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        F.append(w)


def png(path, a, driver="d3d12", note=True, bits=10):
    """As the game writes it (OpenHoD src/hod/picture.cpp)."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    h, w = a.shape[:2]
    wide = (a << 6 | a >> 4).astype(">u2").tobytes()
    raw = b"".join(b"\0" + wide[y * w * 6:(y + 1) * w * 6] for y in range(h))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 16, 2, 0, 0, 0))
                + (chunk(b"tEXt", b"openhod\0driver=%s bits=%d" % (driver.encode(), bits)) if note else b"")
                + chunk(b"IDAT", zlib.compress(raw, 0)) + chunk(b"IEND", b""))


def cmd(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = hodsense.main(list(argv))
    return rc or 0, out.getvalue().strip().splitlines()


class Client:
    """picture.save / picture.state of a game that needs two looks to write the file."""

    def __init__(self, src, end="done"):
        self.src, self.end, self.looks, self.id = src, end, 0, 6

    def call(self, name, args):
        if name == "picture.save":
            self.id += 1
            self.name = args["name"]
            return {"id": self.id, "frame": 100}
        self.looks += 1
        st = {"state": "busy", "id": self.id, "name": self.name, "file": None, "width": 0, "height": 0, "bits": 0,
              "driver": None, "why": None}
        if self.looks > 2 and self.end != "busy":
            st.update(state=self.end, file=self.src, width=64, height=48, bits=10, driver="vulkan", why="no way")
        return st


with tempfile.TemporaryDirectory() as td:
    rng = np.random.default_rng(7)
    a = rng.integers(0, 1024, (48, 64, 3), dtype=np.int32)
    b = a.copy()
    b[10:14, 20:25] = (a[10:14, 20:25] + 500) % 1024     # a small moved sprite: 20 pixels, 500 or 524 steps
    b[40, 60, 1] = a[40, 60, 1] + (1 if a[40, 60, 1] < 1023 else -1)     # and one rounding
    for n, arr, d in (("a", a, "d3d12"), ("same", a, "d3d12"), ("b", b, "vulkan"), ("small", a[:40], "d3d12")):
        png(os.path.join(td, n + ".png"), arr, d)
    png(os.path.join(td, "foreign.png"), a, note=False)
    png(os.path.join(td, "eight.png"), a, "vulkan", bits=8)
    got, note = hp.load(os.path.join(td, "a.png"))
    check((got == a).all() and note == {"driver": "d3d12", "bits": "10"}, "a picture is read back exactly")
    r = hp.compare(a, b)
    check(r["different"] == 21 and r["largest"] >= 500 and r["box"] == (20, 10, 61, 41) and r["over"][1] == 20, "compare %s" % r)
    r = hp.compare(a, b, 1)
    check(r["different"] == 20 and r["box"] == (20, 10, 25, 14), "the rounding is within one step %s" % r)
    S = ("--shots-dir", td, "pictures", "compare")
    rc, out = cmd(*S, "a", "same")
    check(rc == 0 and out[-1].startswith("PASS") and "0 of 3072" in out[-1], "equal: %s" % out[-1])
    rc, out = cmd(*S, "a", "b", "--diff", "d")
    check(rc == 1 and "21 of 3072" in out[-1] and "20 10 61 41" in out[-1] and "vulkan" in out[-1], "different: %s" % out[-1])
    from PIL import Image
    with Image.open(os.path.join(td, "d.png")) as im:
        check(im.size == (64, 48) and im.getpixel((21, 11)) == (255, 0, 0) and im.getpixel((0, 0))[0] < 100, "the diff picture")
    check(cmd(*S, "a", "b", "--step", "1", "--pixels", "20")[0] == 0, "within the limit")
    check(cmd(*S, "a", "b", "--step", "1", "--pixels", "19")[0] == 1, "past the limit")
    rc, out = cmd(*S, "a", "b", "--box", "0", "20", "64", "48")
    check(rc == 1 and "1 of 1792" in out[-1] and "60 40 61 41" in out[-1], "only a part: %s" % out[-1])
    check(cmd(*S, "a", "b", "--pixels", "21", "--drivers", "d3d12,vulkan")[0] == 0, "the drivers asked for")
    for what, argv, why in (("the same file", ("a", os.path.join(td, "a.png")), "same file"),
                            ("another driver", ("a", "same", "--drivers", "d3d12,vulkan"), "made by d3d12,d3d12"),
                            ("bit depths", ("a", "eight"), "bit depths differ"),
                            ("diff over A", ("a", "b", "--diff", "a"), "write over")):
        rc, out = cmd(*S, *argv)
        check(rc == 1 and why in out[-1], "%s: %s" % (what, out[-1]))
    check((hp.load(os.path.join(td, "a.png"))[0] == a).all(), "A is untouched")
    for what, argv in (("sizes", ("a", "small", "--pixels", "99999")), ("no file", ("a", "gone")), ("foreign", ("a", "foreign")),
                       ("box", ("a", "b", "--box", "0", "0", "65", "48"))):
        rc, out = cmd(*S, *argv)
        check(rc == 1 and out[-1].startswith("FAIL pictures compare: "), "%s: %s" % (what, out[-1]))
    with open(os.path.join(td, "a.png"), "rb") as f:
        data = f.read()
    with open(os.path.join(td, "cut.png"), "wb") as f:
        f.write(data[:len(data) // 2])
    rc, out = cmd(*S, "a", "cut")
    check(rc == 1 and "damaged" in out[-1], "a cut file: %s" % out[-1])
    # save
    naps = []
    path, st = hp.save(Client(os.path.join(td, "b.png")), "got", os.path.join(td, "new"), sleep=naps.append)
    check((hp.load(path)[0] == b).all() and len(naps) == 2 and path.endswith("got.png"), "saved once the game is done")
    png(os.path.join(td, "x.png"), a)
    for end, why in (("failed", "no way"), ("busy", "no finished picture in 1 s")):
        t = [0.0]

        def nap(s):
            t[0] += s
        try:
            hp.save(Client("", end), "x", td, 1.0, clock=lambda: t[0], sleep=nap)
            check(False, end)
        except hp.PictureError as e:
            check(why in str(e) and not os.path.exists(os.path.join(td, "x.png")), "%s, no older file left: %s" % (end, e))
    rc, out = cmd("--shots-dir", td, "pictures", "save", "x")
    check(rc == 1 and "--api-access" in out[-1], "save needs the game API: %s" % out[-1])
check(hodsense.api_argv(["pictures", "save", "x"]) and not hodsense.api_argv(["--shots-dir", "d", "pictures", "compare", "a", "b"]),
      "only save reads the game")
import hs_run  # noqa: E402


def kit_errs(step, levels=("read",), **access):
    k = {"kit": "t", "title": "t", "setup": {"api_access": dict({"file": "a.json", "grants": ["read", "control", "test"],
                                                    "levels": list(levels)}, **access)},
         "launches": [{"id": "l", "title": "l", "cases": [{"id": "c", "title": "c", "steps": [step]}]}]}
    return [e for e in hs_run.validate(k) if "pictures save" in e]


BOX = {"box": {"file": "C:/x/a.json", "ml_port": 8000}}
for line in ("pictures save a", "--player 9 pictures save a", "--player=9 pictures save a --driver vulkan"):
    check(len(kit_errs({"hs": line})) == 1 and not kit_errs({"hs": line}, ("read", "test")), "kit check, test level: %s" % line)
check(not kit_errs({"hs": "pictures compare a b"}), "kit check: compare needs no level")
check("in the box" in "".join(kit_errs({"box_hs": "pictures save a"}, ("read", "test"), **BOX)), "kit check: not in the box")
print("test_hs_pictures: %s" % ("%d FAILED" % len(F) if F else "ok"))
sys.exit(1 if F else 0)
