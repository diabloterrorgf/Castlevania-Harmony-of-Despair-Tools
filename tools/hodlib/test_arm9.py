"""The DS's processor and memory (hodlib/arm9.py): each instruction written out by hand, results by the ARMv5TE manual. No game."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import arm7, arm9  # noqa: E402

AT, BX_LR = 0x02001000, 0xE12FFF1E
MAX, MIN = 0x7FFFFFFF, 0x80000000


def run(words, args=(), thumb=False, more=None):
    cpu = arm9.ARM9()
    for k, w in enumerate(words):
        (cpu.mem.w16h if thumb else cpu.mem.w32h)(AT + (2 if thumb else 4) * k, w)
    for at, v in (more or {}).items():
        cpu.mem.w32h(at, v)
    res = cpu.run_call(AT | thumb, args, max_steps=1000, sp=0x027E3F00)
    return cpu, res


def r0(word, *args):
    return run([word, BX_LR], args)[1].r0


class Instructions(unittest.TestCase):
    def test_clz(self):
        for v, n in ((0, 32), (1, 31), (MIN, 0), (0xFFFF, 16)):
            self.assertEqual(r0(0xE16F0F10, v), n)                           # clz r0, r0

    def test_short_multiplications(self):
        lo, hi = 0xFFFE0003, 0x0005FFFC                                      # (-2, 3) and (5, -4) as upper, lower half
        for w, want in ((0xE1600180, 3 * -4), (0xE16001A0, -2 * -4), (0xE16001C0, 3 * 5), (0xE16001E0, -2 * 5)):
            self.assertEqual(r0(w, lo, hi), want & arm7.M32, hex(w))         # smulbb, smultb, smulbt, smultt r0, r0, r1
        self.assertEqual(r0(0xE1002180, lo, hi, 100), 88)                    # smlabb r0, r0, r1, r2
        self.assertEqual(r0(0xE12001A0, 0x00030000, 2), 6)                   # smulwb r0, r0, r1
        self.assertEqual(r0(0xE1202180, 0xFFFD0000, 2, 10), 4)               # smlawb r0, r0, r1, r2
        cpu, res = run([0xE1410382, BX_LR], (5, 0, 0xFFFF, 2))               # smlalbb r0, r1, r2, r3
        self.assertEqual((res.r0, res.r1), (3, 0))

    def test_saturating(self):
        self.assertEqual(r0(0xE1010050, MAX, 1), MAX)                        # qadd r0, r0, r1
        self.assertEqual(r0(0xE1210050, MIN, 1), MIN)                        # qsub r0, r0, r1
        self.assertEqual(r0(0xE1410050, 5, 3), 11)                           # qdadd r0, r0, r1
        self.assertEqual(r0(0xE1610050, 5, 3), arm7.M32)                     # qdsub r0, r0, r1

    def test_two_registers(self):
        data = 0x02002000
        cpu, res = run([0xE1C200D0, 0xE1C200F8, BX_LR], (0, 0, data), more={data: 11, data + 4: 22})    # ldrd r0, [r2]; strd r0, [r2, #8]
        self.assertEqual((res.r0, res.r1, cpu.mem.u32(data + 8), cpu.mem.u32(data + 12)), (11, 22, 11, 22))
        cpu, res = run([0xE0C200D8, 0xE1A00002, BX_LR], (0, 0, data), more={data: 11, data + 4: 22})    # ldrd r0, [r2], #8; mov r0, r2
        self.assertEqual((res.r0, res.r1), (data + 8, 22))

    def test_calls_between_the_states(self):
        """push {lr}; blx r1; pop {pc}: Thumb code called from ARM code and back; and what returns through a load."""
        there = 0x02003000
        thumb = {there: 0x47703001}                                          # adds r0, #1; bx lr
        cpu, res = run([0xE52DE004, 0xE12FFF31, 0xE49DF004], (6, there | 1), more=thumb)
        self.assertEqual((res.reason, res.r0), ("trap", 7))
        off = (there - (AT + 4) - 8) >> 2                                    # blx there
        cpu, res = run([0xE52DE004, 0xFA000000 | off, 0xE8BD8000], (6,), more=thumb)
        self.assertEqual((res.reason, res.r0), ("trap", 7))
        self.assertEqual(run([0xE59F0000, 0xE59FF000, 0, there | 1], (), more=dict(thumb))[1].r0, 1, "ldr pc goes on in Thumb code")

    def test_thumb_calls_arm(self):
        there = 0x02003000
        arm = {there: 0xE2800005, there + 4: BX_LR}                          # add r0, r0, #5; bx lr
        cpu, res = run([0xB500, 0x4788, 0xBD00], (1, there), True, arm)      # push {lr}; blx r1; pop {pc}
        self.assertEqual(res.r0, 6)
        off = (there - ((AT + 2 + 4) & ~3)) >> 1
        cpu, res = run([0xB500, 0xF000 | off >> 11, 0xE800 | off & 0x7FE, 0xBD00], (1,), True, arm)
        self.assertEqual(res.r0, 6)

    def test_a_jump_table(self):
        """cmp r0, #1; ldrls pc, [pc, r0, lsl #2]: out of it, the next instruction runs."""
        words = [0xE3500001, 0x979FF100, 0xEA000001, AT + 0x14, AT + 0x1C, 0xE3A00007, BX_LR, 0xE3A00008, BX_LR]
        self.assertEqual([r0(0xE1A00000)] + [run(words, (n,))[1].r0 for n in (0, 1)], [0, 7, 8])
        self.assertEqual(run([0xE3500001, 0x979FF100, 0xE3A00063, BX_LR], (5,))[1].r0, 0x63)

    def test_what_does_nothing(self):
        self.assertEqual(run([0xF5D1F000, 0xEE070F9A, 0xE3A00003, BX_LR])[1].r0, 3)      # pld; mcr (cache); mov r0, #3
        with self.assertRaises(arm7.CpuException):
            run([0xE7F000F0, BX_LR])


class Hardware(unittest.TestCase):
    def sums(self, mode, n, d):
        m = arm9.DSMemory()
        m.w16(0x04000280, mode)
        for at, v in ((0x04000290, n), (0x04000298, d)):
            m.w32(at, v & arm7.M32)
            m.w32(at + 4, v >> 32 & arm7.M32)
        return [arm9._signed(m.r32(at) | m.r32(at + 4) << 32, 64) for at in (0x040002A0, 0x040002A8)]

    def test_divider(self):
        for mode, n, d in ((0, 100, 7), (0, -100, 7), (1, -(1 << 40), 1000), (2, 1 << 50, -(1 << 35)), (1, 5, -3)):
            q = abs(n) // abs(d) * (1 if (n < 0) == (d < 0) else -1)
            self.assertEqual(self.sums(mode, n, d), [q, n - q * d], (mode, n, d))
        self.assertEqual(self.sums(1, 9, 0), [-1, 9])

    def test_square_root(self):
        m = arm9.DSMemory()
        m.w16(0x040002B0, 1)
        m.w32(0x040002BC, 0x10)
        self.assertEqual(m.r32(0x040002B4), 1 << 18)

    def test_memory(self):
        m = arm9.DSMemory()
        m.w32(0x02000010, 0x11223344)
        self.assertEqual((m.r32(0x02400010), m.r8(0x02000011), m.r16(0x02000012)), (0x11223344, 0x33, 0x1122), "main memory is mirrored")
        m.w32(0x027FFF00, 5)
        self.assertEqual((m.r32(0x027FFF00), m.r32(0x023FFF00)), (5, 0))
        for a in (0x08000000, 0x04100000, 0x0A000000):
            self.assertRaises(arm7.CpuException, m.r32, a)

    def test_code_that_changes(self):
        """Another overlay in the same place: the old instructions are forgotten."""
        cpu, res = run([0xE3A00001, BX_LR])
        cpu.mem.w32h(AT, 0xE3A00002)
        self.assertEqual((res.r0, cpu.run_call(AT, sp=0x027E3F00).r0), (1, 2))


if __name__ == "__main__":
    unittest.main()
