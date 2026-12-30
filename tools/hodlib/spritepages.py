"""Repainting an enemy's sprite pages: f_*.csr pages (128x128 and similar, 4 bits per pixel) as indexed PNGs.

A page holds palette indices (0-15; 0 is transparent); which 16-colour palette row a pixel is drawn with comes from
the frame part that uses it (hodlib/sprites.py). So a page goes out as an indexed PNG whose palette is the row its
parts use most (for a recognisable picture) and comes back as the indices the picture holds: any paint program that
keeps an indexed image's indices (Aseprite, GraphicsGale, GIMP in indexed mode, Paint.NET with an indexed plugin)
can repaint it, and the frames, hitboxes and animations stay the game's.
"""
import io
import os
import struct

import numpy as np

from . import saveio
from .sprites import CSR_PIXELS, Opd, parse_col, read_csr


class PageError(ValueError):
    pass


def pages_of(folder):
    """[{file, w, h, rows: {row: pixel count}, main_row}] of the csr pages a sprite folder's opd files use."""
    files = {f.lower(): f for f in os.listdir(folder)}
    usage = {}
    for f in sorted(files.values()):
        if not f.lower().endswith(".opd"):
            continue
        try:
            o = Opd(os.path.join(folder, f))
        except (OSError, ValueError, struct.error, IndexError):
            continue
        names = []
        for n in o.pages:
            low = n.lower()
            cand = files.get(low) or files.get(low + ".csr") or next(
                (v for k, v in files.items() if k.endswith(".csr") and k.startswith(low)), None)
            names.append(cand)
        for fr in o.frames:
            for pt in fr.parts:
                if pt.page < len(names) and names[pt.page]:
                    rows = usage.setdefault(names[pt.page], {})
                    rows[pt.pal] = rows.get(pt.pal, 0) + pt.w * pt.h
    out = []
    for f in sorted(v for k, v in files.items() if k.endswith(".csr")):
        a = read_csr(os.path.join(folder, f))
        rows = usage.get(f, {})
        out.append({"file": f, "w": int(a.shape[1]), "h": int(a.shape[0]), "rows": {str(k): v for k, v in sorted(rows.items())},
                    "main_row": max(rows, key=rows.get) if rows else 0})
    return out


def page_png(csr_path, col_bytes, row):
    """An indexed PNG of a page, drawn with palette row `row` of the bank (index 0 transparent)."""
    from PIL import Image
    idx = read_csr(csr_path)
    pal = parse_col(col_bytes)
    row = row % len(pal)
    img = Image.fromarray(idx.astype(np.uint8), "P")
    rgb = pal[row][:, :3].reshape(-1).tolist()
    img.putpalette(rgb + [0, 0, 0] * (256 - 16))
    buf = io.BytesIO()
    img.save(buf, "PNG", transparency=0)
    return buf.getvalue()


def png_indices(png_bytes, w, h):
    """The palette indices of a repainted page picture (it must stay indexed, the page's size, indices 0-15)."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(png_bytes)) as im:
            if im.width * im.height > 4096 * 4096:
                raise PageError("the picture is too large")
            if im.mode not in ("P", "L"):
                raise PageError("the picture is not indexed any more (it is %s): keep it as an indexed (palette) "
                                "picture when painting, so each pixel keeps its colour number" % im.mode)
            if im.size != (w, h):
                raise PageError("the picture is %dx%d; this page is %dx%d" % (im.width, im.height, w, h))
            a = np.asarray(im, dtype=np.uint8)
    except PageError:
        raise
    except Exception as e:  # noqa: BLE001  (not a picture PIL can read)
        raise PageError("the picture cannot be read (%s)" % e)
    if int(a.max(initial=0)) > 15:
        raise PageError("the picture uses colour number %d: a page has colours 0-15 only (0 is transparent)" % int(a.max()))
    return a


def csr_with(csr_bytes, indices):
    """The csr file with its pixels replaced by `indices` (h, w)."""
    d = bytearray(csr_bytes)
    w, h = struct.unpack_from(">HH", d, 0x20)
    if not w or not h:
        w = h = 128
    if indices.shape != (h, w):
        raise PageError("page size mismatch")
    flat = indices.reshape(-1)
    packed = (flat[0::2] << 4) | flat[1::2]
    d[CSR_PIXELS:CSR_PIXELS + len(packed)] = packed.astype(np.uint8).tobytes()
    return bytes(d)


def apply_pages(folder, pages, src_dir):
    """Write repainted pages ({csr file: picture file in src_dir}) into a sprite folder."""
    files = {f.lower(): f for f in os.listdir(folder)}
    for csr, pic in (pages or {}).items():
        real = files.get(csr.lower())
        if not real:
            raise PageError("%s has no page %s" % (os.path.basename(folder), csr))
        path = os.path.join(folder, real)
        raw = open(path, "rb").read()
        w, h = struct.unpack_from(">HH", raw, 0x20)
        idx = png_indices(open(os.path.join(src_dir, pic), "rb").read(), w or 128, h or 128)
        saveio.write_new(path, csr_with(raw, idx))
