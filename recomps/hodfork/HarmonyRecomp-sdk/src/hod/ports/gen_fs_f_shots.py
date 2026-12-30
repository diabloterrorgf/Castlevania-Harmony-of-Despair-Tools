"""Write the fixed-step copy-ports of batch F's shots and of the shots' shared move (fs_f_mg14bottle, fs_f_sniperarrow,
fs_f_harpyshot, fs_f_objmove; framestep.h; OPENHOD_GRAPHICS_MENU.md §3.2): each game function's generated body, copied
from the ReXGlue codegen, with one line added at each per-frame step, between the asm comment of the instruction that
takes the step and its statements (gen_fs_e.py render, which checks the asm there: a codegen change that moves the code
fails the check instead of scaling the wrong register). An added line changes only a register that instruction reads and
that is dead after it. With frames == 1 it changes nothing (src/hod/tests/test_fs_f_*.cpp).

usage:
  gen_fs_f_shots.py write GENDIR [NAME]   writes the .inc files (or NAME's)
  gen_fs_f_shots.py check GENDIR [NAME]   fails when one differs from what GENDIR gives
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_fs_e  # noqa: E402
import genfile  # noqa: E402

_F = 'StepF(ctx.%s, frames);'

# name -> (function, [(address, the asm there, the added line, what it is, 'before' its statements)])
PORTS = {
    # vt+0x68, f1 = dt; r31 = the bottle: state +388, timer +360, angle +364, spin +368, hits +376, alpha +384
    'fs_f_mg14bottle': ('sub_82577E10', [
        (0x82577E6C, 'fadds f0,f1,f0', 't_old = static_cast<float>(ctx.f0.f64);',
         'keeps the timer +360 as the last call left it (a local of Run; changes nothing)', 'before'),
        (0x82577E74, 'fadds f1,f12,f13', _F % 'f12', 'state 1: the angle +364 += +368 (f12, dead after)', 'before'),
        (0x82577ED0, 'addi r10,r11,-2', 'FadeStep(ctx, base, t_old, frames);',
         'state 1 after a bounce: the alpha +384 (an int) -= 2 -> the 1/120 s the timer crossed (r11, dead after)',
         'before'),
    ]),
    # vt+0x68, f1 = dt (kept in f31); r31 = the arrow: state +356, timer +380 (+= dt at the end), angle +388, spin +392,
    # hits +400, fade +404
    'fs_f_sniperarrow': ('sub_82497F68', [
        (0x824981D0, 'fadds f0,f13,f0', _F % 'f13', 'state 3: the angle +388 += +392 (f13, dead after)', 'before'),
        (0x824981DC, 'subf r10,r10,r11', 'FadeStep(ctx, base, ctx.r10, frames);',
         'state 3: the fade +404 (an int) -= int(dt * -480) -> the 1/480 s the timer crosses (r10, the destination)',
         'before'),
        (0x8249839C, 'fadds f0,f13,f0', _F % 'f13', 'state 2: the angle +388 += +392 (f13, dead after)', 'before'),
        (0x82498518, 'subf r10,r11,r10', 'FadeStep(ctx, base, ctx.r11, frames);',
         'state 2 after a hit: the fade as in state 3 (r11, dead after)', 'before'),
    ]),
    # vt+0x68, f1 = dt (kept in f30); r31 = the shot: state +356, timer +380 (+= dt at the end), angle +384, spin +388,
    # fade +396 (a float), hits +404
    'fs_f_harpyshot': ('sub_824D7A60', [
        (0x824D7C70, 'fadds f0,f13,f0', _F % 'f13', 'state 1: the angle +384 += +388 (f13, dead after)', 'before'),
        (0x824D7D9C, 'fadds f0,f0,f13', 'FadeStep(ctx, base, frames);',
         'state 1 after a hit: the fade +396 += float(int(dt * 480)) -> the 1/480 s the timer crosses (f0, the '
         'destination)', 'before'),
    ]),
    # called by the shared move 824823A0 with f1 = dt for an object with +180 set; f31 = its y displacement so far
    'fs_f_objmove': ('sub_82484EB0', [
        (0x824856F8, 'fmadds f31,f13,f0,f31', _F % 'f0',
         'in the air with +262 set: y += 4.9 * (+264)^2 (4.9 in f0, dead after)', 'before'),
    ]),
}


def main(argv):
    if len(argv) not in (2, 3) or argv[0] not in ('write', 'check') or (len(argv) == 3 and argv[2] not in PORTS):
        print(__doc__)
        return 2
    bad = 0
    for name in argv[2:] or sorted(PORTS):
        path = os.path.join(HERE, name + '.inc')
        text = gen_fs_e.render(argv[1], name, *PORTS[name]).replace('gen_fs_e.py', 'gen_fs_f_shots.py', 1)
        if argv[0] == 'write':
            genfile.write_text(path, text)
            print('gen_fs_f_shots: wrote %s' % path)
            continue
        have = open(path, encoding='utf8').read() if os.path.exists(path) else None
        if have != text:
            print('gen_fs_f_shots: %s.inc differs from %s: rerun write' % (name, argv[1]))
            bad += 1
    if argv[0] == 'check':
        print('gen_fs_f_shots: check %s' % ('FAILED' if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
