"""Sound Settings (page 21) in the menu driver: hs_sound.sound_page / track_titles through hs_menu.screen and Driver, on a
simulated page that follows 823F0158 (which part has the pad, the cursors, the wraps). Starts no game.
  py -3.12 -I tools/hodsense/test_hs_sound_page.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hodsense as hs  # noqa: E402
import hs_menu as hm  # noqa: E402
import hs_sound as so  # noqa: E402

TITLES = ["Vampire Killer", "A Tune With A Long Name", "Pack Tune One", "Pack Tune Two"]


class Sim:
    def __init__(self, cleared=True, own=()):
        self.m, _ = hs.synth()
        m, self.t = self.m, 0.0
        for a, n in ((hs.GAME_STATE, 0x2000), (0x46000000, 0x2000), (0x51000000, 0x2000)):
            m.blocks[a] = bytes(n)
        self.sim = hm.SimMenu(m)          # (its book and page 40's place; the page is then made page 21)
        self.sim.open(40)
        page = hs.Mem(m).u32(hs.Mem(m).u32(hs.Mem(m).u32(hm.UI_PTR)) + 800)
        mem = hs.Mem(m)
        self.data = 0x51000000
        m.put(page + 128, ">I", 21)
        m.put(page + 156, ">I", self.data)
        self.ends = {252: 6, 256: 1, 260: len(TITLES) - 1}
        m.put(self.data + 264, ">i", 7)
        m.put(self.data + 316, ">II", self.data + 0x400, self.data + 0x404)
        m.put(self.data + 0x400, ">4B", 0, 0, 0, 1)
        self.cleared, self.own = cleared, list(own)
        mg, vec = 0x46000000, 0x46000100
        m.put(so.MUSIC_MGR, ">I", mg)
        m.put(mg + 12, ">II", vec, vec + 4 * len(TITLES))
        for i, t in enumerate(TITLES):
            e, b = 0x46000200 + 0x40 * i, t.encode()
            m.put(vec + 4 * i, ">I", e)
            m.put(e + 28, ">II", len(b), 31 if len(b) > 15 else 15)
            if len(b) > 15:
                m.put(e + 12, ">I", 0x46001000 + 0x40 * i)
                m.put(0x46001000 + 0x40 * i, ">%ds" % len(b), b)
            else:
                m.put(e + 12, ">%ds" % len(b), b)
        self.mem = mem

    def press(self, b):
        g = lambda o: self.mem.s32(self.data + o)   # noqa: E731
        p = lambda o, v: self.m.put(self.data + o, ">i", v)   # noqa: E731
        part = g(248)
        off = {0: 252, 1: 256, 2: 260}[part]
        c, n = g(off), self.ends[off] + 1
        if part == 0 and self.own and b in "UD":   # (OpenHoD's rows: 0 1 2 3 7 8 4 5 6)
            order = [0, 1, 2, 3] + self.own + ([4] if self.cleared else []) + [5, 6]
            return p(off, order[(order.index(c) + (1 if b == "D" else -1)) % len(order)])
        if b in "UD":
            c = (c + (1 if b == "D" else -1)) % n
            if part == 0 and c == 4 and not self.cleared:
                c = 5 if b == "D" else 3
            p(off, c)
        elif b == "A" and part < 2 and (part == 1 or c == 4):
            p(248, part + 1)
        elif b == "B" and part:
            p(248, part - 1)

    def sleep(self, s):
        self.t += s

    def now(self):
        self.t += 0.01
        return self.t


def main():
    s = Sim()
    d = hm.Driver(s.mem, s.press, sleep=s.sleep, now=s.now, log=lambda *_: None, learned={})
    u = hm.screen(s.mem, {})
    assert u["type"] == 21 and u["sub"] == "options" and u["row"] == "volume 1" and len(u["rows"]) == 9, u
    ok, why = d.select(row=4)
    u = hm.screen(s.mem, {})
    assert ok and u["sub"] == "chapters" and u["rows"] == ["ch1 stage", "ch1 boss"], (why, u)
    ok, why = d.select(row=0)
    u = hm.screen(s.mem, {})
    assert ok and u["sub"] == "tracks" and u["rows"] == TITLES and u["cursor"] == 0, (why, u)
    ok, why = d.move_to(0)
    assert ok, why
    s.press("U")
    assert hm.screen(s.mem, {})["row"] == TITLES[-1], "Up on the first track goes to the last"
    ok, why = d.move_to(2)
    assert ok and hm.screen(s.mem, {})["row"] == TITLES[2], why
    s = Sim(cleared=False)
    d = hm.Driver(s.mem, s.press, sleep=s.sleep, now=s.now, log=lambda *_: None, learned={})
    ok, why = d.select(row=4)
    assert not ok and why == hm.SKIPPED % 4, ("no cleared chapter: the game jumps over the row", why)
    names = {7: "output device", 8: "character voices"}
    # the original game; a build before Character voices; one with it; Android, which has no output device
    for own in ((), (7,), (7, 8), (8,)):
        for cleared in (True, False):
            s = Sim(cleared=cleared, own=own)
            d = hm.Driver(s.mem, s.press, sleep=s.sleep, now=s.now, log=lambda *_: None, learned={})
            there = [0, 1, 2, 3] + list(own) + ([4] if cleared else []) + [5, 6]
            for a in there:           # (from every row to every row, the short way: no going back and forth)
                for b in there:
                    ok, why = d.move_to(a)
                    assert ok, (own, cleared, a, why)
                    d.presses = 0
                    ok, why = d.move_to(b)
                    u = hm.screen(s.mem, {})
                    assert ok and u["cursor"] == b and d.presses == abs(there.index(a) - there.index(b)), (own, cleared, a, b, d.presses, why)
                    assert u["row"] == names.get(b, so.SOUND_OPTIONS[b] if b < 7 else None), u
                for b in {4, 7, 8} - set(there):
                    ok, why = d.move_to(a)
                    assert ok, (own, cleared, a, why)
                    ok, why = d.select(row=b)
                    assert not ok and why == hm.SKIPPED % b, ("a row the game doesn't have", own, cleared, a, b, why)
    print("test_hs_sound_page: all passed")


if __name__ == "__main__":
    main()
