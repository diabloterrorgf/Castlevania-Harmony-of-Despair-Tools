"""Write the fixed-step copy-port of the Harpy's feather (fs_d_feather.cpp; framestep.h): the generated body of
sub_824D70C8 with one line added at each per-frame step. gen_fs_d_trollhit.py has the method and the shared code.

usage:
  gen_fs_d_feather.py write GENDIR   writes fs_d_feather.inc
  gen_fs_d_feather.py check GENDIR   fails when it differs from what GENDIR gives
"""
import sys

import gen_fs_d_trollhit as copyport

NS = '::hod::fs_d_feather::'
# [(address, the asm there, the added line, what it is)]
SITES = [
    (0x824D7144, 'fadds f0,f0,f13', NS + 'StepF(ctx.f13, frames);',
     'state 2: the fade-in +400 += 0.1 up to 1 (f13, dead after)'),
    (0x824D7244, 'fadds f0,f0,f12', NS + 'FadeF(ctx.f0, frames);',
     'state 2, ending: the fade-out +396 += int(dt * 960) (f0, the destination)'),
]

if __name__ == '__main__':
    sys.exit(copyport.main(sys.argv[1:], __doc__, 'fs_d_feather', 'sub_824D70C8', SITES))
