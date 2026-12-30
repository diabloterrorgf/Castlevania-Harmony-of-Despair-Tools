"""Write the collision call sites: the [[call_redirect]] list and the copy-ports (T-recomp-fork-collision steps 3-4).

Some of the game's calls of its cell read and probes need another answer than the plain one (collision.h): enemy code
(player-only shapes are air), the ground class (a one-way floor's top row is solid ground). Nothing reads a caller's
return address: each such call calls its own source function, chosen here at build time.

1. harmonyrecomp_hodcollision.toml: the SDK's [[call_redirect]] entries (every direct call of `callee` inside
   `function` compiles to a call of `target`). One per (enemy-code function, probe) in collision_enemy_callers.txt,
   plus the fixed ones below (FIXED). Included by harmonyrecomp_config_tu2.toml; the codegen fails on an entry that
   matches no call.
2. collision_gen.cpp: the copy-ports. A function that calls the cell read at two sites but needs another answer at
   only one of them can't be redirected (a redirect is per function): its generated body is copied here with only the
   lines marked `// openhod:` changed (as src/hod/ports/make_ports.py on the heap-chapters branch). The copy replaces
   the generated function (REX_HOOK_RAW).

collision_enemy_callers.txt is the reviewed list of enemy code. It was seeded (`seed`) from the HoD proxy's rule,
which the game tests covered: a caller in the game's enemy code [0x8223E000, 0x823C0000) (collshapes.h
enemy_caller: the enemy framework, its services for the DLC enemies 8225B080..8225B150, the exe's enemy classes).
`check` fails when a codegen or SDK change adds, drops or moves a caller, so a new caller gets looked at.

usage:
  gen_collision.py seed GENDIR     writes collision_enemy_callers.txt from GENDIR's callers (the proxy's rule)
  gen_collision.py write GENDIR    writes harmonyrecomp_hodcollision.toml and collision_gen.cpp
  gen_collision.py check GENDIR    fails if either differs from what GENDIR gives, or the list from GENDIR's callers
GENDIR: generated/default (a build's codegen; with the redirects in force or not: a redirected call counts as a call
of its probe).
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
LIST = os.path.join(HERE, 'collision_enemy_callers.txt')
TOML = os.path.join(ROOT, 'harmonyrecomp_hodcollision.toml')
GEN = os.path.join(HERE, 'collision_gen.cpp')

# probe -> the enemy-code variant (collision.cpp)
PROBES = {
    'sub_823C31D8': 'HodCellRead_Enemy',
    'sub_823C2D80': 'HodFloorProbe_Enemy',
    'sub_823C29C8': 'HodCeilProbe_Enemy',
    'sub_823C2468': 'HodWallProbeL_Enemy',
    'sub_823C2720': 'HodWallProbeR_Enemy',
}
# (probe, caller) -> a variant of its own, in place of PROBES' (collision.cpp). The variant reads the caller's object
# from the register named here, which the caller must set exactly once, from its first argument: `check` looks.
OWN = {
    ('sub_823C2468', 'sub_82252E88'): ('HodWallProbeL_Standin', 'r22'),
    ('sub_823C2720', 'sub_82252E88'): ('HodWallProbeR_Standin', 'r22'),
}
ENEMY_LO, ENEMY_HI = 0x8223E000, 0x823C0000

# Redirects outside the list: (function, callee, target, why)
FIXED = [
    ('sub_823C2178', 'sub_823C31D8', 'HodCellRead_Enemy',
     'the module objects\' cell callback (DLC enemies, DLC shots, skill shots: a tail call): player-only shapes are '
     'air, as the proxy answered module code'),
    ('sub_8244BB88', 'sub_823C31D8', 'HodCellRead_Hazard',
     'the player\'s hazard check (one cell read, a 2x4 grid): a water + hazard shape\'s body reads as the dry hazard\'s '
     'code there (0x0C -> 0x04), so it hurts in water; every other caller reads water'),
]

# The copy-ports: (function, what it is, [changes], body). A change replaces the line right after its anchor line
# (both whitespace-trimmed), or with op='after' keeps it and adds its new line after it. body None: the copy is the
# game function (REX_HOOK_RAW); else the copy is that C++ function (declared in collision.h), whose game function is
# a hand-written wrapper in collision.cpp. Each call of the copies' own probes passes what the proxy read from the
# caller's registers at that call (collshapes.h kWalkCell, scan_body_top) as an argument: the copy is the caller.
WALK_BODY = 'void hod::collision::WalkCheckBody(PPCContext& ctx, u8* base, u32* openhod_dir)'
PUSH_WHY = ('the push-out scan\'s wall probe: rows above the body\'s top (self r%d + 0x984 and y f31, as the proxy\'s '
            'scan_body_top) don\'t count, so a one-way wall over the body doesn\'t push it')
COPIES = [
    ('sub_82454AA8', 'the ground class (self r3, x f1, y f2, Obj** r6 -> r3 class): what the player stands on', [
        dict(anchor='ctx.lr = 0x82454B24;', line='sub_823C31D8(ctx, base);', new='HodCellRead_Ground(ctx, base);',
             why='the ground answer (a one-way floor\'s top row is solid ground, one-way stairs have support); '
                 'the second cell read (lr 0x82454BB0, the slope test one push lower) keeps the plain answer'),
    ], None),
    ('sub_82456280', 'the player\'s push-out scan to the left (the right wall probe)', [
        dict(anchor='ctx.lr = 0x8245640C;', line='sub_823C2720(ctx, base);',
             new='hod::collision::WallProbePush(ctx, base, false, hod::collision::PushBodyTop(base, ctx.r26.u32, '
                 'ctx.f31.f64));', why=PUSH_WHY % 26),
        dict(anchor='ctx.lr = 0x82456468;', line='sub_823C2720(ctx, base);',
             new='hod::collision::WallProbePush(ctx, base, false, hod::collision::PushBodyTop(base, ctx.r26.u32, '
                 'ctx.f31.f64));', why=PUSH_WHY % 26 + ' (the re-probe)'),
    ], None),
    ('sub_82456668', 'the player\'s push-out scan to the right (the left wall probe)', [
        dict(anchor='ctx.lr = 0x824567F4;', line='sub_823C2468(ctx, base);',
             new='hod::collision::WallProbePush(ctx, base, true, hod::collision::PushBodyTop(base, ctx.r27.u32, '
                 'ctx.f31.f64));', why=PUSH_WHY % 27),
        dict(anchor='ctx.lr = 0x82456850;', line='sub_823C2468(ctx, base);',
             new='hod::collision::WallProbePush(ctx, base, true, hod::collision::PushBodyTop(base, ctx.r27.u32, '
                 'ctx.f31.f64));', why=PUSH_WHY % 27 + ' (the re-probe)'),
    ], None),
    ('sub_82455AD0', 'the player\'s walk check (self r3, x f1, y f2, step f3, side r6 -> r3 1 blocked): its body; '
     'collision.cpp\'s sub_82455AD0 adds the one-way wall rule after it', [
        dict(anchor='ctx.lr = 0x82455BE4;', line='REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);', op='after',
             new='*openhod_dir = ctx.r3.u32;',
             why='the controller\'s answer (vt+648) the walk picks its edge by: the one-way wall rule uses the same'),
        dict(anchor='ctx.lr = 0x82455F74;', line='sub_823C31D8(ctx, base);',
             new='hod::collision::CellReadWalk(ctx, base, ctx.r27.s32);',
             why='the walk answer: a shape\'s fill below its body reads as the fill only for a body reaching it '
                 '(its samples start at the body\'s top row r27)'),
    ], WALK_BODY),
]

FUNC = re.compile(r'^DEFINE_REX_FUNC\((?:__imp__)?(sub_[0-9A-F]{8})\)')
CALL_RE = r'\b([A-Za-z_][A-Za-z0-9_]*)\(ctx, base\)'


def recomp_files(gendir):
    files = sorted(glob.glob(os.path.join(gendir, '*_recomp.*.cpp')))
    if not files:
        raise SystemExit('gen_collision: no *_recomp.*.cpp in %s' % gendir)
    return files


def scan_callers(gendir):
    """{probe: set(caller)}: direct calls of the probe or of its redirect variant, in the exe's generated code."""
    pats = {p: re.compile(r'\b(?:%s)\(ctx, base\)' % '|'.join(
        [p, v] + sorted(t for (q, _), (t, _) in OWN.items() if q == p))) for p, v in PROBES.items()}
    res = {p: set() for p in PROBES}
    for fn in recomp_files(gendir):
        cur = None
        with open(fn, encoding='utf-8', errors='strict') as f:
            for line in f:
                m = FUNC.match(line)
                if m:
                    cur = m.group(1)
                    continue
                if cur is None or '(ctx, base)' not in line:
                    continue
                for p, pat in pats.items():
                    if pat.search(line):
                        res[p].add(cur)
    return res


def enemy(caller):
    return ENEMY_LO <= int(caller[4:], 16) < ENEMY_HI


def seeded(gendir):
    sc = scan_callers(gendir)
    return sorted((p, c) for p, cs in sc.items() for c in cs if enemy(c))


def read_list(excluded=False):
    """The listed pairs (or, with excluded, the pairs looked at and kept out: lines "- <probe> <caller>")."""
    pairs, out = [], []
    with open(LIST, encoding='utf8') as f:
        for n, line in enumerate(f, 1):
            line = line.split('#', 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            dest = pairs
            if parts[0] == '-':
                parts, dest = parts[1:], out
            if len(parts) != 2 or parts[0] not in PROBES or not re.fullmatch(r'sub_[0-9A-F]{8}', parts[1]):
                raise SystemExit('gen_collision: %s:%d: expected "<probe> <caller>" or "- <probe> <caller>"'
                                 % (LIST, n))
            dest.append((parts[0], parts[1]))
    if len(set(pairs + out)) != len(pairs + out):
        raise SystemExit('gen_collision: %s lists a pair twice' % LIST)
    return sorted(out if excluded else pairs)


def render_list(pairs):
    out = ['# The game\'s enemy code that calls the cell read or a probe: each pair gets a [[call_redirect]] to the',
           '# probe\'s enemy variant (src/hod/gen_collision.py; collision.h). Player-only shapes (stairs) are air to them.',
           '# Seeded from the HoD proxy\'s game-tested rule (a caller in [0x8223E000, 0x823C0000): the enemy framework,',
           '# its services for the DLC enemies 8225B080 / 8225B0C8 / 8225B110 / 8225B150 and the exe\'s enemy classes).',
           '# "<probe> <caller>" per line. A caller looked at and found not to be enemy code stays listed as',
           '# "- <probe> <caller>" (# why): it answers as every other caller, and `check` knows it was looked at.']
    for p, c in pairs:
        out.append('%s %s' % (p, c))
    return '\n'.join(out) + '\n'


def render_toml():
    out = ['# Generated by src/hod/gen_collision.py from src/hod/collision_enemy_callers.txt: do not edit.',
           '# The collision redirects (T-recomp-fork-collision): every direct call of `callee` inside `function` calls',
           '# `target`, a source function of src/hod/collision.cpp, instead. Included by harmonyrecomp_config_tu2.toml.',
           '']
    for f, c, t, why in FIXED:
        out.append('# %s' % why)
        out.append('[[call_redirect]]\nfunction = 0x%s\ncallee = 0x%s\ntarget = "%s"\n' % (f[4:], c[4:], t))
    out.append('# The game\'s enemy code (collision_enemy_callers.txt): player-only shapes are air')
    for p, c in sorted(read_list(), key=lambda pc: (pc[1], pc[0])):
        out.append('[[call_redirect]]\nfunction = 0x%s\ncallee = 0x%s\ntarget = "%s"\n' % (
            c[4:], p[4:], OWN[p, c][0] if (p, c) in OWN else PROBES[p]))
    return '\n'.join(out)


def find_bodies(gendir, names):
    want = set(names)
    found = {}
    for f in recomp_files(gendir):
        if not want:
            break
        txt = open(f, encoding='utf8', errors='strict').read()
        for n in list(want):
            m = re.search(r'^DEFINE_REX_FUNC\(' + re.escape(n) + r'\) \{\n(.*?)^\}\n', txt, re.S | re.M)
            if m:
                found[n] = m.group(1)
                want.discard(n)
    if want:
        raise SystemExit('gen_collision: not in %s: %s' % (gendir, ', '.join(sorted(want))))
    return found


def apply(name, body, changes):
    lines = body.replace('\r\n', '\n').split('\n')
    for ch in changes:
        anchors = [i for i, l in enumerate(lines) if l.strip() == ch['anchor']]
        if len(anchors) != 1:
            raise SystemExit('gen_collision: %s: anchor %r matches %d lines' % (name, ch['anchor'], len(anchors)))
        i = anchors[0] + 1
        if i >= len(lines) or lines[i].strip() != ch['line']:
            raise SystemExit('gen_collision: %s: %r is not the line right after %r' % (name, ch['line'], ch['anchor']))
        indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        new = [indent + '// openhod: ' + ch['why'], indent + ch['new']]
        if ch.get('op', 'replace') == 'after':
            lines[i + 1:i + 1] = new
        elif ch.get('op', 'replace') == 'replace':
            lines[i:i + 1] = new
        else:
            raise SystemExit('gen_collision: %s: unknown op %r' % (name, ch['op']))
    return '\n'.join(lines)


def callees(bodies):
    found = set()
    for b in bodies.values():
        found.update(re.findall(CALL_RE, b))
    return sorted(found)  # (the copies call each other: every one declared before the first body)


def render_gen(gendir):
    names = [c[0] for c in COPIES]
    bodies = find_bodies(gendir, names)
    out = ['// Generated by src/hod/gen_collision.py from the ReXGlue codegen and the change list in that script: do not',
           '// edit. The game\'s functions below are its generated code, copied, with only the lines marked `// openhod:`',
           '// changed (collision.h; HoD Tools LEVEL_EDITOR_FORK_SOURCE.md §2b). HOD_PORT_TEST builds them as plain',
           '// functions for src/hod/tests/test_collision_copies.cpp.',
           '#if defined(HOD_PORT_TEST)',
           '#include "tests/gen_harness.h"',
           '#include "collision.h"',
           '#define COPY_PORT(name) extern "C" REX_FUNC(name)',
           '#else',
           '#include "../../generated/default/harmonyrecomp_pch.h"',
           '#include "collision.h"',
           '#define COPY_PORT(name) REX_HOOK_RAW(name)',
           '#endif',
           '',
           '// The functions these call (the game\'s, or source functions).',
           'extern "C" REX_FUNC(HodCellRead_Ground);']
    out += ['extern "C" REX_FUNC(%s);' % c for c in callees(bodies)]
    out.append('')
    for name, what, changes, body in COPIES:
        out.append('// %s: %s' % (name, what))
        out.append('%s {\n%s}' % (body or 'COPY_PORT(%s)' % name, apply(name, bodies[name], changes)))
        out.append('')
    return '\n'.join(out)


def own_problems(gendir):
    """What OWN's variants rely on and the codegen doesn't give: [line]."""
    out, listed = [], set(read_list())
    bodies = find_bodies(gendir, {c for _, c in OWN})
    for (p, c), (target, reg) in sorted(OWN.items()):
        sets = re.findall(r'^\s*ctx\.%s\.\w+ = ([^;]*);' % reg, bodies[c], re.M)
        if (p, c) not in listed:
            out.append('%s of %s is not in the list' % (p, c))
        if sets != ['ctx.r3.u64']:
            out.append('%s: %s is not set once from r3 (%s): %s reads its object there' % (c, reg, sets, target))
    return out


def write(path, text):
    with open(path, 'w', encoding='utf8', newline='\n') as f:
        f.write(text)


def main(argv):
    if len(argv) == 2 and argv[0] == 'seed':
        write(LIST, render_list(seeded(argv[1])))
        print('gen_collision: wrote %s' % LIST)
        return 0
    if len(argv) == 2 and argv[0] == 'write':
        write(TOML, render_toml())
        write(GEN, render_gen(argv[1]))
        print('gen_collision: wrote %s (%d redirects) and %s (%d copies)'
              % (TOML, len(read_list()) + len(FIXED), GEN, len(COPIES)))
        return 0
    if len(argv) == 2 and argv[0] == 'check':
        ok = True
        if render_toml() != open(TOML, encoding='utf8').read():
            print('gen_collision: FAILED: harmonyrecomp_hodcollision.toml differs from the list: rerun write')
            ok = False
        if render_gen(argv[1]) != open(GEN, encoding='utf8').read():
            print('gen_collision: FAILED: collision_gen.cpp differs from what the codegen gives: rerun write')
            ok = False
        now, listed = set(seeded(argv[1])), set(read_list()) | set(read_list(excluded=True))
        for p, c in sorted(now - listed):
            print('gen_collision: FAILED: new enemy-code caller %s of %s: look at it, then list it (or "- ")' % (c, p))
        for p, c in sorted(listed - now):
            print('gen_collision: FAILED: %s no longer calls %s (or left the enemy range): take it out of the list'
                  % (c, p))
        own = own_problems(argv[1])
        for line in own:
            print('gen_collision: FAILED: %s' % line)
        ok = ok and now == listed and not own
        print('gen_collision: check %s' % ('ok' if ok else 'FAILED'))
        return 0 if ok else 1
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
