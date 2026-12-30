"""tools/enemyai/hodai_dlc_bases.inc: what the engine of DLC enemies' copies (hodai_dlc.h) knows about each base, from
hodlib/enemyclone.py's tables. A build of the old engine got the same as compiler defines (hodlib/enemymodule.py).

    py -3 tools/enemyai/gen_dlc_bases.py [--check]"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import customenemies, enemyclone as ec   # noqa: E402

OUT = os.path.join(HERE, "hodai_dlc_bases.inc")
IMAGE = 0x10000   # (each think lies in the first 64 KB of its image's code, one step behind the image's start)


def image_of(base):
    return (ec.THINK[base] & 0xFFFF0000) - IMAGE


def row(base):
    b = lambda v: "true" if v else "false"
    box = lambda v: "{%d, %d, %d, %d}" % tuple(v)
    walk = ec.walk_box(base)
    flags, pt = ec.HIT_RECORD.get(base, (None, -1))
    turn = ec.TURN.get(base) or (0, 0, 0, 0, 0)
    parts, opp, vbit, parts2 = ec.turn_parts(base) or (1, 0, 0, 0)
    probe = ec.TURN_PROBE.get(base)
    lo, hi = ec.TURN_FLIP0.get(base, (1, 0))
    push, brk = ec.PUSH_EFFECT.get(base) or (0, 0, 0), ec.PART_BREAK.get(base) or (0, 0, 0, 0)
    partner = ec.PARTNER_LINK.get(base)
    left, right = ec.flip_of(base)
    f = ['"%s"' % base, "0x%08X, 0x%08X" % (image_of(base), ec.THINK[base]), b(base in customenemies.BOSSES),
         "%d, %s" % (ec.COLLISION.get(base, 0), b(base in ec.COLLISION_IN_THINK)), box(ec.fly_box(base)),
         "%s, %s" % (b(walk), box(walk or (0, 0, 0, 0))), "%d, %d, %s" % (left, right, b(base in ec.NO_FLIP)),
         "%s, %d, %d, %d" % (b(base in ec.START_HIDDEN), ec.OWN_STATE.get(base, 0), ec.OWN_TRIPS.get(base, (0, ""))[0], ec.EFFECT_PARTS.get(base, 0)),
         "0x%08X, %d.0f, 0x%08X" % (flags or 0, pt, ec.TOUCH_FLAGS.get(base, 0)),
         "%d, %d, %d, %s" % (ec.FUMA_TRIO.get(base, -1), partner[0] if partner else -1, ec.ROOM_X.get(base, -1),
                             '"%s"' % partner[1] if partner else "nullptr"),
         "0x%08X, %d, %d, 0x%016Xull, %d" % (turn[0], turn[1], turn[2], turn[3], turn[4]),
         "%d, %d, %d, %d" % (parts, opp, vbit, parts2), "%s, %d, %d" % (b(probe), *(probe or (0, 0))),
         "%s, %d, %d" % (b(base in ec.TURN_S178), lo, hi), "0x%08X, %d, 0x%016Xull" % push,
         "0x%08X, %d, 0x%016Xull, %d" % brk]
    return "{%s},\n" % ", ".join(f)


def text():
    return "// Made by tools/enemyai/gen_dlc_bases.py from hodlib/enemyclone.py: do not edit.\n" + "".join(row(b) for b in sorted(ec.THINK))


if __name__ == "__main__":
    new = text()
    old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
    if "--check" in sys.argv:
        sys.exit("hodai_dlc_bases.inc is not what hodlib/enemyclone.py says: run gen_dlc_bases.py" if new != old else 0)
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)
    print("%d bases" % len(ec.THINK))
