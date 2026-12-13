"""Custom moves' own art: PNG strips merged into a host character's body (docs/research/charhost/
CUSTOM_MOVE_ART_DESIGN.md, T-charmods-move-art).

The Character Builder keeps a character's own animations in its parts file (`body.art`: [{"name", "png" (base64),
"fw", "pivot", "ticks"}]); check() checks them. At build time the mod carries the PNGs and a spec (spec_files()), and
the host-body-art recipe, on the player's PC, merges them into its copy of the donor's body (merge()):

  - every frame is packed by scratch/artpack (parts of at most 128x128 on 128x128 pages, palette rows of 15 colours);
  - the pages become f_mv<H>00.csr, f_mv<H>01.csr ..., appended to the opd's page list;
  - the rows go into the all-zero rows of a copy of the donor's palette, c_mv<H>.col, which the opd then names (more
    rows than free: the whole art is cut to 15 colours, one row); the donor's other rows are kept byte for byte;
  - the frames are appended with hit box 0 (the hurt box) of the donor's stand frame, the animations after the donor's.

H: 6 hex digits of a sha1 over the donor body's sha256, the spec and the PNGs. The game caches sprites, pages and
palettes by file stem (scratch/stems.py): a changed palette or a new page must not keep a stock name, and the same art
on the same body gives the same bytes under the same names. The donor's own frames, animations, pages and rows are not
changed; base characters are never touched (only the host package's copy in data/opd/player/hostbody/).
"""
import base64
import hashlib
import io
import json
import re

import numpy as np

NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,15}\Z")
MAX_ANIMS = 16          # own animations per character
MAX_FRAMES = 64         # frames per animation
MAX_PNG = 512 * 1024    # bytes of one PNG
MAX_ALL = 2 * 1024 * 1024
MAX_SIDE = 512          # px: a frame's width or height
MAX_ANIM_INDEX = 254    # (a motion's animation is a u8, 255 unused: charbuild.plan)
SPEC = "move_art.json"
SCHEMA = "hod-moveart/1"


class ArtError(ValueError):
    pass


def _png(raw, what):
    from PIL import Image
    try:
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != "PNG":
                raise ArtError("%s: a PNG picture" % what)
            if im.width * im.height > 4096 * 4096:
                raise ArtError("%s: the picture is too large" % what)
            return np.asarray(im.convert("RGBA"))
    except ArtError:
        raise
    except Exception as e:   # (PIL raises many kinds for a broken file)
        raise ArtError("%s: not a picture that can be read (%s)" % (what, e)) from None


def _num(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise ArtError("%s: a whole number %d-%d" % (what, lo, hi))
    return v


def check(art):
    """The parts file's body.art checked -> [{"name", "png" (base64 text, as given), "fw", "pivot", "ticks"}] (ticks
    one per frame). Raises ArtError."""
    if art is None:
        return []
    if not isinstance(art, list) or len(art) > MAX_ANIMS:
        raise ArtError("body.art: a list of up to %d animations" % MAX_ANIMS)
    out, names, total = [], set(), 0
    for i, a in enumerate(art):
        w = "body.art %d" % (i + 1)
        if not isinstance(a, dict) or set(a) - {"name", "png", "fw", "pivot", "ticks"}:
            raise ArtError("%s: {\"name\", \"png\", \"fw\", \"pivot\", \"ticks\"}" % w)
        n = a.get("name")
        if not isinstance(n, str) or not NAME_RE.match(n):
            raise ArtError("%s: a name of letters, digits and _ (up to 15)" % w)
        if n.lower() in names:
            raise ArtError("%s: the name %s is used twice" % (w, n))
        names.add(n.lower())
        w = "own animation %s" % n
        try:
            raw = base64.b64decode(a.get("png") or "", validate=True)
        except (ValueError, TypeError):
            raise ArtError("%s: png is not base64 text" % w) from None
        if not raw or len(raw) > MAX_PNG:
            raise ArtError("%s: a PNG of up to %d KB" % (w, MAX_PNG // 1024))
        total += len(raw)
        if total > MAX_ALL:
            raise ArtError("the own animations' PNGs are over %d MB together" % (MAX_ALL // (1024 * 1024)))
        img = _png(raw, w)
        h, W = img.shape[:2]
        fw = _num(a.get("fw", h), 1, MAX_SIDE, w + ": fw (the frame width)")
        if h > MAX_SIDE:
            raise ArtError("%s: frames up to %d px high" % (w, MAX_SIDE))
        if W % fw:
            raise ArtError("%s: the picture's width (%d) is not a multiple of the frame width (%d)" % (w, W, fw))
        nf = W // fw
        if nf > MAX_FRAMES:
            raise ArtError("%s: %d frames (up to %d)" % (w, nf, MAX_FRAMES))
        pv = a.get("pivot", [fw // 2, h - 1])
        if not isinstance(pv, list) or len(pv) != 2:
            raise ArtError("%s: pivot [x, y] inside a frame" % w)
        pv = [_num(pv[0], 0, fw - 1, w + ": pivot x"), _num(pv[1], 0, h - 1, w + ": pivot y")]
        t = a.get("ticks", 6)
        t = [t] * nf if isinstance(t, int) and not isinstance(t, bool) else t
        if not isinstance(t, list) or len(t) != nf:
            raise ArtError("%s: ticks, one number or one per frame (%d)" % (w, nf))
        t = [_num(x, 1, 255, w + ": a frame's ticks (1/60 s)") for x in t]
        for k in range(nf):
            if not (img[:, k * fw:(k + 1) * fw, 3] >= 128).any():
                raise ArtError("%s: frame %d is empty (no opaque pixels)" % (w, k + 1))
        out.append({"name": n, "png": a["png"], "fw": fw, "pivot": pv, "ticks": t})
    return out


def spec_files(art):
    """A checked body.art -> {file name: bytes}: the spec (move_art.json, without the PNG bytes) and one PNG per
    animation (<name>.png), the files the mod carries for the recipe."""
    spec = {"schema": SCHEMA, "anims": [{k: a[k] for k in ("name", "fw", "pivot", "ticks")} for a in art]}
    out = {SPEC: json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()}
    for a in art:
        out[a["name"] + ".png"] = base64.b64decode(a["png"])
    return out


def _spec(files):
    try:
        s = json.loads(files[SPEC])
    except (KeyError, ValueError):
        raise ArtError("the mod's %s is missing or broken" % SPEC) from None
    if not isinstance(s, dict) or s.get("schema") != SCHEMA or not isinstance(s.get("anims"), list):
        raise ArtError("the mod's %s is not %s" % (SPEC, SCHEMA))
    art = []
    for a in s["anims"]:
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or a["name"] + ".png" not in files:
            raise ArtError("the mod's %s names a picture it does not carry" % SPEC)
        art.append(dict(a, png=base64.b64encode(files[a["name"] + ".png"]).decode()))
    return check(art)


def stem_hash(donor_sha, files):
    h = hashlib.sha1(donor_sha.encode())
    for n in sorted(files):
        h.update(n.encode() + b"\0" + hashlib.sha256(files[n]).digest())
    return h.hexdigest()[:6]


def _frames(art):
    """[(anim index in art, artpack frame dict)] of every frame, in order."""
    out = []
    for ai, a in enumerate(art):
        img = _png(base64.b64decode(a["png"]), a["name"])
        for k in range(len(a["ticks"])):
            out.append((ai, {"image": np.ascontiguousarray(img[:, k * a["fw"]:(k + 1) * a["fw"]]),
                             "pivot": tuple(a["pivot"]), "name": ("%s%d" % (a["name"], k))[:15]}))
    return out


def _one_row(frames):
    """The frames with every opaque pixel cut to one palette of at most 15 colours (median cut over all of them)."""
    from .scratch import artpack
    ops = [f["image"][..., :3][f["image"][..., 3] >= artpack.ALPHA_CUT] for _ai, f in frames]
    pal = artpack._reduce(np.concatenate(ops))
    out = []
    for ai, f in frames:
        a = f["image"].copy()
        m = a[..., 3] >= artpack.ALPHA_CUT
        idx = artpack._nearest(a[..., :3], pal) - 1
        a[..., :3] = np.where(m[..., None], np.asarray(pal, np.uint8)[idx], a[..., :3])
        out.append((ai, dict(f, image=a)))
    return out


def free_rows(col):
    """The rows (0-255) of a .col whose 16 entries are all zero."""
    body = col[0x20:0x20 + 4096 * 4]
    return [r for r in range(len(body) // 64) if not any(body[r * 64:r * 64 + 64])]


def merge(body, opd_name, files, donor_sha):
    """body: {file name: bytes} (hostparts.body_files: the donor's opd at opd_name, its pages and palette); files: the
    mod's carried files (spec_files). -> (body with the changed opd, c_mv<H>.col and the new pages added; notes)."""
    from .scratch import artpack, csrcol, opdfile
    art = _spec(files)
    if not art:
        return dict(body), []
    H = stem_hash(donor_sha, files)
    try:
        o = opdfile.read(body[opd_name])
    except opdfile.OpdError as e:
        raise ArtError("the body's %s can't be read: %s" % (opd_name, e)) from None
    col_name = o.col
    col = next((body[n] for n in body if n.lower() == col_name.lower()), None)
    if col is None or len(col) < 0x20 + 4096 * 4:
        raise ArtError("the body's palette %s is missing" % col_name)
    free = free_rows(col)
    if not free:
        raise ArtError("the body's palette %s has no free row for new colours" % col_name)
    if len(o.anims) + len(art) - 1 > MAX_ANIM_INDEX:
        raise ArtError("the body has %d animations: %d more would pass %d" % (len(o.anims), len(art), MAX_ANIM_INDEX))
    frames = _frames(art)
    notes = []
    try:
        packed = artpack.pack([f for _ai, f in frames])
        if len(packed.rows) > len(free):
            notes.append("the own animations need %d palette rows and the body has %d free: their colours were cut to"
                         " 15" % (len(packed.rows), len(free)))
            frames = _one_row(frames)
            packed = artpack.pack([f for _ai, f in frames])
        notes += artpack.warnings(packed, [f["name"] for _ai, f in frames])
    except csrcol.ArtError as e:
        raise ArtError("the own animations: %s" % e) from None
    if len(o.frames) + len(packed.frames) > 0xFFFF:
        raise ArtError("too many frames for one body")
    # the hurt box: the stand frame's box 0 (animation 0, first key), from its pivot
    hurt = []
    if o.anims and o.anims[0].keys:
        sf = o.frames[o.anims[0].keys[0].frame]
        if sf.hitboxes:
            x0, y0, x1, y1 = sf.box(0)
            hurt = [(x0, y0, x1 - x0, y1 - y0)]
    page0 = len(o.pages)
    page_names = ["f_mv%s%02d.csr" % (H, i) for i in range(len(packed.pages))]
    if len(page_names) > 100:
        raise ArtError("the own animations need %d pages (up to 100)" % len(page_names))
    rowmap = {r: free[i] for i, r in enumerate(sorted(packed.rows))}
    f0 = len(o.frames)
    for fr in packed.frames:
        for p in fr.parts:
            p.page += page0
            p.pal = rowmap[p.pal]
        fr.hitboxes = list(hurt)
        o.frames.append(fr)
    k = 0
    for ai, a in enumerate(art):
        keys = []
        for t in a["ticks"]:
            keys.append(opdfile.Key(f0 + k, t))
            k += 1
        o.anims.append(opdfile.Anim(a["name"], keys))
    o.pages += [(n, None) for n in page_names]
    new_col = "c_mv%s.col" % H
    o.col = new_col
    try:
        opd = o.write()
    except opdfile.OpdError as e:
        raise ArtError("the merged body: %s" % e) from None
    c = bytearray(col)
    top = csrcol.DEPTH_TOP.get(c[0x1F], 31)
    for r, cols in packed.rows.items():
        o_ = 0x20 + rowmap[r] * 64
        for i, rgb in enumerate(cols[:16]):
            c[o_ + 4 * i:o_ + 4 * i + 4] = bytes((csrcol._down(rgb[2], top), csrcol._down(rgb[1], top),
                                                   csrcol._down(rgb[0], top), 0))
    out = dict(body)
    out[opd_name] = opd
    out[new_col] = bytes(c)
    try:
        for n, pg in zip(page_names, packed.pages):
            out[n] = csrcol.write_csr(pg)
    except csrcol.ArtError as e:
        raise ArtError("the own animations' pages: %s" % e) from None
    return out, notes


def anim_index(donor_anims, art, name):
    """The animation index of own animation `name` once merged after the donor's donor_anims animations."""
    for k, a in enumerate(art):
        if a["name"] == name:
            return donor_anims + k
    raise ArtError("no own animation named %s" % name)


__all__ = ["ArtError", "check", "spec_files", "merge", "free_rows", "anim_index", "stem_hash", "SPEC"]
