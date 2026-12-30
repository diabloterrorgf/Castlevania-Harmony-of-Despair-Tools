"""test_hs_keys.py: the key names and combinations of `hodsense.py key` (no game, no window)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs  # noqa: E402


def refused(press):
    try:
        hs.test_key_codes(press)
    except ValueError as e:
        return str(e)
    raise AssertionError("%r was taken" % press)


assert hs.test_key_codes("f6") == [0x75] and hs.test_key_codes("ESC") == hs.test_key_codes("Escape") == [0x1B]
assert hs.test_key_codes("CTRL+INSERT") == [0x11, 0x2D]
assert hs.test_key_codes("PAGEUP") == [0x21] and hs.test_key_codes("PAGEDOWN") == [0x22]
assert hs.test_key_codes("A") == [0x41] and hs.test_key_codes("F24") == [0x87] and hs.test_key_codes("NUM9") == [0x69]
assert "PAD_A" in refused("PAD_A") and "(empty)" in refused("CTRL+") and "twice" in refused("ESC+ESCAPE")
# every fixed key name of the script engine's table, with its code
src = open(os.path.join(HERE, "..", "hodproxy", "behaviour", "bh_debugview.h"), encoding="utf-8").read()
table = src[src.index("kDvKeys[] = {"):]
keys = {n: int(v, 16) for n, v in re.findall(r'\{"(\w+)", (0x[0-9A-Fa-f]+)\}', table[:table.index("};")])}
keys = {n: v for n, v in keys.items() if v < 0x10000}
assert len(keys) == 18, sorted(keys)
assert all(hs.TEST_KEYS.get(n) == v for n, v in keys.items()), [n for n in keys if hs.TEST_KEYS.get(n) != keys[n]]
print("test_hs_keys: all ok")

# the messages of one command, read back from a hidden window of this process: down in order, up the other way round
if sys.platform == "win32":
    import argparse
    import ctypes
    import ctypes.wintypes as wt
    u = ctypes.windll.user32
    u.CreateWindowExW.restype = wt.HWND
    u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD] + [ctypes.c_int] * 4 + [wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
    hwnd = u.CreateWindowExW(0, "STATIC", "test_hs_keys", 0, 0, 0, 0, 0, None, None, None, None)
    assert hwnd
    hs.window_of_pid = lambda pid: hwnd
    assert hs.cmd_key(argparse.Namespace(keys=["CTRL+INSERT", "home"], pid=1, exe=None, hold=1, gap=1)) == 0
    got, m = [], wt.MSG()
    while u.PeekMessageW(ctypes.byref(m), hwnd, hs.TEST_KEY_MSG, hs.TEST_KEY_MSG, 1):
        got.append((m.wParam, m.lParam))
    u.DestroyWindow(wt.HWND(hwnd))
    assert got == [(0x11, 1), (0x2D, 1), (0x2D, 0), (0x11, 0), (0x24, 1), (0x24, 0)], got
    print("test_hs_keys: messages ok")
