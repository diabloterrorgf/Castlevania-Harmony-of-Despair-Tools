"""Grab the game window as a fast frame sequence (for judging enemy/boss behaviour from several frames).

  python tools/capture_game.py [seconds=4] [fps=12] [out_dir=work/captures/<time>]

Saves frame_###.png plus contact.png (a grid of every frame, scaled down) and prints the folder. Only the
harmonyrecomp window's rectangle is captured, nothing else on screen.
"""
import ctypes
import ctypes.wintypes as wt
import os
import sys
import time

from PIL import Image, ImageGrab

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
user32 = ctypes.windll.user32
ctypes.windll.shcore.SetProcessDpiAwareness(2)   # real pixel coordinates on scaled displays


def game_window():
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def cb(hwnd, _):
        n = user32.GetWindowTextLengthW(hwnd)
        if n and user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value.startswith(("OpenHoD", "harmonyrecomp")):   # (the second: builds before train-23)
                found.append(hwnd)
        return True
    user32.EnumWindows(cb, 0)
    return found[0] if found else None


def client_rect(hwnd):
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, pt.x + r.right, pt.y + r.bottom


def capture(seconds=4.0, fps=12, out=None):
    hwnd = game_window()
    if not hwnd:
        raise SystemExit("game window not found")
    out = out or os.path.join(ROOT, "work", "captures", time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out, exist_ok=True)
    frames, t0 = [], time.time()
    while time.time() - t0 < seconds:
        t = time.time()
        frames.append(ImageGrab.grab(bbox=client_rect(hwnd), all_screens=True))
        time.sleep(max(0.0, 1.0 / fps - (time.time() - t)))
    for i, im in enumerate(frames):
        im.save(os.path.join(out, "frame_%03d.png" % i))
    cols = 4
    tw = 480
    th = int(frames[0].height * tw / frames[0].width)
    sheet = Image.new("RGB", (cols * tw, ((len(frames) + cols - 1) // cols) * th))
    for i, im in enumerate(frames):
        sheet.paste(im.resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
    sheet.save(os.path.join(out, "contact.png"))
    print(out, len(frames), "frames")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    capture(float(a[0]) if a else 4.0, int(a[1]) if len(a) > 1 else 12, a[2] if len(a) > 2 else None)
