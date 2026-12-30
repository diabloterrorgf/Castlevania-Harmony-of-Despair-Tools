"""Capture one game_mi instance's window without bringing it to the front (PrintWindow, PW_RENDERFULLCONTENT), so a
covered window can be read while someone else uses the desktop. usage: py -3.12 -I winshot.py <n> <name> [scale]
Writes shots/<name>.png beside this file. (The instance numbers are game_mi's: dev checkout only; hodsense
itself finds a window by its process id.)"""
import ctypes
import ctypes.wintypes as wt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if "__compiled__" in globals():   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
    HERE = os.path.join(HERE, "hodsense")
from PIL import Image  # noqa: E402

ctypes.windll.user32.SetProcessDPIAware()


def grab(hwnd):
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = wt.RECT()
    u.GetClientRect(hwnd, ctypes.byref(r))
    w, h = r.right, r.bottom
    hdc = u.GetDC(hwnd)
    mdc = g.CreateCompatibleDC(hdc)
    bmp = g.CreateCompatibleBitmap(hdc, w, h)
    g.SelectObject(mdc, bmp)
    u.PrintWindow(hwnd, mdc, 3)   # PW_CLIENTONLY | PW_RENDERFULLCONTENT

    class BIH(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                    ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                    ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                    ("biClrImportant", wt.DWORD)]
    bi = BIH(ctypes.sizeof(BIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    g.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    g.DeleteObject(bmp)
    g.DeleteDC(mdc)
    u.ReleaseDC(hwnd, hdc)
    return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)


if __name__ == "__main__":
    n, name = int(sys.argv[1]), sys.argv[2]
    scale = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
    if not os.path.isdir(os.path.join(HERE, "..", "..", "work", "gameport_check")):
        sys.exit("this needs our own multi-instance set-up (work/gameport_check), which the public source leaves out")
    sys.path.insert(0, os.path.join(HERE, "..", "..", "work", "gameport_check"))
    import mictl
    hwnd = mictl.instance_windows()[n]
    im = grab(hwnd)
    if scale != 1:
        im = im.resize((int(im.width * scale), int(im.height * scale)))
    os.makedirs(os.path.join(HERE, "shots"), exist_ok=True)
    p = os.path.join(HERE, "shots", name + ".png")
    im.save(p)
    print(p)
