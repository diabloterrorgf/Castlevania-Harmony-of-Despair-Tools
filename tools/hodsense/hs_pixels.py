"""Game-sense `pixels`: counts the pixels of given colours in the game window's PrintWindow picture (no focus change),
over a number of grabs. A mod's draw order, tint or fade is judged from what is on screen, with numbers, not a look.

  hodsense.py pixels --color blue=0000FF --color red=FF0000 --frames 60 --gap 0.1 [--tol 60] [--box X0 Y0 X1 Y1]
                     [--shrink 4] --min blue=200 --max red=5

A colour matches when each of R, G, B is within --tol of the wanted one. --box is in window pixels (default: the whole
client area; given before --shrink). A negative X or Y counts from the right or bottom edge and every value is clamped
to the picture, so `--box 0 -64 700 99999` is the bottom 64 rows' left 700 columns of a window of any height. --min
NAME=N: the colour's count in EVERY frame is at least N; --max NAME=N: at most N in every frame. Prints one line `PASS|FAIL pixels: ...` with each colour's lowest and highest count (exit 1 on
FAIL). Used by the draw tie-break check (work/draw_tiebreak_1207)."""
import time


def parse_color(spec):
    """'name=RRGGBB' -> (name, (r, g, b))."""
    name, _, hexa = spec.partition("=")
    if not name or len(hexa) != 6:
        raise SystemExit("pixels: --color NAME=RRGGBB, got %r" % spec)
    return name, tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4))


def parse_limits(specs):
    out = {}
    for s in specs or []:
        name, _, n = s.partition("=")
        if not name or not n.lstrip("-").isdigit():
            raise SystemExit("pixels: --min/--max NAME=COUNT, got %r" % s)
        out[name] = int(n)
    return out


def resolve_box(box, w, h):
    """(x0, y0, x1, y1) in window pixels -> the crop box: a negative value counts from the right (x) or bottom (y)
    edge (-1 is one pixel in), clamped to the picture."""
    out = []
    for i, v in enumerate(box):
        size = w if i % 2 == 0 else h
        v = size + v if v < 0 else v
        out.append(max(0, min(size, v)))
    return tuple(out)


def count_colors(im, colors, tol, box=None, shrink=1):
    """{name: pixel count} of picture im (RGB) for colors {name: (r, g, b)}, each channel within tol."""
    from PIL import ImageChops
    if box:   # (a negative X or Y counts from the right or bottom edge: a corner strip of a window of any size)
        im = im.crop(resolve_box(box, im.width, im.height))
    if shrink > 1:
        im = im.resize((max(1, im.width // shrink), max(1, im.height // shrink)))
    bands = im.convert("RGB").split()
    out = {}
    for name, rgb in colors.items():
        mask = None
        for band, want in zip(bands, rgb):
            m = band.point(lambda v, w=want: 255 if abs(v - w) <= tol else 0)
            mask = m if mask is None else ImageChops.multiply(mask, m)
        out[name] = mask.histogram()[255]
    return out


def judge(per_frame, mins, maxs):
    """(ok, why): per_frame is a list of {name: count}; every frame must meet every min and max."""
    names = sorted({n for f in per_frame for n in f})
    ok, why = True, []
    for n in names:
        lo, hi = min(f[n] for f in per_frame), max(f[n] for f in per_frame)
        bad = (n in mins and lo < mins[n]) or (n in maxs and hi > maxs[n])
        ok = ok and not bad
        why.append("%s %d..%d%s" % (n, lo, hi, " (min %d)" % mins[n] if n in mins else "") +
                   ("" if n not in maxs else " (max %d)" % maxs[n]) + (" BAD" if bad else ""))
    for n in list(mins) + list(maxs):
        if n not in names:
            ok = False
            why.append("%s: not a --color" % n)
    return ok, "%d frames: " % len(per_frame) + ", ".join(why)


def run(args, grab, window_of_pid, sleep=time.sleep):
    """The command: args.pid, .color, .frames, .gap, .tol, .box, .shrink, .min, .max."""
    colors = dict(parse_color(c) for c in args.color)
    mins, maxs = parse_limits(args.min), parse_limits(args.max)
    hw = window_of_pid(args.pid)
    if not hw:
        print("FAIL pixels: no window for pid %d" % args.pid)
        return 1
    frames = []
    for i in range(args.frames):
        im = grab(hw)
        frames.append(count_colors(im, colors, args.tol, args.box, args.shrink))
        if i + 1 < args.frames:
            sleep(args.gap)
    ok, why = judge(frames, mins, maxs)
    print(("PASS" if ok else "FAIL") + " pixels: " + why, flush=True)
    return 0 if ok else 1
