"""The pictures of Castle Brawl's own enemy, a bone dog with a coffin on its back, and its coin: drawn here, nothing taken from anywhere.
draw() -> {name: picture}; frames are 30 x 24 pixels, its feet in the middle of the bottom edge."""
import math

from PIL import Image, ImageDraw, ImageFilter

S, W, H = 8, 40, 32          # drawn on 40 x 32, S times as large, then made small
DOG = (30, 24)               # its real size: a player is 40 pixels tall


def _canvas():
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _p(pts, dx=0.0, dy=0.0):
    return [((x + dx) * S, (y + dy) * S) for x, y in pts]


def _small(im, size):
    """Small again, with a dark rim and hard edges."""
    im = im.resize(size, Image.LANCZOS)
    a = im.getchannel("A").point(lambda v: 255 if v > 110 else 0)
    im.putalpha(a)
    rim = a.filter(ImageFilter.MaxFilter(3))
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.paste((14, 9, 16, 255), mask=rim)
    out.paste(im, mask=a)
    return out


WOOD, WOOD_HI, WOOD_LO, GOLD, GOLD_HI, BONE, BONE_LO, EYE = (
    (104, 70, 44), (158, 112, 68), (62, 38, 28), (206, 158, 62), (255, 226, 140), (222, 212, 184), (150, 136, 112), (255, 70, 40))


def dog(step, up=True):
    """A little bone dog that carries a coffin on its back. step 0..1 of its walk; up False: it has toppled over, lies on the
    coffin and kicks (drawn upright, then turned upside down)."""
    im, d = _canvas()
    sway = math.sin(step * 2 * math.pi)
    bob = 0.7 * abs(sway) if up else 0

    def line(pts, c, w):
        d.line(_p(pts, 0, -bob), fill=c, width=int(w * S), joint="curve")

    def poly(pts, c):
        d.polygon(_p(pts, 0, -bob), fill=c)

    def dot(x, y, r, c):
        d.ellipse([v * S for v in (x - r, y - bob - r, x + r, y - bob + r)], fill=c)
    # the legs, far ones first: a thigh, a knee, a paw
    for far, x, ph in ((True, 12.5, .5), (True, 26.5, 0), (False, 10, 0), (False, 24, .5)):
        a = 2 * math.pi * (step + ph)
        dx, lift = (3.4 if up else 4.4) * math.cos(a), max(0, 2.6 * math.sin(a))
        c, w = (BONE_LO, 1.6) if far else (BONE, 1.9)
        d.line(_p([(x, 19 - bob), (x + dx * .4 - 1.2, 24.5 - lift * .5), (x + dx, 30 - lift)]), fill=c, width=int(w * S), joint="curve")
        d.line(_p([(x + dx - .4, 30.4 - lift), (x + dx + 2, 30.4 - lift)]), fill=c, width=int(1.7 * S))
    line([(8, 17), (4, 14.5 - sway), (1.6, 10.5 - 2 * sway)], BONE, 1.5)            # its tail wags
    line([(7, 17.2), (27, 17)], BONE, 2.2)                                           # the spine
    for x in (13, 16, 19, 22):                                                      # the ribs
        line([(x, 17), (x + 1.2, 20), (x - .2, 22.4)], BONE_LO, 1.3)
    poly([(6.5, 17.4), (10.5, 16), (11.5, 19.4), (8, 20.4)], BONE)                   # hip and shoulder
    poly([(22.5, 16), (27, 16), (26, 20.4), (23, 20)], BONE)
    line([(26, 17), (30, 13.6)], BONE, 2.2)                                          # the neck
    # the coffin: six-sided, tied on with a strap
    poly([(4.5, 9.5), (8, 5), (23, 4), (26, 7.4), (26, 9.8)], WOOD_HI)
    poly([(4.5, 9.5), (26, 9.5), (25, 15.6), (5.5, 15.6)], WOOD)
    poly([(5.2, 13.8), (25.4, 13.8), (25, 15.6), (5.5, 15.6)], WOOD_LO)
    line([(4.5, 9.5), (26, 9.5)], GOLD, 1.3)
    line([(10, 7.4), (20.5, 6.8)], GOLD_HI, 1.4)
    line([(13.4, 5.4), (12.8, 9)], GOLD_HI, 1.4)
    line([(18.6, 9.8), (18.4, 17.5)], (150, 52, 44), 1.7)
    # the head: skull, ear, snout with teeth, and a glowing eye
    poly([(28.6, 9.4), (28, 4.6), (31.4, 8)], BONE_LO)
    dot(32, 11, 4, BONE)
    poly([(32, 9.4), (39.2, 11.4), (39.4, 13.4), (33, 14.6)], BONE)
    line([(32.4, 15.8), (38, 15)], BONE_LO, 1.4)
    for x in (35, 37):
        line([(x, 13.6), (x, 14.8)], WOOD_LO, .7)
    dot(39, 11.6, .9, WOOD_LO)
    if up:
        dot(33.2, 10.2, 1.4, EYE)
    else:                                                                           # dizzy: a crossed eye
        line([(31.8, 8.9), (34.6, 11.7)], WOOD_LO, 1.1)
        line([(34.6, 8.9), (31.8, 11.7)], WOOD_LO, 1.1)
    if not up:
        im = im.transpose(Image.FLIP_TOP_BOTTOM).transform(im.size, Image.AFFINE, (1, 0, 0, 0, 1, -4 * S))   # the coffin on the floor
    return _small(im, DOG)


def coin():
    """The coin: a gold medal with a bat's outline, 16 x 16."""
    im = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([v * S for v in (1, 1, 15, 15)], fill=GOLD)
    d.ellipse([v * S for v in (2.6, 2.4, 12.6, 12.4)], fill=GOLD_HI)
    d.polygon(_p([(3, 6), (5.5, 7), (7, 5.4), (8, 6.6), (9, 5.4), (10.5, 7), (13, 6), (11.4, 9.6), (9.4, 8.8), (8, 11), (6.6, 8.8), (4.6, 9.6)]), fill=WOOD_LO)
    return _small(im, (W, H)).crop((0, 0, 16, 16))


def draw():
    out = {"walk_%d" % k: dog(k / 6) for k in range(6)}
    out.update({"down_%d" % k: dog(k / 4, False) for k in range(4)})
    return {n: p.transpose(Image.FLIP_LEFT_RIGHT) for n, p in out.items()}      # (drawn looking right; the game wants them looking left, and turns them itself)


if __name__ == "__main__":                                  # a look at them: python examples/castle_brawl_art.py OUT.png
    import sys
    pics = list(draw().values())
    sheet = Image.new("RGBA", (DOG[0] * len(pics), DOG[1]), (44, 70, 78, 255))
    for i, p in enumerate(pics):
        sheet.alpha_composite(p, (DOG[0] * i, 0))
    sheet.resize((sheet.width * 4, sheet.height * 4), 0).convert("RGB").save(sys.argv[1])
