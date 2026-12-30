"""Write the fixed-step copy-port of a dead Dead Warrior's flying part (fs_d_dwpart.cpp; framestep.h): the generated body of
sub_82324570 with one line added at each per-frame step. gen_fs_d_trollhit.py has the method and the shared code.

usage:
  gen_fs_d_dwpart.py write GENDIR   writes fs_d_dwpart.inc
  gen_fs_d_dwpart.py check GENDIR   fails when it differs from what GENDIR gives
"""
import sys

import gen_fs_d_trollhit as copyport

NS = '::hod::fs_d_dwpart::'
# [(address, the asm there, the added line, what it is)]
SITES = [
    (0x8232496C, 'fadds f0,f12,f0', NS + 'StepF(ctx.f0, frames);',
     'state 1: gravity, the vertical speed +24 += 5 (f0, the destination)'),
]

if __name__ == '__main__':
    sys.exit(copyport.main(sys.argv[1:], __doc__, 'fs_d_dwpart', 'sub_82324570', SITES))
