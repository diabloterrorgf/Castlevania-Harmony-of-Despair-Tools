"""A watch's with_pad beside its with_hs: the command leaves the playing pad alone (LiveBackend.hs / pad_seq), and a pad
connection that ends releases only what it holds itself (paddaemon.py, here with a stand-in for vgamepad: no pad, no driver)."""
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hodsense as hs   # noqa: E402
import hs_run           # noqa: E402

FAKE_VG = '''import sys
class _B:
    def __getattr__(self, n):
        return n.replace("XUSB_GAMEPAD_", "")
XUSB_BUTTON = _B()
class VX360Gamepad:
    def __init__(self):
        self.d = []
    def reset(self):
        self.d = []
    def press_button(self, button):
        self.d.append(button)
    def update(self):
        print("PAD " + ",".join(self.d), flush=True)
'''
RUN = '''import sys, types
winreg = types.ModuleType("winreg")   # (the ViGEmBus check: not what is tested)
winreg.HKEY_LOCAL_MACHINE, winreg.OpenKey, winreg.CloseKey = 0, lambda *a: 0, lambda *a: None
sys.modules["winreg"] = winreg
vg = types.ModuleType("vgamepad")
exec(open(sys.argv[1]).read(), vg.__dict__)
sys.modules["vgamepad"] = vg
path = sys.argv[2]
sys.argv = [path] + sys.argv[3:]
exec(compile(open(path, encoding="utf-8").read(), path, "exec"), {"__name__": "__main__"})
'''


class PadShare(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, text in (("vg.py", FAKE_VG), ("run.py", RUN)):
            with open(os.path.join(tmp.name, name), "w") as f:
                f.write(text)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.p = subprocess.Popen([sys.executable, os.path.join(tmp.name, "run.py"), os.path.join(tmp.name, "vg.py"),
                                   os.path.join(HERE, "paddaemon.py"), "--port", str(self.port)],
                                  stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.stop)
        self.log = []   # ((time, buttons) of each pad update)
        up = threading.Event()

        def read():
            for line in self.p.stdout:
                if line.startswith("PAD "):
                    self.log.append((time.perf_counter(), line[4:].strip()))
                elif "listening" in line:
                    up.set()
        threading.Thread(target=read, daemon=True).start()
        self.assertTrue(up.wait(20), "the pad daemon did not start")

    def stop(self):
        self.p.kill()
        self.p.wait()
        self.p.stdout.close()

    def held(self, btn):
        """Seconds of the first press of btn."""
        end = time.time() + 5
        while time.time() < end:
            on = next((i for i, (_, b) in enumerate(self.log) if btn in b.split(",")), None)
            off = next((t for t, b in self.log[on:] if btn not in b.split(",")), None) if on is not None else None
            if off is not None:
                return off - self.log[on][0]
            time.sleep(0.02)
        self.fail("no whole press of %s: %s" % (btn, self.log))

    def backend(self, main):
        be = hs_run.LiveBackend(11, {}, 1, "127.0.0.1:%d" % self.port)
        be.hs_mod = type("Mod", (), {"main": staticmethod(main), "Pad": hs.Pad, "parse_seq": staticmethod(hs.parse_seq),
                                     "api_argv": staticmethod(lambda argv: False)})
        self.addCleanup(lambda: be._pad and be._pad.close())
        return be

    def test_burst_leaves_the_playing_pad_alone(self):
        be = self.backend(lambda argv: 0)
        r = hs_run.Runner({"kit": "t", "title": "t", "launches": []}, be, lambda s: None)
        r.read = lambda st: {"hp": 1}
        for _ in range(5):
            del self.log[:]
            r.watch({"watch": "status", "seconds": 0.2, "every_ms": 30, "with_pad": "X:150", "with_hs": "burst b --n 3"})
            self.assertGreater(self.held("X"), 0.1)

    def test_command_after_the_sequence_gets_a_free_pad(self):
        be = self.backend(lambda argv: 0)
        be.pad_seq("X:20")
        self.assertIsNotNone(be._pad)
        be.hs(["burst", "b"])
        self.assertIsNone(be._pad)
        self.assertEqual(be._pad_playing, 0)

    def test_an_ending_connection_leaves_another_ones_press(self):
        a, b = hs.Pad(("127.0.0.1", self.port)), hs.Pad(("127.0.0.1", self.port))
        self.addCleanup(b.close)
        a.hold(["A"])
        b.hold(["X"])
        n = len(self.log)
        for x in (a.f, a.s):   # (gone without a word, as a killed command)
            x.close()
        time.sleep(0.3)
        self.assertEqual(self.log[n:], [])

    def test_an_ending_connection_releases_its_own(self):
        a = hs.Pad(("127.0.0.1", self.port))
        a.hold(["A"])
        for x in (a.f, a.s):
            x.close()
        self.held("A")


if __name__ == "__main__":
    unittest.main()
