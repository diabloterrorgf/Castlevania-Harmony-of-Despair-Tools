"""The per-frame steps of batch E's group `effects` (gen_fs_e.py; fs_e_effects.cpp says what each was and became): the
shared puff, the potion effect and the pulsing ring. All three are the effect list's updates (vt+0xC), with dt in the
object's field +8."""

_F = 'StepF(ctx.%s, frames);'
_M = 'FactorF(ctx.%s, frames);'

PORTS = {
    # the puff: velocity +168/+172 and its factors +176/+180, five parts with a drift factor each at +144..+160
    'fs_e_effects_puff': ('sub_82497288', [
        (0x82497534, 'fmuls f0,f12,f0', _M % 'f12', 'vx +168 *= +176', 'before'),
        (0x82497540, 'fmuls f13,f11,f13', _M % 'f11', 'vy +172 *= +180', 'before'),
        (0x82497544, 'lfs f0,25140(r30)', _M % 'f0', 'the five drift factors *= 0.8 (f0, for the whole loop)', 'after'),
    ]),
    # the potion effect: timer +100, angles +120/+124 and their steps +128/+132, sizes +136/+140
    'fs_e_effects_potion': ('sub_82238780', [
        (0x822388C0, 'fadds f9,f12,f13', _F % 'f13', 'the first picture\'s turn step +128 += 0.0004', 'before'),
        (0x822388CC, 'fsubs f10,f10,f12', _F % 'f12', 'sizes +136 and (at 822388F8) +140 -= 0.005', 'before'),
        (0x822388E0, 'fsubs f9,f8,f9', _F % 'f9', 'the first picture\'s angle +120 -= +128 (stored already)', 'before'),
        (0x82238904, 'fsubs f10,f10,f9', _F % 'f9', 'the second picture\'s angle +124 -= +132', 'before'),
    ]),
    # the ring: nodes made +84 of +76, their timer +88 and interval +64, pulse length +68 in frames; a node is 16 bytes:
    # base radius +0, radius +4, frame counter +8, done +12
    'fs_e_effects_ring': ('sub_825487B0', [
        (0x82548854, 'fcmpu cr6,f0,f13', 'NodeInterval(ctx.f13, frames);', 'one node a frame at most', 'before'),
        (0x82548864, 'stw r11,84(r31)', 'MoreNodes(ctx, base, frames);', 'the nodes this call owes', 'before'),
        (0x825488C4, 'lfs f29,0(r29)', _F % 'f29', 'a node\'s frame counter += 1 (f29, for the whole loop)', 'after'),
        (0x82548994, 'fcmpu cr6,f13,f0', 'over = PulseEnd(ctx.f13, ctx.f0);',
         'the counter reaches the pulse length (== in the game)', 'before'),
        (0x8254899C, 'stfs f31,8(r30)', 'NextPulse(ctx, base, over);', 'a looping pulse keeps what is over', 'after'),
    ]),
}
