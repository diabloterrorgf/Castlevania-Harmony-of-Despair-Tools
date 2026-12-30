"""The per-frame steps of batch E's group `parts` (gen_fs_e.py; fs_e_parts.cpp says what each was and became): the
Ectoplasm's floating blobs, the pieces of the skill object p_es06 and the floating props of the sluice water."""

_F = 'StepF(ctx.%s, frames);'

PORTS = {
    # the Ectoplasm's five blobs: f1 = dt (r1+716); r30 the enemy, r31 = blob + 20 of the 36-byte blobs at +0xF4C4:
    # position -20/-16, velocity -12/-8, clock 0 (60 FPS frames), fade +4, blink counter +8, state byte +12
    'fs_e_parts_blobs': ('sub_822D18F8', [
        (0x822D1C9C, 'stfs f13,300(r1)', 'BlobStepX(ctx, base, frames);',
         'x += vx (a random walk while it dies: a new vx each call)', 'before'),
        (0x822D1CD8, 'stfs f12,332(r1)', _F % 'f12', 'y += vy', 'before'),
        (0x822D1D58, 'stfs f11,0(r31)', 'blink = BlinkSteps(ctx, frames);',
         'the frame numbers the clock passes: at most one blink a call', 'before'),
        (0x822D1E0C, 'addi r11,r11,1', 'ctx.r11.s64 += blink - 1;', 'the blink counter += 1 (odd: hidden)', 'before'),
    ]),
    # one piece of p_es06: f1 = dt (f30); r31 = the piece: alpha +8, timer +16, state +28
    'fs_e_parts_es06': ('sub_8249CC70', [
        (0x8249CD14, 'fsubs f0,f13,f0', _F % 'f0', 'state 4: alpha -= 0.1 down to 0', 'before'),
        (0x8249CE04, 'fsubs f0,f13,f0', _F % 'f0', 'state 2: alpha -= 0.1 down to 0', 'before'),
        (0x8249CE54, 'fadds f13,f13,f0', _F % 'f0', 'state 1: alpha += 0.1 up to 1', 'before'),
    ]),
    # one floating prop of sluiceWater: f1 = dt (f31); state +8, timer +12, x +24, angle +80, drift +88, sink step +92,
    # sink depth +96
    'fs_e_parts_drift': ('sub_823B6A50', [
        (0x823B6AC4, 'fcmpu cr6,f13,f12', _F % 'f12',
         'state 6: sink depth -= 0.15, 0 below one step (f12, here and at 823B6ACC)', 'before'),
        (0x823B6B78, 'fsubs f13,f13,f12', _F % 'f12', 'state 6, upright (from the right): sink depth -= 0.3', 'before'),
        (0x823B6B94, 'fsubs f0,f13,f0', _F % 'f0', 'state 6: x -= drift', 'before'),
        (0x823B6BF8, 'fsubs f13,f13,f12', _F % 'f12', 'state 6, upright (from the left): sink depth -= 0.3', 'before'),
        (0x823B6C14, 'fadds f0,f0,f13', _F % 'f0', 'state 6: x += drift', 'before'),
        (0x823B6C74, 'fadds f12,f10,f12', _F % 'f10', 'state 5: sink depth += sink step', 'before'),
    ]),
}
