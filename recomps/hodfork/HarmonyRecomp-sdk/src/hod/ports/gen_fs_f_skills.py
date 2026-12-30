"""Write the fixed-step copy-ports of batch F's skills and pieces (fs_f_*.cpp of PORTS below; framestep.h;
OPENHOD_GRAPHICS_MENU.md §3.2): each game function's generated body, copied from the ReXGlue codegen, with one line added
at each per-frame step (gen_fs_e.py render, which checks the asm there: a codegen change that moves the code fails the
check instead of scaling the wrong register). An added line changes only a register that instruction reads and that is
dead after it (or, where the note says so, its result). With frames == 1 it changes nothing
(src/hod/tests/test_fs_f_*.cpp).

usage:
  gen_fs_f_skills.py write GENDIR [NAME]   writes the .inc files (or NAME's)
  gen_fs_f_skills.py check GENDIR [NAME]   fails when one differs from what GENDIR gives
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_fs_e  # noqa: E402
import genfile  # noqa: E402

_F = 'StepF(ctx.%s, frames);'

# name -> (function, [(address, the asm there, the added line, what it is, 'before' or 'after' its statements)])
PORTS = {
    # vt+0x14, f1 = dt (kept in f31); r30 = the piece: +264 += dt, vy (+72) += 9.8 * +264
    'fs_f_skill41': ('sub_8255B7E8', [
        (0x8255B934, 'vaddfp128 v63,v62,v63', '::hod::fs_objgravity::StepV(ctx.v62, frames);',
         'vy += +264 * 9.8 (in v62, dead after)', 'before'),
    ]),
    # vt+0x6C, f1 = dt; r31 = Menace
    'fs_f_menaceroll': ('sub_8229EBA8', [
        (0x8229ED70, 'bl 0x825c08c8', 'RollRange(ctx.r4, frames);',
         'the 1-in-1000 roll for a bomb: its range (r4, the call\'s argument)', 'before'),
        (0x8229ED74, 'cmpwi r3,0', 'RollHit(ctx.r3, frames);',
         'its answer: 0 when it hits, as the game\'s own roll (r3)', 'before'),
    ]),
    # vt+0x68, f1 = dt (kept in f27); r31 = the beam: state +1092, its timer +1156 += dt, length +1192 toward +1188,
    # thickness +1196, alpha +1139
    'fs_f_ram0b': ('sub_8250C730', [
        (0x8250CF4C, 'fmadds f13,f13,f0,f12', _F % 'f13',
         'the length +1192 += 0.05 * its goal (the goal in f13, the destination; f0 = 0.05 is read again)', 'before'),
        (0x8250CF64, 'fmadds f0,f13,f13,f0', 'FadeIn(ctx, frames);',
         'the thickness +1196 += t^2 (t = +1156 in f13, dead after)', 'before'),
        (0x8250D140, 'fnmsubs f0,f27,f0,f13', 'FadeOut(ctx, base, frames);',
         'the end: the alpha +1139 (a byte, in f13) -= 800 * dt, cut to a whole number (f0, the destination)', 'after'),
    ]),
    # vt+0x68, f1 = dt (kept in f30); r31 = the shot: state +676, step +680, timer +684, fade +712 (an int), the fades of
    # its two trail pictures +376 and +408
    'fs_f_alioshot': ('sub_824EAC98', [
        (0x824EAE68, 'fctidz f12,f12', 'HitFade(ctx, base, frames);',
         'after a hit: the fade +712 += 400 * dt, cut to a whole number (f12, dead after)', 'before'),
        (0x824EB05C, 'addi r11,r11,8', 'EndFade(ctx, base, frames);',
         'after 0.5 s: the fade +712 += 8 (r11, the destination)', 'before'),
        (0x824EB104, 'bctrl ', 'trail = TrailFade(ctx, base);',
         'keeps the trail picture\'s fade +376 + 32 * r30 (a local of Run; changes nothing)', 'before'),
        (0x824EB104, 'bctrl ', 'TrailStep(ctx, base, trail, frames);',
         'the call (824EB1B8) made that fade += 8: made 8 * frames', 'after'),
    ]),
    # vt+0x68, f1 = dt (kept in f31); r31 = the ball: state +932, timer +964, the sparks' start count +936, speed +944
    'fs_f_sparks': ('sub_824FD988', [
        (0x824FDA74, 'fmuls f0,f12,f0', 'SlowDown(ctx, base, frames);',
         'going out: the speed +944 *= 30 * dt, half of it a frame (f0, the destination)', 'after'),
        (0x824FDC94, 'bne 0x824fdcc0', 'SoundGate(ctx, frames);',
         'sound 127 on every 10th frame number of the timer +964 (cr0.eq, read here only)', 'before'),
        (0x824FDD4C, 'addi r11,r11,1', 'StartCount(ctx, base, frames);',
         'the count +936 += 1: spark i starts at 4 * i (r11, the destination)', 'before'),
    ]),
    # called by 824FD988 only (r3 = the ball, r4 = which spark); r31 = the spark: fade +12, size +16 += +20
    'fs_f_sparks_one': ('sub_824FDFD0', [
        (0x824FE244, 'fmadds f0,f12,f0,f9', _F % 'f12',
         'the fade += 478.2 * a fixed 1 / 59.94 s (in f12, dead after)', 'before'),
        (0x824FE254, 'fadds f1,f10,f11', _F % 'f10', 'the size += 0.0666 (f10, dead after)', 'before'),
    ]),
    # f1 = dt (kept in f28); r27 = the player's component 7: its six pieces at +56, spin +68, alpha +72 (an int); r31 = a
    # piece: velocity +8 / +12, angle +24, fall timer +28
    'fs_f_bodyparts': ('sub_8246A698', [
        (0x8246A6E8, 'addic. r10,r10,-2', 'AlphaStep(ctx, base, frames);',
         'the alpha +72 -= 2, over under 0 (r10, the destination)', 'before'),
        (0x8246AAA0, 'fadds f13,f13,f12', _F % 'f13', 'the angle += +68 (f13, the destination)', 'before'),
        (0x8246AAC0, 'vaddfp128 v63,v63,v62', '::hod::fs_objgravity::StepV(ctx.v62, frames);',
         'vy += +28 * 9.8 (in v62, dead after)', 'before'),
    ]),
    # vt+0x68, f1 = dt (kept in f29); r31 = the skull: velocity +68 / +72, angle +444, its roll +448
    'fs_f_yorickskull': ('sub_824F7EB8', [
        (0x824F8410, 'fsubs f1,f0,f13', _F % 'f13', 'the angle +444 -= +448 (f13, dead after)', 'before'),
    ]),
}


def main(argv):
    if len(argv) not in (2, 3) or argv[0] not in ('write', 'check') or (len(argv) == 3 and argv[2] not in PORTS):
        print(__doc__)
        return 2
    bad = 0
    for name in argv[2:] or sorted(PORTS):
        path = os.path.join(HERE, name + '.inc')
        text = gen_fs_e.render(argv[1], name, *PORTS[name]).replace('gen_fs_e.py', 'gen_fs_f_skills.py', 1)
        if argv[0] == 'write':
            genfile.write_text(path, text)
            print('gen_fs_f_skills: wrote %s' % path)
            continue
        have = open(path, encoding='utf8').read() if os.path.exists(path) else None
        if have != text:
            print('gen_fs_f_skills: %s.inc differs from %s: rerun write' % (name, argv[1]))
            bad += 1
    if argv[0] == 'check':
        print('gen_fs_f_skills: check %s' % ('FAILED' if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
