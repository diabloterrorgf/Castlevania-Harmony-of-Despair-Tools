"""Clicks the game window at (x, y) of a half-scale bh_stage.py screenshot. usage: python bh_click.py x y"""
import ctypes
import sys
import time
from ctypes import wintypes

sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "..", "..", "..", "tools"))
import play_chapter

u = ctypes.windll.user32
hwnd = play_chapter.find_window()
if not hwnd:
    sys.exit("no game window")
r = wintypes.RECT()
u.GetWindowRect(hwnd, ctypes.byref(r))
x, y = r.left + 2 * int(sys.argv[1]), r.top + 2 * int(sys.argv[2])
play_chapter.focus(hwnd)
time.sleep(0.3)
u.SetCursorPos(x, y)
time.sleep(0.2)
u.mouse_event(0x0002, 0, 0, 0, 0)   # left down
time.sleep(0.1)
u.mouse_event(0x0004, 0, 0, 0, 0)   # left up
print("clicked", x, y, "foreground ok" if u.GetForegroundWindow() == hwnd else "NOT foreground")
