"""Tests of hs_start (watch start / read start): a stage start's camera and clock from scripted game API snapshots."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import hs_run     # noqa: E402
import hs_start   # noqa: E402

W, H = 1920, 1080


def cam(cx, z=1.0):
    return {"zoom": z, "scroll_x": cx * z - W / 2, "scroll_y": H / 2 - 400 * z, "back_w": W, "back_h": H}


def start(*parts):
    """Snapshot lines: the old stage's clock, the new one's zeros with the camera at each (cx, frames), then the clock."""
    lines, f = [], 100
    for cx in (1500, 1501):
        lines.append((f, 33.0, cam(cx)))
        f += 1
    for cx, n in ((960, 200),) + parts:
        for _ in range(n):
            lines.append((f, 0.0, cam(cx)))
            f += 1
    return lines + [(f, 0.016, cam(parts[-1][0] if parts else 960)), (f + 1, 0.033, cam(1600))]


def slide(a, b, n=30):
    return tuple((a + (b - a) * (i + 1) / (n + 1.0), 1) for i in range(n))


class Client:
    closed = False

    def __init__(self, lines, drop=0):
        self.lines, self.calls, self.drop = list(lines), [], drop

    def snapshot(self, want, every=1):
        self.want, self.every = want, every
        return 7

    def call(self, name, args):
        self.calls.append((name, args))

    def next_snapshot(self, sid, timeout=None):
        if not self.lines:
            return None
        f, el, c = self.lines.pop(0)
        return {"snapshot": sid, "frame": f, "dropped": self.drop,
                "data": {"camera.get": {"ok": c}, "stage.manager": {"ok": {"elapsed": el}}}}

    def unsnapshot(self, sid):
        self.off = sid


class Sn:
    api = True

    def __init__(self, lines, drop=0):
        self.c = Client(lines, drop)

    def _client(self):
        return self.c


class Tests(unittest.TestCase):
    def test_two_targets(self):
        sn = Sn(start(*slide(960, 1000, 5), (1000, 60), *slide(1000, 2600), (2600, 60), *slide(2600, 1600), (1600, 30)))
        v = hs_start.read(sn, {"restart": True})
        self.assertEqual([round(s["cx"]) for s in v["stops"]], [1000, 2600, 1600])
        self.assertEqual([s["frames"] for s in v["stops"]], [60, 60, 30])
        self.assertEqual((v["clock"], v["wait"], v["back"]), (True, 5 + 60 + 30 + 60 + 30 + 30, [W, H]))
        self.assertEqual((sn.c.calls, sn.c.every, sn.c.off), ([("stage.restart", {})], 1, 7))

    def test_at_once(self):
        v = hs_start.read(Sn(start((1600, 2))), {})
        self.assertEqual((v["clock"], v["wait"], v["stops"]), (True, 2, []))

    def test_clock_in_the_corner(self):   # (the clock counts while the camera still stands there)
        v = hs_start.read(Sn(start()), {})
        self.assertEqual((v["clock"], v["wait"], v["stops"]), (True, 0, []))

    def test_missed_lines_count(self):   # (frames are counted by number, not by line)
        lines = start(*slide(960, 1000, 5), (1000, 60), (1600, 30))
        v = hs_start.read(Sn(lines[:230] + lines[245:], drop=1), {})
        self.assertEqual([s["frames"] for s in v["stops"]], [60, 30])
        self.assertGreater(v["dropped"], 0)

    def test_no_clock(self):
        t = [0.0]

        def clock():
            t[0] += 0.05
            return t[0]
        v = hs_start.read(Sn(start((1600, 20))[:-2]), {"seconds": 20}, clock=clock)
        self.assertFalse(v["clock"])

    def test_needs_the_api(self):
        self.assertIsNone(hs_start.read(object(), {}))

    def test_runner(self):   # (the read step, the watch step and the kit check)
        self.assertEqual(hs_run.read_state(Sn(start((1600, 2))), {"read": "start"}, 1)["wait"], 2)

        class Be:
            api_access = "x.json"

            def sense(self):
                return Sn(start((1600, 3)))

            def now(self):
                return 0.0
        r = hs_run.Runner.__new__(hs_run.Runner)
        r.b, r.player = Be(), 1
        self.assertEqual(r._watch({"watch": "start", "restart": True}, 0, 0, [], 0)["wait"], 3)
        kit = {"kit": "k", "title": "t", "base": ".", "setup": {}, "launches": [{"id": "L", "title": "t", "cases": [
            {"id": "A", "title": "t", "steps": [{"watch": "start", "seconds": 60, "restart": True, "as": "v"}],
             "expect": [{"expr": "v['clock']", "what": "w"}]},
            {"id": "B", "title": "t", "steps": [{"hs": "status", "restart": True}], "expect": []}]}]}
        errs = [e for e in hs_run.validate(kit) if "start" in e]
        self.assertEqual(len(errs), 1, errs)


if __name__ == "__main__":
    unittest.main()
