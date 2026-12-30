"""Nathan's menu art (CVHDmods Nathan port, D8): data/menu/chara_SEL11, ui_chara11, ui_face11 and g_face11.dds cut from
DanaCrysalis's hand-made portrait (his art/menu/nathan_menu_art.png, carried in the mod as an input file), laid out
like the other characters' panels.

A clean port of Dana's builder (CVHDmods, ported with permission), read from its source and never run:
mods/nathan/tools/make_menu_art.py, called by make_nathan_package.py:89-97 (menu()) with his MENU_CROPS. For the
recorded copies of the game's panels (REFERENCE_SHA256, BASE_FACE_SHA256) every file is byte for byte what that
builder writes when it is given all ten other face panels (see "The face-panel frame"), checked by
test_nathan_menu_art.py against a transcription of it. His preview PNG is left out (nothing reads it); the
face panel interior he prints is in the report.

What each texture copies from the reference (Simon's own slot-09 textures: Dana's package is a clone of Simon's, so
his builder reads them renamed to slot 11):
  chara_SEL  select art: the portrait (MENU_CROPS "select") fitted into the reference's figure box (alpha > 24),
             top-aligned and centred, its bottom seventh faded out
  ui_chara   status art: the whole figure, bottom-aligned, as faint as the reference (its highest alpha)
  ui_face    face panel: the "panel" crop filling the panel, clipped to the inside of the ornamental frame
             (FRAME_INTERIOR), with the frame (Simon's panel at the frame mask's positions) on top
  g_face     HUD face: the "face" crop centred in the reference's round mask, times the mask's alpha
Textures are uncompressed 32-bit A8R8G8B8 (bytes A, R, G, B), one level; each output keeps its reference's 128-byte
header as it is.

The face-panel frame. Dana's builder takes as the frame the pixels of Simon's panel that every other character's face
panel shares (alpha >= 200, each colour channel within 20), over whichever ui_face00-08,10 his extracted assets hold.
Run on a player's install that would make ui_face11 depend on which other DLC characters the player owns, and fewer
panels give a visibly worse panel (the base game's five only: interior (32, 17, 289, 222) and ~131 dark specks).
Decision (made overnight 2026-11-24 by the CVHDmods plan session): ui_face11 must not depend on
which other DLC characters a player owns, and the mod must not carry the frame itself (a stored ten-panel mask, drawn
as an image, is a recognisable outline of the game's frame art: "a mod never carries another game's files"). Of the
options, (a) was chosen: the mask is computed at build time from the player's own files with Dana's rule, over
Simon's ui_face09 and the base game's five panels ui_face00, 01, 02, 05 and 06 (every install has them, in the base
game's data/menu). That mask is a superset of the ten-panel one (the ten-panel mask lies entirely inside it) and the
two differ by exactly 131 positions. So what this module stores is only those 131 positions
(FRAME_REMOVED: y * 320 + x, sorted, with FRAME_REMOVED_SHA256): they are removed from the mask computed from the
player's own panels, and the result is checked against FRAME_MASK_SHA256 (the sha256 of the ten-panel mask, made
2026-11-24 from the older install: base 00-02, 05, 06 and the official DLC's 03, 04, 07, 08, 10) and its
FRAME_MASK_PIXELS (8541) before use. If it does not match, the player's panels differ from the recorded copies and
the build is refused (NathanMenuArtError). FRAME_INTERIOR is the inside Dana's builder finds for the ten-panel mask.
Nothing stored holds game pixels or colours. Drawn as an image, the 131 positions are mostly isolated points in 59
small groups (the largest a 42-position curl about 11x10 px); they are not the frame's outline (checked
2026-11-24). Any encoding that keeps the byte match with Dana carries this same small shape. The frame's shape and
colours come from the player's own panels.
frame_mask() does this at build time. frame_removed_from_panels() is how the 131 positions were made (never run by
build(); test_nathan_menu_art.py re-makes them from the ten real panels). No other DLC character's panel is read.
No compressed or encoded data is stored (the positions are plain integers).

Inputs (the player's own game files, read only, plus Dana's portrait):
  portrait    PNG bytes. Art with its own transparency is used as it is; art on white has the white background cut
              out (Dana's cutout()). Dana's is PORTRAIT_SHA256.
  reference   {"chara_SEL"|"ui_chara"|"ui_face"|"g_face": DDS bytes}: Simon (8-bit)'s chara_SEL09 .. g_face09.dds
  base_faces  {0|1|2|5|6: DDS bytes}: the base game's ui_face00, 01, 02, 05, 06.dds (BASE_SLOTS)
find_inputs() reads them from a game install (gamepaths.detect(): paths.json / use_game.py): the base panels from
the base game's data/menu only, Simon's textures from Simon Belmont's official DLC package folder only: the content
folder that is not one of this project's own packages (gamepaths is_official) and holds 000info/package15.dat
(official package 15, gamepaths.OFFICIAL_NAMES). Folder names follow the player's package files, so there is no
fixed list of them; the report names the folder and file each input came from. It never writes anything.

Pillow is needed: the bytes depend on Pillow's Lanczos resize and alpha_composite (the byte match with Dana's
builder was proven on Pillow 13.0.0; other Pillow versions may round differently). numpy is used directly
and through hodlib.dds. No expected output hash is pinned here: the outputs depend on the player's copy of the Simon DLC
(REFERENCE_SHA256 records the copy they were checked with); the test pins the hashes for that copy.
A game without the DLC gets the same layout from stored numbers and the base game's textures: base_layout(), stored_frame_mask().
"""
import base64
import hashlib
import io
import os
import struct
import zlib

import numpy as np

from . import dds

__all__ = ["NathanMenuArtError", "build", "find_inputs", "build_from_game", "NAMES", "SLOT", "REFERENCE_SLOT",
           "SIMON_PACKAGE", "FRAME_SLOTS", "BASE_SLOTS", "CROPS", "PORTRAIT_SHA256", "REFERENCE_SHA256",
           "BASE_FACE_SHA256", "FRAME_SIZE", "FRAME_INTERIOR", "FRAME_MASK_SHA256", "FRAME_MASK_PIXELS",
           "FRAME_REMOVED", "FRAME_REMOVED_SHA256", "frame_mask", "frame_mask_from_panels",
           "frame_removed_from_panels", "stored_frame_mask", "base_layout", "pack_frame_mask", "positions_sha256", "output_name"]


class NathanMenuArtError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise NathanMenuArtError(what)


SEAT = 12                    # Nathan's seat (his character id; the default of every seat argument here)
SLOT = SEAT - 1              # Nathan's menu index (character ID 12 - 1)
REFERENCE_SLOT = 9           # Simon (8-bit), whose package Dana's is cloned from
SIMON_PACKAGE = 15           # Simon Belmont's official DLC package number (gamepaths.OFFICIAL_NAMES)
FRAME_SLOTS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 10)   # the ten face panels the recorded mask is Dana's rule over
BASE_SLOTS = (0, 1, 2, 5, 6)                    # the base game's face panels (every install has them)
NAMES = ("chara_SEL", "ui_chara", "ui_face", "g_face")
# make_nathan_package.py MENU_CROPS (left, top, right, bottom as fractions of the portrait); they replace every
# default of make_menu_art.py's __main__.
CROPS = {"select": (0, 0, 1, 1), "panel": (0.064, 0.124, 0.489, 0.409), "face": (0.170, 0.205, 0.362, 0.376)}
PORTRAIT_SHA256 = "5f300ff24ab442fdf3b646edfe317ab763e366c62c148df657b571dea63387e7"   # (CVHDmods-main, art/menu)
# v0.6.0's copy of the official Simon (8-bit) DLC (recorded 2026-11-24). With another copy the other three
# textures change; ui_face11 is refused unless that copy's frame pixels give the recorded mask (frame_mask).
REFERENCE_SHA256 = {
    "chara_SEL": "799f58f818ece8bcc3221026718e8d7998520a5d084f4bd1cec20f7688c2a6e5",
    "ui_chara": "de2a2464cdc5a0012908ee885638d3dc7145bcb46cb93eceb14bb4f68176212f",
    "ui_face": "9a513f5189dc65415ab52ab124f25faf19818bc28350a6db5cd632cf30a78bd9",
    "g_face": "36ca400ce9b3815d56805cc6d1662182dea40ccf443890015a5cd94da6e2c13c",
}
# The older install's base-game face panels (recorded 2026-11-24): the copies FRAME_REMOVED was made with.
BASE_FACE_SHA256 = {
    0: "375683bd20032c100f34f775e2c025d91ad78efa1e703dca602b7b86a7af8c3e",
    1: "dd4605958939bd5da6776c30ee91446daaf928ba5e2d4af1804f1fb700b698a2",
    2: "ddb6135efa81fdc0ce96e586ed1daf9417d1e7575607804464554259bcc9e3a4",
    5: "f27fe5570893b90e320995c27610298fb2c35e73b8277380e578dcd36882e2f7",
    6: "561e3d70dc49fc28b837b6c14c588c00bcc1a0c0ec43d6aff5b58625f9724a8e",
}
MAX_SIDE = 4096
CONTENT_SUB = os.path.join("0000000000000000", "58410A7A", "00000002")

# The face-panel frame (see the module docstring). FRAME_MASK_SHA256 is the sha256 of the recorded ten-panel mask
# (Dana's rule over Simon's ui_face09 and the panels FRAME_SLOTS) as pack_frame_mask() packs it: FRAME_SIZE (width,
# height), row by row, one bit per pixel (numpy packbits order), FRAME_MASK_PIXELS set. FRAME_REMOVED are the
# positions (y * width + x, sorted) that Dana's rule over Simon's ui_face09 and the base game's five panels BASE_SLOTS
# marks as frame and the ten-panel mask does not; FRAME_REMOVED_SHA256 is positions_sha256() of them. Made
# 2026-11-24 with frame_removed_from_panels() from the older install.
FRAME_SIZE = (320, 240)
FRAME_INTERIOR = (32, 17, 297, 222)    # (left, top, right, bottom), right/bottom exclusive: Dana's printed interior
FRAME_MASK_PIXELS = 8541
FRAME_MASK_SHA256 = "c7f215fd2b7de510deff0e1a6e20785110d2aaeb4b289b107941055bfb1cbd0c"
FRAME_REMOVED = (
    3287, 3290, 3291, 3292, 3601, 3612, 3613, 3614, 3615, 3922, 4588, 4985, 5002, 5216, 5304, 5542, 5857, 6792,
    7111, 7113, 7434, 7455, 7776, 8076, 8099, 8103, 8421, 9375, 9698, 10306, 10322, 10324, 10642, 10643, 10961,
    10962, 11267, 12546, 13824, 30251, 34267, 51077, 51079, 52998, 53319, 53641, 53960, 53961, 54265, 54286,
    55227, 55547, 55879, 59146, 59784, 63601, 63602, 63603, 63604, 63920, 63921, 63922, 63923, 63924, 63925,
    63926, 64240, 64241, 64244, 64245, 64246, 64253, 64559, 64560, 64565, 64566, 64567, 64879, 64886, 64887,
    65199, 65206, 65207, 65517, 65518, 65525, 65526, 65532, 65838, 65842, 65843, 65844, 65845, 65846, 66157,
    66161, 66162, 66477, 66482, 66493, 67442, 68047, 68404, 68418, 68723, 69313, 69365, 69645, 69651, 69652,
    69686, 69688, 70007, 70974, 71791, 71799, 72352, 72356, 72360, 72432, 73150, 73666, 73668, 74366, 74685,
    74697, 75001, 75006, 75018, 75019, 75338,
)
FRAME_REMOVED_SHA256 = "d6e728388e733f29605b742235252e8cede5a345b7c641f4305bc6b2d5466884"


def output_name(name, seat=SEAT):
    """The menu texture's path for a character's seat (12-15): NN = seat - 1 (Nathan's seat 12: 11)."""
    _need(isinstance(seat, int) and not isinstance(seat, bool) and 12 <= seat <= 15, "seat: a seat from 12 to 15")
    return "data/menu/%s%02d.dds" % (name, seat - 1)


# --------------------------------------------------------------------------------------------- DDS in and out
def _read_dds(blob, what):
    """(header bytes, RGBA Pillow image) of a 32-bit A8R8G8B8 texture as the menu ships them."""
    from PIL import Image
    _need(isinstance(blob, (bytes, bytearray)), "%s: not file bytes" % what)
    blob = bytes(blob)
    try:
        hd = dds.header(blob)
    except (ValueError, struct.error):
        raise NathanMenuArtError("%s: not a DDS texture" % what) from None
    _need(len(blob) >= 128, "%s: short DDS header" % what)
    w, h = hd["width"], hd["height"]
    _need(hd["fourcc"] == b"\0\0\0\0" and hd["bits"] == 32 and
          tuple(hd["masks"]) == (0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000),
          "%s: not an uncompressed 32-bit A8R8G8B8 texture" % what)
    _need(0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE, "%s: size %dx%d out of range" % (what, w, h))
    _need(len(blob) == 128 + w * h * 4, "%s: %d pixel bytes, %dx%d needs %d (one level)"
          % (what, len(blob) - 128, w, h, w * h * 4))
    return blob[:128], Image.fromarray(dds.decode(blob), "RGBA")


def _write_dds(img, header):
    return header + dds.encode_argb(np.asarray(img), mips=1)[128:]


# --------------------------------------------------------------------------------------------- Dana's steps
def _parts(mask):
    """(numbers, count): each cell of the bool picture `mask` with the number of the part it belongs to (cells that touch
    by a side), -1 where it is False. Worked out on each row's runs, not on each cell."""
    h, w = mask.shape
    edge = np.zeros((h, w + 2), np.int8)
    edge[:, 1:-1] = mask
    edge = np.diff(edge, axis=1)
    rows, starts = np.nonzero(edge == 1)
    ends = np.nonzero(edge == -1)[1]
    root = list(range(len(rows)))

    def top(k):
        while root[k] != k:
            root[k] = root[root[k]]
            k = root[k]
        return k
    at, s, e = np.searchsorted(rows, np.arange(h + 1)).tolist(), starts.tolist(), ends.tolist()
    for y in range(1, h):
        a, b = at[y - 1], at[y]
        while a < at[y] and b < at[y + 1]:
            if s[a] < e[b] and s[b] < e[a]:   # (a run of this row over one of the row above)
                root[top(b)] = top(a)
            if e[a] < e[b]:
                a += 1
            else:
                b += 1
    names, number = np.unique([top(k) for k in range(len(root))], return_inverse=True)
    out = np.full((h, w), -1, np.int64)
    out[mask] = np.repeat(number.reshape(-1), ends - starts)
    return out, len(names)


def _cutout(im):
    """Remove white background touching the border, plus enclosed pure-white areas (make_menu_art.cutout; test_menu_cutout.py
    holds it against her cell-by-cell steps)."""
    from PIL import Image
    rgb = np.array(im.convert("RGB"))
    white = rgb.min(axis=2).astype(np.int64)
    part, count = _parts(white >= 228)
    border = np.zeros(count + 1, bool)   # (the last one: -1, no part)
    for side in (part[0], part[-1], part[:, 0], part[:, -1]):
        border[side] = True
    border[-1] = False
    bg = border[part]
    part, count = _parts((white >= 235) & ~bg)
    cells = np.bincount(part[part >= 0], minlength=count)
    pure = np.bincount(part[(part >= 0) & (white >= 250)], minlength=count)
    bg |= np.append((cells >= 150) & (pure >= 0.9 * cells), False)[part]
    near = np.pad(bg, 1)   # (background in the cell or one of the 8 around it)
    near = near[:, :-2] | near[:, 1:-1] | near[:, 2:]
    near = near[:-2] | near[1:-1] | near[2:]
    alpha = np.where(near & (white > 170), (255 - white) * 3, 255)   # (170: solid, 255: clear)
    alpha[bg] = 0
    return Image.fromarray(np.dstack((rgb, alpha.astype(np.uint8))), "RGBA")


def _load_art(data):
    """make_menu_art.load_art: art with its own transparency is used as it is; otherwise the white background is
    cut out."""
    from PIL import Image
    _need(isinstance(data, (bytes, bytearray)) and data[:8] == b"\x89PNG\r\n\x1a\n", "portrait: not a PNG file")
    try:
        im = Image.open(io.BytesIO(bytes(data)), formats=("PNG",))
        _need(0 < im.width <= MAX_SIDE and 0 < im.height <= MAX_SIDE,
              "portrait: size %dx%d out of range (largest %d)" % (im.width, im.height, MAX_SIDE))
        im.load()
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            rgba = im.convert("RGBA")
            if rgba.split()[3].getextrema()[0] < 255:
                return rgba
        return _cutout(im)
    except NathanMenuArtError:
        raise
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as e:
        raise NathanMenuArtError("portrait: unreadable PNG (%s)" % e) from None


def _fit(img, box_w, box_h):
    from PIL import Image
    s = min(box_w / img.width, box_h / img.height)
    return img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)


def _trim(img, what):
    box = img.getbbox()
    _need(box is not None, "portrait: the %s is empty (fully transparent)" % what)
    return img.crop(box)


def _scale_alpha(img, factor):
    from PIL import Image
    r, g, b, a = img.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: int(v * factor))))


def _fade_bottom(img, rows):
    from PIL import Image
    r, g, b, a = img.split()
    a = a.copy()
    ap = a.load()
    for y in range(max(0, img.height - rows), img.height):
        k = (img.height - y) / rows
        for x in range(img.width):
            ap[x, y] = int(ap[x, y] * k)
    return Image.merge("RGBA", (r, g, b, a))


def _alpha_box(img, threshold, what):
    box = img.split()[3].point(lambda v: 255 if v > threshold else 0).getbbox()
    _need(box is not None, "%s: no pixel more opaque than %d" % (what, threshold))
    return box


def _check_crops(crops, hud=False):
    """The crops as tuples. hud: the HUD face is a picture of its own, so there is no "face"."""
    names = ("select", "panel") if hud else ("select", "panel", "face")
    _need(isinstance(crops, dict) and set(crops) == set(names), "crops: needs exactly the boxes %s and %s%s" % (
        ", ".join(names[:-1]), names[-1], " (the HUD's face is the picture hud.png)" if hud else ""))
    out = {}
    for k, v in crops.items():
        _need(isinstance(v, (tuple, list)) and len(v) == 4 and
              all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in v),
              "crops: %s is not four numbers" % k)
        _need(0 <= v[0] < v[2] <= 1 and 0 <= v[1] < v[3] <= 1, "crops: %s is not a box inside the portrait" % k)
        out[k] = tuple(v)
    return out


def _face_frame(ref, others):
    """The pixels of the reference panel that every other face panel shares (alpha >= 200, channels within 20)."""
    from PIL import Image
    r = np.asarray(ref).astype(np.int16)
    keep = r[..., 3] >= 200
    for o in others:
        o = np.asarray(o).astype(np.int16)
        keep &= (o[..., 3] >= 200) & (np.abs(o[..., :3] - r[..., :3]).max(-1) <= 20)
    out = np.zeros(r.shape, np.uint8)
    out[keep] = r[keep]
    return Image.fromarray(out, "RGBA")


def _frame_interior(frame):
    """Inner edge of each border line, scanning outward from the centre; the median over five lines so corner
    ornaments don't count. (left + 1, top + 1, right, bottom), right/bottom exclusive."""
    fa = frame.split()[3].load()
    W, H = frame.size

    def first_hit(points):
        for i, (x, y) in enumerate(points):
            if fa[x, y] > 0:
                return i
        return None

    def median(vals, side):
        vals = sorted(v for v in vals if v is not None)
        _need(vals, "face panels: no frame line found on the %s side (the panels share no border)" % side)
        return vals[len(vals) // 2]

    cols = [int(W * k / 10) for k in range(3, 8)]
    rows = [int(H * k / 10) for k in range(3, 8)]
    bottom = H // 2 + median((first_hit([(x, y) for y in range(H // 2, H)]) for x in cols), "bottom")
    top = H // 2 - median((first_hit([(x, y) for y in range(H // 2, -1, -1)]) for x in cols), "top")
    right = W // 2 + median((first_hit([(x, y) for x in range(W // 2, W)]) for y in rows), "right")
    left = W // 2 - median((first_hit([(x, y) for x in range(W // 2, -1, -1)]) for y in rows), "left")
    inner = (left + 1, top + 1, right, bottom)
    _need(inner[0] < inner[2] and inner[1] < inner[3], "face panels: the frame leaves no room inside it %r" % (inner,))
    return inner


# --------------------------------------------------------------------------------------------- the frame mask
def frame_mask_from_panels(simon_face, other_faces):
    """(mask, interior) under Dana's rule: mask is a (height, width) bool array of the positions of Simon's face panel
    (DDS bytes) that every other face panel ([DDS bytes]) shares, interior what Dana's builder finds inside it."""
    _, ref = _read_dds(simon_face, "ui_face%02d.dds" % REFERENCE_SLOT)
    _need(isinstance(other_faces, (list, tuple)) and other_faces, "needs at least one other face panel")
    others = [_read_dds(b, "face panel %d" % i)[1] for i, b in enumerate(other_faces)]
    for i, o in enumerate(others):
        _need(o.size == ref.size, "face panel %d: %dx%d, Simon's is %dx%d" % ((i,) + o.size + ref.size))
    frame = _face_frame(ref, others)
    return np.asarray(frame)[..., 3] > 0, _frame_interior(frame)


def frame_removed_from_panels(simon_face, base_faces, all_faces):
    """How FRAME_REMOVED was made (never run by build()): the sorted positions (y * width + x) that Dana's rule marks
    as frame over the base panels base_faces but not over all ten panels all_faces ([DDS bytes] each). Refuses if the
    ten-panel mask is not inside the base one (then removing positions could not give it)."""
    base, _ = frame_mask_from_panels(simon_face, list(base_faces))
    full, _ = frame_mask_from_panels(simon_face, list(all_faces))
    _need(not (full & ~base).any(), "the ten-panel frame mask is not inside the base panels' one")
    return tuple(int(p) for p in np.flatnonzero((base & ~full).reshape(-1)))


def pack_frame_mask(mask):
    """{"size", "pixels", "bytes", "sha256"} of a bool mask as FRAME_MASK_SHA256 hashes it (packbits, row by row)."""
    mask = np.asarray(mask, bool)
    packed = np.packbits(mask.reshape(-1)).tobytes()
    return {"size": (mask.shape[1], mask.shape[0]), "pixels": int(mask.sum()), "bytes": len(packed),
            "sha256": hashlib.sha256(packed).hexdigest()}


def positions_sha256(positions):
    """sha256 of positions as big-endian 32-bit integers, as FRAME_REMOVED_SHA256 hashes them."""
    return hashlib.sha256(np.asarray(positions, ">u4").tobytes()).hexdigest()


def _base_faces(base_faces):
    _need(isinstance(base_faces, dict) and set(base_faces) == set(BASE_SLOTS),
          "base_faces: needs exactly the base game's %s" % ", ".join("ui_face%02d.dds" % s for s in BASE_SLOTS))
    for s in BASE_SLOTS:
        _need(isinstance(base_faces[s], (bytes, bytearray)), "ui_face%02d.dds: not file bytes" % s)
    return [bytes(base_faces[s]) for s in BASE_SLOTS]


def frame_mask(simon_face, base_faces):
    """The ten-panel frame mask, a (height, width) bool array, rebuilt from the player's own panels: Dana's rule over
    Simon's ui_face09 (DDS bytes) and the base game's five panels ({slot: DDS bytes}, BASE_SLOTS), less the stored
    FRAME_REMOVED positions, checked against FRAME_MASK_PIXELS and FRAME_MASK_SHA256. Refused if it does not match
    (the player's panels differ from the recorded copies)."""
    w, h = FRAME_SIZE
    removed = FRAME_REMOVED
    _need(isinstance(removed, tuple) and all(isinstance(p, int) and 0 <= p < w * h for p in removed) and
          list(removed) == sorted(set(removed)) and positions_sha256(removed) == FRAME_REMOVED_SHA256,
          "the stored face-panel frame positions are damaged")
    panels = _base_faces(base_faces)
    _, ref = _read_dds(simon_face, "ui_face%02d.dds" % REFERENCE_SLOT)
    _need(ref.size == FRAME_SIZE, "ui_face%02d.dds: %dx%d, the face-panel frame is for %dx%d"
          % ((REFERENCE_SLOT,) + ref.size + FRAME_SIZE))
    for s, b in zip(BASE_SLOTS, panels):
        size = _read_dds(b, "ui_face%02d.dds" % s)[1].size
        _need(size == FRAME_SIZE, "ui_face%02d.dds: %dx%d, the face-panel frame is for %dx%d"
              % ((s,) + size + FRAME_SIZE))
    differ = [n for n, b, want in [("ui_face%02d.dds (Simon's DLC)" % REFERENCE_SLOT, simon_face,
                                    REFERENCE_SHA256["ui_face"])] +
              [("ui_face%02d.dds (base game)" % s, b, BASE_FACE_SHA256[s]) for s, b in zip(BASE_SLOTS, panels)]
              if hashlib.sha256(bytes(b)).hexdigest() != want]
    why = ("the face-panel frame could not be rebuilt from your game's panels (%s): they differ from the copies the "
           "frame was recorded with%s" % ("%s", "; differing: " + ", ".join(differ) if differ else ""))
    try:
        mask, _ = frame_mask_from_panels(simon_face, panels)
    except NathanMenuArtError as e:
        raise NathanMenuArtError(why % e) from None
    flat = mask.reshape(-1).copy()
    idx = np.asarray(removed, np.int64)
    _need(flat[idx].all(), why % "a stored position is not frame in them")
    flat[idx] = False
    mask = flat.reshape(h, w)
    packed = pack_frame_mask(mask)
    _need(packed["pixels"] == FRAME_MASK_PIXELS and packed["sha256"] == FRAME_MASK_SHA256,
          why % ("%d frame pixels, sha256 %s..., recorded %d, %s..."
                 % (packed["pixels"], packed["sha256"][:12], FRAME_MASK_PIXELS, FRAME_MASK_SHA256[:12])))
    _need(_frame_interior(_mask_image(mask)) == FRAME_INTERIOR, why % "the frame's interior is not FRAME_INTERIOR")
    mask.setflags(write=False)
    return mask



# ------------------------------------------------------------------------- without the Simon DLC
# Simon's textures give a portrait's pictures only their sizes, places and frame. A game without his DLC gets them from these numbers
# and the base game's own textures (user, 2026-12-27: "Why do we need Simon DLC?"), so nobody needs it for a character's pictures.
LAYOUT_BOXES = {"chara_SEL": ((81, 74, 601, 577), 255), "ui_chara": ((0, 67, 704, 896), 92)}   # (what build() reads of his: the figure's
#                                                                                                 box and how opaque it is)
DLC_LAYOUTS = {("dlc:11", 3), ("dlc:12", 8), ("dlc:13", 4), ("dlc:14", 7), ("dlc:15", 9), ("dlc:16", 10)}   # (the DLC characters' own)
LAYOUT_SLOTS = {"chara_SEL": 2, "ui_chara": 2, "ui_face": 6, "g_face": 2}   # (the base game textures in their place: the panel whose frame
#                                                               is nearest to his, by 27 of 255 at most; a round mask that differs in 2 pixels)
FRAME_MASK = (   # (the recorded ten-panel mask, packed as pack_frame_mask() does it, zlib, base85)
    "c-oDc-HRL76~NEkyPi?uc1CHST*t#|sUc4-%tpnTV6ocbem#W#1%-@Iu>0U9<Ejk{G0|03q?B&G>6;(?;6EY3rH}1ZWVE5kyY#6`G4-emekx^_g&-24>"
    "A6y3dv~QdGazZT``ej&&pluFo&x~uknaldWyjCICmCFI^6V?0EaA+p68G6x+cEFXLXM?e&mj$h15BWL4r7LJ^?Xz!0?8D+0}XYKGtXto_Uwxczz5Aa+}"
    "CG0j`Oh7i8uRF@gR&tizywS!P2yu;x%>CuRq4sza>w`Z>29@$W4(OL&={10zW3zblk+ZbKDq*$lINP8D|?sB0;P>!Ktw!H)+NkC)ZQ{7|aLQ0xaM5&U4"
    "xbIn>NNAjVfWO-t$Si;q147>iI(&HqGThM3@J`)TSL7>D_s`!XH1XDccJe(ft+@gWvm^?EM~u#8-5)Ri2ECQytcC1ePZU@hHOXSiOi6Syf3A1B`g3p4~"
    "C)KwEsb6<?gtNtcW7*8i)E6x;n0scefEO+aYh$0ABPghZpMu4acYo`~@aMfKAh2TLPLsLcYv(w7`jGGqs3ZVuY@TR3iLa<1cXI#B7QYi5t05Mrztny`G"
    "|0!;Kh#V--0a;yH#@X#ee%8kyw;T)nMt>Q%#-+Gv{_49NYVk-d;hO1=_5Dxr$Kr)nJP2<s<GxG>{PO{9f>@2;pXgv22je>X_5da4tVWlP)wW*BZM44i5"
    "Ng_5t)Orw%Q@M5`61|-uR7qco#ou^+DpiVTyPzLTFf<2ucp;MJ%rfj64H1Xhx(khH~z5~N5z#QlmPW}5yp_4u=~luSjx@WFZv7R!X6l}7;pdElX9+?>B"
    "7hItH!G}$73N1p>db+!D6n2Tvb)#RUywgo)<YZ@LrO*y@$x@46dV~uPSzTBIGE8L)(Eq*j-nOVnbzwgd~Q6olY<A27WUubZq-DsHT(3UgEE1ag_iDQ;_"
    "e~;xIE5ZA#cnz(4XKn|octfr4ATyG&<tWgqsTdKB(+mCZ%)m?cO4jcInMJh=~JTkYK~k25iLq9Ji$FqGN1<EU3LisrhTCRv<~_7O+$Y1vNWEY3nshfu$"
    "$Tt#vk8aq0BzSbqc$OxN*T9Q2vXKrD8_3Y)qc>IkPj_l|Lk&^V(#g?+6{tm$<8o83HzthZq@OJn{OTD3vZW3I@N6wG?H^Xf1ivK<2n(b|ZD;IyMlwVrO"
    "!)YHZntNAiOdBGK^KU5affo_;Er&PMmIFaZak{QTyOm^HCF;GptRt4{Ekf^4U<0T70hO7e-fw70XRuBgWGrY-yaqCKXs%EO;alM3;2g=Jq^ReX!74D-p"
    "g89e<|CkMnv#nP=+G!7Ksk3!_8gF$341Y=dK3pS`nAyJ)I4x#F!sSE1s(YCIDk!(t4J7nFebT80RxAT(}33n^zAk|4JdbD)Sf~fF7By(T&(kPl(Ee?0W"
    "k_X50^X+a&QuoVGe`CxS9-d7+fQSq@RN`@v`3`G4?>gVQ)Zk9OK)e?vtE}gNI?A_8U35Lc?&kNJWq*hT9;yB67n#Tq7Tc{t7vIeBu&v{w-R5XyN<*F})"
    "t>)%G_Y(CdpPxqtOLw7#IH+TVON$I(U%2j1H>=ZEk}zDbR4Z2Z+Dd6$}P3Y8)}@;;`#I9FGY`(sQ+1<>Up9PCnlL-=9&W7yv%SGVGqV;GX=Ce~zG!;my"
    "LQ4(bZL(<%wOFO84kB)3&BKC0y_5Pr?O9+O?d#F;wjl+m~av%5SL!Wk(^)m3G+$ImsYPgRdq8KUelLmZqXcb8A)(I4b9H@C%pFDuVO{OV@DFnz>Af*)M"
    "CHVk^N2f2ZA!p_A;;#lLU|Tfzw%5ROFq-?}y#{Vs>9G2voyIIRp{`wlT#m4MXVv(7QVZD5>SffwBF&jNvtJ-NWw?Vvj{Bj1J|M$16NcL-#|It5(er@8i"
    "s5Ma^=BNt9@jYTFCWqCTkB)KdyvD6BWLaB;OZ`jA<fCM3o-}iU3J0F!HJTci?duCYB@M==i^vAAJ^=4^Kh&e_rd=!Jv<fF!M{y%MF?>JR-u;-1#SElbt"
    "x1ySUI+NG3GBOHKF6az3gQ0v>upU*@)D8bfvgON$ykJ3OA>TbaY!`su<?6U(hnj!4+Xk__^*ESrXpNvHkFE+`mOR436)>kcw`2Y#@+3(3JF2<?x5>K#@"
    "6YY_S2))_eXx%Y$fzJ+%mK9}7AGXHN<L!Y#+g>9WrY6!%Jq(`A35xRqD7#)6R?vtH@_70We$7B`9KUg>k>?ul%><o~)dVE2%-*0Q<jdjmFRt-G8$6nJj"
    "{F>;K`4}QFdvuS+<nmBUo9N`-tI!4)?Yt?UqDLx%$$G0Zm*f-~xL>y!ZyE_1j<m}yecnutMLfLwc2gKLw;34-&Q$ec^k%^btdS4n|JYsPPE)a3G`Bdz="
    ">MA&dUg?IlH^KT0rT6M$`;Mu*$n5xGgV+<`9)Zk`AC}#@E}@B{$<|Zh9#ybVQO8Y9Hs>9G)J)^LIbzG0Efjp2jAAUN@T^m$6_D%IUR+^)U|ENH$oZGsi"
    "R-q_k#@#xkz2PbY=U|))=Qk@+=u&qsWdgGiH{d^Ulp)qF?fH?HYat9^RRi?D`4HLbmCr6Se;+2SH{A|Ah!yRee{Q&9^QSiUU6pX!BPtwF8_Yge1iGuGS"
    "0KLuhD`of7sc?df8&V;u~1vP1d!I+-GgMoU3B}xw0Pe4)CA0c9wH%&^>h4BQ}NlFVtWu$Gny5)L!@D=TLuF*V8A<xH~KLZtK3u>92h^+(@U(xGr><PRu"
    "5&f5n%2dkF{azY7Q>Q(o@BEZttbjN8J)(kNi&&M)m0exjCf>s3svJQNP=76*mqlKFZd-7z>0<|EuH9xdc-bYQ>25-)0<jn#AvaL1Fk&T-p-fe)~_qe>I"
    "B9nWxwcg}JZn3^sCEIwh&L^IXO)wjj^uzQx9vOUvPz_DC7#b%NiUx`=iw4a>eevA6)J77tlbz_rBLP^U}w{?c&tv1s>`ksnpVsq9Cfh{k+E-o(|r0H)="
    "yTr7F@3l0UwNcEvL*jX%pvf)2WVlK5S^vdxI!@Ekye%Y66*rsXgiotzAE(SRh(!oK4!>nw^TY%{rtR~b7p-F2fSHswR@fZjIT#8OJ5Wr&%EUb5pR?yqs"
    "?(C`Lz%UOm?2_=N}7Jfy>NX|`qG_D+<99_`t`>&JzL(k8B^FLV?i)?vq9AqA}zhZY?bEN8sg1&r)#r1q<zk1u;0NC6jO4h3?{tsWELFGDc%H&_kg7$K9"
    "7!EV?zlnNZDt}W%N9R&iap*rS{e5<DT_1SxbY^DdmP7M;o)tG>QBlh&VcH")


def stored_frame_mask():
    """frame_mask()'s mask without any panel: its positions as they are stored here, checked against FRAME_MASK_SHA256."""
    w, h = FRAME_SIZE
    mask = np.unpackbits(np.frombuffer(zlib.decompress(base64.b85decode(FRAME_MASK)), np.uint8))[:w * h].reshape(h, w).astype(bool)
    _need(pack_frame_mask(mask)["sha256"] == FRAME_MASK_SHA256, "the stored face-panel frame is damaged")
    return mask


def base_layout(textures):
    """build()'s `reference` for a game without the character's DLC a portrait is laid out like, from the base game's textures
    ({name: DDS bytes} at LAYOUT_SLOTS): the figure's boxes as Simon's textures have them. Use it with frame "stored"."""
    from PIL import Image
    out = dict(textures)
    for n, (box, level) in LAYOUT_BOXES.items():
        header, img = _read_dds(textures[n], "%s%02d.dds" % (n, LAYOUT_SLOTS[n]))
        flat = Image.new("RGBA", img.size, (0, 0, 0, 0))
        flat.paste((0, 0, 0, level), box)
        out[n] = _write_dds(flat, header)
    return out


def _mask_image(mask):
    from PIL import Image
    return Image.fromarray(np.where(mask[..., None], 255, 0).astype(np.uint8).repeat(4, -1), "RGBA")


def _hud_face(face, ref, reference_slot):
    """The face picture fitted into the reference's round mask."""
    from PIL import Image, ImageChops
    bx0, by0, bx1, by1 = _alpha_box(ref, 24, "g_face%02d.dds" % reference_slot)
    face = _fit(face, bx1 - bx0, by1 - by0)
    c = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    c.alpha_composite(face, (bx0 + (bx1 - bx0 - face.width) // 2, by0 + (by1 - by0 - face.height) // 2))
    r, g, b, a = c.split()
    return Image.merge("RGBA", (r, g, b, ImageChops.multiply(a, ref.split()[3])))


# --------------------------------------------------------------------------------------------- build
def build(portrait, reference, base_faces, crops=None, seat=SEAT, reference_slot=REFERENCE_SLOT, frame="recorded",
          hud=None):
    """({"data/menu/chara_SEL11.dds": bytes, ...}, report) from Dana's portrait (PNG bytes), Simon's four slot-09
    textures ({name: DDS bytes}) and the base game's five face panels ({slot: DDS bytes}, BASE_SLOTS), from which
    frame_mask() rebuilds the face-panel frame. seat (12-15) names the files (output_name); the pixels are the
    same for every seat. See the module docstring.
    crops: None for CROPS (Nathan's, right for his portrait only); else {"select", "panel", "face": box}.
    hud: the HUD's face as a picture of its own (PNG bytes), fitted whole into the round mask: crops then has no "face".
    With hud alone (portrait None) only g_face is made.
    Generic use (resource recipe character-menu-art): reference may be any character's four menu textures, at
    reference_slot (names in messages only); frame "recorded" is the ten-panel frame above (Simon's panel only: other
    panels are refused by its sha256 check), "shared" is Dana's rule over the reference's panel and the base game's
    five as they are (frame_mask_from_panels: no stored positions, its own interior), "stored" the ten-panel frame's
    stored positions, for base_layout()."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        raise NathanMenuArtError("Pillow is needed for the menu art (pip install pillow)") from None
    _need(portrait is not None or hud is not None, "needs a portrait or a picture for the HUD's face")
    if portrait is not None:
        crops = _check_crops(CROPS if crops is None else crops, hud is not None)
    _need(isinstance(reference_slot, int) and 0 <= reference_slot <= 99, "reference_slot: 0 to 99")
    _need(frame in ("recorded", "shared", "stored"), "frame: recorded, shared or stored")
    _need(isinstance(reference, dict) and set(reference) == set(NAMES),
          "reference: needs exactly %s" % ", ".join("%s%02d.dds" % (n, reference_slot) for n in NAMES))
    refs = {n: _read_dds(reference[n], "%s%02d.dds" % (n, reference_slot)) for n in NAMES}
    if portrait is None:
        return {output_name("g_face", seat): _write_dds(_hud_face(_load_art(hud), refs["g_face"][1], reference_slot),
                                                        refs["g_face"][0])}, {}
    if frame == "recorded":
        mask, inner = frame_mask(reference["ui_face"], base_faces), FRAME_INTERIOR
    elif frame == "stored":
        mask, inner = stored_frame_mask(), FRAME_INTERIOR
    else:
        mask, inner = frame_mask_from_panels(reference["ui_face"], _base_faces(base_faces))
    art = _load_art(portrait)
    w, h = art.size

    def frac(key):
        box = crops[key]
        px = (int(w * box[0]), int(h * box[1]), int(w * box[2]), int(h * box[3]))
        _need(px[0] < px[2] and px[1] < px[3], "crops: %s is under one pixel of this %dx%d portrait %r"
              % (key, w, h, px))
        return art.crop(px)

    results = {}
    # Select art: same figure box as the reference, faded bottom edge.
    ref = refs["chara_SEL"][1]
    bx0, by0, bx1, by1 = _alpha_box(ref, 24, "chara_SEL%02d.dds" % reference_slot)
    fig = _fit(_trim(frac("select"), "select crop"), bx1 - bx0, by1 - by0)
    fig = _fade_bottom(fig, max(1, fig.height // 7))
    c = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    c.alpha_composite(fig, (bx0 + (bx1 - bx0 - fig.width) // 2, by0))
    results["chara_SEL"] = c

    # Status art: whole figure, bottom-aligned, as faint as the reference.
    ref = refs["ui_chara"][1]
    bx0, by0, bx1, by1 = _alpha_box(ref, 8, "ui_chara%02d.dds" % reference_slot)
    level = max(ref.split()[3].getextrema()[1], 1) / 255
    fig = _fit(_trim(art, "art"), ref.width, ref.height - by0)
    c = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    c.alpha_composite(_scale_alpha(fig, level), ((ref.width - fig.width) // 2, ref.height - fig.height))
    results["ui_chara"] = c

    # Face panel: portrait filling the panel, clipped to the frame's inside, the shared frame on top.
    ref = refs["ui_face"][1]
    portrait_img = _fit(frac("panel"), ref.width, ref.height)
    c = Image.new("RGBA", ref.size, (0, 0, 0, 0))
    c.alpha_composite(portrait_img, ((ref.width - portrait_img.width) // 2, ref.height - portrait_img.height))
    r_arr = np.asarray(ref)
    keep = mask & (r_arr[..., 3] >= 200)
    f_arr = np.zeros(r_arr.shape, np.uint8)
    f_arr[keep] = r_arr[keep]
    frame_img = Image.fromarray(f_arr, "RGBA")
    clip = Image.new("L", ref.size, 0)
    clip.paste(255, inner)
    r_, g_, b_, a_ = c.split()
    c = Image.merge("RGBA", (r_, g_, b_, ImageChops.multiply(a_, clip)))
    c.alpha_composite(frame_img)
    results["ui_face"] = c

    # HUD face: face in the reference's round mask.
    results["g_face"] = _hud_face(frac("face") if hud is None else _load_art(hud), refs["g_face"][1], reference_slot)

    files = {output_name(n, seat): _write_dds(results[n], refs[n][0]) for n in NAMES}
    sha = lambda b: hashlib.sha256(bytes(b)).hexdigest()  # noqa: E731
    report = {"face_panel_interior": list(inner), "frame": frame,
              "frame_mask_sha256": FRAME_MASK_SHA256 if frame != "shared" else pack_frame_mask(mask)["sha256"],
              "portrait_is_danas": sha(portrait) == PORTRAIT_SHA256,
              "reference_as_recorded": all(sha(reference[n]) == REFERENCE_SHA256[n] for n in NAMES),
              "base_faces_as_recorded": all(sha(base_faces[s]) == BASE_FACE_SHA256[s] for s in BASE_SLOTS),
              "files": {k: sha(v) for k, v in files.items()}}
    return files, report


# --------------------------------------------------------------------------------------------- the player's files
def _read(path):
    with open(path, "rb") as f:
        return f.read()


def _simon_folder(content_root):
    """(folder name, its path) of Simon Belmont's official DLC package in the content root: the one folder that is
    not this project's own (gamepaths.is_official) and holds 000info/package15.dat."""
    from . import gamepaths
    dlc = os.path.join(content_root, CONTENT_SUB) if content_root else None
    title = "%s (8-bit) DLC, official package %d" % (gamepaths.OFFICIAL_NAMES.get(SIMON_PACKAGE, "Simon Belmont"),
                                                     SIMON_PACKAGE)
    _need(dlc and os.path.isdir(dlc), "the %s, is needed: no DLC content folder (%s)" % (title, dlc))
    hits = [d for d in sorted(os.listdir(dlc))
            if gamepaths.is_official(d) and os.path.isfile(os.path.join(dlc, d, "000info", "package%02d.dat"
                                                                        % SIMON_PACKAGE))]
    _need(hits, "the %s, is needed: no folder in %s holds 000info/package%02d.dat" % (title, dlc, SIMON_PACKAGE))
    _need(len(hits) == 1, "%d folders say they are the %s (%s): take out the copies that are not the official one"
          % (len(hits), title, ", ".join(hits)))
    return hits[0], os.path.join(dlc, hits[0])


def find_inputs(game_data=None, content_root=None):
    """(reference, base_faces, sources) from a game install, read only: Simon's four slot-09 textures, from the
    data/menu of Simon Belmont's official DLC package folder only (see _simon_folder), and the base game's five face
    panels (BASE_SLOTS), from the base game's data/menu only. game_data / content_root default to gamepaths.detect()
    (paths.json, use_game.py). sources names where each input came from: {"folder": the package folder's name,
    "package": 15, "reference": {name: path}, "base_faces": {slot: path}}."""
    from . import gamepaths
    if game_data is None or content_root is None:
        found = gamepaths.detect()
        game_data = game_data if game_data is not None else found.get("game_data")
        content_root = content_root if content_root is not None else found.get("content_root")
    _need(game_data and os.path.isdir(os.path.join(game_data, "data", "menu")),
          "the game's files were not found (%s); choose the game with tools/use_game.py" % game_data)
    base_menu = os.path.join(game_data, "data", "menu")
    base_faces, base_paths = {}, {}
    for s in BASE_SLOTS:
        p = os.path.join(base_menu, "ui_face%02d.dds" % s)
        _need(os.path.isfile(p), "ui_face%02d.dds not found in the base game's %s" % (s, base_menu))
        base_faces[s], base_paths[s] = _read(p), p
    folder, path = _simon_folder(content_root)
    menu = os.path.join(path, "data", "menu")
    reference, sources = {}, {"folder": folder, "package": SIMON_PACKAGE, "reference": {}, "base_faces": base_paths}
    for n in NAMES:
        p = os.path.join(menu, "%s%02d.dds" % (n, REFERENCE_SLOT))
        _need(os.path.isfile(p), "%s%02d.dds not found in Simon Belmont's DLC package folder %s"
              % (n, REFERENCE_SLOT, menu))
        reference[n], sources["reference"][n] = _read(p), p
    return reference, base_faces, sources


def build_from_game(portrait, game_data=None, content_root=None, crops=None):
    """build() on find_inputs(); the report also names the folder and files read."""
    reference, base_faces, sources = find_inputs(game_data, content_root)
    files, report = build(portrait, reference, base_faces, crops)
    report["sources"] = sources
    return files, report
