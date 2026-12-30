"""arm9_blocks.py against the plain loop: random code, run both ways, must leave the same registers, flags, memory, steps and faults.

  python -m unittest hodlib.test_arm9_blocks            (HOD_FUZZ=n: n pieces of code instead of 1500; HOD_SEED: others)"""
import os
import random
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import arm7, arm9, arm9_blocks  # noqa: E402

CODE, DATA, STACK, STOP = 0x02010000, 0x02020000, 0x027E3000, 0x01FFFFF0


class Plain(arm9.ARM9):
    """The processor without blocks."""
    run = arm7.ARM7.run


def word(rnd, k, n):
    """One instruction at place k of n: mostly those compilers write, any registers but the ones that lead to data (r8, r9, sp) as goals."""
    c = 14 if rnd.random() < .65 else rnd.randrange(14)
    free = [0, 1, 2, 3, 4, 5, 6, 7, 10, 11, 12]
    d, a, m, s = (rnd.choice(free) for _ in range(4))
    what = rnd.random()
    if what < .45:                                     # data processing
        op, S = rnd.randrange(16), rnd.randrange(2)
        S = 1 if 8 <= op <= 11 else S
        a = rnd.choice(free + [15]) if rnd.random() < .1 else a
        kind = rnd.randrange(3)
        low = 1 << 25 | rnd.randrange(16) << 8 | rnd.randrange(256) if kind == 0 else rnd.randrange(32) << 7 | rnd.randrange(4) << 5 | m if kind == 1 else s << 8 | rnd.randrange(4) << 5 | 0x10 | m
        return c << 28 | op << 21 | S << 20 | a << 16 | d << 12 | low
    if what < .65:                                     # one value, from r8, r9 or sp
        base, up = rnd.choice((8, 9, 13)), rnd.randrange(2)
        P, W = rnd.choice(((1, 0), (1, 0), (1, 1), (0, 0)))
        head = c << 28 | P << 24 | up << 23 | W << 21 | rnd.randrange(2) << 20 | base << 16 | d << 12
        if rnd.random() < .6:
            return head | 1 << 26 | rnd.randrange(2) << 22 | rnd.randrange(64)
        kind = rnd.choice((1, 2, 3)) if head >> 20 & 1 else 1
        return head | 1 << 22 | rnd.randrange(3) << 8 | rnd.randrange(16) | 0x90 | kind << 5
    if what < .68:                                     # from the code itself, or from anywhere (it may fault)
        return c << 28 | 0x059F0000 | d << 12 | 4 * rnd.randrange(8) if rnd.random() < .7 else c << 28 | 0x05900000 | a << 16 | d << 12
    if what < .76:                                     # several
        base, load = rnd.choice((8, 9, 13, 13)), rnd.randrange(2)
        return c << 28 | 4 << 25 | rnd.randrange(4) << 23 | rnd.randrange(2) << 21 | load << 20 | base << 16 | sum(1 << r for r in rnd.sample(free, rnd.randint(1, 5)))
    if what < .84:                                     # products
        kind = rnd.choice((0, 1, 4, 5, 6, 7))
        x = rnd.choice([r for r in free if r != d])
        return c << 28 | kind << 21 | rnd.randrange(2) << 20 | d << 16 | x << 12 | s << 8 | 0x90 | m
    if what < .87:                                     # CLZ, SMULxy, SMLAxy, the others beside them
        return c << 28 | (0x016F0F10 | d << 12 | m if rnd.random() < .4 else 0x01000080 | rnd.randrange(4) << 21 | d << 16 | a << 12 | s << 8 | rnd.randrange(4) << 5 | m)
    if what < .97:                                     # a jump inside the code, forward or back
        return c << 28 | (0xB if rnd.random() < .2 else 0xA) << 24 | (rnd.randrange(n) - k - 2) & 0xFFFFFF
    if rnd.random() < .3:                              # the system coprocessor, now and then another one or an SWI (both fault)
        return c << 28 | 0x0E000F10 | rnd.randrange(8) << 21 | rnd.randrange(2) << 20 | a << 16 | d << 12 | rnd.randrange(8) << 5 | m if rnd.random() < .8 else c << 28 | rnd.choice((0x0EF00000, 0x0F1000F0, 0x0C100000)) | d << 12 | m
    return rnd.choice((c << 28 | 0x012FFF1E, 0xF5D8F000, c << 28 | 0x010F0000 | d << 12, 0xE1A00000 | d << 12 | m))


class Blocks(unittest.TestCase):
    def setUp(self):
        self.hot, arm9_blocks.HOT = arm9_blocks.HOT, 1
        arm9_blocks.TEMPLATES.clear()

    def tearDown(self):
        arm9_blocks.HOT = self.hot
        arm9_blocks.TEMPLATES.clear()

    def once(self, kind, words, regs, data, steps, hook):
        cpu = kind(arm9.DSMemory())
        cpu.mem.load(CODE, struct.pack("<%dI" % len(words), *words))
        cpu.mem.load(DATA - 0x800, data)
        cpu.mem.load(STACK - 0x800, data)
        log = []
        if hook is not None:
            cpu.add_pc_hook(CODE + 4 * hook, lambda c: log.append((c.regs[:], [int(x) for x in c.flags])))
        cpu.add_stop(STOP)
        cpu.regs[:] = regs
        cpu.pc = CODE
        try:
            end = tuple(cpu.run(steps, "return"))
        except arm7.CpuError as ex:
            end = type(ex).__name__, str(ex), getattr(ex, "pc", None)
        return end, cpu.regs[:], [int(x) for x in cpu.flags], cpu.steps, cpu.pc, log, bytes(cpu.mem.main), bytes(cpu.mem.high)

    def test_random_code(self):
        rnd, many, ran = random.Random(int(os.environ.get("HOD_SEED", 5))), int(os.environ.get("HOD_FUZZ", 1500)), 0
        for t in range(many):
            n = rnd.randint(3, 40)
            words = [word(rnd, k, n) for k in range(n)] + [0xE12FFF1E]
            edge = (0, 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 31, 32, 33)
            regs = [rnd.choice(edge) if rnd.random() < .4 else rnd.getrandbits(32) for _ in range(16)]
            regs[8], regs[9], regs[13], regs[14], regs[15] = DATA, DATA + rnd.randrange(8), STACK, STOP, CODE
            args = words, regs, rnd.randbytes(0x1000), rnd.choice((500, 500, 97, 130)), rnd.choice((None, None, rnd.randrange(n)))
            arm9_blocks.TEMPLATES.clear()              # (another piece of code at the same place, and other jumps that are taken often)
            arm9_blocks.COUNTS.clear()
            arm9_blocks.COUNTS.update((CODE + 4 * k, rnd.choice((0, 0, 5))) for k in range(n))
            a, b = self.once(Plain, *args), self.once(arm9.ARM9, *args)
            ran += bool(arm9_blocks.TEMPLATES)
            self.assertEqual(a[:6], b[:6], "piece %d: %s" % (t, " ".join("%08X" % w for w in words)))
            self.assertTrue(a[6:] == b[6:], "piece %d: memory" % t)
        self.assertGreater(ran, many * .9)

    def test_new_code_in_the_same_place(self):
        cpu = arm9.ARM9(arm9.DSMemory())
        for k in (1, 2):
            cpu.mem.load(CODE, struct.pack("<2I", 0xE3A00000 | k, 0xE12FFF1E))
            self.assertEqual(cpu.run_call(CODE).r0, k)
        cpu.add_pc_hook(CODE + 4, lambda c: c.return_from_call(9))
        self.assertEqual(cpu.run_call(CODE).r0, 9)

    def test_the_same_code_in_two_places(self):
        cpu, other = arm9.ARM9(arm9.DSMemory()), CODE + 0x100
        for at in (CODE, other):
            cpu.mem.load(at, struct.pack("<3I", 0xE1A00000, 0xE3A00001, 0xE12FFF1E))
            self.assertEqual(cpu.run_call(at).r0, 1)
        cpu.mem.w32(CODE + 4, 0xE3A00002)              # (a word in the middle of the first block)
        self.assertEqual((cpu.run_call(CODE).r0, cpu.run_call(other).r0), (2, 1))
        again = arm9.ARM9(arm9.DSMemory())             # (another processor, other code there: the blocks both have are shared)
        again.mem.load(CODE, struct.pack("<3I", 0xE1A00000, 0xE3A00007, 0xE12FFF1E))
        self.assertEqual((again.run_call(CODE).r0, cpu.run_call(CODE).r0), (7, 2))

    def test_a_block_that_writes_over_itself_is_refused(self):
        cpu = arm9.ARM9(arm9.DSMemory())
        cpu.mem.load(CODE, struct.pack("<3I", 0xE5801008, 0xE3A02001, 0xE12FFF1E))         # str r1, [r0, #8]
        with self.assertRaises(arm7.CpuError):
            cpu.run_call(CODE, (CODE, 0))


if __name__ == "__main__":
    unittest.main()
