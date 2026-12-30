"""Game-sense `pictures`: the game's own finished picture as a file, and two of them compared pixel by pixel (the two
graphics drivers, or one before and after a change; docs/research/OPENHOD_VULKAN_PLAN.md A.8).

  hodsense.py pictures save NAME [--driver d3d12|vulkan] [--timeout 20]   (needs --api-access with the test level: game API 30)
  hodsense.py pictures compare A B [--step N] [--pixels N] [--drivers D,D] [--diff NAME] [--box X0 Y0 X1 Y1]

save: the picture as the graphics driver finished it, before it is scaled to the window and without the overlay, as
NAME.png in the shots folder. The window's size and what covers it don't matter. Only a still screen (a menu, a paused
stage, a level where nothing moves) gives the same picture twice. --driver: FAIL when another driver made it.
compare: A and B are names in the shots folder or paths of such files. Colours are compared in steps of the driver's 10
bits (0-1023); a pixel counts as different when one of its three colours is more than --step away (default 0: any
difference). PASS when at most --pixels of them are (default 0). --box: only that part, in picture pixels. The line says
how many differ, the largest step and where; the line before it counts the pixels per size of step, from which a limit for
two drivers is read. --diff NAME writes a picture: A in dim grey, different pixels red. Two sizes, two
bit depths and a file compared with itself never pass. --drivers d3d12,vulkan: FAIL unless A and B were made by just these, in this
order: without it a start that fell back to the other driver looks like two equal drivers.

Only files of picture.save are read (16 bits a channel): a screenshot has lost what is compared here."""
import os
import shutil
import struct
import time
import zlib

STEPS = (0, 1, 2, 4, 8, 16, 32, 64, 128, 256, 512)


class PictureError(Exception):
    pass


def load(path):
    """(height x width x 3 array of the driver's 10-bit values, the file's note: {"driver": "d3d12", "bits": "8"})."""
    import numpy as np
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as e:
        raise PictureError("%s can't be read: %s" % (path, e.strerror or e)) from None
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise PictureError("%s is no PNG file" % path)
    at, head, idat, note = 8, None, [], None
    try:
        while at + 12 <= len(data):
            n, kind = struct.unpack(">I4s", data[at:at + 8])
            body = data[at + 8:at + 8 + n]
            if struct.unpack(">I", data[at + 8 + n:at + 12 + n])[0] != zlib.crc32(kind + body):
                raise PictureError("%s is damaged" % path)
            if kind == b"IHDR":
                head = struct.unpack(">IIBBBBB", body)
            elif kind == b"IDAT":
                idat.append(body)
            elif kind == b"tEXt" and body.startswith(b"openhod\0"):
                note = dict(p.split("=", 1) for p in body[8:].decode("latin-1").split() if "=" in p)
            at += 12 + n
        if head is None or note is None or head[2:4] != (16, 2):
            raise PictureError("%s is not a picture of picture.save" % path)
        w, h = head[:2]
        raw = np.frombuffer(zlib.decompress(b"".join(idat)), np.uint8).reshape(h, w * 6 + 1)
    except (struct.error, zlib.error, ValueError) as e:
        raise PictureError("%s is damaged (%s)" % (path, e)) from None
    if raw[:, 0].any():
        raise PictureError("%s is not a picture of picture.save" % path)
    return (raw[:, 1:].reshape(h, w, 3, 2).copy().view(">u2")[..., 0] >> 6).astype(np.int32), note


def compare(a, b, step=0, box=None):
    """Two arrays of load() -> {"different", "total", "largest", "box" (x0, y0, x1, y1 around the different pixels, the
    last two outside it) or None, "over": {step: pixels more than that away}}. The sizes must be equal."""
    import numpy as np
    if a.shape != b.shape:
        raise PictureError("the sizes differ: %dx%d and %dx%d" % (a.shape[1], a.shape[0], b.shape[1], b.shape[0]))
    x0, y0 = 0, 0
    if box:
        x0, y0, x1, y1 = box
        if not (0 <= x0 < x1 <= a.shape[1] and 0 <= y0 < y1 <= a.shape[0]):
            raise PictureError("--box %d %d %d %d lies outside the %dx%d picture" % (*box, a.shape[1], a.shape[0]))
        a, b = a[y0:y1, x0:x1], b[y0:y1, x0:x1]
    d = np.abs(a - b).max(axis=2)
    ys, xs = np.nonzero(d > step)
    return {"different": int(len(xs)), "total": int(d.size), "largest": int(d.max()),
            "box": (int(xs.min()) + x0, int(ys.min()) + y0, int(xs.max()) + x0 + 1, int(ys.max()) + y0 + 1) if len(xs) else None,
            "over": {s: int((d > s).sum()) for s in STEPS}}


def diff_image(a, b, step=0):
    import numpy as np
    from PIL import Image
    grey = (a.mean(axis=2) / 1023 * 96).astype(np.uint8)
    out = np.stack([grey] * 3, axis=2)
    out[np.abs(a - b).max(axis=2) > step] = (255, 0, 0)
    return Image.fromarray(out)


def save(client, name, shots, timeout=20.0, clock=time.time, sleep=time.sleep):
    """Asks the game for its next finished picture and copies it to shots\\NAME.png: the path."""
    path = os.path.join(shots, name + ".png")
    try:
        os.remove(path)     # (a failed save must not leave an older picture to compare)
    except FileNotFoundError:
        pass
    asked = client.call("picture.save", {"name": name})
    end = clock() + timeout
    while True:
        st = client.call("picture.state", {})
        if st.get("id") != asked["id"]:
            raise PictureError("another picture was asked for meanwhile (%s)" % st.get("name"))
        if st["state"] == "done":
            break
        if st["state"] == "failed":
            raise PictureError("the game wrote no picture: %s" % st.get("why"))
        if clock() >= end:
            raise PictureError("no finished picture in %g s" % timeout)
        sleep(0.05)
    os.makedirs(shots, exist_ok=True)
    shutil.copyfile(st["file"], path)
    return path, st


def find(name, shots):
    if os.path.dirname(name):
        return name
    return os.path.join(shots, name if name.lower().endswith(".png") else name + ".png")


def run(args, shots, open_sense=None):
    """The `pictures` command. open_sense(access file) -> an ApiSense (hs_api.open_sense)."""
    what = "pictures " + args.what
    try:
        if args.what == "save":
            if not args.api_access:
                raise PictureError("needs --api-access (an OpenHoD start with game API 30)")
            from hodlib import openhodapi as oa
            try:
                sense = open_sense(args.api_access)
                try:
                    path, st = save(sense._client(), args.name, shots, args.timeout)
                finally:
                    sense.close()
            except (oa.ApiError, OSError, ValueError) as e:
                raise PictureError(str(e)) from None
            if args.driver and st["driver"] != args.driver:
                raise PictureError("%s was made by %s, not %s" % (path, st["driver"], args.driver))
            print("PASS %s: %s %dx%d, %s, %d bits" % (what, path, st["width"], st["height"], st["driver"], st["bits"]))
            return 0
        fa, fb = find(args.a, shots), find(args.b, shots)
        (a, na), (b, nb) = load(fa), load(fb)
        if os.path.samefile(fa, fb):
            raise PictureError("A and B are the same file: %s" % fa)
        made = "%s,%s" % (na.get("driver"), nb.get("driver"))
        if args.drivers and made != args.drivers:
            raise PictureError("made by %s, not %s" % (made, args.drivers))
        if na.get("bits") != nb.get("bits"):
            raise PictureError("the bit depths differ: %s and %s" % (na.get("bits"), nb.get("bits")))
        r = compare(a, b, args.step, args.box)
        if args.diff:
            p = args.diff if os.path.dirname(args.diff) else os.path.join(shots, args.diff + ".png")
            if any(os.path.normcase(os.path.abspath(p)) == os.path.normcase(os.path.abspath(q)) for q in (fa, fb)):
                raise PictureError("--diff would write over %s" % p)
            os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
            diff_image(a, b, args.step).save(p)
        ok = r["different"] <= args.pixels
        print("steps over: " + ", ".join("%d: %d" % kv for kv in r["over"].items() if kv[1] or kv[0] == 0))
        print("%s %s: %s (%s) / %s (%s), %dx%d: %d of %d pixels more than %d steps apart (at most %d), largest step %d%s"
              % ("PASS" if ok else "FAIL", what, args.a, na.get("driver"), args.b, nb.get("driver"), a.shape[1], a.shape[0],
                 r["different"], r["total"], args.step, args.pixels, r["largest"],
                 ", inside %d %d %d %d" % r["box"] if r["box"] else ""))
        return 0 if ok else 1
    except PictureError as e:
        print("FAIL %s: %s" % (what, e))
        return 1


def add_args(sub):
    s = sub.add_parser("pictures", help="the game's own finished picture as a file (OpenHoD), and two compared pixel by pixel")
    w = s.add_subparsers(dest="what", required=True)
    p = w.add_parser("save")
    p.add_argument("name")
    p.add_argument("--driver", choices=("d3d12", "vulkan"))
    p.add_argument("--timeout", type=float, default=20.0)
    p = w.add_parser("compare")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--step", type=int, default=0)
    p.add_argument("--pixels", type=int, default=0)
    p.add_argument("--drivers", metavar="D,D", choices=["%s,%s" % (x, y) for x in ("d3d12", "vulkan") for y in ("d3d12", "vulkan")])
    p.add_argument("--diff", metavar="NAME")
    p.add_argument("--box", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
