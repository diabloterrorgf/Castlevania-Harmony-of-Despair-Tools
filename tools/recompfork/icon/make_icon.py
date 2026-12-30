"""OpenHoD's icon: makes the files the Windows and Linux builds carry from openhod.svg (48 pixels and more) and openhod_small.svg (16 to 40).

  .venv/Scripts/python.exe -I tools/recompfork/icon/make_icon.py FORK_CHECKOUT

Writes openhod.ico (Windows: 16 to 256 pixels) beside this file and to FORK_CHECKOUT/src/icon, and there window_icon.inc (Linux: the
window's icon as the bytes of a PNG file). Only needed after a change of a drawing: the results are committed. Draws with the PC's Edge, without a
window. The Android app has its own drawings of the same picture, in tools/recompfork/android/res. All of it is our own work.
"""
import io
import os
import pathlib
import struct
import subprocess
import sys
import tempfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SMALL, LARGE = (16, 20, 24, 32, 40), (48, 64, 128, 256)
WINDOW = 128   # (one size: SDL gives an X11 desktop only one, and the desktop makes it smaller)


def drawn(svg, side=1024):
    """The drawing as a picture of side x side pixels."""
    with tempfile.TemporaryDirectory() as tmp:
        page, out = os.path.join(tmp, "page.html"), os.path.join(tmp, "out.png")
        with open(os.path.join(HERE, svg), encoding="utf-8") as f, open(page, "w", encoding="utf-8") as g:
            g.write("<!doctype html><meta charset=utf-8><style>html,body{margin:0;overflow:hidden}svg{display:block}</style>" + f.read())
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--user-data-dir=" + os.path.join(tmp, "edge"), "--window-size=%d,%d" % (side, side), "--screenshot=" + out,
                        pathlib.Path(page).as_uri()], check=True, capture_output=True, timeout=120)
        with Image.open(out) as im:
            if im.size != (side, side):
                raise SystemExit("Edge drew %s x %s pixels" % im.size)
            return im.convert("RGBA")


def pictures():
    """{pixels: picture}"""
    small, large = drawn("openhod_small.svg"), drawn("openhod.svg")
    return {n: (small if n in SMALL else large).resize((n, n), Image.Resampling.BOX if n in SMALL else Image.Resampling.LANCZOS)
            for n in SMALL + LARGE}


def png(im):
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def dib(im):
    """An icon's picture as Windows has always read it: 32 bits a pixel from the bottom up, then the mask (nothing cut out)."""
    n = im.width
    rows = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    mask = bytes((n + 31) // 32 * 4 * n)
    return struct.pack("<IiiHHIIiiII", 40, n, 2 * n, 1, 32, 0, len(rows) + len(mask), 0, 0, 0, 0) + rows + mask


def ico(by_size):
    held = [(n, png(im) if n == 256 else dib(im)) for n, im in sorted(by_size.items())]
    head, at = struct.pack("<HHH", 0, 1, len(held)), 6 + 16 * len(held)
    for n, data in held:
        head += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(data), at)
        at += len(data)
    return head + b"".join(data for _, data in held)


def inc(im):
    data = png(im)
    lines = ["// Made by HoD Tools' tools/recompfork/icon/make_icon.py: the window's icon, a PNG file of %d x %d pixels." % im.size,
             "constexpr unsigned char kIcon[] = {"]
    return "\n".join(lines + ["    " + ",".join(map(str, data[k:k + 32])) + "," for k in range(0, len(data), 32)] + ["};", ""])


def main():
    if len(sys.argv) != 2 or not os.path.isfile(os.path.join(sys.argv[1], "CMakeLists.txt")):
        raise SystemExit(__doc__)
    made = pictures()
    folder = os.path.join(sys.argv[1], "src", "icon")
    os.makedirs(folder, exist_ok=True)
    data = ico(made)
    for path in (os.path.join(HERE, "openhod.ico"), os.path.join(folder, "openhod.ico")):
        with open(path, "wb") as f:
            f.write(data)
    with open(os.path.join(folder, "window_icon.inc"), "w", encoding="utf-8", newline="\n") as f:
        f.write(inc(made[WINDOW]))
    print("openhod.ico: %d bytes, %s pixels" % (len(data), ", ".join(map(str, sorted(made)))))


if __name__ == "__main__":
    main()
