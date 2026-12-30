"""A sprite set at another size, by rewriting its opd (T-em-variant-scale; docs/research/ENEMY_AI.md 4.10.1).

The game has no size setting that reaches every box (the part scale reaches attack boxes only, ENEMY_AI.md 4.10), so
a scaled enemy gets its own main .opd with every offset from the pivot multiplied by one factor s, and its art
resampled onto new pages:

  pivot ox, oy        kept (scaling is about the pivot: the feet, the facing mirror and the placed position stay)
  hitboxes            each edge from the pivot rounded once, R(s * edge); a box with a size keeps at least 1 px
  parts               resampled (nearest neighbour on the 4-bit indices: they can't be blended), the flip put into
                      the pixels, padded to even sizes with index 0, cut into tiles of at most 128 x 128, empty tiles
                      dropped, identical tiles packed once (shelf packer), on new pages <stem>[:10] + "s" + 2 hex
  key dx, dy          R(s * d)
  everything else     kept (frame, animation and key counts, durations, names, unread bytes, the palette)

R is round half away from zero, so a box symmetric about the pivot stays symmetric and an edge at 0 stays at 0. A
part's size is R(s * right) - R(s * left), never R(s * w), so parts that touched still touch (no seams).

scale_opd is pure (no file I/O); scale_sprite_set is the file wrapper finalize calls (customenemies)."""
import math
import os

import numpy as np

from . import sprites
from .scratch import artpack, csrcol, opdfile

SCALES = (0.5, 0.75, 1.25, 1.5, 2.0, 2.5, 3.0)   # (1.0: no rewrite; the Enemy Maker's Size select lists these)
PAGE = csrcol.PAGE
TILE = 128
STEM_CHARS = 10   # (page names: <stem>[:10] + "s" + 2 hex digits = 13 characters at most)


class ScaleError(ValueError):
    pass


def R(v):
    """Round half away from zero (R(-v) == -R(v), R(0) == 0)."""
    return int(math.floor(abs(v) + 0.5)) * (1 if v >= 0 else -1)


def scale_edges(l, t, r, b, s):
    """Edges from the pivot scaled by s, each rounded once."""
    return R(s * l), R(s * t), R(s * r), R(s * b)


def scale_box(l, t, r, b, s=1.0):
    """A body box in the game's request form {l, t + 1, r, b + 1} (enemyclone.FLY_BOX / WALK_BOX) scaled by s: the +1
    taken off t and b, the edges scaled with R, the +1 put back. s == 1 returns the box unchanged."""
    if s == 1:
        return (l, t, r, b)
    return (R(s * l), R(s * (t - 1)) + 1, R(s * r), R(s * (b - 1)) + 1)


def page_name(stem, n):
    """The n-th page of a scaled set whose main .opd stem is `stem`."""
    if not 0 <= n <= 0xFF:
        raise ScaleError("a scaled sprite needs more than 256 pages")
    name = "%ss%02x" % (stem[:STEM_CHARS].lower(), n)
    if "_arc" in name:
        raise ScaleError("the sprite %s can't be given scaled page names (they would contain _arc)" % stem)
    return name


def _hitbox(box, ox, oy, s):
    x, y, w, h = box
    l, t = x - ox, y - oy
    L, T, Rr, B = scale_edges(l, t, l + w, t + h, s)
    if w > 0 and Rr - L < 1:
        Rr = L + 1
    if h > 0 and B - T < 1:
        B = T + 1
    return (ox + L, oy + T, max(0, Rr - L), max(0, B - T))


def _sample(src, W, H):
    """Nearest neighbour of the index array src (h, w) onto (H, W): src = floor((i + 0.5) * w / W)."""
    h, w = src.shape
    ys = ((2 * np.arange(H) + 1) * h) // (2 * H)
    xs = ((2 * np.arange(W) + 1) * w) // (2 * W)
    return src[ys][:, xs]


def scale_opd(opd, pages, s, page_stem):
    """opd (opdfile.OpdFile) at size s. pages: {page name as the opd holds it: (h, w) index array}. page_stem: the
    stem the new pages are named from (the set's own main .opd stem). -> (new OpdFile, {new page name: 128 x 128
    indices}). Raises ScaleError."""
    s = float(s)
    if not s > 0:
        raise ScaleError("the size must be more than 0")
    names = [n for n, _ in opd.pages]
    cache = {}     # (page, u, v, w, h, flip, W, H) -> [(tx, ty, tile key)]
    uniq = {}      # tile key -> index into tiles
    tiles = []     # [(indices, pal)]
    frames = []
    for fi, f in enumerate(opd.frames):
        parts = []
        for p in f.parts:
            l, t = p.x - f.ox, p.y - f.oy
            L, T, Rr, B = scale_edges(l, t, l + p.w, t + p.h, s)
            W, H = Rr - L, B - T
            if W <= 0 or H <= 0:
                continue   # (a part of 1-2 px at a small size: it vanishes)
            ck = (p.page, p.u, p.v, p.w, p.h, p.flip & 3, W, H, p.pal)
            got = cache.get(ck)
            if got is None:
                if not 0 <= p.page < len(names) or pages.get(names[p.page]) is None:
                    raise ScaleError("frame %d (%s) names a page the set does not have" % (fi, f.name))
                pg = np.asarray(pages[names[p.page]])
                src = np.zeros((p.h, p.w), np.uint8)
                cut = pg[p.v:p.v + p.h, p.u:p.u + p.w]
                src[:cut.shape[0], :cut.shape[1]] = cut
                if p.flip & 2:
                    src = src[:, ::-1]
                if p.flip & 1:
                    src = src[::-1, :]
                img = _sample(src, W, H)
                if W % 2 or H % 2:   # (the game draws sizes rounded up to even: pad with transparent index 0)
                    img = np.pad(img, ((0, H % 2), (0, W % 2)))
                got = []
                for ty in range(0, img.shape[0], TILE):
                    for tx in range(0, img.shape[1], TILE):
                        tile = np.ascontiguousarray(img[ty:ty + TILE, tx:tx + TILE])
                        if not tile.any():
                            continue
                        key = (tile.shape, tile.tobytes(), p.pal)
                        if key not in uniq:
                            uniq[key] = len(tiles)
                            tiles.append((tile, p.pal))
                        got.append((tx, ty, uniq[key]))
                cache[ck] = got
            for tx, ty, k in got:
                parts.append((f.ox + L + tx, f.oy + T + ty, k, p.pal, p.tail))
        if not parts:   # (a frame with no parts makes the game's frame getter return null: one empty 2 x 2 part)
            key = ((2, 2), bytes(4), 0)
            if key not in uniq:
                uniq[key] = len(tiles)
                tiles.append((np.zeros((2, 2), np.uint8), 0))
            parts.append((f.ox, f.oy, uniq[key], 0, None))
        frames.append((f, parts))
    pos = artpack.shelves([t.shape for t, _ in tiles])
    npages = 1 + max(pg for pg, _, _ in pos)
    out_pages = [np.zeros((PAGE, PAGE), np.uint8) for _ in range(npages)]
    for (pg, u, v), (t, _) in zip(pos, tiles):
        out_pages[pg][v:v + t.shape[0], u:u + t.shape[1]] = t
    new_names = [page_name(page_stem, n) for n in range(npages)]
    new_frames = []
    for f, parts in frames:
        nparts = []
        for x, y, k, pal, tail in parts:
            pg, u, v = pos[k]
            th, tw = tiles[k][0].shape
            nparts.append(opdfile.Part(x, y, pg, u, v, tw, th, pal, 0, tail))
        boxes = [_hitbox(b, f.ox, f.oy, s) for b in f.hitboxes]
        new_frames.append(opdfile.Frame(f.name, f.ox, f.oy, boxes, nparts, f.flag, f.tool, raw=f.raw))
    anims = [opdfile.Anim(a.name, [opdfile.Key(k.frame, k.dur, R(s * k.dx), R(s * k.dy), k.raw) for k in a.keys], raw=a.raw)
             for a in opd.anims]
    new = opdfile.OpdFile(opd.col, new_names, new_frames, anims, sec0=opd.sec0, raw=opd.raw)
    return new, dict(zip(new_names, out_pages))


# ---------------------------------------------------------------------- files
def _files(folder):
    return {f.lower(): f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))}


def _page_file(files, name):
    """The file a page name in an opd loads (names cut at 15 characters or without the extension, as sprites.Sprite)."""
    low = name.lower()
    f = files.get(low) or files.get(low + ".csr")
    if f:
        return f
    cand = [k for k in files if k.endswith(".csr") and k.startswith(low)]
    return files[cand[0]] if len(cand) == 1 else None


def has_idx_pair(folder, main_name):
    """Whether the set draws from <stem>_idx.dds + <stem>_uv.uvb (the game then ignores its pages: sub_823CC0B0)."""
    files = _files(folder)
    stem = main_name.rsplit(".", 1)[0].lower()
    return (stem + "_idx.dds") in files and (stem + "_uv.uvb") in files


def scale_sprite_set(folder, main_name, s, dry=False):
    """Rewrite the sprite set of `folder` whose main .opd is `main_name` at size s: the .opd in place, new pages named
    from its stem, the old pages removed unless another .opd in the folder names them. The .col and the other .opd
    files stay. dry: nothing written. -> {"pages_before", "pages_after", "pages": [new page files]}, or None for s ==
    1. Raises ScaleError (an _idx.dds / _uv.uvb set, a file missing or unreadable, names that would clash)."""
    if float(s) == 1:
        return None
    files = _files(folder)
    main = files.get(main_name.lower())
    if not main:
        raise ScaleError("the sprite folder has no %s" % main_name)
    if has_idx_pair(folder, main):
        raise ScaleError("%s draws from its _idx.dds / _uv.uvb pair, which can't be scaled yet" % main)
    path = os.path.join(folder, main)
    try:
        with open(path, "rb") as fh:
            opd = opdfile.read(fh.read())
    except (OSError, opdfile.OpdError) as ex:
        raise ScaleError("%s can't be read (%s)" % (main, ex))
    pages, header, old_files = {}, None, []
    for name, _ in opd.pages:
        f = _page_file(files, name)
        if not f:
            raise ScaleError("%s names the page %s, which its folder lacks" % (main, name))
        p = os.path.join(folder, f)
        try:
            pages[name] = sprites.read_csr(p)
            if header is None:
                with open(p, "rb") as fh:
                    try:
                        header = csrcol.read_csr(fh.read())[1]
                    except csrcol.ArtError:
                        pass
        except (OSError, ValueError) as ex:
            raise ScaleError("the page %s can't be read (%s)" % (f, ex))
        old_files.append(f)
    stem = main.rsplit(".", 1)[0]
    try:
        new, new_pages = scale_opd(opd, pages, s, stem)
        data = new.write()
        blobs = {n + ".csr": csrcol.write_csr(px, header) for n, px in new_pages.items()}
    except (opdfile.OpdError, csrcol.ArtError) as ex:
        raise ScaleError("%s can't be scaled (%s)" % (main, ex))
    # pages another .opd in the folder still names stay
    keep = set()
    for f in files.values():
        if f.lower().endswith(".opd") and f != main:
            try:
                other = sprites.Opd(os.path.join(folder, f))
            except (OSError, ValueError, IndexError):
                continue
            for _, kind, text in other.name_fields:
                if kind == "page":
                    pf = _page_file(files, text)
                    if pf:
                        keep.add(pf)
    gone = [f for f in dict.fromkeys(old_files) if f not in keep]
    clash = [n for n in blobs if n.lower() in files and files[n.lower()] not in gone]
    if clash:
        raise ScaleError("the scaled pages of %s would overwrite %s" % (main, clash[0]))
    info = {"pages_before": len(opd.pages), "pages_after": len(new_pages), "pages": sorted(blobs)}
    if dry:
        return info
    for f in gone:
        os.remove(os.path.join(folder, f))
    for n, b in blobs.items():
        with open(os.path.join(folder, n), "wb") as fh:
            fh.write(b)
    with open(path, "wb") as fh:
        fh.write(data)
    return info
