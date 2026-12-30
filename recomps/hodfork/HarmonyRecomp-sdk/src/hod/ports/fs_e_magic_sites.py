"""The per-frame steps of batch E's group `magic` (gen_fs_e.py; fs_e_magic.cpp says what each was and became): the
ice needle p_mg06, the effect p_rbc08 and Hellfire's shot p_ub11. All three are vt+0x68 updates."""

_F = 'StepF(ctx.%s, frames);'

PORTS = {
    # p_mg06: f1 = dt (kept in f29); state +376, timer +380, velocity +68/+72, sprite angle +392 (degrees) and its
    # step +396 (+-20)
    'fs_e_magic_mg06': ('sub_824D0388', [
        (0x824D052C, 'fadds f0,f13,f0', _F % 'f13', 'state 3: the spin +392 += +396 (+-20 degrees)', 'before'),
        (0x824D05C0, 'lfs f0,128(r1)', _F % 'f0', 'state 3: gravity, vy += 9.8', 'after'),
        (0x824D064C, 'bne 0x824d065c', 'TrailGate(ctx, base, frames);',
         'state 2: the trail puff when int(t * 60) % (rand + 5) == 0', 'before'),
        (0x824D0834, 'bne 0x824d0844', 'TrailGate(ctx, base, frames);', 'state 1: the same trail puff', 'before'),
    ]),
    # p_rbc08: f1 = dt, never read by the game; state +644, size +652, fade +668, ring frame +676 and its step +680
    'fs_e_magic_rbc08': ('sub_824E96A0', [
        (0x824E9874, 'fmuls f0,f11,f0', 'FactorF(ctx.f0, frames);', 'state 2: size x1.02', 'before'),
        (0x824E98F4, 'fadds f0,f0,f13', _F % 'f13', 'state 2: fade += 20', 'before'),
        (0x824EA3D8, 'fadds f0,f0,f13', _F % 'f13', 'state 1: ring frame +676 += +680 (0.5)', 'before'),
        (0x824EA480, 'fmuls f0,f0,f13', 'FactorF(ctx.f13, frames);', 'state 1: size x1.02 up to 65', 'before'),
    ]),
    # p_ub11: f1 = dt (kept in f30); state +372, timer +380, speed +388 and its step +392 (10), fade +396, scale +400
    'fs_e_magic_ub11': ('sub_824D8880', [
        (0x824D8B48, 'fadds f0,f0,f13', _F % 'f13', 'state 1: scale += 0.1 up to 1', 'before'),
        (0x824D8C7C, 'fadds f0,f0,f10', _F % 'f0', 'state 1: speed +388 += +392 (10) up to 300', 'before'),
        (0x824D9040, 'bne 0x824d90d8', 'FeatherGate(ctx, base, frames);',
         'state 1: the afterimage when int(t * 100) % 2 == 0', 'before'),
        (0x824D917C, 'fadds f13,f12,f13', _F % 'f13', 'state 1: fade += 32 after 1.5 s', 'before'),
    ]),
}
