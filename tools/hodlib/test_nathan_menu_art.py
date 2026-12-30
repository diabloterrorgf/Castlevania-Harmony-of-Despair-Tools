"""Nathan's menu art (hodlib/nathan_menu_art.py), byte for byte against Dana's own builder.

Dana's tools are never run (CVHDmods rule: read, never execute). DANA below is a line-for-line transcription of
work/cvhdmods_dl/x/CVHDmods-main/mods/nathan/tools/make_menu_art.py (cutout .. build; the preview sheet and the
hodpaths bootstrap left out: nothing reads them) and of make_nathan_package.py:89-97 menu() with its MENU_CROPS. The
only other changes: paths are parameters, Simon's slot-09 textures stand for the clone's slot-11 copies (the clone
copies them byte for byte, make_nathan_package.py:51-73), and the frame panels are looked for in the base game's
data/menu and the DLC folders' data/menu (Dana's rglob over his extracted assets).

The module rebuilds the ten-panel face-panel frame mask from Simon's panel and the base game's five (Dana's rule),
less the 131 stored positions nm.FRAME_REMOVED, checked against nm.FRAME_MASK_SHA256. The real-file part shows: the
four outputs are Dana's builder on all ten panels byte for byte; the 131 positions and the mask's hash regenerate
from the ten real panels; Dana's builder on the base game's five panels differs, while the module's output with
Simon's DLC as the only DLC is unchanged; a changed base panel is refused; and the outputs' hashes for the current
older copies (pinned here only, Pillow 13.0.0). The synthetic part records a synthetic mask and positions in nm
(recorded()) and makes panels whose Dana's rule gives them.

  .venv/Scripts/python.exe -I tools/hodlib/test_nathan_menu_art.py
Synthetic checks always (also against the transcription); with Dana's portrait and the game's files (paths.json, as
gamepaths.detect() finds them), the full byte match. Nothing is written but a temp folder.
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gamepaths, nathan_menu_art as nm  # noqa: E402

try:
    from PIL import Image, ImageChops
except ImportError:
    Image = None

PORTRAIT = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan", "art", "menu",
                        "nathan_menu_art.png")
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", exc=nm.NathanMenuArtError):
    try:
        fn()
    except exc as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    SLOT = 11  # menu index = character ID - 1
    IDENT = '000000000000000000000000000000000C00001758'
    MENU_CROPS = '{"select":[0,0,1,1],"panel":[0.064,0.124,0.489,0.409],"face":[0.170,0.205,0.362,0.376]}'

    @staticmethod
    def whiteness(c):
        return min(c[:3])

    @staticmethod
    def cutout(src):
        from collections import deque
        im = Image.open(src).convert('RGB')
        w, h = im.size
        px = im.load()
        bg = [[False] * w for _ in range(h)]
        q = deque((x, y) for x in range(w) for y in (0, h - 1))
        q.extend((x, y) for y in range(h) for x in (0, w - 1))
        while q:
            x, y = q.popleft()
            if bg[y][x] or DANA.whiteness(px[x, y]) < 228:
                continue
            bg[y][x] = True
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < w and 0 <= ny < h and not bg[ny][nx]:
                    q.append((nx, ny))
        seen = [[False] * w for _ in range(h)]
        for sy in range(h):
            for sx in range(w):
                if bg[sy][sx] or seen[sy][sx] or DANA.whiteness(px[sx, sy]) < 235:
                    continue
                comp, q = [], deque([(sx, sy)])
                seen[sy][sx] = True
                while q:
                    x, y = q.popleft()
                    comp.append((x, y))
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and not bg[ny][nx] \
                                and DANA.whiteness(px[nx, ny]) >= 235:
                            seen[ny][nx] = True
                            q.append((nx, ny))
                if len(comp) >= 150 and sum(DANA.whiteness(px[x, y]) >= 250 for x, y in comp) >= 0.9 * len(comp):
                    for x, y in comp:
                        bg[y][x] = True
        out = Image.new('RGBA', (w, h))
        op = out.load()
        for y in range(h):
            for x in range(w):
                r, g, b = px[x, y]
                if bg[y][x]:
                    op[x, y] = (r, g, b, 0)
                    continue
                a = 255
                if any(0 <= x + dx < w and 0 <= y + dy < h and bg[y + dy][x + dx]
                       for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                    wv = DANA.whiteness((r, g, b))
                    if wv > 170:
                        a = max(0, min(255, int((255 - wv) * 255 / 85)))
                op[x, y] = (r, g, b, a)
        return out

    @staticmethod
    def read_dds(path):
        d = Path(path).read_bytes()
        h, w = struct.unpack_from('<II', d, 12)
        a, r, g, b = (Image.frombytes('L', (w, h), d[128 + i::4]) for i in range(4))
        return d[:128], Image.merge('RGBA', (r, g, b, a))

    @staticmethod
    def write_dds(img, header, dst):
        r, g, b, a = img.split()
        Path(dst).write_bytes(header + Image.merge('RGBA', (a, r, g, b)).tobytes())

    @staticmethod
    def fit(img, box_w, box_h):
        s = min(box_w / img.width, box_h / img.height)
        return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)

    @staticmethod
    def trim(img):
        return img.crop(img.getbbox())

    @staticmethod
    def scale_alpha(img, factor):
        r, g, b, a = img.split()
        return Image.merge('RGBA', (r, g, b, a.point(lambda v: int(v * factor))))

    @staticmethod
    def fade_bottom(img, rows):
        r, g, b, a = img.split()
        a = a.copy()
        ap = a.load()
        for y in range(max(0, img.height - rows), img.height):
            k = (img.height - y) / rows
            for x in range(img.width):
                ap[x, y] = int(ap[x, y] * k)
        return Image.merge('RGBA', (r, g, b, a))

    @staticmethod
    def alpha_box(img, threshold=24):
        return img.split()[3].point(lambda v: 255 if v > threshold else 0).getbbox()

    @staticmethod
    def load_art(src):
        im = Image.open(src)
        if im.mode in ('RGBA', 'LA', 'PA') or 'transparency' in im.info:
            rgba = im.convert('RGBA')
            if rgba.split()[3].getextrema()[0] < 255:
                return rgba
        return DANA.cutout(src)

    @staticmethod
    def build(src, ref_dir, out_dirs, crops, frame_refs):
        SLOT = DANA.SLOT
        read_dds, fit, trim, alpha_box = DANA.read_dds, DANA.fit, DANA.trim, DANA.alpha_box
        art = DANA.load_art(src)
        w, h = art.size
        frac = lambda box: art.crop((int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3])))  # noqa
        results, headers = {}, {}
        refs = {n: read_dds(Path(ref_dir) / f'{n}{SLOT:02d}.dds') for n in ('chara_SEL', 'ui_chara', 'ui_face', 'g_face')}
        for n, (hdr, _) in refs.items():
            headers[n] = hdr

        ref = refs['chara_SEL'][1]
        bx0, by0, bx1, by1 = alpha_box(ref)
        fig = fit(trim(frac(crops['select'])), bx1 - bx0, by1 - by0)
        fig = DANA.fade_bottom(fig, max(1, fig.height // 7))
        c = Image.new('RGBA', ref.size, (0, 0, 0, 0))
        c.alpha_composite(fig, (bx0 + (bx1 - bx0 - fig.width) // 2, by0))
        results['chara_SEL'] = c

        ref = refs['ui_chara'][1]
        bx0, by0, bx1, by1 = alpha_box(ref, 8)
        level = max(ref.split()[3].getextrema()[1], 1) / 255
        fig = fit(trim(art), ref.width, ref.height - by0)
        c = Image.new('RGBA', ref.size, (0, 0, 0, 0))
        c.alpha_composite(DANA.scale_alpha(fig, level), ((ref.width - fig.width) // 2, ref.height - fig.height))
        results['ui_chara'] = c

        ref = refs['ui_face'][1]
        portrait = fit(frac(crops['panel']), ref.width, ref.height)
        c = Image.new('RGBA', ref.size, (0, 0, 0, 0))
        c.alpha_composite(portrait, ((ref.width - portrait.width) // 2, ref.height - portrait.height))
        others = [read_dds(p)[1].load() for p in frame_refs]
        rp = ref.load()
        frame = Image.new('RGBA', ref.size, (0, 0, 0, 0))
        fp = frame.load()
        for y in range(ref.height):
            for x in range(ref.width):
                r, g, b, a = rp[x, y]
                if a < 200:
                    continue
                if all(o[x, y][3] >= 200 and max(abs(o[x, y][i] - (r, g, b)[i]) for i in range(3)) <= 20
                       for o in others):
                    fp[x, y] = (r, g, b, a)
        fa = frame.split()[3].load()
        W, H = ref.size

        def first_hit(points):
            for i, (x, y) in enumerate(points):
                if fa[x, y] > 0:
                    return i
            return None

        def median(vals):
            vals = sorted(v for v in vals if v is not None)
            return vals[len(vals) // 2]
        cols = [int(W * k / 10) for k in range(3, 8)]
        rows = [int(H * k / 10) for k in range(3, 8)]
        bottom = H // 2 + median(first_hit([(x, y) for y in range(H // 2, H)]) for x in cols)
        top = H // 2 - median(first_hit([(x, y) for y in range(H // 2, -1, -1)]) for x in cols)
        right = W // 2 + median(first_hit([(x, y) for x in range(W // 2, W)]) for y in rows)
        left = W // 2 - median(first_hit([(x, y) for x in range(W // 2, -1, -1)]) for y in rows)
        inner = (left + 1, top + 1, right, bottom)   # right/bottom exclusive
        clip = Image.new('L', ref.size, 0)
        clip.paste(255, inner)
        r_, g_, b_, a_ = c.split()
        c = Image.merge('RGBA', (r_, g_, b_, ImageChops.multiply(a_, clip)))
        c.alpha_composite(frame)
        DANA.printed = inner                          # print('face panel frame interior', inner)
        results['ui_face'] = c

        ref = refs['g_face'][1]
        bx0, by0, bx1, by1 = alpha_box(ref)
        face = fit(frac(crops['face']), bx1 - bx0, by1 - by0)
        c = Image.new('RGBA', ref.size, (0, 0, 0, 0))
        c.alpha_composite(face, (bx0 + (bx1 - bx0 - face.width) // 2, by0 + (by1 - by0 - face.height) // 2))
        r, g, b, a = c.split()
        results['g_face'] = Image.merge('RGBA', (r, g, b, ImageChops.multiply(a, ref.split()[3])))

        for n, img in results.items():
            for d in out_dirs:
                DANA.write_dds(img, headers[n], Path(d) / f'{n}{SLOT:02d}.dds')

    @staticmethod
    def main(src, ref_dir, out_dirs, frame_refs, crops_json):
        """make_menu_art.py __main__ with argv[5] (frame_refs) and argv[6] (crops) given."""
        crops = {
            'select': (0.0, 0.0, 1.0, 0.66),
            'panel': (0.255, 0.0, 0.922, 0.281),
            'face': (0.472, 0.069, 0.739, 0.219),
        }
        crops.update({k: tuple(v) for k, v in json.loads(crops_json).items()})
        DANA.build(src, ref_dir, out_dirs, crops, frame_refs)

    @staticmethod
    def menu(portrait, simon_menu, assets_menus, tmp):
        """make_nathan_package.menu(): Simon's menu art as the clone's slot-11 copies, the frame refs, the builder."""
        refs = sorted(p for m in assets_menus for p in Path(m).rglob('ui_face*.dds')
                      if DANA.IDENT not in p.as_posix() and p.name != 'ui_face09.dds')
        reference = Path(tmp) / 'out' / 'data' / 'menu'
        reference.mkdir(parents=True)
        for n in ('chara_SEL', 'ui_chara', 'ui_face', 'g_face'):
            shutil.copyfile(Path(simon_menu) / f'{n}09.dds', reference / f'{n}11.dds')
        work = Path(tmp) / 'out_menu_reference'
        shutil.copytree(reference, work)
        try:
            DANA.main(portrait, work, [reference], [str(p) for p in refs], DANA.MENU_CROPS)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return {f'data/menu/{n}11.dds': (reference / f'{n}11.dds').read_bytes()
                for n in ('chara_SEL', 'ui_chara', 'ui_face', 'g_face')}, refs


# =========================================================================== synthetic
def dds_bytes(img, header_tag=0):
    """A menu-style A8R8G8B8 texture (header as the game's: pitch flag and the DXGI-ish reserved byte varied)."""
    w, h = img.size
    hdr = bytearray(128)
    hdr[0:4] = b"DDS "
    struct.pack_into("<7I", hdr, 4, 124, 0x81007, h, w, w * 4, 0, 0)
    struct.pack_into("<8I", hdr, 76, 32, 0x41, 0, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000)
    struct.pack_into("<I", hdr, 108, 0x1000)
    hdr[0x24] = header_tag & 0xFF
    r, g, b, a = img.convert("RGBA").split()
    return bytes(hdr) + Image.merge("RGBA", (a, r, g, b)).tobytes()


def synth_panel(seed, frame=True, size=(40, 30)):
    """A face panel: a shared two-pixel ornamental border (same for every character) around a per-character face."""
    W, H = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    px = im.load()
    for y in range(H):
        for x in range(W):
            edge = min(x, y, W - 1 - x, H - 1 - y)
            if frame and edge in (2, 3):
                px[x, y] = (90 + (x * 3) % 7, 60, 30, 255)
            elif edge > 3:
                px[x, y] = ((x * 11 + seed * 53) % 256, (y * 17 + seed * 29) % 256, (seed * 71) % 256, 255)
            elif edge < 2:
                px[x, y] = (200, 190, 40, 120 + seed * 10)
    if frame:
        px[1, 1] = (90, 60, 30, 255)       # a corner ornament
    return im


def syn_frame():
    """A synthetic ten-panel frame mask of nm.FRAME_SIZE whose Dana interior is nm.FRAME_INTERIOR: two-pixel border
    lines just outside it and a corner ornament."""
    w, h = nm.FRAME_SIZE
    left, top, right, bottom = nm.FRAME_INTERIOR
    m = np.zeros((h, w), bool)
    m[top - 2:bottom + 2, left - 2:left] = True
    m[top - 2:bottom + 2, right:right + 2] = True
    m[top - 2:top, left - 2:right + 2] = True
    m[bottom:bottom + 2, left - 2:right + 2] = True
    m[3:12, 4:14] = True
    return m


# Synthetic "removed" positions: frame under the base panels only (off Dana's scan lines, outside the low corner).
SYN_SPECKS = tuple(sorted(y * nm.FRAME_SIZE[0] + x for x, y in ((100, 50), (101, 50), (250, 200), (45, 180),
                                                                    (300, 5), (5, 230))))


def syn_base_frame():
    m = syn_frame().reshape(-1).copy()
    m[list(SYN_SPECKS)] = True
    return m.reshape(syn_frame().shape)


@contextlib.contextmanager
def recorded(mask, removed):
    """Record a synthetic ten-panel mask and removed positions in nm for the duration."""
    names = ("FRAME_MASK_SHA256", "FRAME_MASK_PIXELS", "FRAME_REMOVED", "FRAME_REMOVED_SHA256")
    old = {k: getattr(nm, k) for k in names}
    packed = nm.pack_frame_mask(mask)
    new = dict(zip(names, (packed["sha256"], packed["pixels"], tuple(removed), nm.positions_sha256(removed))))
    try:
        for k, v in new.items():
            setattr(nm, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(nm, k, v)


def synth_simon_panel(low_corner=True):
    """A Simon-sized face panel (nm.FRAME_SIZE), opaque, every pixel a different colour; with low_corner the frame
    positions in the top-left 40x40 corner get alpha 150 (Dana's rule leaves them out)."""
    w, h = nm.FRAME_SIZE
    y, x = np.mgrid[0:h, 0:w]
    a = np.stack([(x * 7) % 256, (y * 5) % 256, ((x + y) * 3) % 256, np.full_like(x, 255)], -1).astype(np.uint8)
    if low_corner:
        a[(x < 40) & (y < 40) & syn_frame(), 3] = 150
    return Image.fromarray(a, "RGBA")


def synth_other_panels(simon, n=3, mask=None):
    """Panels that share exactly Simon's pixels at the mask positions (syn_frame() unless given), every other
    pixel 128 off in red."""
    mask = syn_frame() if mask is None else mask
    s = np.asarray(simon)
    out = []
    for k in range(n):
        o = s.copy()
        o[..., 3] = 255
        o[~mask, 0] = (o[~mask, 0].astype(np.int16) + 128).astype(np.uint8)
        o[~mask, 1] = (o[~mask, 1].astype(np.int16) + k * 9).astype(np.uint8)
        out.append(dds_bytes(Image.fromarray(o, "RGBA")))
    return out


def synth_refs():
    sel = Image.new("RGBA", (64, 80), (0, 0, 0, 0))
    sel.paste((120, 30, 30, 255), (14, 6, 50, 70))
    sel.paste((10, 10, 10, 20), (5, 2, 60, 78))          # faint pixels outside the >24 box
    sel.paste((120, 30, 30, 255), (14, 6, 50, 70))
    chara = Image.new("RGBA", (64, 80), (0, 0, 0, 0))
    chara.paste((80, 80, 160, 90), (10, 20, 54, 80))
    chara.paste((80, 80, 160, 5), (0, 4, 64, 20))
    face = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
    fp = face.load()
    for y in range(24):
        for x in range(24):
            d = (x - 11.5) ** 2 + (y - 11.5) ** 2
            if d < 100:
                fp[x, y] = (255, 255, 255, 255 if d < 81 else 128)
    return {"chara_SEL": dds_bytes(sel, 1), "ui_chara": dds_bytes(chara, 2),
            "ui_face": dds_bytes(synth_simon_panel(), 3), "g_face": dds_bytes(face, 4)}


def synth_portrait(kind):
    """kind 'alpha': a figure on transparency; 'white': the same on white, anti-aliased edge, an enclosed pure-white
    area (cut out) and a small enclosed white spot (kept); 'palette': a P image with a transparent index."""
    W, H = 60, 72
    im = Image.new("RGB", (W, H), (255, 255, 255))
    px = im.load()
    for y in range(6, 68):
        for x in range(12, 50):
            px[x, y] = ((x * 5) % 200, (y * 3) % 200, 90)
    for y in range(20, 40):              # enclosed pure white, 20 x 10 = 200 px
        for x in range(20, 30):
            px[x, y] = (255, 255, 255)
    for y in range(50, 54):              # small enclosed white spot (16 px): kept
        for x in range(36, 40):
            px[x, y] = (252, 252, 252)
    for y in range(6, 68):               # an anti-aliased right edge
        px[50, y] = (230, 220, 200)
        px[51, y] = (245, 240, 236)
    if kind == "white":
        out = im
    elif kind == "alpha":
        out = im.convert("RGBA")
        op = out.load()
        for y in range(H):
            for x in range(W):
                if not (12 <= x < 52 and 6 <= y < 68):
                    op[x, y] = (0, 0, 0, 0)
        op[51, 30] = (245, 240, 236, 100)
    else:
        out = im.convert("P", palette=Image.ADAPTIVE, colors=64)
        out.info["transparency"] = out.getpixel((0, 0))
    b = io.BytesIO()
    out.save(b, "PNG", **({"transparency": out.info["transparency"]} if kind == "palette" else {}))
    return b.getvalue()


def dana_on(tmp, portrait, reference, frames, crops_json=None):
    """The transcription on synthetic inputs (written to tmp)."""
    tmp = Path(tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "ref").mkdir(parents=True)
    (tmp / "out").mkdir()
    (tmp / "portrait.png").write_bytes(portrait)
    for n, b in reference.items():
        (tmp / "ref" / ("%s11.dds" % n)).write_bytes(b)
    fpaths = []
    for i, b in enumerate(frames):
        p = tmp / ("ui_face%02d.dds" % i)
        p.write_bytes(b)
        fpaths.append(str(p))
    DANA.main(tmp / "portrait.png", tmp / "ref", [tmp / "out"], fpaths, crops_json or DANA.MENU_CROPS)
    return {"data/menu/%s11.dds" % n: (tmp / "out" / ("%s11.dds" % n)).read_bytes() for n in nm.NAMES}


def synthetic(tmp):
    reference = synth_refs()
    simon = nm._read_dds(reference["ui_face"], "simon")[1]
    frames = synth_other_panels(simon)     # "the ten panels": Dana's rule gives syn_frame(), less the low corner
    base = dict(zip(nm.BASE_SLOTS, synth_other_panels(simon, 5, syn_base_frame())))   # "the base five": + specks
    target, _ = nm.frame_mask_from_panels(reference["ui_face"], frames)
    check(np.array_equal(target, syn_frame() & (np.asarray(simon)[..., 3] >= 200)) and
          not np.array_equal(target, syn_frame()),
          "generator: Simon's pixels under alpha 200 are not frame (Dana's rule)")
    removed = nm.frame_removed_from_panels(reference["ui_face"], [base[k] for k in nm.BASE_SLOTS], frames)
    check(removed == SYN_SPECKS, "frame_removed_from_panels gives the positions only the base panels share")
    raises(lambda: nm.frame_removed_from_panels(reference["ui_face"], frames, [base[k] for k in nm.BASE_SLOTS]),
           "frame_removed_from_panels: a ten-panel mask outside the base one is refused", "not inside")
    portrait = synth_portrait("alpha")
    raises(lambda: nm.build(portrait, reference, base), "panels other than the recorded copies are refused "
           "(the real recorded mask)", "differ from the copies the frame was recorded with; differing: ui_face09")
    with recorded(target, removed):
        _synthetic(tmp, reference, base, frames, target)


def _synthetic(tmp, reference, base, frames, target):
    for kind in ("alpha", "white", "palette"):
        portrait = synth_portrait(kind)
        files, rep = nm.build(portrait, reference, base)
        dana = dana_on(os.path.join(tmp, "s_" + kind), portrait, reference, frames)
        check(files == dana, "synthetic %s portrait: the four textures byte for byte as the transcription on the "
              "'ten' panels" % kind)
        check(tuple(rep["face_panel_interior"]) == DANA.printed == nm.FRAME_INTERIOR,
              "synthetic %s: face panel interior %r as Dana's print" % (kind, DANA.printed))
    crops = {"select": [0, 0.1, 1, 0.66], "panel": [0.255, 0.0, 0.922, 0.281], "face": [0.472, 0.069, 0.739, 0.219]}
    portrait = synth_portrait("alpha")
    files, _ = nm.build(portrait, reference, base, crops)
    check(files == dana_on(os.path.join(tmp, "s_crops"), portrait, reference, frames, json.dumps(crops)),
          "synthetic: other crops byte for byte as the transcription")
    check(set(files) == {"data/menu/chara_SEL11.dds", "data/menu/ui_chara11.dds", "data/menu/ui_face11.dds",
                         "data/menu/g_face11.dds"}, "the four slot-11 file names")
    check(all(files[nm.output_name(n)][:128] == reference[n][:128] for n in nm.NAMES), "each header is its reference's")
    check(not rep["portrait_is_danas"] and not rep["reference_as_recorded"] and not rep["base_faces_as_recorded"],
          "the report tells synthetic inputs apart")
    check(rep["frame_mask_sha256"] == nm.FRAME_MASK_SHA256, "the report names the recorded frame mask")

    # ------------------------------------------------------------ the rebuilt frame mask
    mask = nm.frame_mask(reference["ui_face"], base)
    packed = nm.pack_frame_mask(mask)
    check(np.array_equal(mask, target) and packed["size"] == nm.FRAME_SIZE and
          packed["pixels"] == nm.FRAME_MASK_PIXELS and packed["sha256"] == nm.FRAME_MASK_SHA256,
          "frame_mask: Dana's rule over Simon + the base five, less the stored positions, is the recorded mask")
    check(nm._frame_interior(nm._mask_image(mask)) == nm.FRAME_INTERIOR,
          "Dana's interior scan of the mask is FRAME_INTERIOR %r" % (nm.FRAME_INTERIOR,))
    raises(lambda: nm.frame_mask_from_panels(reference["ui_face"], []), "generator: no other panels is refused",
           "at least one")
    raises(lambda: nm.frame_mask_from_panels(reference["ui_face"], [dds_bytes(synth_panel(1, size=(42, 30)))]),
           "generator: a panel of another size is refused", "42x30")
    raises(lambda: nm.frame_mask_from_panels(dds_bytes(synth_panel(9)), [dds_bytes(synth_panel(1, frame=False))]),
           "generator: panels that share no border are refused", "no frame line")

    # changed or missing base panels: refused cleanly
    def changed(slot, pos, alpha=0):
        b = bytearray(base[slot])
        b[128 + 4 * pos] = alpha                       # the A byte of that pixel
        return {**base, slot: bytes(b)}
    speck = nm.FRAME_REMOVED[2]
    frame_pos = int(np.flatnonzero(target.reshape(-1))[100])
    raises(lambda: nm.build(portrait, reference, changed(5, speck)),
           "a base panel that no longer shares a stored position is refused", "a stored position is not frame")
    raises(lambda: nm.build(portrait, reference, changed(1, frame_pos)),
           "a base panel that no longer shares a frame pixel is refused", "frame pixels, sha256")
    raises(lambda: nm.build(portrait, reference, changed(1, frame_pos)),
           "the refusal names the base panels that differ from the recorded copies", "ui_face01.dds (base game)")
    raises(lambda: nm.build(portrait, reference, {k: v for k, v in base.items() if k != 6}),
           "a missing base panel is refused", "needs exactly the base game's")
    raises(lambda: nm.build(portrait, reference, {**base, 2: None}), "a base panel that is not bytes is refused",
           "ui_face02.dds: not file bytes")
    raises(lambda: nm.build(portrait, reference, {**base, 5: dds_bytes(synth_panel(1, size=(42, 30)))}),
           "a base panel of another size is refused", "ui_face05.dds: 42x30")
    raises(lambda: nm.build(portrait, reference, list(base.values())), "base panels not given by slot are refused",
           "needs exactly")
    old = nm.FRAME_REMOVED
    try:
        nm.FRAME_REMOVED = old[:-1] + (old[-1] + 1,)
        raises(lambda: nm.build(portrait, reference, base), "damaged stored positions are refused (sha256)",
               "positions are damaged")
        nm.FRAME_REMOVED = tuple(reversed(old))
        raises(lambda: nm.build(portrait, reference, base), "unsorted stored positions are refused",
               "positions are damaged")
    finally:
        nm.FRAME_REMOVED = old

    # ------------------------------------------------------------ errors
    bad = nm.NathanMenuArtError
    raises(lambda: nm.build(b"GIF89a....", reference, base), "a portrait that is not a PNG is refused", "not a PNG")
    raises(lambda: nm.build(b"\x89PNG\r\n\x1a\n" + b"\0" * 40, reference, base), "a broken PNG is refused",
           "unreadable PNG")
    big = io.BytesIO()
    Image.new("RGBA", (4097, 2), (0, 0, 0, 0)).save(big, "PNG")
    raises(lambda: nm.build(big.getvalue(), reference, base), "an oversized portrait is refused", "out of range")
    empty = io.BytesIO()
    Image.new("RGBA", (30, 30), (0, 0, 0, 0)).save(empty, "PNG")
    raises(lambda: nm.build(empty.getvalue(), reference, base), "a fully transparent portrait is refused", "empty")
    raises(lambda: nm.build(portrait, dict(reference, ui_face=None), base),
           "a reference that is not bytes is refused", "not file bytes")
    raises(lambda: nm.build(portrait, {k: v for k, v in reference.items() if k != "g_face"}, base),
           "a missing reference texture is refused", "g_face09.dds")
    raises(lambda: nm.build(portrait, dict(reference, g_face=b"XXXX" + reference["g_face"][4:]), base),
           "a reference that is not a DDS is refused", "not a DDS")
    raises(lambda: nm.build(portrait, dict(reference, g_face=reference["g_face"][:-4]), base),
           "a short reference payload is refused", "pixel bytes")
    raises(lambda: nm.build(portrait, dict(reference, g_face=reference["g_face"] + b"\0" * 16), base),
           "a reference with extra levels is refused", "one level")
    dxt = bytearray(reference["g_face"])
    struct.pack_into("<I", dxt, 80, 0x4)
    dxt[84:88] = b"DXT1"
    raises(lambda: nm.build(portrait, dict(reference, g_face=bytes(dxt)), base),
           "a compressed reference is refused", "A8R8G8B8")
    raises(lambda: nm.build(portrait, dict(reference, ui_face=dds_bytes(synth_panel(9))), base),
           "a Simon face panel of another size than the stored frame is refused", "the face-panel frame is for")
    no_box = dds_bytes(Image.new("RGBA", (8, 8), (9, 9, 9, 20)))
    raises(lambda: nm.build(portrait, dict(reference, chara_SEL=no_box), base),
           "a select reference without a figure box is refused", "chara_SEL09.dds")
    raises(lambda: nm.build(portrait, reference, base, {"select": (0, 0, 1, 1)}), "missing crops are refused",
           "exactly")
    raises(lambda: nm.build(portrait, reference, base, dict(nm.CROPS, face=(0.5, 0.2, 0.4, 0.3))),
           "an inverted crop is refused", "face is not a box")
    raises(lambda: nm.build(portrait, reference, base, dict(nm.CROPS, panel=(0, 0, 1.2, 1))),
           "a crop outside the portrait is refused", "panel is not a box")
    raises(lambda: nm.build(portrait, reference, base, dict(nm.CROPS, panel=(0, 0, True, 1))),
           "a crop with a non-number is refused", "four numbers")
    for key, box in (("face", (0.5, 0.2, 0.505, 0.3)), ("panel", (0.1, 0.40, 0.5, 0.401)),
                     ("select", (0.0, 0.0, 0.01, 1.0))):
        raises(lambda: nm.build(portrait, reference, base, dict(nm.CROPS, **{key: box})),
               "a %s crop under one pixel of the 60x72 portrait is refused (not a ZeroDivisionError)" % key,
               "%s is under one pixel" % key)

    # ------------------------------------------------------------ find_inputs on a made-up install
    root = Path(tmp) / "install"
    gd, cr = root / "assets", root / "user"
    (gd / "data" / "menu").mkdir(parents=True)
    dlc = cr / nm.CONTENT_SUB
    for slot in nm.BASE_SLOTS:
        (gd / "data" / "menu" / ("ui_face%02d.dds" % slot)).write_bytes(base[slot])
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "an install without a DLC folder is refused", "Simon Belmont")
    dlc.mkdir(parents=True)
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "an install without Simon's DLC is refused", "package15.dat")
    raises(lambda: nm.find_inputs(str(root / "nope"), str(cr)), "a missing game folder is refused", "not found")
    simon_dir = dlc / "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58"
    (simon_dir / "data" / "menu").mkdir(parents=True)
    for n in nm.NAMES[:3]:
        (simon_dir / "data" / "menu" / ("%s09.dds" % n)).write_bytes(reference[n])
    # a third-party folder with Simon's names but not package 15, and our own package claiming 15: both ignored
    third = dlc / "ABCDEF0000000000000000000000000000000000FF" / "data" / "menu"
    third.mkdir(parents=True)
    ours = dlc / "HoDGameMod_01"
    (ours / "data" / "menu").mkdir(parents=True)
    (ours / "000info").mkdir()
    (ours / "000info" / "package15.dat").write_bytes(b"x")
    for n in nm.NAMES:
        (third / ("%s09.dds" % n)).write_bytes(dds_bytes(synth_panel(4)))
        (ours / "data" / "menu" / ("%s09.dds" % n)).write_bytes(dds_bytes(synth_panel(5)))
        (gd / "data" / "menu" / ("%s09.dds" % n)).write_bytes(dds_bytes(synth_panel(6)))
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "Simon's textures only from package 15's folder (not found "
           "elsewhere: base game, third-party or our own packages)", "package15.dat")
    (simon_dir / "000info").mkdir()
    (simon_dir / "000info" / "package15.dat").write_bytes(b"x")
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "a texture missing from Simon's folder is refused",
           "g_face09.dds not found in Simon Belmont's DLC package folder")
    (simon_dir / "data" / "menu" / "g_face09.dds").write_bytes(reference["g_face"])
    # the base panels only from the base game's data/menu (copies in DLC folders are not taken)
    (gd / "data" / "menu" / "ui_face05.dds").unlink()
    for d in (simon_dir / "data" / "menu", ours / "data" / "menu", third):
        (d / "ui_face05.dds").write_bytes(base[5])
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "the base panels only from the base game's data/menu",
           "ui_face05.dds not found in the base game's")
    (gd / "data" / "menu" / "ui_face05.dds").write_bytes(base[5])
    ref, base_found, src = nm.find_inputs(str(gd), str(cr))
    check(ref == reference and src["folder"] == simon_dir.name and src["package"] == 15 and
          all(Path(p).parent == simon_dir / "data" / "menu" for p in src["reference"].values()),
          "find_inputs: Simon's four from package 15's folder; the base game, third-party and our own copies skipped")
    check(base_found == base and sorted(src["base_faces"]) == list(nm.BASE_SLOTS) and
          all(Path(p).parent == gd / "data" / "menu" for p in src["base_faces"].values()),
          "find_inputs: the base game's five face panels from its data/menu")
    files, rep = nm.build_from_game(portrait, str(gd), str(cr))
    check(files == nm.build(portrait, reference, base)[0] and rep["sources"] == src,
          "build_from_game is build on find_inputs, the report naming the folder and files")
    claim = dlc / "ABCDEF0000000000000000000000000000000000FF" / "000info"
    claim.mkdir()
    (claim / "package15.dat").write_bytes(b"x")
    raises(lambda: nm.find_inputs(str(gd), str(cr)), "two folders claiming package 15 are refused", "2 folders")
    check(isinstance(bad("x"), ValueError), "NathanMenuArtError is a ValueError")


# =========================================================================== the real files
# The outputs for the current older install's Simon (8-bit) DLC copy (nm.REFERENCE_SHA256), base-game face panels
# (nm.BASE_FACE_SHA256) and Dana's portrait, with Pillow 13.0.0 (checked only for those inputs).
RECORDED_OUTPUT_SHA256 = {
    "data/menu/chara_SEL11.dds": "4053cceeea03bc8113f5816271847daff00aac70456f1646fbe8e58caab7346f",
    "data/menu/ui_chara11.dds": "fedbd9e28a5fd143543b13f4a6831e3beaeb4fba483093479e733c4901eceb13",
    "data/menu/ui_face11.dds": "53e176103129336b669508f870b3985ab5cdcc8c9e9a7b6da73ef24a99082df0",
    "data/menu/g_face11.dds": "f456279d28ce245b96d2e817877d67e9b2f6ad07a9f17d7c8ea1af7aab5ea829",
}
RECORDED_PILLOW = "13.0.0"


def real(tmp):
    if not os.path.isfile(PORTRAIT):
        print("skip: Dana's portrait is not here (%s)" % PORTRAIT)
        return
    found = gamepaths.detect()
    gd, cr = found.get("game_data"), found.get("content_root")
    try:
        reference, base, sources = nm.find_inputs(gd, cr)
    except nm.NathanMenuArtError as e:
        print("skip: the game's files (%s)" % e)
        return
    portrait = Path(PORTRAIT).read_bytes()
    check(sha(portrait) == nm.PORTRAIT_SHA256, "Dana's portrait as recorded")
    for n in nm.NAMES:
        check(sha(reference[n]) == nm.REFERENCE_SHA256[n], "input %s09.dds as recorded" % n)
    for k in nm.BASE_SLOTS:
        check(sha(base[k]) == nm.BASE_FACE_SHA256[k], "input ui_face%02d.dds (base game) as recorded" % k)
    print("     Simon's textures from package %d folder %s" % (sources["package"], sources["folder"]))
    files, rep = nm.build(portrait, reference, base)
    simon_menu = os.path.dirname(sources["reference"]["ui_face"])
    base_menu = os.path.join(gd, "data", "menu")
    dlc = os.path.join(cr, nm.CONTENT_SUB)
    menus = [base_menu] + [os.path.join(dlc, d, "data", "menu") for d in sorted(os.listdir(dlc))
                           if gamepaths.is_official(d) and os.path.isdir(os.path.join(dlc, d, "data", "menu"))]
    dana, refs = DANA.menu(PORTRAIT, simon_menu, menus, os.path.join(tmp, "all"))
    slots = sorted(int(p.name[7:9]) for p in refs)
    if slots != list(nm.FRAME_SLOTS):
        print("skip: this install does not have all ten other face panels (%s)" % slots)
        return
    check(len(refs) == 10, "Dana's selection is the ten panels %s" % (slots,))
    diff = sorted(n for n in set(dana) | set(files) if dana.get(n) != files.get(n))
    check(not diff, "chara_SEL11, ui_chara11, ui_face11, g_face11 byte for byte as Dana's "
          "builder on all ten panels%s" % ("; differ: %s" % diff if diff else ""))
    check(tuple(rep["face_panel_interior"]) == DANA.printed == nm.FRAME_INTERIOR,
          "face panel interior %r as Dana's print" % (DANA.printed,))
    check(rep["portrait_is_danas"] and rep["reference_as_recorded"] and rep["base_faces_as_recorded"],
          "the report says the inputs are the recorded ones")

    # the stored data regenerates from the ten real panels
    ten = [p.read_bytes() for p in refs]
    m, inner = nm.frame_mask_from_panels(reference["ui_face"], ten)
    packed = nm.pack_frame_mask(m)
    check(packed["sha256"] == nm.FRAME_MASK_SHA256 and packed["pixels"] == nm.FRAME_MASK_PIXELS == 8541 and
          inner == nm.FRAME_INTERIOR, "Dana's rule over the ten real panels gives FRAME_MASK_SHA256 (%s...), %d pixels "
          "and FRAME_INTERIOR" % (packed["sha256"][:16], packed["pixels"]))
    check(np.array_equal(nm.frame_mask(reference["ui_face"], base), m),
          "frame_mask (Simon + the base five, less the stored positions) is the ten-panel mask")
    base_refs = sorted(p for p in refs if p.parent == Path(base_menu))
    check([int(p.name[7:9]) for p in base_refs] == list(nm.BASE_SLOTS) and
          [p.read_bytes() for p in base_refs] == [base[k] for k in nm.BASE_SLOTS],
          "Dana's selection holds the same base five that find_inputs read")
    removed = nm.frame_removed_from_panels(reference["ui_face"], [base[k] for k in nm.BASE_SLOTS], ten)
    check(removed == nm.FRAME_REMOVED and len(removed) == 131 and
          nm.positions_sha256(removed) == nm.FRAME_REMOVED_SHA256,
          "the 131 stored positions regenerate from the ten real panels (sha256 %s...)"
          % nm.positions_sha256(removed)[:16])

    # a changed base panel: refused cleanly (in build() and from an install)
    pos = int(np.flatnonzero(m.reshape(-1))[2000])
    bad2 = bytearray(base[2])
    bad2[128 + 4 * pos] = 0                           # one frame pixel's alpha
    raises(lambda: nm.build(portrait, reference, {**base, 2: bytes(bad2)}),
           "a changed base panel (one frame pixel) is refused", "differing: ui_face02.dds (base game)")
    fake = Path(tmp) / "changed_base" / "data" / "menu"
    fake.mkdir(parents=True)
    for k in nm.BASE_SLOTS:
        (fake / ("ui_face%02d.dds" % k)).write_bytes(bytes(bad2) if k == 2 else base[k])
    raises(lambda: nm.build_from_game(portrait, str(fake.parent.parent), cr),
           "an install with a changed base panel is refused", "could not be rebuilt from your game's panels")

    # fewer panels: Dana's builder changes (base game's five only), the module does not
    dana5, refs5 = DANA.menu(PORTRAIT, simon_menu, [base_menu], os.path.join(tmp, "five"))
    check(len(refs5) == 5 and dana5["data/menu/ui_face11.dds"] != dana["data/menu/ui_face11.dds"] and
          DANA.printed == (32, 17, 289, 222),
          "(Dana's builder on the base game's five panels gives another ui_face11, interior %r)" % (DANA.printed,))
    lone = Path(tmp) / "simon_only"
    simon_dir = Path(simon_menu).parent.parent
    (lone / nm.CONTENT_SUB / sources["folder"] / "000info").mkdir(parents=True)
    shutil.copyfile(simon_dir / "000info" / ("package%02d.dat" % nm.SIMON_PACKAGE),
                    lone / nm.CONTENT_SUB / sources["folder"] / "000info" / ("package%02d.dat" % nm.SIMON_PACKAGE))
    shutil.copytree(simon_menu, lone / nm.CONTENT_SUB / sources["folder"] / "data" / "menu")
    files_lone, _ = nm.build_from_game(portrait, gd, str(lone))
    check(files_lone == files, "with Simon's DLC as the only DLC installed, the module's output is unchanged")

    import PIL
    if (rep["portrait_is_danas"] and rep["reference_as_recorded"] and rep["base_faces_as_recorded"] and
            PIL.__version__ == RECORDED_PILLOW):
        check(rep["files"] == RECORDED_OUTPUT_SHA256, "the outputs' sha256 as recorded for this Simon DLC copy "
              "(Pillow %s)" % RECORDED_PILLOW)
    else:
        print("     (recorded output hashes not checked: other inputs or Pillow %s)" % PIL.__version__)
    for n, b in sorted(files.items()):
        print("     %s %d bytes sha256 %s" % (n, len(b), sha(b)))


def main():
    if Image is None:
        print("skip: Pillow is not installed")
        return 0
    tmp = tempfile.mkdtemp(prefix="nathan_menu_")
    try:
        synthetic(tmp)
        real(os.path.join(tmp, "real"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
