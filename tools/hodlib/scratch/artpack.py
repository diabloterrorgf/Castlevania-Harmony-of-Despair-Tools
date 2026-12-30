"""User art -> sprite pages, palette rows and opd frames (FROM_SCRATCH_ENEMY_DESIGN.md 2.a).

A frame is a picture (RGBA; alpha below 128 is transparent, but see "see-through" below) with a pivot (the point the game places at the enemy's
position, usually between the feet) and up to 4 hitboxes in picture coordinates (hitbox 0 is the body: it hurts on
touch and is what players hit). pack():

  1. crops each frame to its opaque pixels and cuts it into parts of at most 128x128 (even sizes: the game draws
     part sizes rounded up to even);
  2. gives each part a palette row of at most 15 colours plus transparent index 0: exact when the part has 15 colours
     or fewer, else reduced (median cut). Parts share a row when their colours fit in one;
  3. drops repeated parts (same pixels, same row: e.g. a frame that repeats another);
  4. packs the parts onto 128x128 pages (shelves, tallest first);
  5. returns the pages (index arrays), the palette rows and the opd frames (pivot at 0, 0; parts and boxes relative
     to it, as the DLC's own enemy sprites are laid out).

A part given by itself ("parts") whose pixels are all equally see-through keeps that: its colours get the palette's
transparency level (csrcol: 1 to 14), as the game's own ghosts and glows have it. Any other alpha is solid or a hole.

See-through over something: the game puts a frame's parts together before it draws them, and there the front part's pixel takes the place of what
lies behind it, with its transparency: nothing shines through. So where that would be seen, pack() lays patches in front, which hold the mixed
colours of just those pixels (_patches). They share a few palette rows of their own among all frames; the other parts stay as they are.

Colour loss (step 2): Packed.reduced lists each part that had more than 15 colours and was reduced (frame, part,
colours before, its rectangle in the picture); warnings(packed) says it in words.
"""
import hashlib

import numpy as np

from . import opdfile
from .csrcol import ArtError, PAGE

ALPHA_CUT = 128
MAX_ROWS = 256
PATCH_SEEN = 12             # so far (of 255) the game's pixel has to be off to be patched
PATCH_LEAST = 4             # fewer such pixels in a frame aren't
PATCH_NEAR = 4              # so far the patches' colours may be off on average, or they get another palette row ...
PATCH_ROWS = 12             # ... up to so many
PATCH_TILE = 32             # so large a patch is at most: each has one palette row
PATCH_PARTS = 64            # so many patches a frame has at most: a wide one gets larger tiles, up to a page; still more, none
PATCH_PAIRS = 1 << 20       # parts of a frame looked at against one another, all frames together; the frames after that go without
PATCH_WORK = 1 << 24        # tiles times colours, at most
PATCH_PIXELS = 1 << 21      # all patches of an enemy together (128 pages); the frames after that go without


class Packed:
    def __init__(self, pages, rows, frames, parts_total, parts_unique, reduced=None):
        self.pages, self.rows, self.frames = pages, rows, frames
        self.parts_total, self.parts_unique = parts_total, parts_unique
        # [{"frame", "part" (index in that frame's parts), "colours" (before), "kept", "rect" [x, y, w, h] in the
        #   frame's picture}]: parts with more than 15 colours, reduced (median cut)
        self.reduced = reduced or []


def _rgba(img):
    from PIL import Image
    if isinstance(img, str):
        with Image.open(img) as im:
            if im.width * im.height > 4096 * 4096:
                raise ArtError("a frame picture is too large")
            return np.asarray(im.convert("RGBA"))
    if isinstance(img, Image.Image):
        return np.asarray(img.convert("RGBA"))
    a = np.asarray(img)
    if a.ndim != 3 or a.shape[2] != 4:
        raise ArtError("a frame must be an RGBA picture")
    return a


def _reduce(rgb, n=15, info=None):
    """[(r, g, b)] of at most n colours for an (k, 3) array of opaque pixels: exact when it has n colours or fewer.
    info (a dict): gets "colours", the number of colours before."""
    uniq = np.unique(rgb.reshape(-1, 3), axis=0)
    if info is not None:
        info["colours"] = len(uniq)
    if len(uniq) <= n:
        return [tuple(int(v) for v in c) for c in uniq]
    from PIL import Image
    img = Image.fromarray(rgb.reshape(1, -1, 3).astype(np.uint8), "RGB")
    q = img.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[:3 * n]
    used = sorted(set(np.asarray(q).reshape(-1).tolist()))
    return [tuple(pal[3 * i:3 * i + 3]) for i in used]


def level_of(c):
    """How see-through a palette colour is: 0 (solid, also for a plain (r, g, b)) to 15."""
    return c[3] if len(c) > 3 else 0


def _see_through(a):
    """The transparency level (1-14) of a picture whose pixels are all equally see-through, else 0."""
    seen = a[..., 3][a[..., 3] > 0]
    if not seen.size or seen[0] == 255 or (seen != seen[0]).any():
        return 0
    return min(14, int(round((255 - int(seen[0])) / 17)))


def _nearest(rgb, palette, level=0):
    """Index (1-based, 0 is transparent) of the nearest palette colour of that transparency for each pixel of an (h, w, 3) array."""
    p = np.asarray([c[:3] for c in palette], np.int32)
    d = ((rgb[..., None, :].astype(np.int32) - p[None, None, :, :]) ** 2).sum(-1)
    d[..., [level_of(c) != level for c in palette]] = 1 << 30
    return d.argmin(-1).astype(np.uint8) + 1


def pack(frames, max_part=PAGE):
    """frames: [{"image": RGBA array / PIL image / path, "pivot": (x, y), "hitboxes": [(x0, y0, x1, y1)],
    "name": optional, "parts": optional [(image, x, y)], what the image is made of, back to front (the same image object in many
    frames is stored once)}] -> Packed (pages: [128x128 uint8], rows: {row: [16 (r, g, b) or, see-through, (r, g, b, level)]}, frames: [opdfile.Frame])."""
    if not frames:
        raise ArtError("no frames")
    if not 2 <= max_part <= PAGE or max_part % 2:
        raise ArtError("parts are 2-128 pixels (even)")
    rows = []          # [[(r, g, b)] up to 15]
    cuts = []          # per frame: [(x, y, w, h, row, indices)]
    reduced = []       # parts with more than 15 colours (Packed.reduced)

    def cut(fi, a, level=0):
        """One image in parts of at most max_part pixels: [[x, y, w, h, row, indices]]. level: how see-through it is."""
        least = 1 if level else ALPHA_CUT
        op = a[..., 3] >= least
        if not op.any():
            return []
        ys, xs = np.nonzero(op)
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1
        lst = []
        for ty in range(y0, y1, max_part):
            for tx in range(x0, x1, max_part):
                w, h = min(max_part, x1 - tx), min(max_part, y1 - ty)
                sub = a[ty:ty + h, tx:tx + w]
                m = sub[..., 3] >= least
                if not m.any():
                    continue
                info = {}
                pal = _reduce(sub[..., :3][m], info=info)
                if info["colours"] > 15:
                    reduced.append({"frame": fi, "part": len(lst), "colours": info["colours"], "kept": len(pal),
                                    "rect": [tx, ty, w, h]})
                if level:
                    pal = [c + (level,) for c in pal]
                row = _row_for(rows, pal)
                idx = np.zeros((h + h % 2, w + w % 2), np.uint8)
                idx[:h, :w] = np.where(m, _nearest(sub[..., :3], rows[row], level), 0)
                lst.append([tx, ty, idx.shape[1], idx.shape[0], row, idx])
        return lst

    seen = {}          # id of a part's image: its cuts
    for fi, fr in enumerate(frames):
        if fr.get("parts"):
            lst = []
            for img, x, y in fr["parts"]:
                if id(img) not in seen:
                    a = _rgba(img)
                    seen[id(img)] = cut(fi, a, _see_through(a))
                lst += [[c[0] + x, c[1] + y] + c[2:] for c in seen[id(img)]]
            if not lst:
                raise ArtError("frame %d is empty (no opaque pixels)" % fi)
        else:
            lst = cut(fi, _rgba(fr["image"]))
            if not lst:
                raise ArtError("frame %d is empty (no opaque pixels)" % fi)
        cuts.append((lst, fr))
    _lay_patches(cuts, rows)
    # repeated parts are packed once
    uniq, place = {}, []
    for lst, _ in cuts:
        for c in lst:
            k = hashlib.sha1(c[5].tobytes() + bytes([c[4]]) + bytes(str(c[5].shape), "ascii")).hexdigest()
            if k not in uniq:
                uniq[k] = len(place)
                place.append(c[5])
            c.append(uniq[k])
    pos = shelves([p.shape for p in place])
    pages = [np.zeros((PAGE, PAGE), np.uint8) for _ in range(1 + max(pg for pg, _, _ in pos))]
    for (pg, u, v), idx in zip(pos, place):
        pages[pg][v:v + idx.shape[0], u:u + idx.shape[1]] = idx
    out = []
    total = 0
    for fi, (lst, fr) in enumerate(cuts):
        px, py = fr.get("pivot", (0, 0))
        parts = []
        for tx, ty, w, h, row, idx, k in lst:
            pg, u, v = pos[k]
            parts.append(opdfile.Part(int(tx - px), int(ty - py), pg, u, v, w, h, row, 0))
            total += 1
        boxes = []
        for b in fr.get("hitboxes") or []:
            bx0, by0, bx1, by1 = (int(round(v)) for v in b)
            if bx1 < bx0 or by1 < by0:
                raise ArtError("frame %d: a hitbox has a negative size" % fi)
            boxes.append((bx0 - int(px), by0 - int(py), bx1 - bx0, by1 - by0))
        if len(boxes) > 4:
            raise ArtError("frame %d: 4 hitboxes at most" % fi)
        out.append(opdfile.Frame(str(fr.get("name") or "f%d" % fi)[:15], 0, 0, boxes, parts))
    return Packed(pages, {r: [(0, 0, 0)] + list(p) + [(0, 0, 0)] * (15 - len(p)) for r, p in enumerate(rows)},
                  out, total, len(place), reduced)


def _mixed(parts):
    """What the game doesn't show of a frame's parts ([(RGBA, x, y, level)], back to front): (x, y, (h, w) which pixels, (h, w, 4) their
    right colours: RGB and level, (h, w) how far off the game's are), or None."""
    over_what = []
    for i, (a, x, y, level) in enumerate(parts):             # (where a see-through part's box meets one behind it)
        for b, u, v, _ in parts[:i] if level else ():
            box = max(x, u), max(y, v), min(x + a.shape[1], u + b.shape[1]), min(y + a.shape[0], v + b.shape[0])
            if box[0] < box[2] and box[1] < box[3]:
                over_what.append(box)
    if not over_what:
        return None
    x0, y0, x1, y1 = (f(b[k] for b in over_what) for k, f in enumerate((min, min, max, max)))
    right = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)        # (laid over one another)
    game = right.copy()                                      # (each in place of the one behind)
    for a, x, y, level in parts:
        u0, v0, u1, v1 = max(x, x0), max(y, y0), min(x + a.shape[1], x1), min(y + a.shape[0], y1)
        if u0 >= u1 or v0 >= v1:
            continue
        a = a[v0 - y:v1 - y, u0 - x:u1 - x]
        m = a[..., 3] >= (1 if level else ALPHA_CUT)
        new = a[m].copy()
        new[:, 3] = 255 - 17 * level
        game[v0 - y0:v1 - y0, u0 - x0:u1 - x0][m] = new
        to = right[v0 - y0:v1 - y0, u0 - x0:u1 - x0]
        if level:
            new[:, 3] = a[m][:, 3]
            new = over(new, to[m])
        to[m] = new
    level = np.minimum(14, np.rint((255 - right[..., 3].astype(int)) / 17)).astype(np.uint8)
    right[..., 3] = np.where(right[..., 3] > 0, 255 - 17 * level, 0)
    far = _apart(*(np.concatenate([v[..., :3] * (v[..., 3:] / 255), v[..., 3:]], -1) for v in (right, game)))
    off = far >= PATCH_SEEN
    if off.sum() < PATCH_LEAST:
        return None
    ys, xs = np.nonzero(off)
    v0, v1, u0, u1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    right[..., 3] = level
    return x0 + int(u0), y0 + int(v0), off[v0:v1, u0:u1], right[v0:v1, u0:u1], far[v0:v1, u0:u1]


def _weighed(c):
    """(n, 4) RGB and level as they weigh on the screen: a colour that is hardly there may be further off."""
    a = 1 - c[:, 3:] * 17 / 255
    return np.concatenate([c[:, :3] * a, 255 * a], 1)


def _apart(v, w):
    """How far apart colours (as _weighed says) look at most, whatever is behind them: it is most before black or before white."""
    d = v - w
    return np.maximum(np.abs(d[..., :3]), np.abs(d[..., :3] - d[..., 3:])).max(-1)


def _few(w, many, n=15):
    """At most n groups of alike colours: [indices]. w: (k, 4) as _weighed says, many: how often each is there."""
    def widest(g):
        mean = (w[g] * many[g, None]).sum(0) / many[g].sum()
        v = ((w[g] - mean) ** 2 * many[g, None]).sum(0) if len(g) > 1 else np.zeros(1)
        return float(v.max()), int(v.argmax()), mean
    groups = [np.arange(len(w))]
    spread = [widest(groups[0])]
    while len(groups) < n:                                   # (the group that is off the most is cut in two, at its mean)
        i = max(range(len(groups)), key=lambda k: spread[k][0])
        if spread[i][0] <= 1e-6:
            break
        g, (_, axis, mean) = groups[i], spread[i]
        low = w[g, axis] <= mean[axis]
        if low.all():                                        # (rounding: the topmost apart)
            low = w[g, axis] < w[g, axis].max()
        groups[i:i + 1] = [g[low], g[~low]]
        spread[i:i + 1] = [widest(g[low]), widest(g[~low])]
    return groups


def _patch_colours(colours, tiles):
    """Palettes for the patches: ([[(r, g, b, level), up to 15], ...], the palette of each tile, [for a palette: each colour's nearest, and how far off it is]).
    colours: (n, 4) RGB and level; tiles: [(which colours are in it, how often each)]. One palette for each tile, and few of them for all."""
    w = _weighed(colours.astype(float))
    solid = 1 - colours[:, 3] * 17 / 255.
    many = np.zeros((len(tiles), len(colours)), np.float32)
    for i, (k, n) in enumerate(tiles):
        many[i, k] = n
    mean = many @ w / many.sum(1)[:, None]
    order = np.argsort(mean @ np.linalg.svd(mean - mean.mean(0), full_matrices=False)[2][0], kind="stable")      # (alike tiles beside each other)
    for n in sorted({min(n, PATCH_ROWS, len(tiles)) for n in (1, 2, 4, 8, PATCH_ROWS)}):      # (most need them all: not each number is tried)
        whose = np.zeros(len(tiles), int)
        whose[order] = np.arange(len(tiles)) * n // len(tiles)
        for _ in range(5):
            pals, near, off = [], [], np.zeros((len(tiles), n))
            for r in range(n):
                sums = many[whose == r].sum(0)
                k = np.nonzero(sums)[0]
                if not len(k):                               # (nobody's any more)
                    pals.append([]), near.append(None)
                    off[:, r] = np.inf
                    continue
                pal = []
                for g in _few(w[k], sums[k]):
                    g = k[g]
                    part = sums[g] * solid[g]
                    level = int(round(float((colours[g, 3] * sums[g]).sum() / sums[g].sum())))
                    pal.append(tuple(int(round(float(v))) for v in (colours[g, :3] * part[:, None]).sum(0) / part.sum()) + ((level,) if level else ()))
                pals.append(pal)
                to = _apart(w[:, None], _weighed(np.array([tuple(c[:3]) + (level_of(c),) for c in pal], float))[None])
                near.append((to.argmin(1), to.min(1)))
                off[:, r] = many @ to.min(1)
            best = off.argmin(1)
            if (best == whose).all():
                break
            last, whose = whose, best
        else:
            whose = last                                     # (the palettes are made for these)
        if off[np.arange(len(tiles)), whose].sum() / many.sum() <= PATCH_NEAR:
            break
    return pals, whose, near


def _lay_patches(cuts, rows):
    """Adds the patches to pack()'s cuts, as each frame's front parts, and their palette rows. Not enough rows left: none at all."""
    seen, tiles, spent, pairs = {}, [], 0, 0
    for lst, fr in cuts:
        parts = []
        for img, x, y in fr.get("parts") or ():
            if id(img) not in seen:
                a = _rgba(img)
                seen[id(img)] = a, _see_through(a)
            a, level = seen[id(img)]
            parts.append((a, int(x), int(y), level))
        pairs += len(parts) ** 2 if any(p[3] for p in parts) else 0
        if pairs > PATCH_PAIRS:
            break
        got = _mixed(parts) if any(p[3] for p in parts) else None
        if not got:
            continue
        x, y, off, right, far = got
        spent += off.size
        if spent > PATCH_PIXELS:
            break
        code = (right.astype(np.uint32) >> np.array([3, 3, 3, 0], np.uint32)) @ np.array([1 << 14, 1 << 9, 1 << 4, 1], np.uint32)
        size = PATCH_TILE
        while size < PAGE and -(-off.shape[0] // size) * -(-off.shape[1] // size) > PATCH_PARTS:
            size *= 2
        if -(-off.shape[0] // size) * -(-off.shape[1] // size) > PATCH_PARTS:
            continue
        for ty in range(0, off.shape[0], size):
            for tx in range(0, off.shape[1], size):
                m = off[ty:ty + size, tx:tx + size]
                if m.any():
                    ys, xs = np.nonzero(m)
                    v0, v1, u0, u1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
                    tiles.append((lst, x + tx + u0, y + ty + v0, m[v0:v1, u0:u1].copy(), code[ty + v0:ty + v1, tx + u0:tx + u1].copy(), far[ty + v0:ty + v1, tx + u0:tx + u1].copy()))
    if not tiles:
        return
    each = np.unique(np.concatenate([code[m] for *_, m, code, _ in tiles]))
    if len(each) * len(tiles) > PATCH_WORK:                  # (a stranger's: too many to weigh against one another)
        return
    colours = np.stack([each >> 14, each >> 9 & 31, each >> 4 & 31, each & 15], 1).astype(np.int64)
    colours[:, :3] = colours[:, :3] * 255 // 31
    pals, whose, near = _patch_colours(colours, [np.unique(np.searchsorted(each, code[m]), return_counts=True) for *_, m, code, _ in tiles])
    was = [list(r) for r in rows]
    try:
        place = {r: _row_for(rows, sorted(set(pals[r]))) for r in sorted(set(whose.tolist()))}
        if len(rows) >= MAX_ROWS:                            # (one is left for the attack box)
            raise ArtError("no palette rows left for the patches")
    except ArtError:
        rows[:] = was
        return
    index = {r: np.array([rows[row].index(c) + 1 for c in pals[r]], np.uint8) for r, row in place.items()}
    for (lst, x, y, m, code, far), r in zip(tiles, whose.tolist()):
        h, w = m.shape
        k, idx = np.searchsorted(each, code[m]), np.zeros((h + h % 2, w + w % 2), np.uint8)
        idx[:h, :w][m] = np.where(near[r][1][k] < far[m], index[r][near[r][0][k]], 0)      # (where the patch is no better the pixel stays as the game has it)
        if idx.any():
            lst.append([x, y, idx.shape[1], idx.shape[0], place[r], idx])


def warnings(packed, names=None):
    """The colour-loss warnings of a pack in words, one per frame that lost colours: [str]. names: frame labels."""
    per = {}
    for r in getattr(packed, "reduced", None) or []:
        per.setdefault(r["frame"], []).append(r)
    out = []
    for fi in sorted(per):
        lst = per[fi]
        label = names[fi] if names and fi < len(names) else "frame %d" % fi
        most = max(r["colours"] for r in lst)
        out.append("%s had more than 15 colours (%s): reduced to 15, so some colours changed"
                   % (label, "%d" % most if len(lst) == 1 else "%d parts, up to %d" % (len(lst), most)))
    return out


def _row_for(rows, pal):
    """The row that holds all of pal (or can take the rest of it), else a new one."""
    s = set(pal)
    for i, r in enumerate(rows):
        if s <= set(r):
            return i
    for i, r in enumerate(rows):
        extra = [c for c in pal if c not in r]
        if len(r) + len(extra) <= 15:
            r.extend(extra)
            return i
    if len(rows) >= MAX_ROWS:
        raise ArtError("the art needs more than %d palette rows" % MAX_ROWS)
    rows.append(list(pal))
    return len(rows) - 1


def shelves(sizes):
    """(page, u, v) for each (h, w): shelf packing onto 128x128 pages, tallest first (also hodlib/spritescale)."""
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][0], -sizes[i][1]))
    out = [None] * len(sizes)
    page, x, y, shelf = 0, 0, 0, 0
    for i in order:
        h, w = sizes[i]
        if x + w > PAGE:
            x, y, shelf = 0, y + shelf, 0
        if y + h > PAGE:
            page, x, y, shelf = page + 1, 0, 0, 0
        out[i] = (page, x, y)
        x += w
        shelf = max(shelf, h)
    return out


_shelves = shelves   # (the old private name)


def over(new, old):
    """See-through pixels over others: both (n, 4) RGBA."""
    new, old = new.astype(float), old.astype(float)
    a, b = new[:, 3:] / 255, old[:, 3:] / 255
    whole = np.maximum(a + b * (1 - a), 1e-9)
    return np.concatenate([(new[:, :3] * a + old[:, :3] * b * (1 - a)) / whole, whole * 255], 1).round().astype(np.uint8)


def render(packed, frame):
    """Draw a packed frame back (RGBA, origin at the parts' bounding box) as the game shows it, to check a pack: -> (image, (x0, y0))."""
    fr = packed.frames[frame]
    x0 = min(p.x for p in fr.parts)
    y0 = min(p.y for p in fr.parts)
    x1 = max(p.x + p.w for p in fr.parts)
    y1 = max(p.y + p.h for p in fr.parts)
    img = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    for p in fr.parts:
        idx = packed.pages[p.page][p.v:p.v + p.h, p.u:p.u + p.w]
        pal = np.array([(0, 0, 0, 0)] + [tuple(c[:3]) + (255 - 17 * level_of(c),) for c in packed.rows[p.pal][1:]], np.uint8)
        m = idx > 0                                          # (as the game does: the front part's pixel in place of the one behind it)
        img[p.y - y0:p.y - y0 + p.h, p.x - x0:p.x - x0 + p.w][m] = pal[idx][m]
    return img, (x0, y0)
