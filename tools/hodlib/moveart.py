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

An own animation's pivot is the point at the feet, but a body's frames are drawn from the character's position, which is
in the body on some frames (feet()). The spec's "down" (parts file: body.art_feet, charbuild.build) is how many px below
the position the pivots go. Without it they go to the position itself, as in every mod made before 2026-12-27: such a mod
stays as it was, since its author may have moved the pivots to make up for it (B-tools-own-animation-height).

A body drawn from the player's own DS ROM (rom-sprite, a sprite's "own") goes through the same merge right after it is
drawn (hodlib/romart.py), on the player's PC. Its files are the character's already, so they keep the names the recipe
gives: page_names() for the pages, the body's own .col name (merge's names).
"""
import base64
import hashlib
import io
import json
import re
import struct

import numpy as np

NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,15}\Z")
MAX_ANIMS = 16          # own animations per character
MAX_FRAMES = 64         # frames per animation
MAX_PNG = 512 * 1024    # bytes of one PNG
MAX_ALL = 2 * 1024 * 1024
MAX_SIDE = 512          # px: a frame's width or height
MAX_PAGES = 100         # (the pages the own animations may take)
MAX_DOWN = 128          # px (a spec's "down")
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


def spec_files(art, down=0):
    """A checked body.art -> {file name: bytes}: the spec (move_art.json, without the PNG bytes) and one PNG per
    animation (<name>.png), the files the mod carries for the recipe. down: how many px below the character's position
    the pivots go (feet() of the character's frame, for pivots at the feet); 0 leaves it out of the spec."""
    spec = {"schema": SCHEMA, "anims": [{k: a[k] for k in ("name", "fw", "pivot", "ticks")} for a in art]}
    if down:
        spec["down"] = _num(down, 1, MAX_DOWN, "own animations: down")
    out = {SPEC: json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()}
    for a in art:
        out[a["name"] + ".png"] = base64.b64decode(a["png"])
    return out


def _spec(files):
    """(the checked body.art of the mod's files, how many px below the position its pivots go)."""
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
    return check(art), _num(s.get("down", 0), 0, MAX_DOWN, "the mod's %s: down" % SPEC)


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


COSTUMES = 8
SPARE_FROM = 40   # (no part of the 12 stock bodies draws with a row past 39, costume 8 of the last one, 32)


def _unused(col, r):
    """Whether row r holds nothing: all zero, or the 4096-colour ramp that fills the end of most stock palettes (entry n of the
    palette is B, G, R = the three hex digits of n, doubled)."""
    row = col[0x20 + r * 64:0x20 + r * 64 + 64]
    return not any(row) or row == b"".join(bytes(((r >> 4) * 2, (r & 15) * 2, i * 2, 0)) for i in range(16))


def free_blocks(col, used=()):
    """The first rows of the blocks of 8 rows in a row that new colours may take. The game draws a part with its palette row +
    the costume (0-7), so one palette needs its colours 8 times. used: the rows the body's parts name (each keeps its
    own 8). First the blocks whose rows hold nothing, then, from the end down, those past SPARE_FROM that no part draws
    with. Rows 0-7 are the costume colours, never free."""
    kept = set(range(COSTUMES)) | {u + c for u in used for c in range(COSTUMES)}
    out, taken = [], set(kept)

    def take(r, ok):
        rows = range(r, r + COSTUMES)
        if not taken.intersection(rows) and all(ok(x) for x in rows):
            out.append(r)
            taken.update(rows)
    for r in range(COSTUMES, 257 - COSTUMES):
        take(r, lambda x: _unused(col, x))
    for r in range(256 - COSTUMES, SPARE_FROM - 1, -1):
        take(r, lambda x: True)
    return out


def page_names(stem):
    """Every page name the own animations may take in a body whose files a recipe names: <stem>m00.csr ..."""
    return ["%sm%02d.csr" % (stem, i) for i in range(MAX_PAGES)]


def merge(body, opd_name, files, donor_sha, names=None):
    """body: {file name: bytes} (hostparts.body_files: the donor's opd at opd_name, its pages and palette); files: the
    mod's carried files (spec_files). -> (body with the changed opd, c_mv<H>.col and the new pages added; notes).
    names: (page names, palette name) to use in place of the f_mv<H> / c_mv<H> ones; donor_sha is then unused, and the
    palette may be the body's own, whose file is then replaced."""
    from .scratch import artpack, csrcol, opdfile
    art, down = _spec(files)
    if not art:
        return dict(body), []
    H = None if names else stem_hash(donor_sha, files)
    try:
        o = opdfile.read(body[opd_name])
    except opdfile.OpdError as e:
        raise ArtError("the body's %s can't be read: %s" % (opd_name, e)) from None
    col_name = o.col
    col = next((body[n] for n in body if n.lower() == col_name.lower()), None)
    if col is None or len(col) < 0x20 + 4096 * 4:
        raise ArtError("the body's palette %s is missing" % col_name)
    free = free_blocks(col, {p.pal for f in o.frames for p in f.parts})
    if not free:
        raise ArtError("the body's palette %s has no free rows for new colours" % col_name)
    if len(o.anims) + len(art) - 1 > MAX_ANIM_INDEX:
        raise ArtError("the body has %d animations: %d more would pass %d" % (len(o.anims), len(art), MAX_ANIM_INDEX))
    frames = _frames(art)
    notes = []
    try:
        packed = artpack.pack([f for _ai, f in frames])
        if len(packed.rows) > len(free):
            notes.append("the own animations need %d palettes and the body has room for %d: their colours were cut to"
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
    if len(packed.pages) > MAX_PAGES:
        raise ArtError("the own animations need %d pages (up to %d)" % (len(packed.pages), MAX_PAGES))
    new_pages = list(names[0][:len(packed.pages)]) if names else \
        ["f_mv%s%02d.csr" % (H, i) for i in range(len(packed.pages))]
    rowmap = {r: free[i] for i, r in enumerate(sorted(packed.rows))}
    f0, a0 = len(o.frames), len(o.anims)
    for fr in packed.frames:
        for p in fr.parts:
            p.page += page0
            p.pal = rowmap[p.pal]
            p.y += down   # (the picture alone: the hurt box is the standing body's, which is on the floor already)
        fr.hitboxes = list(hurt)
        o.frames.append(fr)
    k = 0
    for ai, a in enumerate(art):
        keys = []
        for t in a["ticks"]:
            keys.append(opdfile.Key(f0 + k, t))
            k += 1
        o.anims.append(opdfile.Anim(a["name"], keys))
    o.pages += [(n, None) for n in new_pages]
    new_col = names[1] if names else "c_mv%s.col" % H
    o.col = new_col
    try:
        o.check(f0, a0)   # (only what was added: some stock bodies hold frames our own writer would refuse)
        opd = o.write(check=False)
    except opdfile.OpdError as e:
        raise ArtError("the merged body: %s" % e) from None
    c = bytearray(col)
    top = csrcol.DEPTH_TOP.get(c[0x1F], 31)
    for r, cols in packed.rows.items():
        row = bytearray(c[0x20 + rowmap[r] * 64:0x20 + rowmap[r] * 64 + 64])
        for i, rgb in enumerate(cols[:16]):
            row[4 * i:4 * i + 4] = bytes((csrcol._down(rgb[2], top), csrcol._down(rgb[1], top), csrcol._down(rgb[0], top), 0))
        c[0x20 + rowmap[r] * 64:0x20 + (rowmap[r] + COSTUMES) * 64] = bytes(row) * COSTUMES   # (the same in every costume)
    out = dict(body)
    out[opd_name] = opd
    out[new_col] = bytes(c)
    try:
        for n, pg in zip(new_pages, packed.pages):
            out[n] = csrcol.write_csr(pg)
    except csrcol.ArtError as e:
        raise ArtError("the own animations' pages: %s" % e) from None
    return out, notes


ORIGIN_AT_FEET = 8   # (px: feet())
FOG_ANIM = "fog"   # (Alucard's mist: the last animation of his body that has this name, one frame of one part)


def feet(files, opd_name):
    """How far below its position a character stands on the floor, in px: the lowest drawn row of its stand frame (animation
    0, first key) from the frame's origin. Most bodies have the origin at the feet (0: a few px of hem or a hovering
    stand count as that), others in the body (Alucard and Axe Armor 25, Richter 24, Maria 22)."""
    from .scratch import csrcol, opdfile
    low = None
    try:
        o = opdfile.read(files[opd_name])
        fr = o.frames[o.anims[0].keys[0].frame]
        for p in fr.parts:
            name = o.pages[p.page][0]
            name = name if name.lower().endswith(".csr") else name + ".csr"
            px, _h = csrcol.read_csr(next(b for n, b in files.items() if n.lower() == name.lower()))
            rows = np.nonzero(px[p.v:p.v + p.h, p.u:p.u + p.w].any(axis=1))[0]
            if len(rows):
                y = p.y - fr.oy + (p.h - int(rows[0]) if p.flip & 1 else int(rows[-1]) + 1)
                low = y if low is None else max(low, y)
    except (opdfile.OpdError, csrcol.ArtError, IndexError, StopIteration) as e:
        raise ArtError("a body's stand frame can't be read: %s" % (e or type(e).__name__)) from None
    if low is None:
        raise ArtError("a body's stand frame is empty")
    return low if abs(low) > ORIGIN_AT_FEET else 0


def raised(body, opd_name, up):
    """The body drawn `up` px higher at the same position (down when negative): every frame's origin moves, so its parts, its
    hurt box and its attack box go together. Pages, palette and animations stay as they are; up 0: the body itself."""
    from .scratch import opdfile
    if not up:
        return body
    try:
        o = opdfile.read(body[opd_name])
        for fr in o.frames:
            fr.oy += up
        return dict(body, **{opd_name: o.write(check=False)})   # (unchecked: some stock bodies hold frames our own writer would refuse)
    except (opdfile.OpdError, struct.error) as e:
        raise ArtError("the body can't be moved to the floor: %s" % e) from None


def add_fog(body, opd_name, source, source_opd, floor):
    """The body with Alucard's fog as its last animation (B-tools-mix-mist-no-cloud): the mist's code ripples the picture the
    character shows for motion 258, so on a body without the fog the body itself smears. source: hostparts.body_files of
    Alucard, the player's own copy. The frame and its page go in as they are, the page under its own name (nothing in it
    changes); its colours go into a free block of a copy of the body's palette, named from its bytes. floor: feet() of the
    character whose module moves this one (its frame): the fog is drawn round its position, and Alucard's is in his body,
    not at his feet, so it moves by the difference and floats as high over the floor as his (B-tools-mix-mist-cloud-low)."""
    from .scratch import csrcol, opdfile
    try:
        o, a = opdfile.read(body[opd_name]), opdfile.read(source[source_opd])
    except opdfile.OpdError as e:
        raise ArtError("the mist's fog: a body can't be read: %s" % e) from None

    def palette(files, f, whose):
        n = next((n for n in files if n.lower() == f.col.lower()), None)
        if n is None or len(files[n]) != csrcol.COL_SIZE:
            raise ArtError("the mist's fog: %s palette %s is missing" % (whose, f.col))
        return n, files[n]
    old, col = palette(body, o, "the body's")
    _n, fog_col = palette(source, a, "Alucard's")
    fog = next((x for x in reversed(a.anims) if x.name.startswith(FOG_ANIM)), None)
    fr = a.frames[fog.keys[0].frame] if fog and fog.keys else None
    if fr is None or not fr.parts or len({p.page for p in fr.parts}) != 1 or len({p.pal for p in fr.parts}) != 1:
        raise ArtError("the mist's fog is not in this game's Alucard as the tools know it")
    if col[0x1F] != fog_col[0x1F]:
        raise ArtError("the mist's fog: the body's palette has another colour depth than Alucard's")
    free = free_blocks(col, {p.pal for f in o.frames for p in f.parts})
    if not free:
        raise ArtError("the body's palette %s has no free rows for the mist's fog" % o.col)
    if len(o.anims) > MAX_ANIM_INDEX or len(o.frames) >= 0xFFFF:
        raise ArtError("the body has no room for one more animation (the mist's fog)")
    page = a.pages[fr.parts[0].page]
    name = page[0] if page[0].lower().endswith(".csr") else page[0] + ".csr"
    data = next((b for n, b in source.items() if n.lower() == name.lower()), None)
    if data is None:
        raise ArtError("the mist's fog: Alucard's page %s is missing" % name)
    row = fog_col[0x20 + fr.parts[0].pal * 64:0x20 + fr.parts[0].pal * 64 + 64]
    c = bytearray(col)
    c[0x20 + free[0] * 64:0x20 + (free[0] + COSTUMES) * 64] = row * COSTUMES   # (the same in every costume)
    own_floor = feet(source, source_opd)
    f0, a0, p0 = len(o.frames), len(o.anims), len(o.pages)
    for p in fr.parts:
        p.page, p.pal, p.y = p0, free[0], p.y + floor - own_floor
    o.pages.append(page)
    o.frames.append(fr)
    o.anims.append(opdfile.Anim(FOG_ANIM, [opdfile.Key(f0, max(1, fog.keys[0].dur))]))
    o.col = "c_fg%s.col" % hashlib.sha256(c).hexdigest()[:6]
    try:
        o.check(f0, a0)
        opd = o.write(check=False)
    except opdfile.OpdError as e:
        raise ArtError("the body with the mist's fog: %s" % e) from None
    out = {n: b for n, b in body.items() if n != old}   # (nothing names the palette it was made from any more)
    out.update({opd_name: opd, o.col: bytes(c), name: data})
    return out


def anim_index(donor_anims, art, name):
    """The animation index of own animation `name` once merged after the donor's donor_anims animations."""
    for k, a in enumerate(art):
        if a["name"] == name:
            return donor_anims + k
    raise ArtError("no own animation named %s" % name)


__all__ = ["ArtError", "check", "spec_files", "merge", "add_fog", "feet", "raised", "page_names", "free_blocks", "anim_index", "stem_hash", "SPEC"]
