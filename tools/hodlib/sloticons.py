"""A character's own picture in a slot of the equipment page ("slot_icons" of a format 2 mod): any number of them at once.

The page draws a slot's picture as a frame of data/opd/menu/p_ui_equip0.opd: one 64x48 part of a 4-bit page with one of the 256
rows of 16 colours of its palette file; the same part with another row is the dimmed look. OpenHoD draws a listed character's
frames instead (hodproxy/cardicon.h, the engine kind menu_icons: a row of kinds\\menu_icons.txt per character UUID).

  picture(png)           a mod's .png as the shared package keeps it: 64x48, at most 15 colours
  path(mod, character, slot)   where it lies in the shared package (sharedpack.make_part)
  installed(folder, info)      the pictures of the installed package, the mods in load order
  compose(read, pictures)      the game's menu sprite with two frames more for each picture, as files of one start

Each picture goes on a page of its own mod-made pages (four to a page), so the game's pages stay as they are and a format 1
mod's card icon (card_icon_art.py) can be there too. Its colours take two rows no frame of the sprite uses (normal and dimmed).
When no row is left, the next pictures are drawn in the colours of the game's own slot icons. Nothing here has a limit but the
65535 frames of a sprite file.
"""
import io
import os
import re
import struct

from . import sotn_sprites as ss
from .card_icon_art import DIM_FRAME, DIM_PALETTE, MENU, NORMAL_PALETTE, OPD_REL, PAGE_REL, SLOT_FRAME

W, H = 64, 48
COLOURS = 15                 # (colour 0 of a row is the see-through one)
PAGE, PER_ROW, PER_PAGE = 128, 2, 4
FIRST_ROW = 16               # (the sprite's frames and its screens use rows below: 0-8 and 15)
PAGE_NAME = "f_ohs%04x.csr"  # (no game file is called that; the game finds a page by its bare name)
FOLDER = "openhod_slots/"
PATH_RE = re.compile(r"openhod_slots/([0-9a-f]{32})_([0-9a-f]{32})_([a-z]+)\.png")


class SlotIconError(ValueError):
    pass


def path(mod, character, slot):
    return "%s%s_%s_%s.png" % (FOLDER, mod.replace("-", ""), character.replace("-", ""), slot)


def _rgba(png):
    from PIL import Image
    try:
        img = Image.open(io.BytesIO(png))
        img.load()
        return img.convert("RGBA")
    except Exception as e:  # noqa: BLE001  (Pillow raises many kinds for a damaged file)
        raise SlotIconError("not a picture Pillow can read (%s)" % e) from None


def picture(png):
    """A mod's picture as a 64x48 .png with at most 15 colours: a smaller one in the middle, a pixel half or more opaque drawn.
    SlotIconError for a bigger or an empty one."""
    from PIL import Image
    img = _rgba(png)
    if img.width > W or img.height > H:
        raise SlotIconError("the picture is %dx%d, and the slot shows %dx%d" % (img.width, img.height, W, H))
    full = Image.new("RGBA", (W, H))
    full.paste(img, ((W - img.width) // 2, (H - img.height) // 2))
    raw = full.tobytes()
    px = [raw[k:k + 3] if raw[k + 3] >= 128 else None for k in range(0, len(raw), 4)]
    solid = [p for p in px if p is not None]
    if not solid:
        raise SlotIconError("the picture is empty")
    if len(set(solid)) > COLOURS:
        few = Image.frombytes("RGB", (len(solid), 1), b"".join(solid)).quantize(COLOURS, dither=Image.Dither.NONE)
        few = few.convert("RGB").tobytes()
        it = iter(few[k:k + 3] for k in range(0, len(few), 3))
        px = [None if p is None else next(it) for p in px]
    out = io.BytesIO()
    Image.frombytes("RGBA", (W, H), b"".join(bytes(4) if p is None else p + b"\xff" for p in px)).save(out, "PNG")
    return out.getvalue()


def installed(folder, info):
    """[(mod uuid, character uuid, slot, its file)] of the shared package in a folder (info: its mod.json), the mods in load
    order. The uuids with hyphens, in small letters."""
    import uuid
    order = {m[0]: n for n, m in enumerate(info.get("mods") or [])}
    out = []
    for rel in info.get("files") or {}:
        m = PATH_RE.fullmatch(rel)
        if m:
            mod, character = (str(uuid.UUID(x)) for x in m.group(1, 2))
            if mod in order:
                out.append((order[mod], mod, character, m.group(3), os.path.join(folder, *rel.split("/"))))
    return [x[1:] for x in sorted(out)]


def shown(entries):
    """installed's entries without those a mod lower in the list replaces (one character's slot, two pictures)."""
    last = {(e[1], e[2]): e for e in entries}
    return [e for e in entries if last[(e[1], e[2])] is e]


def _light(c):   # (b, g, r)
    return 114 * c[0] + 587 * c[1] + 299 * c[2]


def _near(c, row):
    """The place (1-15) of the colour of a row nearest to c."""
    return min(range(1, 16), key=lambda i: (sum((a - b) ** 2 for a, b in zip(c, row[i])), i))


def compose(read, pictures):
    """(files, frames): files {path under data/: bytes} of the menu sprite with the pictures (a list of picture()'s .png), and
    frames [(frame, dimmed frame)] of each. read(path under data/): the files as this start's mods leave them.
    SlotIconError when they are not the game's kind."""
    try:
        doc = ss.read_opd(read, OPD_REL)
        col_rel = MENU + doc.palette
        head, colours = ss.col_entries(read(col_rel))
        top = ss.col_top(head)
        page_head = read(PAGE_REL)[:ss.CSR_HEADER]
        if len(doc.frames) <= DIM_FRAME or len(doc.frame_parts(SLOT_FRAME)) != 1:
            raise SlotIconError("p_ui_equip0.opd doesn't have the game's slot icons")
        return _compose(doc, col_rel, head, colours, top, page_head, pictures)
    except (ss.SotnSpriteError, struct.error, TypeError, IndexError) as e:   # (TypeError: read gave None)
        raise SlotIconError("the game's menu sprite can't be read (%s)" % e) from None


def _compose(doc, col_rel, head, colours, top, page_head, pictures):
    def row(n):
        return [tuple(e[:3]) for e in colours[16 * n:16 * n + 16]]
    game, dim = row(NORMAL_PALETTE), row(DIM_PALETTE)
    used = {p[7] >> 8 for i in range(len(doc.frames)) for p in doc.frame_parts(i)}
    free = [n for n in range(FIRST_ROW, 256) if n not in used]   # (taken from the end)
    rows = {}   # ({the colours of a picture: (its normal row, its dimmed row, {colour: place})})

    def rows_of(colour_set):
        if colour_set in rows:
            return rows[colour_set]
        if all(c in game[1:] for c in colour_set):
            got = (NORMAL_PALETTE, DIM_PALETTE, {c: game.index(c, 1) for c in colour_set})
        elif len(free) >= 2:
            n, d = free.pop(), free.pop()
            at = {c: k for k, c in enumerate(sorted(colour_set, key=lambda c: (_light(c), c)), 1)}
            for c, k in at.items():
                colours[16 * n + k][:3] = c
                # (as dark as the game's dimmed icons: the dimmed colour of the game's icon colour as light as this one)
                colours[16 * d + k][:3] = dim[min(range(1, 16), key=lambda i: (abs(_light(game[i]) - _light(c)), i))]
            got = (n, d, at)
        else:
            got = (NORMAL_PALETTE, DIM_PALETTE, {c: _near(c, game) for c in colour_set})
        rows[colour_set] = got
        return got

    rec = doc.frames[SLOT_FRAME]
    boxes = struct.unpack_from(">H", rec, 39)[0]
    hitboxes = [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(boxes)]
    tail = rec[45 + 8 * boxes + 16:45 + 8 * boxes + 22]
    x0, y0 = doc.frame_parts(SLOT_FRAME)[0][:2]
    names, pages, frames, made = {n.lower() for n in doc.texture_names()}, [], [], {}
    for png in pictures:
        if png in made:
            frames.append(made[png])
            continue
        img = _rgba(png)
        if img.size != (W, H):
            raise SlotIconError("a picture is %dx%d, not %dx%d" % (img.size + (W, H)))
        raw = img.tobytes()
        px = [None if raw[k + 3] < 128 else tuple((v * top + 127) // 255 for v in (raw[k + 2], raw[k + 1], raw[k]))
              for k in range(0, len(raw), 4)]
        normal, dimmed, at = rows_of(frozenset(p for p in px if p is not None))
        n = len(made)
        if n % PER_PAGE == 0:
            name = PAGE_NAME % len(pages)
            if name in names or len(doc.textures) > 0xFFFE:
                raise SlotIconError("p_ui_equip0.opd has no room for the page %s" % name)
            doc.textures.append(ss.texture_entry(name, PAGE, PAGE, doc.textures[0][37]))
            pages.append((name, len(doc.textures) - 1, [0] * (PAGE * PAGE)))
        _name, page, sheet = pages[-1]
        u, v = n % PER_PAGE % PER_ROW * W, n % PER_PAGE // PER_ROW * H
        for y in range(H):
            for x in range(W):
                p = px[y * W + x]
                if p is not None:
                    sheet[(v + y) * PAGE + u + x] = at[p]
        if len(doc.frames) + 2 > 0xFFFF:
            raise SlotIconError("p_ui_equip0.opd has too many frames")
        made[png] = (len(doc.frames), len(doc.frames) + 1)
        for r in (normal, dimmed):
            doc.frames.append(ss.frame_record(rec[:45], hitboxes, [(x0, y0, page, u, v, W, H, r << 8, tail)]))
        frames.append(made[png])
    files = {OPD_REL: doc.to_bytes(), col_rel: ss.col_bytes(head, colours)}
    files.update({MENU + name: ss.csr_bytes(page_head, PAGE, PAGE, sheet) for name, _n, sheet in pages})
    return files, frames
