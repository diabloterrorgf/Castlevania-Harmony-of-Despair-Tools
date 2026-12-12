"""The Enemy Maker's part of the editor's server (page: static/enemies.html; library: hodlib/enemylib.py).

  GET  /enemies                      the page
  GET  /api/enemylib                 the library, the bases, which recomps can build modules here, free addresses
  POST /api/enemylib/new             {base, kind} -> a new enemy (not saved)
  POST /api/enemylib/save            {enemy} -> saved enemy (version + 1)
  POST /api/enemylib/variant         {source: {id} | {base}, spec: {name, kind?, art?, stats?, resist?}, dry?}: a quick
                                     variant (enemylib.make_variant) -> {enemy} (saved; dry: checked only)
  POST /api/enemylib/delete          {id}
  POST /api/enemylib/build           {id}: build a clone's modules, or an enemy made from scratch whole (art, XEX, store,
                                     host libraries; in the background); GET .../build_status
  POST /api/enemylib/ai              {ai, base, ...}: an AI checked and previewed; base "own" + own: {name, own}: an enemy
                                     made from scratch (aicomp's check, its own frames, animations and collision box)
  POST /api/enemylib/art             {base}: its palette rows, sprite pages (as indexed PNGs) and animations
  POST /api/enemylib/sprite          {base, art, anim}: one animation drawn with the colours and repainted pages
  POST /api/enemylib/page            {base, csr, image}: a repainted page checked and kept -> {name}
  POST /api/enemylib/own_import      {data: PNG data URL, name, sheet?: {cell, count, margin, spacing, columns}}: a
                                     frame picture or a sheet of an enemy made from scratch, checked, into projects/assets
                                     -> {name, w, h, frames: [{src, pivot}], sheet?, empty?} (no data: re-grid `name`)
  POST /api/enemylib/own_pack        {enemy}: its frames packed (hodlib/scratch/artpack.py), nothing saved -> pages,
                                     palette rows, per-frame packed and original pictures, colour-loss warnings
  POST /api/enemylib/own_sprite      {name}: the level editor's map sprite of an enemy made from scratch (animation 0)
  POST /api/enemylib/own_start       {base, piece: art|frames|anims|ai|stats, enemy}: that piece filled from an installed
                                     base (hodlib/scratch/ownstart.py; nothing saved) -> {own?, ai?, stats?, note,
                                     game_art?: {base, needs}, problem?}
  POST /api/enemylib/own_rom_games   {}: the ROM picker's tables (hodlib/rom_enemies/*.json) -> {tables: [{table, game,
                                     label, kind, enemies, ready}]}
  POST /api/enemylib/own_rom_take    {table, path, enemy?}: the player's ROM (a file on this PC) taken into the store for
                                     that table (hodlib/scratch/ownrom.py; enemy {name, own}: its own folder filled too)
                                     -> the store's status
  POST /api/enemylib/own_rom_enemies {table}: its enemies, each with its first frame drawn from the store (PNG data URL)
  POST /api/enemylib/own_rom_use     {enemy, table, id}: that enemy's rom block, frames, animations and hurt/death sounds
                                     for the own section (nothing saved) -> {own, sounds, note}
  POST /api/enemylib/own_rom_sounds  {table}: the sounds an author may add from that ROM -> {format, songs | strm, ready}
  POST /api/enemylib/own_rom_listen  {table, pick}: one of them decoded from this PC's store -> {wav: WAV data URL}
  POST /api/enemylib/own_rom_sound   {enemy, table, pick, name}: it added to the enemy's sounds as "name" (its rom block
                                     takes the file it reads; nothing saved) -> {own, sounds}
  POST /api/enemylib/export          {id} -> download URL of a .hodenemy;  GET /enemyexports/<file>
  POST /api/enemylib/import          {data: data URL}
  POST /api/enemylib/arena           {id}: Play's copy of a small test room with the enemy placed (for /api/export)
  POST /api/enemylib/preview_options {}: Preview in game's layouts (hodlib/aiscenarios.py), distances and characters
  POST /api/enemylib/preview_room    {layout, distance, facing}: the room it would install (nothing written)
  POST /api/enemylib/preview_in_game {id, character (0-10 or null: the menus pick), layout, distance (px), facing
                                     (toward/away), enemy?, close_game?}: saves, installs the room as Play's copy and
                                     starts Play on it (in the background; 409 code "game_running" while the game runs)
  POST /api/enemylib/preview_status  {}: its steps, error, and Play's own status once started
  POST /api/enemylib/ai_original     {base}: that base's own AI written down (hodlib/aioriginals.py; read-only) ->
                                     {found, kind, title, summary, states, script, fidelity, not_expressible}
  POST /api/enemylib/ai_timeline     {script}: the script read back into a timeline (hodlib/enemytimeline.py) ->
                                     {timeline} when nothing in it would be lost, else {readonly: a note, line}
  GET  /api/enemylib/kit_plan        clone building for the game in use (hodlib/clonekit.py): its steps, sizes, sources
                                     (read-only: it changes no file; zips older tools kept under the assets' own names
                                     are renamed per release by kit_start's setup and by kit_remove)
  POST /api/enemylib/kit_start       {}: set it up, resume or repair (in the background, with no yes); {answer: {run,
                                     step}}: yes to the question that run asked, and go on; GET .../kit_status
  POST /api/enemylib/kit_clear       no to the pending question: it and every earlier yes of that run are dropped
  POST /api/enemylib/kit_cancel      {run?}: stop it (Resume goes on from the last finished step); with `run`, only
                                     when that is the run going now (a test passes a run that never is)
  POST /api/enemylib/kit_remove      {tag}: remove the kit of that release, the game's or any other on this PC (its
                                     downloads and partial downloads too, and Microsoft's components we downloaded when
                                     no other kit uses them); {msvc: true}: only those, when no kit uses them;
                                     {unknown: true}: downloads of no known release. {} is refused: the page names it
"""
import base64
import io
import json
import os
import re
import threading
import time
import urllib.parse

from hodlib import chapterpack, clonekit, customenemies, enemylib, enemymodule, enemyproxy, gamepaths, library, spritepages
from hodlib.sprites import Sprite, parse_col

EXPORTS = os.path.join(library.ROOT, "work", "exports", "enemies")
BUILD = {"thread": None, "id": None, "log": [], "result": None, "error": None, "started": 0}
BUILD_LOCK = threading.Lock()
# (the setup in the background; "run_id" counts the runs, "allow": the yeses given in this chain of runs, kept here:
# the page only answers the question the latest run asked)
KIT = {"thread": None, "run": None, "tag": None, "ask": None, "error": None, "result": None, "started": 0, "cancelled": False,
       "run_id": 0, "allow": []}


def _png_data(img):
    from PIL import Image
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _decode_data_url(s):
    head, _, b64 = str(s).partition(",")
    if not head.startswith("data:") or ";base64" not in head:
        raise ValueError("expected a base64 data URL")
    return base64.b64decode(b64)


def _base_folder(base):
    """The installed DLC folder of a base's own sprites, or a base-game class's folder in the game's data (raises
    CustomEnemyError)."""
    if base in customenemies.BASE_GAME:
        d = customenemies.basegame_art_dir(base)
        if not d:
            raise customenemies.CustomEnemyError("colours of its own are not available for %s yet: it has no sprite "
                                                 "folder the HoD proxy can load (it draws as its base)" % base)
        if not os.path.isdir(d):
            raise customenemies.CustomEnemyError("the game's sprite folder for %s is missing" % base)
        return d
    _, dlc = customenemies.base_record(base, customenemies.package_folders(library.CONTENT))
    return os.path.join(dlc, "data", "enemy", customenemies.BASES[base][1][0])


def _main_opd(folder, base):
    """The opd a base's DLL draws (its name is inside the DLL; the folder's opd whose name ends like the base's)."""
    opds = sorted(f for f in os.listdir(folder) if f.lower().endswith(".opd"))
    if not opds:
        raise ValueError("%s has no sprite" % os.path.basename(folder))
    if base in customenemies.BASE_GAME:   # (the class's loader: p_<its constant name>.opd, the folder's name)
        want = "p_%s.opd" % os.path.basename(folder).lower()
        return os.path.join(folder, next((f for f in opds if f.lower() == want), opds[0]))
    want = base[4:].lower()
    for f in opds:
        if want.endswith(f[2:-4].lower()) or f[2:-4].lower().endswith(want[-5:]):
            return os.path.join(folder, f)
    return os.path.join(folder, opds[0])


# ------------------------------------------------------------------------------------------------ requests
def kit_summary():
    """Clone building for the game in use, in short (the page's status line): {"applies", "tag", "ready", "ok", "why",
    "how", "repair", "running", "kit", "mb"}. "applies": the game is a Wrexxial release the kit can serve; "ok": a
    finished kit that fits the game and has Microsoft's components (clonekit.health); "repair": they are gone. Never
    raises (a damaged exe, runtime or kit.json is a "why"), so the Enemy Maker's state always loads. "advice": for a
    Wrexxial release the kit doesn't serve, what to do (update the game or the tools); "on_pc": kits, downloads or
    Microsoft's components of clone building are on this PC (the dialog can remove them)."""
    t = KIT.get("thread")
    out = {"applies": False, "tag": None, "ready": False, "ok": False, "how": None, "repair": False,
           "why": "", "running": bool(t and t.is_alive()), "kit": None, "mb": 0, "advice": "", "on_pc": False}
    try:
        out["on_pc"] = os.path.isdir(clonekit.KITS) and bool(os.listdir(clonekit.KITS))
        g = clonekit.game_info()
        out.update(applies=not g["why"], tag=g["tag"], why=g["why"])
        if g["family"] == "wrexxial" and g["tag"] and g["tag"] not in clonekit.KNOWN_ASSETS:
            out["advice"] = g["why"]
        if g["why"]:
            return out
        k = clonekit.load_kit(g["tag"])
        out["kit"] = clonekit.kit_dir(g["tag"])
        if k:
            h = clonekit.health(k, g)
            out.update(ready=True, ok=h["ok"], how=h["match"]["how"], why=h["why"], repair=h["repair"], mb=clonekit.kit_mb(k))
    except Exception as e:  # noqa: BLE001  (the status line says it; the rest of the page works)
        out.update(ok=False, why="clone building could not be checked (%s)" % e)
    return out


def state():
    profiles = {}
    for p, v in enemymodule.PROFILES.items():
        r = enemymodule.profile(p)
        profiles[p] = {"title": v["title"], "available": enemymodule.available(p), "source": r["source"]}
    try:
        free = enemylib.free_slot(library.CONTENT and os.path.join(library.CONTENT))
    except enemylib.EnemyLibError:
        free = None
    rt, prof = enemyproxy.runtime_of(library.PATHS.get("exe"))
    store = customenemies.module_store()
    built = {n: sorted(customenemies.module_profiles(n)) for n in (os.listdir(store) if os.path.isdir(store) else [])
             if customenemies.CLONE_NAME_RE.match(n)}   # (every built module here, also those that came with levels)
    return {"enemies": enemylib.list_all(), "profiles": profiles, "free_slot": free, "game_profile": prof, "modules": built,
            "bases": customenemies.bases(library.CONTENT), "basegame": basegame_bases(), "elements": customenemies.ELEMENTS,
            "name_limit": {b: customenemies.clone_name_limit(b) for b in customenemies.BASES}, "kit": kit_summary()}


def basegame_bases():
    """The base-game classes the Enemy Maker offers (no module, no build: the HoD proxy runs them): name, installed (its
    record found in the game's data), its values, and what it can have of its own: "sprites" (colours and repainted
    pages), "partial" (what of its look stays stock), "replace" ("only my AI"), "collides" (collision of its own: walls,
    gravity and jump act on it), "own_turns" (beside its own AI, the engine sees its own wall / ledge turns and target-
    relative facing waits there: enemyai.BASE_GAME_OWN_TURN), "own_wait" (beside its own AI, its own AI waits on its
    animation in some states, where the AI's `anim` / `attack N` are ignored: enemyai.OWN_WAITS "wait"), "own_freeze"
    (one of those waits is on a key or frame of its animation, where another would freeze it: "freezes"), "own_cycle"
    (some states of its own AI move on only at an animation's end, where they are ignored too: OWN_WAITS "cycle"),
    "gravity" (its own gravity scale, which the Enemy Maker's Gravity multiplies: customenemies.BASE_GAME_GRAVITY),
    "data_only" (a base-game boss, customenemies.BASE_GAME_BOSSES: only its data and boss settings), "boss_byte" (its
    class is on the boss-byte list, hodlib/bossbyte.py: "Counts as the stage's boss" gives it the boss byte)."""
    from hodlib import bossbyte, enemyai
    out = []
    for b in customenemies.bases(library.CONTENT, basegame=True):
        if not b.get("basegame"):
            continue
        n = b["name"]
        out.append(dict(b, sprites=n in customenemies.BASE_GAME_SPRITES, replace=n in customenemies.BASE_GAME_REPLACE,
                        partial=customenemies.BASE_GAME_SPRITES_PARTIAL.get(n, ""), flyer=n in customenemies.BASE_GAME_NO_COLLISION,
                        collides=n not in customenemies.BASE_GAME_NO_COLLISION,
                        own_turns=n in enemyai.BASE_GAME_OWN_TURN and n not in customenemies.BASE_GAME_NO_COLLISION,
                        own_wait=bool((enemyai.OWN_WAITS.get(n) or {}).get("wait")),
                        own_freeze=bool((enemyai.OWN_WAITS.get(n) or {}).get("freezes")),
                        own_cycle=bool((enemyai.OWN_WAITS.get(n) or {}).get("cycle")),
                        gravity=customenemies.BASE_GAME_GRAVITY.get(n, 1.0),
                        data_only=n in customenemies.BASE_GAME_BOSSES,   # (a boss: no AI, colours or gravity of its own)
                        boss_byte=bossbyte.allowed(n)))
    return out




def art(base):
    if base not in customenemies.BASES and base not in customenemies.BASE_GAME:
        raise ValueError("unknown base")
    folder = _base_folder(base)
    info = customenemies.art_info(base, customenemies.package_folders(library.CONTENT))
    col = open(os.path.join(folder, info["col"]), "rb").read()
    pages = []
    for p in spritepages.pages_of(folder):
        png = spritepages.page_png(os.path.join(folder, p["file"]), col, p["main_row"] + customenemies.BASE_GAME_PAL_SHIFT.get(base, 0))
        pages.append(dict(p, image="data:image/png;base64," + base64.b64encode(png).decode()))
    sp = Sprite(_main_opd(folder, base))
    sp.pal_shift = customenemies.BASE_GAME_PAL_SHIFT.get(base, 0)
    anims = [{"i": i, "name": a.name or "anim %d" % i, "frames": len(a.keys)} for i, a in enumerate(sp.opd.anims) if a.keys]
    return dict(info, pages=pages, anims=anims)


def swap_pages(sp, folder, pages):
    """Put repainted pages ({csr file: picture in projects/assets}) into a loaded Sprite of `folder` (the level
    editor's custom enemy sprites use this too). A picture that is missing or no longer fits is left out."""
    if not pages:
        return
    files = {f.lower(): f for f in os.listdir(folder)}
    for i, name in enumerate(sp.opd.pages):   # (by the csr file each page index resolves to, as sprites.Sprite does)
        low = name.lower()
        real = files.get(low) or files.get(low + ".csr") or next((v for k, v in files.items() if k.endswith(".csr") and k.startswith(low)), None)
        pic = pages.get(real or "")
        if pic and i < len(sp.pages) and sp.pages[i] is not None:
            h, w = sp.pages[i].shape
            try:
                sp.pages[i] = spritepages.png_indices(open(os.path.join(enemylib.ASSETS, os.path.basename(pic)), "rb").read(), w, h)
            except (OSError, spritepages.PageError):
                pass


def sprite(base, art_, anim):
    """One animation of a base's sprite drawn with the given colours and repainted pages."""
    import numpy as np
    folder = _base_folder(base)
    clean = customenemies.clean_art(base, art_ or {}) if art_ else {}
    sp = Sprite(_main_opd(folder, base))
    sp.pal_shift = customenemies.BASE_GAME_PAL_SHIFT.get(base, 0)
    if clean and sp.col_path:
        data = open(sp.col_path, "rb").read()
        main = os.path.basename(sp.col_path) == customenemies.main_col(folder)
        sp.col = parse_col(customenemies.recolor_col(data, clean, overrides=main, mirror=customenemies.BASE_GAME_PAL_MIRROR.get(base)), top=customenemies.bank_top(data))
    swap_pages(sp, folder, clean.get("pages"))
    anims = [a for a in sp.opd.anims if a.keys]
    if not anims or int(anim or 0) < 0:   # (-1: every frame of the sprite, as many enemies' code picks frames itself)
        keys = [(i, 10) for i in range(min(len(sp.opd.frames), 120)) if sp.opd.frames[i].parts]
    else:
        a = anims[max(0, min(int(anim or 0), len(anims) - 1))]
        keys = [(f, d) for f, d in a.keys if f < len(sp.opd.frames)]
    boxes = [sp.opd.frames[f].bbox() for f, _ in keys]
    boxes = [b for b in boxes if b] or [(0, 0, 1, 1)]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    frames, hit = [], []
    for f, _ in keys:
        img, _ = sp.render(f, (x0, y0, x1, y1))
        frames.append(img)
        fr = sp.opd.frames[f]
        hit.append([[hx - fr.ox - x0, hy - fr.oy - y0, hw, hh] for hx, hy, hw, hh in fr.hitboxes])
    strip = np.concatenate(frames, 1)
    return {"image_data": _png_data(strip), "frames": len(frames), "w": x1 - x0, "h": y1 - y0, "origin": [-x0, -y0],
            "durations": [max(1, d) * 1000 // 60 for _, d in keys], "hitboxes": hit}


def page(base, csr, image):
    """Check a repainted page against the base's page and keep it in projects/assets; returns its name."""
    folder = _base_folder(base)
    files = {f.lower(): f for f in os.listdir(folder)}
    real = files.get(str(csr).lower())
    if not real or not real.lower().endswith(".csr"):
        raise ValueError("%s has no page %s" % (base, csr))
    raw = open(os.path.join(folder, real), "rb").read()
    import struct
    w, h = struct.unpack_from(">HH", raw, 0x20)
    data = _decode_data_url(image)
    spritepages.png_indices(data, w or 128, h or 128)   # (raises PageError with what is wrong)
    os.makedirs(enemylib.ASSETS, exist_ok=True)
    import hashlib
    name = "page_%s_%s.png" % (re.sub(r"[^A-Za-z0-9_]", "_", os.path.splitext(real)[0])[:30], hashlib.sha256(data).hexdigest()[:10])
    path = os.path.join(enemylib.ASSETS, name)
    if not os.path.exists(path):
        open(path, "wb").write(data)
    return {"name": name}


# ------------------------------------------------------------------------------------------------ made from scratch: Art
OWN_MAX_BYTES = 16 * 1024 * 1024   # (one PNG upload)
OWN_MAX_SIDE = 4096                # (a picture's width and height: ownedit's coordinates go up to 4096)
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def _own_name(name):
    """A frame picture's name checked: a plain .png file name in projects/assets (never a path)."""
    from hodlib.scratch import ownedit
    n = name if isinstance(name, str) else ""
    if not n or n != os.path.basename(n) or "/" in n or "\\" in n or ".." in n or ":" in n:
        raise ValueError("a picture name is a plain file name, not a path")
    if not ownedit.ASSET_RE.match(n) or not n.lower().endswith(".png"):
        raise ValueError("picture names: letters, digits, space, - _ . (64 at most) and .png")
    return n


def _own_rgba(data):
    """PNG bytes checked (type, size) -> RGBA array. Raises ValueError."""
    import numpy as np
    from PIL import Image
    if len(data) > OWN_MAX_BYTES:
        raise ValueError("the picture is larger than %d MB" % (OWN_MAX_BYTES // 1048576))
    if not data.startswith(PNG_MAGIC):
        raise ValueError("frames are PNG pictures (with transparency): this file is not a PNG")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "PNG":
                raise ValueError("not a PNG")
            if im.width > OWN_MAX_SIDE or im.height > OWN_MAX_SIDE or im.width < 1 or im.height < 1:
                raise ValueError("the picture is %dx%d: %d pixels a side at most" % (im.width, im.height, OWN_MAX_SIDE))
            return np.ascontiguousarray(np.asarray(im.convert("RGBA")))
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001  (a damaged PNG, a decompression bomb)
        raise ValueError("the PNG cannot be read (%s)" % (str(e) or e.__class__.__name__))


def _own_pivot(cell):
    """The default pivot of a frame picture: the middle of its opaque pixels, under their lowest row (the feet)."""
    import numpy as np
    from hodlib.scratch import artpack
    ys, xs = np.nonzero(cell[..., 3] >= artpack.ALPHA_CUT)
    return [int(xs.min() + xs.max() + 1) // 2, int(ys.max()) + 1]


def _own_sheet(s, name):
    """A sheet's grid checked as ownedit.validate does: {image, cell, count, margin, spacing, columns}."""
    from hodlib.scratch import ownedit
    if not isinstance(s, dict):
        raise ValueError("the sheet's grid: {cell, count, margin, spacing, columns}")
    return {"image": name, "cell": ownedit._pair(s.get("cell"), 1, ownedit.COORD, "the sheet's cell size"),
            "count": ownedit._int(s.get("count"), 1, ownedit.MAX_CELLS, "the sheet's cell count"),
            "margin": ownedit._pair(s.get("margin"), 0, ownedit.COORD, "the sheet's margin", (0, 0)),
            "spacing": ownedit._pair(s.get("spacing"), 0, ownedit.COORD, "the sheet's spacing", (0, 0)),
            "columns": None if s.get("columns") in (None, "", 0) else
            ownedit._int(s.get("columns"), 1, ownedit.MAX_CELLS, "the sheet's columns")}


def own_import(req):
    """A frame picture or a sheet for an enemy made from scratch: {data: PNG data URL, name, sheet?: grid}. Checked
    whole first (PNG, size, name, a sheet's grid and that it has a cell with pixels), then kept in projects/assets (a
    different picture of that name gets a new name, the same picture is reused). Without data, `name` is a picture
    already there and `sheet` a new grid for it. -> {name, w, h, frames: [{src, pivot}], sheet?, empty?}"""
    from hodlib.scratch import ownedit
    name = _own_name(req.get("name"))
    data = req.get("data")
    folder = enemylib.ASSETS
    if data in (None, ""):
        if req.get("sheet") is None:
            raise ValueError("no picture sent")
        p = os.path.join(folder, name)
        if not os.path.isfile(p):
            raise ValueError("the picture %s is not in projects/assets" % name)
        with open(p, "rb") as f:
            raw = f.read()
    else:
        try:
            raw = _decode_data_url(data)
        except (ValueError, TypeError) as e:
            raise ValueError("the picture: %s" % e)
    rgba = _own_rgba(raw)
    h, w = rgba.shape[:2]
    if req.get("sheet") is not None:
        sh = _own_sheet(req["sheet"], name)
        cells, empty = ownedit.slice_sheet(rgba, sh["cell"], sh["count"], sh["margin"], sh["spacing"], sh["columns"])
        if len(empty) == len(cells):
            raise ValueError("every cell of that grid is empty (no opaque pixels): check the cell size, margin and spacing")
        frames = [{"src": i, "pivot": _own_pivot(c), "w": int(c.shape[1]), "h": int(c.shape[0])}
                  for i, c in enumerate(cells) if i not in empty]
    else:
        from hodlib.scratch import artpack
        if not (rgba[..., 3] >= artpack.ALPHA_CUT).any():
            raise ValueError("%s is empty (no opaque pixels)" % name)
        sh, empty, frames = None, [], [{"src": 0, "pivot": _own_pivot(rgba), "w": w, "h": h}]
    if data not in (None, ""):
        os.makedirs(folder, exist_ok=True)
        stem, ext = os.path.splitext(name)
        n = 1
        while os.path.exists(os.path.join(folder, name)):   # (never replace a different picture: others may use it)
            with open(os.path.join(folder, name), "rb") as f:
                if f.read() == raw:
                    break
            n += 1
            name = "%s_%d%s" % (stem[:58], n, ext)
        else:
            with open(os.path.join(folder, name), "wb") as f:
                f.write(raw)
        if sh:
            sh["image"] = name
    out = {"name": name, "w": w, "h": h, "frames": frames}
    if sh:
        out.update(sheet=sh, empty=empty, cells=sh["count"])
    return out


def _game_rgb(c):
    """A palette colour as the game shows it: 5 bits a channel (the .col bank's depth, csrcol.write_col)."""
    return tuple(int(round(((v * 31 + 127) // 255) * 255 / 31)) for v in c)


def own_pack(enemy):
    """The Art tab's packed view of an enemy made from scratch (nothing saved): {pages: [PNG data URL] (each part in
    its palette row, at the game's colour depth), rows: {row: ["#rrggbb" x 16]}, frames: [{packed, original: PNG data
    URLs, packed_at / original_at: their top left from the pivot, parts, lost}], reduced, warnings, parts, unique}."""
    import numpy as np
    from hodlib.scratch import artpack, ownedit
    from hodlib.scratch.csrcol import ArtError, PAGE
    if not isinstance(enemy, dict):
        raise ValueError("no enemy sent")
    own = ownedit.validate(enemy.get("own"), str(enemy.get("name") or "it")[:40])
    if not own["frames"]:
        return {"pages": [], "rows": {}, "frames": [], "reduced": [], "warnings": [], "parts": 0, "unique": 0}
    inputs = ownedit.frame_inputs(own, enemylib.ASSETS, library.CONTENT)
    try:
        packed = artpack.pack(inputs)
    except ArtError as e:
        raise ValueError(str(e))
    rows = {r: [_game_rgb(c) for c in cols] for r, cols in packed.rows.items()}
    pages = [np.zeros((PAGE, PAGE, 4), np.uint8) for _ in packed.pages]
    for fr in packed.frames:
        for p in fr.parts:
            idx = packed.pages[p.page][p.v:p.v + p.h, p.u:p.u + p.w]
            pal = np.array([(0, 0, 0, 0)] + [c + (255,) for c in rows[p.pal][1:]], np.uint8)
            dst = pages[p.page][p.v:p.v + p.h, p.u:p.u + p.w]
            m = idx > 0
            dst[m] = pal[idx][m]
    game = artpack.Packed(packed.pages, rows, packed.frames, packed.parts_total, packed.parts_unique)
    lost = {}
    for r in packed.reduced:
        lost.setdefault(r["frame"], []).append(r)
    frames = []
    for i, (fin, fr) in enumerate(zip(inputs, packed.frames)):
        img, (x0, y0) = artpack.render(game, i)
        a = np.asarray(fin["image"])
        op = a[..., 3] >= artpack.ALPHA_CUT
        ys, xs = np.nonzero(op)
        ox0, oy0 = int(xs.min()), int(ys.min())
        orig = np.where(op[..., None], a, 0).astype(np.uint8)[oy0:int(ys.max()) + 1, ox0:int(xs.max()) + 1]
        px, py = fin["pivot"]
        frames.append({"name": fin["name"], "packed": _png_data(img), "packed_at": [int(x0), int(y0)],
                       "original": _png_data(np.ascontiguousarray(orig)), "original_at": [int(ox0 - px), int(oy0 - py)],
                       # (the Frames tab, M4 step 3: the picture's opaque area and size, the pivot and boxes the build
                       # uses, all in picture coordinates; a game frame's default to its base frame's)
                       "src_at": [ox0, oy0], "size": [int(a.shape[1]), int(a.shape[0])], "pivot": [int(px), int(py)],
                       "boxes": [[int(v) for v in b] for b in fin["hitboxes"]],
                       "parts": len(fr.parts), "lost": [{"part": r["part"], "colours": r["colours"],
                                                        "rect": [r["rect"][0] - int(px), r["rect"][1] - int(py)] + r["rect"][2:]}
                                                       for r in lost.get(i, [])]})
    names = ["frame %d" % i for i in range(len(inputs))]
    return {"pages": [_png_data(p) for p in pages],
            "rows": {str(r): ["#%02x%02x%02x" % c for c in cols] for r, cols in rows.items()},
            "frames": frames, "reduced": packed.reduced, "warnings": artpack.warnings(packed, names),
            "parts": packed.parts_total, "unique": packed.parts_unique}


def start_build(eid):
    if enemylib.load(eid)["kind"] not in ("clone", "own"):   # (own: made from scratch, enemylib.build_own)
        raise ValueError("only cloned enemies and enemies made from scratch have modules to build")
    with PREVIEW_LOCK, BUILD_LOCK:   # (always PREVIEW_LOCK first, as preview_start: no deadlock)
        p = PREVIEW.get("thread")
        if p and p.is_alive() and PREVIEW.get("id") == eid:
            raise ValueError("a preview of this enemy is being installed: build once it has started")
        t = BUILD.get("thread")
        if t and t.is_alive():
            raise ValueError("a build is running already (%s)" % BUILD["id"])
        k = KIT.get("thread")   # (the clone kit it may build with is being set up or repaired: kit_start checks too)
        if k and k.is_alive():
            raise ValueError("clone building is being set up: wait for it (or cancel it) first")
        BUILD.update(id=eid, log=[], result=None, error=None, started=time.time())

        def run():
            try:
                BUILD["result"] = enemylib.build_modules(eid, library.CONTENT, log=lambda m: BUILD["log"].append(m))
            except Exception as e:  # noqa: BLE001  (reported to the page)
                BUILD["error"] = str(e)
        th = threading.Thread(target=run, daemon=True)
        BUILD["thread"] = th
        th.start()


def build_status():
    t = BUILD.get("thread")
    return {"id": BUILD["id"], "running": bool(t and t.is_alive()), "log": BUILD["log"][-30:], "result": BUILD["result"],
            "error": BUILD["error"], "seconds": int(time.time() - BUILD["started"]) if BUILD["started"] else 0}


# ------------------------------------------------------------------------------------------------ clone kit
def kit_plan():
    out = clonekit.plan()   # (offline: the release's sizes and SHA-256 are built in; read-only, also old-named zips)
    return dict(out, status=kit_status())


def kit_start(allow=None, answer=None):
    """Start, resume or repair (no yes: `allow` must be empty), or answer yes to the question the latest run asked
    (`answer`: {"run", "step"} of that question) and go on with the yeses given since that chain of runs began. A
    question of an earlier run, or one a No dropped (kit_clear), can't be answered."""
    if allow is None:
        allow = []
    if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
        raise ValueError("allow must be a list of step names")
    if allow:
        raise ValueError("a yes is given by answering the question the setup asked (answer), not by a list")
    g = clonekit.game_info()
    if g["why"]:
        raise ValueError(g["why"])
    with BUILD_LOCK:   # (start_build takes it too: no module build can start between this check and the run)
        t = KIT.get("thread")
        if t and t.is_alive():
            raise ValueError("clone building is being set up already")
        b = BUILD.get("thread")
        if b and b.is_alive():
            raise ValueError("a module is being built (%s): wait for it to finish first" % BUILD["id"])
        if answer is not None:
            ask = KIT.get("ask")
            if not isinstance(answer, dict) or not ask or answer.get("run") != ask.get("run") or \
                    answer.get("step") != ask.get("step") or ask.get("run") != KIT["run_id"] or KIT["tag"] != g["tag"]:
                raise ValueError("that question is no longer open: press %s to ask again"
                                 % ("Repair" if clonekit.load_kit(g["tag"]) else "Resume"))
            yes = sorted(set(KIT["allow"]) | {ask["step"]})
        else:
            yes = []   # (a new chain: every yes is asked again)
        run = clonekit.Run()
        KIT["run_id"] += 1
        rid = KIT["run_id"]
        KIT.update(run=run, tag=g["tag"], ask=None, error=None, result=None, started=time.time(), cancelled=False, allow=yes)

        def go():
            try:
                k = clonekit.setup(allow=yes, run=run)
                KIT["result"] = {"tag": k["tag"], "kit": k["dir"], "mb": clonekit.kit_mb(k),
                                 "peak_mb": clonekit.kit_mb(k, "peak"), "seconds": k.get("seconds", 0),
                                 "repaired": bool(k.get("repaired")), "match": clonekit.match(k, clonekit.game_info())}
                KIT["allow"] = []
            except clonekit.NeedsConsent as e:
                KIT["ask"] = dict(e.ask, run=rid)
            except clonekit.Cancelled:
                KIT["cancelled"] = True
                run.log("Cancelled: Resume goes on from the last finished step")
            except Exception as e:  # noqa: BLE001  (reported to the page)
                KIT["error"] = str(e)
                run.log("Stopped: %s" % e)
        th = threading.Thread(target=go, daemon=True)
        KIT["thread"] = th
        th.start()


def kit_status():
    t, run = KIT.get("thread"), KIT.get("run")
    return {"running": bool(t and t.is_alive()), "tag": KIT["tag"], "log": run.lines[-40:] if run else [],
            "progress": run.progress if run else "", "ask": KIT["ask"], "error": KIT["error"], "result": KIT["result"],
            "cancelled": KIT["cancelled"], "seconds": int(time.time() - KIT["started"]) if KIT["started"] else 0,
            "run_id": KIT["run_id"]}


def kit_clear():
    """No to the pending question (or the dialog opened again): the question and every yes given in that chain of runs
    are dropped, so the next Start / Resume / Repair asks each one again."""
    with BUILD_LOCK:
        t = KIT.get("thread")
        if t and t.is_alive():
            raise ValueError("clone building is being set up: cancel it first")
        KIT.update(ask=None, allow=[], error=None, cancelled=False)
    return {"ok": True}


def kit_cancel(run_id=None):
    """Stop the run going now; `run_id`: only when it is that run (else nothing is stopped)."""
    run, t = KIT.get("run"), KIT.get("thread")
    if run_id is not None and run_id != KIT["run_id"]:
        return {"stopping": False}
    if run and t and t.is_alive():
        run.stop()
        return {"stopping": True}
    return {"stopping": False}


def kit_remove(tag=None, msvc=False, unknown=False):
    """Remove the kit (and downloads) of release `tag` (the game's or any other on this PC, also with another game or
    Dojutsu in use); `msvc`: only Microsoft's components we downloaded, when no kit uses them; `unknown`: our downloads
    of no known release. Exactly one of them: a request that names none is refused (never the game's kit by default),
    and so is a tag with nothing on this PC."""
    if tag is not None and (not isinstance(tag, str) or not clonekit.TAG_RE.match(tag)):
        raise ValueError("bad release tag")
    if (tag is not None) + bool(msvc) + bool(unknown) != 1:
        raise ValueError("say what to remove: a release tag, Microsoft's components or the unknown downloads")
    with BUILD_LOCK:
        for what, rec in (("clone building is being set up", KIT), ("a module is being built", BUILD)):
            t = rec.get("thread")
            if t and t.is_alive():
                raise ValueError("%s: wait for it (or cancel it) first" % what)
        if tag is not None and tag not in {k["tag"] for k in clonekit.pc_kits()[0]}:
            raise ValueError("nothing of clone building for Wrexxial's %s is on this PC" % tag)
        try:
            freed = clonekit.remove_msvc() if msvc else clonekit.remove_unknown() if unknown else clonekit.remove(tag)
        finally:
            KIT.update(ask=None, allow=[], error=None, result=None, cancelled=False)
    return {"freed_mb": round(freed / 1048576), "tag": tag, "msvc": bool(msvc), "unknown": bool(unknown)}


ARENA_STAGE = "stage00_00"


# Cells: at least the game's view (120 x 68 cells, the level editor's check), with the floor at the bottom, so the
# players start well below the HUD (a smaller level shows in a corner of the screen, much of it under the HUD).
ARENA_W, ARENA_H = 120, 68


def _arena_tiles(lib):
    """(solid fg tile, empty-space bg tile) of the arena's stage: the commonest of each in the library stage."""
    import numpy as np
    from hodlib import room_prefabs
    meta = json.load(open(os.path.join(lib, ARENA_STAGE, "stage.json")))
    fg, bg, hit = room_prefabs._stage_cells(os.path.join(lib, ARENA_STAGE), meta)
    solid = (hit & 0xFF) == 0x03
    surface = solid.copy()   # (floor tops: solid cells with open space above, drawn, not the dark filler inside walls)
    surface[1:] &= ~solid[:-1]
    surface[0] = False
    vals, counts = np.unique(fg[surface & (fg != 0)], return_counts=True)
    wall = int(vals[np.argmax(counts)]) if len(vals) else 0
    vals, counts = np.unique(bg[~solid & (bg != 0)], return_counts=True)
    back = int(vals[np.argmax(counts)]) if len(vals) else 0
    return wall, back


def arena(eid, enemy=None):
    """Play's copy of a test room: a plain box (floor, walls, ceiling, all one room) drawn with Chapter 1's tiles, the
    enemy twice on its floor, the players at its left. The page sends it to /api/export and starts it with /api/play
    like the level editor's Play."""
    import numpy as np
    e = enemylib.validate(enemy) if enemy else enemylib.load(eid)
    lib = os.path.join(library.ROOT, "library")
    wall, back = _arena_tiles(lib)
    w, h = ARENA_W, ARENA_H
    solid = np.zeros((h, w), bool)
    solid[h - 3:, :] = True          # floor: 3 rows
    solid[:2, :] = True              # ceiling
    solid[:, :2] = solid[:, w - 2:] = True   # walls
    ch = np.where(solid, 0x0103, 0x0100).astype("<u2")   # (room 1 everywhere; 0x03 solid)
    pf = np.where(solid & bool(wall), (1 << 24) | wall, 0).astype("<u4")
    pb = np.where(~solid & bool(back), (1 << 24) | 0x800000 | back, 0).astype("<u4")
    feet = (h - 3) * 16 - 1
    entry, look = enemylib.to_level(e)
    entry["id"] = "e1"
    players = [[(64 + 12 * i) * 2, feet] for i in range(6)]
    enemies = [{"x": cx * 16 * 2, "y": arena_enemy_y(e, feet + 1), "name": "@e1", "flags": 0,
                "params": "0000000000000000"} for cx in (24, 34)]   # (a few steps from the players)
    pl = {"players": players, "player_floats": "", "spawners": [], "enemies": enemies, "gimmicks": []}
    proj = {"name": chapterpack.EDITOR_TEST_ID, "id": chapterpack.EDITOR_TEST_ID, "title": "Enemy test: " + e["name"],
            "width": w, "height": h, "tilesets": [ARENA_STAGE],
            "fg": base64.b64encode(pf.tobytes()).decode(), "bg": base64.b64encode(pb.tobytes()).decode(),
            "hit": base64.b64encode(ch.astype("<u2").tobytes()).decode(),
            "far": ARENA_STAGE, "far_image": "", "bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1", "area": 0, "flag34": 0,
            "boss_room": 0, "normal": pl, "hard": json.loads(json.dumps(pl)), "format": 3, "custom_enemies": [entry],
            "package": chapterpack.EDITOR_PACKAGE, "chapter": chapterpack.EDITOR_CHAPTER,
            "stage": "stage%02d_99" % chapterpack.EDITOR_PACKAGE}
    if look:
        proj["enemy_art"] = {look[0]: look[1]}
    return proj


def arena_enemy_y(e, floor):
    """The test room's enemy position (its sprite pivot) above the floor's top row `floor`: 1 px above it, as the
    walkers stand; a base without a box of its own (enemyclone.flies_alone, in the mode its AI runs in) so that the
    feet of the body box its AI's "walls on" asks for (enemyclone.fly_box) rest on the floor: floor - b. (Lower, the
    box would start inside the floor: the game freezes a box whose feet start 16 px or more inside, so the engine
    lifts a tall box out first and makes a short one wait; docs/research/ENEMY_AI.md.)"""
    from hodlib import enemyclone
    base = e.get("base")
    if base not in customenemies.BASES or base in customenemies.BASE_GAME:
        return floor - 1
    ai = e.get("ai") if e.get("kind") == "clone" and not e.get("ai_error") else None
    mode = ai.get("mode") if isinstance(ai, dict) else None   # (no AI of its own runs: as "beside its own AI")
    if not enemyclone_flies(base, mode):
        return floor - 1
    return floor - enemyclone.fly_box(base)[3]


def preview_half_width(base, flies):
    """The AI preview body's half width (px, as the game's points: at most 25): a cloned walker's box
    (enemyclone.WALK_BOX), a flyer's body box (FLY_BOX); base-game classes and the rest: 8. As the game's wall points:
    |floor((l - r) / 2)| = ceil((r - l) / 2), one px more than (r - l) // 2 for an odd width."""
    from hodlib import enemyclone
    box = None if base in customenemies.BASE_GAME else enemyclone.fly_box(base) if flies else enemyclone.walk_box(base)
    return min(25, -((box[0] - box[2]) // 2)) if box else 8


def enemyclone_flies(base, mode):
    from hodlib import enemyclone
    if base in customenemies.BASE_GAME:   # (as the proxy's engine: a class without collision of its own flies; walls,
        return base in customenemies.BASE_GAME_NO_COLLISION   # gravity and jump do nothing on it: SimHost no_collision)
    return enemyclone.flies_alone(base, "replace" if mode == "replace" else "extend")


# ------------------------------------------------------------------------------------------------ the AI room preview
# (cached: each base's sprite facts and each sheet are read once; the art's colours are part of a sheet's key)
_AI_CACHE = {"opd": {}, "sheet": {}}
_AI_CACHE_LOCK = threading.Lock()
SHEET_FRAMES = 400   # (frames drawn into one sheet at most: the rest of a big sprite's animations stay out)


def _enemy_opd(base):
    """(base's main opd path, its Opd) or None when it has no sprite here (cached)."""
    from hodlib.sprites import Opd
    with _AI_CACHE_LOCK:
        if base in _AI_CACHE["opd"]:
            return _AI_CACHE["opd"][base]
    try:
        folder = _base_folder(base)
        path = _main_opd(folder, base)
        got = (path, Opd(path))
    except (customenemies.CustomEnemyError, ValueError, OSError, KeyError, IndexError, TypeError):
        got = None
    with _AI_CACHE_LOCK:
        _AI_CACHE["opd"][base] = got
    return got


def enemy_anim_lengths(base):
    """{animation number: its length in frames (1/60 s)} of the base's own sprite, as `anim N` numbers them (the opd's
    index); {} without a sprite."""
    got = _enemy_opd(base)
    if not got:
        return {}
    return {i: sum(max(1, d) for _, d in a.keys) for i, a in enumerate(got[1].anims) if a.keys}


def enemy_anim_keys(base):
    """{animation number: [(frame number, frames shown)]} of the base's own sprite (the preview's anim_frame); {}
    without a sprite."""
    got = _enemy_opd(base)
    if not got:
        return {}
    return {i: [(int(f), max(1, int(d))) for f, d in a.keys] for i, a in enumerate(got[1].anims) if a.keys}


def preview_box(base, flies):
    """The preview body's box (l, t, r, b from the sprite pivot, y down): a walker clone's WALK_BOX, a flyer's FLY_BOX,
    else from its sprite's first key frame: l, r and t + 1 of its hitbox 0 (else of its picture), the bottom its
    lowest picture row + 2 (gen_fly_box.py's rule: the feet points just under the picture, so it stands on the floor
    it is drawn on), else a 16 x 27 walker."""
    from hodlib import enemyclone
    if base not in customenemies.BASE_GAME:
        box = enemyclone.fly_box(base) if flies else enemyclone.walk_box(base)
        if box:
            return tuple(box)
    got = _enemy_opd(base)
    if got:
        opd = got[1]
        for a in opd.anims:
            for f, _ in a.keys:
                if f < len(opd.frames):
                    fr = opd.frames[f]
                    bb = fr.bbox()
                    if not bb:
                        continue
                    if fr.hitboxes and fr.hitboxes[0][2] > 0 and fr.hitboxes[0][3] > 0:
                        x, y, w, _ = fr.hitboxes[0]
                        x, y = x - fr.ox, y - fr.oy
                        return (int(x), min(int(y) + 1, int(bb[3])), int(x + w), int(bb[3]) + 1)
                    return (int(bb[0]), int(bb[1]), int(bb[2]), int(bb[3]) + 1)
    return (-8, -26, 8, 1)


def _sheet_of(sp, anims):
    """One picture of the frames the listed animations use, and where each is: {"image", "frames": [[x, y, w, h, ox,
    oy, hitboxes]] (ox, oy: the picture's top left from the pivot; hitboxes [[x, y, w, h]] from the pivot), "anims":
    {N: {"keys": [[frame, ms]], "len": frames at 60 a second}}} (hodlib.sprites.sheet, shared with the Character
    Viewer; key times here in ms)."""
    from hodlib.sprites import sheet
    img, frames, out_anims, _ = sheet(sp, anims, limit=SHEET_FRAMES)
    for a in out_anims.values():
        a["keys"] = [[f, t * 1000 // 60] for f, t in a["keys"]]
    return {"image": _png_data(img), "frames": frames, "anims": out_anims}


def _enemy_sheet(base, art_):
    from hodlib.sprites import Sprite
    folder = _base_folder(base)
    clean = customenemies.clean_art(base, art_ or {}) if art_ else {}
    sp = Sprite(_main_opd(folder, base))
    sp.pal_shift = customenemies.BASE_GAME_PAL_SHIFT.get(base, 0)
    if clean and sp.col_path:   # (its colours and repainted pages, as the sprite preview draws them)
        data = open(sp.col_path, "rb").read()
        main = os.path.basename(sp.col_path) == customenemies.main_col(folder)
        sp.col = parse_col(customenemies.recolor_col(data, clean, overrides=main, mirror=customenemies.BASE_GAME_PAL_MIRROR.get(base)), top=customenemies.bank_top(data))
    swap_pages(sp, folder, clean.get("pages"))
    return _sheet_of(sp, [(i, a) for i, a in enumerate(sp.opd.anims) if a.keys])


def _player_sheet(ch):
    """A character's idle and walk animations from the user's game files (its pack's folder for the DLC characters)."""
    from hodlib.sprites import Sprite
    if ch["pack"] is None:
        root = library.GAME_DATA
    else:
        root = customenemies.package_folders(library.CONTENT).get(ch["pack"])
        if not root:
            raise ValueError("%s's character pack is not installed" % ch["name"])
    folder = os.path.join(root, "data", "opd", "player", ch["folder"])
    if not os.path.isdir(folder):
        raise ValueError("%s's sprite folder is missing in the game's files" % ch["name"])
    files = {f.lower(): f for f in os.listdir(folder)}
    opd = files.get(ch["opd"].lower())
    if not opd:
        raise ValueError("%s's sprite is missing in the game's files" % ch["name"])
    sp = Sprite(os.path.join(folder, opd))
    return _sheet_of(sp, [(n, sp.opd.anims[n]) for n in (ch["idle"], ch["walk"]) if n < len(sp.opd.anims)])


def ai_sheets(base, art_, character):
    """The preview's pictures: {"enemy": sheet or {"error"}, "player": sheet or {"error"}, "character"}; each sheet
    made once per base and colours / per character (cached)."""
    from hodlib import aiscenarios
    ch = aiscenarios.character(character)
    out = {"character": ch}
    for who, key, make in (("enemy", ("e", base, json.dumps(art_ or {}, sort_keys=True)), lambda: _enemy_sheet(base, art_)),
                           ("player", ("p", ch["id"]), lambda: _player_sheet(ch))):
        with _AI_CACHE_LOCK:
            got = _AI_CACHE["sheet"].get(key)
        if got is None:
            if who == "enemy" and base not in customenemies.BASES and base not in customenemies.BASE_GAME:
                got = {"error": "no base"}
            else:
                try:
                    got = make()
                except (customenemies.CustomEnemyError, ValueError, OSError, KeyError, IndexError, TypeError) as e:
                    got = {"error": str(e) or e.__class__.__name__}
            with _AI_CACHE_LOCK:
                if len(_AI_CACHE["sheet"]) > 64:
                    _AI_CACHE["sheet"].clear()
                _AI_CACHE["sheet"][key] = got
        out[who] = got
    return out


def ai_room_preview(blob, req, base, mode, flies, own_probe, seconds):
    """The page's preview run: the AI in a test room (hodlib/aiscenarios: req's scenario, distance, face) against the
    chosen character's real body, with the base's animation lengths. -> (trace with detail rows, extra fields)."""
    from hodlib import aiscenarios, enemyai
    ch = aiscenarios.character(req.get("character"))
    face = req.get("face") if req.get("face") in (-1, 1) else None
    room = aiscenarios.build(str(req.get("scenario") or "flat"), req.get("distance") or aiscenarios.DIST_DEFAULT, face)
    box = preview_box(base, flies)
    lengths = enemy_anim_lengths(base)
    trace = enemyai.simulate(blob, seconds=seconds, every=2, detail=True, room=room, x=float(room["enemy"]["x"]),
                             player_x=float(room["player"]["x"]), box=box, player_box=ch["box"], face=room["face"],
                             flyer=flies, no_collision=base in customenemies.BASE_GAME_NO_COLLISION,
                             box_check=not own_probe, half_width=preview_half_width(base, flies),
                             loops=customenemies.BASE_GAME_LOOPS.get(base),
                             gravity_k=customenemies.effective_gravity(base, req.get("gravity"), mode),
                             step_cap=base not in customenemies.BASE_GAME_NO_STEP_CAP,
                             anim_lengths=lengths, start_anim=0 if lengths else None, keep_loop=True,
                             anim_keys=enemy_anim_keys(base), attack_keeps=base not in customenemies.BASE_GAME,
                             attack_own=enemyai.attack_own_preview(base, mode),
                             exe=base in customenemies.BASE_GAME)
    return trace, {"room": room, "character": ch, "box": list(box), "anim_lengths": {str(k): v for k, v in lengths.items()},
                   "player_pos": aiscenarios.player_position(ch, room["player"]["floor"])}


# ---- the AI preview of an enemy made from scratch (M4 step 4): its own packed frames, animations and collision box,
# from the own section the page sends (base "own", req["own"]: {name, own}); nothing saved
def own_packed(enemy):
    """(the own section checked, its artpack.Packed) of an enemy made from scratch as the page sends it ({name, own});
    cached by the own section (a picture's name changes with its bytes: own_import gives another bytes a new name)."""
    from hodlib.scratch import artpack, ownedit
    from hodlib.scratch.csrcol import ArtError
    if not isinstance(enemy, dict):
        raise ValueError("no enemy made from scratch sent")
    own = ownedit.validate(enemy.get("own"), str(enemy.get("name") or "it")[:40])
    if not own["frames"]:
        raise ValueError("it has no frames yet")
    key = json.dumps(own, sort_keys=True)
    with _AI_CACHE_LOCK:
        got = _AI_CACHE.setdefault("own", {}).get(key)
    if got is None:
        try:
            got = (own, artpack.pack(ownedit.frame_inputs(own, enemylib.ASSETS, library.CONTENT)))
        except ArtError as e:
            raise ValueError(str(e))
        with _AI_CACHE_LOCK:
            if len(_AI_CACHE["own"]) > 16:
                _AI_CACHE["own"].clear()
            _AI_CACHE["own"][key] = got
    return got


def _own_rebuild_packed(name):
    """(M4d) (own section, artpack.Packed) of a built game-art enemy whose store has no sprites/ (one a share pack
    brought): drawn in memory from own.json's rebuild record, its source/ pictures and this PC's game files, as
    ownedit.rebuild_art does; nothing is written. None when the store has no rebuild record. Raises ValueError with a
    clear note when this PC can't draw it (its base not installed, a damaged record)."""
    from hodlib.scratch import artpack, ownedit, ownkind
    from hodlib.scratch.csrcol import ArtError
    st = ownkind.store(name)
    try:
        info = ownkind.read_store(st)
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, customenemies.CustomEnemyError):
        return None
    game = ownkind.game_art_of(info)
    if not ownkind.drawn_of(info) or not isinstance(info.get("rebuild"), dict):
        return None
    try:
        own = ownkind.check_rebuild(st, info, name)
        if game:
            ownkind.need_game_here(game["base"], name, library.CONTENT)
        if ownkind.rom_art_of(info):   # (2026-12-05: drawn from this PC's store of the player's ROM)
            ownkind.need_rom_here(own, name)
        key = "rebuild:" + json.dumps(own, sort_keys=True)
        with _AI_CACHE_LOCK:
            got = _AI_CACHE.setdefault("own", {}).get(key)
        if got is None:
            got = (own, artpack.pack(ownedit.frame_inputs(own, os.path.join(st, "source"), library.CONTENT)))
            with _AI_CACHE_LOCK:
                if len(_AI_CACHE["own"]) > 16:
                    _AI_CACHE["own"].clear()
                _AI_CACHE["own"][key] = got
        return got
    except (customenemies.CustomEnemyError, ownedit.OwnEditError, ArtError, OSError) as ex:
        raise ValueError("%s's picture can't be shown here: %s" % (name, ex))


def _own_sprite_version(name, lib):
    """(M4e) A short hash of what the map sprite of `name` is drawn from: the library enemy's description and its build
    in the module store (own.json, sprites/ and source/ by size and time), so the level editor redraws it on a change."""
    import hashlib
    from hodlib.scratch import ownkind
    h = hashlib.sha1(json.dumps(lib["own"] if lib is not None else None, sort_keys=True, default=str).encode())
    st = ownkind.store(name)
    for rel in ("own.json", "sprites", "source"):
        p = os.path.join(st, rel)
        for f in ([p] if rel == "own.json" else sorted(os.path.join(p, n) for n in os.listdir(p)) if os.path.isdir(p) else []):
            try:
                s = os.stat(f)
                h.update(("%s|%d|%d;" % (os.path.basename(f), s.st_size, s.st_mtime_ns)).encode())
            except OSError:
                h.update(("%s|-;" % os.path.basename(f)).encode())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------- ROM art (2026-12-05, hodlib/scratch/ownrom.py)
def own_rom_games():
    """The ROM picker's tables: {tables: [{table, game, label, kind, enemies, ready}]} (a damaged table: its error)."""
    from hodlib.scratch import ownrom
    out = []
    for tid, path in ownrom.tables():
        try:
            t = ownrom.load_table(path)
            out.append({"table": tid, "game": t.get("game"), "label": t.get("label"), "kind": t.get("kind"),
                        "enemies": len(t["enemies"]), "ready": ownrom.table_status(t)["ready"]})
        except (ownrom.RomError, OSError, ValueError, KeyError, TypeError) as ex:
            out.append({"table": tid, "error": str(ex)})
    return {"tables": out}


def own_rom_take(req):
    """The player's ROM at `path` taken for a table (its enemies' files, once); an enemy {name, own} whose rom block is
    from that table gets its own folder filled from it. -> the table store's status (+ "enemy": its folder's)."""
    from hodlib.scratch import ownedit, ownrom
    t = ownrom.table(req.get("table"))
    path = req.get("path")
    if path is None:   # (the system's own file dialog, as the level editor's ROM tiles pick)
        from hodlib import dialogs
        what = {"gba-rom": "GBA ROMs", "nds-rom": "NDS ROMs", "j2me-jar": "J2ME games (.jar)"}.get(t.get("kind"),
                                                                                                  "ROMs")
        path = dialogs.open_file("Choose your own copy: %s" % (t.get("label") or t["game"]),
                                 [(what + " (or a .zip of one)", "*.gba;*.nds;*.jar;*.zip")])
        if not path:
            return {"cancelled": True}
    if not isinstance(path, str) or not os.path.isfile(path):
        raise ValueError("choose your %s: that file is not there" % (t.get("label") or t["game"]))
    try:
        out = ownrom.take_table(t, path)
    except ownrom.RomError as ex:
        raise ValueError(str(ex))
    enemy = req.get("enemy")
    if isinstance(enemy, dict) and isinstance(enemy.get("own"), dict) and enemy["own"].get("rom"):
        try:
            own = ownedit.validate(enemy["own"], str(enemy.get("name") or "it")[:40])
            if own["rom"].get("table") == t["id"]:
                out["enemy"] = ownrom.status(own)
        except (ownedit.OwnEditError, OSError, ValueError) as ex:
            out["enemy"] = {"ready": False, "error": str(ex)}
    return out


def own_rom_enemies(req):
    """A table's enemies, each with its first frame drawn from this PC's store: {table, label, ready, enemies: [{id,
    name, frames, anims, sounds, picture | error}]}."""
    from hodlib.scratch import ownrom
    t = ownrom.table(req.get("table"))
    st = ownrom.table_status(t)
    out = {"table": t["id"], "label": t.get("label"), "game": t.get("game"), "ready": st["ready"], "enemies": []}
    rom = _MemoFiles(ownrom.table_reader(t)) if st["ready"] else None   # (each file read once: the GBA ROM is 8 MB)
    for e in t["enemies"]:
        if not isinstance(e, dict):
            continue
        row = {"id": e.get("id"), "name": e.get("name"), "frames": len(e.get("frames") or ()),
               "anims": len(e.get("anims") or ()), "sounds": sorted((e.get("sounds") or {}).keys())}
        if rom is not None:
            try:
                f = dict((e.get("frames") or [None])[0] or {})
                pal = f.pop("palette", 0)
                for k in ("pivot", "boxes", "name"):
                    f.pop(k, None)
                srcs = ownrom.open_sources({"rom": ownrom.enemy_rom(t, e)}, rom)
                img, _ = ownrom.draw(srcs, f, pal)
                row["picture"] = _png_data(img)
            except (ownrom.RomError, KeyError, TypeError, ValueError, IndexError) as ex:
                row["error"] = str(ex)
        out["enemies"].append(row)
    return out


def _rom_body_boxes(t, te, frames):
    """Box 0 (the body) of each ROM frame without boxes: the bounds of its drawn pixels (picture coordinates, as the
    Frames tab's). Needs the table's ROM on this PC (else nothing changes). -> whether it set any."""
    import numpy as np
    from hodlib.scratch import ownrom
    if not ownrom.table_status(t)["ready"]:
        return False
    try:
        srcs = ownrom.open_sources({"rom": ownrom.enemy_rom(t, te)}, _MemoFiles(ownrom.table_reader(t)))
    except ownrom.RomError:
        return False
    done = False
    for fr in frames:
        if fr.get("boxes"):
            continue
        try:
            img, _ = ownrom.draw(srcs, fr["rom"], fr.get("palette", 0))
        except ownrom.RomError:
            continue
        ys, xs = np.nonzero(img[:, :, 3])
        if len(xs):
            fr["boxes"] = [[int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]]
            done = True
    return done


class _MemoFiles:
    """A ROM files reader whose read_file keeps what it read (own_rom_enemies draws every enemy of one table)."""

    def __init__(self, rd):
        self.rd, self.got = rd, {}

    def read_file(self, key):
        if key not in self.got:
            self.got[key] = self.rd.read_file(key)
        return self.got[key]

    def __getattr__(self, k):
        return getattr(self.rd, k)


ROM_SOUND_NAMES = {"hurt": "Hurt", "death": "Death"}
ROM_STAND_IN_TICKS = 8   # (a table enemy without animations gets one: every frame, 8 ticks each)


def own_rom_sounds(req):
    """The sounds an author may add from a table's ROM: {table, format, songs | strm, ready}."""
    from hodlib.scratch import ownrom
    t = ownrom.table(req.get("table"))
    s = ownrom.table_sounds(t)
    out = {"table": t["id"], "label": t.get("label"), "format": s["format"], "ready": ownrom.table_status(t)["ready"]}
    if s["format"] == "m4a-song":
        out["songs"] = int(s.get("songs") or 0)
    elif s["format"] == "sdat-strm":
        out["strm"] = list(s.get("strm") or ())
    elif s["format"] == "j2me-midi":   # (picked from the same list as streams: resource numbers)
        out["strm"] = list(s.get("midi") or ())
    return out


def own_rom_listen(req):
    """One table sound decoded from this PC's store: {wav: data URL}."""
    from hodlib.scratch import ownrom
    t = ownrom.table(req.get("table"))
    wav = ownrom.sound_wav(t, ownrom.sound_spec(t, req.get("pick")))
    return {"wav": "data:audio/wav;base64," + base64.b64encode(wav).decode("ascii")}


def own_rom_sound(req):
    """A table sound added to the enemy's sounds as {"name", "rom": source}; its rom block (from that table) takes the
    file the sound reads. Nothing saved: -> {own, sounds}."""
    from hodlib.scratch import ownedit, ownrom
    t = ownrom.table(req.get("table"))
    enemy = req.get("enemy") if isinstance(req.get("enemy"), dict) else {}
    label = str(enemy.get("name") or "it")[:40]
    name = req.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("give the sound a name")
    name = name.strip()
    try:
        own = ownedit.validate(enemy.get("own"), label)
    except ownedit.OwnEditError as ex:
        raise ValueError(str(ex))
    if not own.get("rom"):
        raise ValueError("%s has no ROM yet: pick an enemy from a ROM first (Art: From a ROM…)" % label)
    spec = ownrom.sound_spec(t, req.get("pick"))
    new = dict(own, rom=ownrom.with_sound_files(own["rom"], t, spec))
    sounds = [x for x in enemy.get("sounds") or () if isinstance(x, dict)
              and str(x.get("name", "")).lower() != name.lower()]
    sounds.append({"name": name, "rom": spec})
    try:
        new = ownedit.validate(new, label)
        ownedit.check_rom_sounds(new, sounds, label)
    except ownedit.OwnEditError as ex:
        raise ValueError(str(ex))
    ownrom.fill_from_table(new)
    return {"own": new, "sounds": sounds}


def own_rom_use(req):
    """A table enemy as the own section's art: its rom block, frames ({"rom": ref, "palette"}), animations (as "Start
    from…" does: the patrol's animations clamped) and its hurt/death sounds (ROM sounds named Hurt and Death, set as
    its sounds on actions). Nothing saved: -> {own, sounds, note}."""
    from hodlib.scratch import ownedit, ownrom
    t = ownrom.table(req.get("table"))
    te = ownrom.table_enemy(t, req.get("id"))
    enemy = req.get("enemy") if isinstance(req.get("enemy"), dict) else {}
    label = str(enemy.get("name") or "it")[:40]
    try:
        own = ownedit.validate(enemy.get("own"), label)
    except ownedit.OwnEditError as ex:
        raise ValueError(str(ex))
    frames = []
    for f in te.get("frames") or ():
        ref = dict(f) if isinstance(f, dict) else {}
        fr = {"palette": ref.pop("palette", te.get("palette", 0))}   # (a frame's own, else the table enemy's)
        for k in ("pivot", "boxes", "name"):
            if k in ref:
                fr[k] = ref.pop(k)
        fr["rom"] = ref
        frames.append(fr)
    anims = [{"name": a.get("name"), "keys": a.get("keys"), "loop": a.get("loop", True)}
             for a in te.get("anims") or () if isinstance(a, dict)]
    stand_in = not anims and bool(frames)   # (a game that animates in code, Order of Shadows: no animations in data)
    if stand_in:   # (one animation, every frame in order, so a patrol or a projectile still has one to name)
        anims = [{"name": "frames", "keys": [[i, ROM_STAND_IN_TICKS] for i in range(min(len(frames), 64))],
                  "loop": True}]
    boxed = _rom_body_boxes(t, te, frames)   # (box 0 from each frame's drawn pixels, when this PC has the ROM)
    new = dict(own, rom=ownrom.enemy_rom(t, te), frames=frames, anims=anims)
    new.pop("from", None)   # (its frames are all the ROM's now)
    mv = dict(new.get("move") or {})
    if isinstance(mv.get("patrol"), dict) and anims:
        mv["patrol"] = dict(mv["patrol"], idle=min(mv["patrol"].get("idle", 0), len(anims) - 1),
                            walk=min(mv["patrol"].get("walk", 0), len(anims) - 1))
        new["move"] = mv
    if anims and isinstance(new.get("shots"), list):   # (a projectile's animation: one the new list has)
        new["shots"] = [dict(x, anim=min(x.get("anim", 0), len(anims) - 1))
                        if isinstance(x, dict) and isinstance(x.get("anim", 0), int) else x for x in new["shots"]]
    snd = te.get("sounds") if isinstance(te.get("sounds"), dict) else {}
    names = {ROM_SOUND_NAMES[k].lower() for k in snd if k in ROM_SOUND_NAMES}
    sounds, dropped = [], []
    for s in enemy.get("sounds") or ():
        if not isinstance(s, dict) or str(s.get("name", "")).lower() in names:
            continue
        if isinstance(s.get("rom"), dict):   # (a sound of the ROM it had: kept only when the new block reads it too)
            try:   # (one of this ROM's sounds: the new block takes the file it reads too)
                r2 = ownrom.with_sound_files(new["rom"], t, s["rom"])
                ownrom.check_sound(r2, s["rom"], label)
                new["rom"] = r2
            except (ownrom.RomError, KeyError, TypeError, ValueError):
                dropped.append(str(s.get("name")))
                continue
        sounds.append(s)
    so = dict(new.get("sound_on") or {})
    for k in ("hurt", "death"):
        if k in snd:
            sounds.append({"name": ROM_SOUND_NAMES[k], "rom": snd[k]})
            so[k] = ROM_SOUND_NAMES[k]
    if so:
        new["sound_on"] = so
    try:
        new = ownedit.validate(new, label)
        ownedit.check_rom_sounds(new, sounds, label)
    except ownedit.OwnEditError as ex:
        raise ValueError(str(ex))
    ownrom.fill_from_table(new)   # (its own folder from the table's, when that is here: the build reads it)
    return {"own": new, "sounds": sounds, "dropped": dropped,
            "note": "Uses %s from your %s (each player's own copy draws them; never shared)%s%s%s" % (
                te.get("name") or te.get("id"), t.get("label") or t["game"],
                "; each frame's body box (box 0) is its drawn outline: adjust them in Frames" if boxed else "",
                "; the game animates it in code, so it has one animation, every frame in order: make its own in "
                "Anims" if stand_in else "",
                "; sounds of the ROM it had before left its Sounds list: %s" % ", ".join(dropped) if dropped else "")}


def own_level_sprite(name, known=None):
    """(M4 step 5) The level editor's map sprite of an enemy made from scratch (`name`: its DLL_ game name), shaped as
    server.custom_sprite's: animation 0 drawn from the library enemy's packed art (game frames from this PC's game) when
    it is in the library, else from its built sprites in the module store. {frames, w, h, origin, durations, faces,
    ground, image_data, version}; {same: true, version} when `known` is still its version (M4e). Raises ValueError when
    there is nothing to draw."""
    import numpy as np
    from hodlib.scratch import artpack, ownkind
    if not customenemies.CLONE_NAME_RE.match(str(name)):
        raise ValueError("bad enemy name")
    pics, keys = None, None
    lib = next((e for e in enemylib.list_all() if e.get("kind") == "own" and e["own"]["name"] == name), None)
    version = _own_sprite_version(name, lib)
    if known is not None and known == version:
        return {"same": True, "version": version}
    if lib is not None and lib["own"].get("frames") and lib["own"].get("anims"):
        own, packed = own_packed({"name": lib.get("name"), "own": lib["own"]})
        keys = own["anims"][0]["keys"]
        pics = {f: artpack.render(packed, f) for f, _ in keys}
    else:
        sp_dir = os.path.join(ownkind.store(name), "sprites")
        opds = sorted(f for f in os.listdir(sp_dir) if f.lower().endswith(".opd")) if os.path.isdir(sp_dir) else []
        if not opds:   # (M4d: an imported game-art build brings no sprites: drawn from its rebuild record, source/ and
                       #  this PC's game files, in memory only; nothing is written)
            got = _own_rebuild_packed(name)
            if got is None:
                raise ValueError("%s has no built pictures here" % name)
            own, packed = got
            if not own["anims"] or not own["anims"][0]["keys"]:
                raise ValueError("%s has no animation" % name)
            keys = own["anims"][0]["keys"]
            pics = {f: artpack.render(packed, f) for f, _ in keys}
    if pics is None:
        sp = Sprite(os.path.join(sp_dir, opds[0]))
        if not sp.opd.anims or not sp.opd.anims[0].keys:
            raise ValueError("%s has no animation" % name)
        keys = [list(k) for k in sp.opd.anims[0].keys]
        pics = {f: sp.render(f) for f, _ in keys}
    boxes = [(x, y, x + im.shape[1], y + im.shape[0]) for im, (x, y) in pics.values()]
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    frames = []
    for f, _ in keys:
        im, (x, y) = pics[f]
        c = np.zeros((h, w, 4), np.uint8)
        c[y - y0:y - y0 + im.shape[0], x - x0:x - x0 + im.shape[1]] = im
        frames.append(c)
    durs = [int(round(max(1, d) * 1000.0 / 60)) for _, d in keys] if len(keys) > 1 else [0]
    return {"frames": len(frames), "w": w, "h": h, "origin": [-x0, -y0], "durations": durs, "faces": "left",
            "ground": False, "image_data": _png_data(np.ascontiguousarray(np.concatenate(frames, 1))), "version": version}


def own_box(own, packed):
    """The preview body of an enemy made from scratch: its collision box (ownedit.collision_box: "from box 0" with its
    half width, or by hand); none, or box 0 missing: a 16 x 27 walker (the frame checks say what is missing)."""
    from hodlib.scratch import ownedit
    try:
        b = ownedit.collision_box(own, packed)
    except (ownedit.OwnEditError, IndexError):
        b = None
    return tuple(int(v) for v in b) if b else (-8, -26, 8, 1)


def own_sheet(enemy):
    """The preview's picture of an enemy made from scratch, as _sheet_of gives a base's: its packed frames (what the
    game draws) and its animations (keys in ms, len in frames at 60 a second)."""
    import numpy as np
    from hodlib.scratch import artpack
    own, packed = own_packed(enemy)
    pics, x, y, row_h, width, frames = [], 0, 0, 0, 1024, []
    for i, fr in enumerate(packed.frames):
        img, (ox, oy) = artpack.render(packed, i)
        h, w = img.shape[:2]
        if x + w > width:
            x, y, row_h = 0, y + row_h + 1, 0
        frames.append([x, y, w, h, int(ox), int(oy), [list(hb) for hb in fr.hitboxes]])
        pics.append((x, y, img))
        x, row_h = x + w + 1, max(row_h, h)
    sheet = np.zeros((max(1, y + row_h), width if y else max(1, x), 4), np.uint8)
    for px, py, img in pics:
        sheet[py:py + img.shape[0], px:px + img.shape[1]] = img
    anims = {str(n): {"keys": [[f, d * 1000 // 60] for f, d in a["keys"]], "len": sum(d for _, d in a["keys"]),
                      "loop": a["loop"]} for n, a in enumerate(own["anims"]) if a["keys"]}
    return {"image": _png_data(sheet), "frames": frames, "anims": anims}


def own_room_preview(blob, req, seconds):
    """ai_room_preview for an enemy made from scratch: its own box, animation lengths and loop flags (each animation
    plays with its own, as the per-animation mode table makes the game do), gravity on (a walker: "my AI" needs it)."""
    from hodlib import aiscenarios, enemyai
    own, packed = own_packed(req.get("own"))
    ch = aiscenarios.character(req.get("character"))
    face = req.get("face") if req.get("face") in (-1, 1) else None
    room = aiscenarios.build(str(req.get("scenario") or "flat"), req.get("distance") or aiscenarios.DIST_DEFAULT, face)
    box = own_box(own, packed)
    lengths = {n: sum(d for _, d in a["keys"]) for n, a in enumerate(own["anims"]) if a["keys"]}
    loops = {n: 1 if a["loop"] else 0 for n, a in enumerate(own["anims"])}
    trace = enemyai.simulate(blob, seconds=seconds, every=2, detail=True, room=room, x=float(room["enemy"]["x"]),
                             player_x=float(room["player"]["x"]), box=box, player_box=ch["box"], face=room["face"],
                             flyer=False, half_width=min(25, -((box[0] - box[2]) // 2)), loops=loops,
                             anim_lengths=lengths, start_anim=0 if lengths else None,
                             anim_keys={n: a["keys"] for n, a in enumerate(own["anims"]) if a["keys"]},
                             start_loop=bool(own["anims"] and own["anims"][0]["loop"]), keep_loop=True, attack_keeps=True)
    return trace, {"room": room, "character": ch, "box": list(box), "anim_lengths": {str(k): v for k, v in lengths.items()},
                   "player_pos": aiscenarios.player_position(ch, room["player"]["floor"])}


def _req_own_shots(req):
    """(M5) {name: (type, id)} of the own enemy's projectiles in an AI check request ({"own": {"own": its own section}}),
    or None when it has none (a damaged section: none)."""
    from hodlib.scratch import ownkind
    try:
        own = (req.get("own") or {}).get("own") or {}
        names = [s["name"] for s in own.get("shots") or () if isinstance(s, dict) and isinstance(s.get("name"), str)]
        return ownkind.own_shots(names, int(str(own.get("image_base")), 16)) if names else None
    except (TypeError, ValueError, AttributeError):
        return None


def _own_refusals():
    """aicomp's refusals for an enemy made from scratch, in its own words: {"extend", "shoot", "attack_own"}."""
    from hodlib import enemyai
    from hodlib.scratch import aicomp
    out = {}
    try:
        aicomp.check_ai({"mode": "extend", "level": "script", "script": "state a:\n    wait 1\n"})
    except enemyai.ScriptError as e:
        out["extend"] = str(e)
    for k, words in (("shoot", "shoot"), ("attack_own", "use \"attack own\"")):
        out[k] = aicomp.NO_PROJECTILES % words
    return out


def own_ready(e, profile=None):
    """'' when an enemy made from scratch can go into the game in use (Test / Preview in game): its build is current
    and has the host library for `profile` (the game in use; None: any). Else what to do, in words."""
    st = enemylib.build_state(e)
    if not st.get("built"):
        return "build it first (Build modules)"
    if st.get("stale"):
        return "its build is out of date (%s): Build modules again" % (st.get("why") or "changed since")
    mods = [p for p in st.get("modules") or [] if p not in (st.get("modules_stale") or [])]
    if profile and profile not in mods:
        return "its module is not built for the game in use: Build modules (for that recomp) first"
    if not mods:
        return "it has no built module: Build modules first"
    return ""


def _safe_script(ai):
    """The HoD Script of an AI that does not compile, as far as it can be made (to show next to the error)."""
    from hodlib import enemyai
    try:
        return enemyai.to_script(ai) if isinstance(ai, dict) and ai.get("level") in enemyai.LEVELS else ""
    except Exception:  # noqa: BLE001  (a half-made rule list: nothing to show)
        return ""


def export(eid):
    path = enemylib.export_pack(eid, EXPORTS)
    return {"url": "/enemyexports/" + urllib.parse.quote(os.path.basename(path)), "bytes": os.path.getsize(path)}


# ------------------------------------------------------------------------------------------------ preview in game
# "Preview in game": a scenario room (hodlib/aiscenarios.py, hodlib/enemypreview.py) with the enemy, installed as Play's
# copy and started with the chosen character, through the editor's own /api/export and /api/play (asked over the
# loopback, so every check and refusal of the level editor's Play applies unchanged; play_chapter.py's --character
# writes the character into the lobby). In the background; the page asks preview_status until Play has started.
PREVIEW = {"thread": None, "id": None, "steps": [], "error": None, "code": None, "result": None, "started": 0}
PREVIEW_LOCK = threading.Lock()
_TILES = {}   # (the tile stage's picked tiles: read once)


def _game_running():
    """Whether a game Play would close runs (by full path: another install's game does not count)."""
    from hodlib import gamepaths, procs
    return any(procs.exe_running(gx) for gx in gamepaths.play_exes(library.PATHS))


def _loopback(port, path, body=None, timeout=900):
    """POST to this editor's own server: (answer, None) or (None, its error message)."""
    import urllib.error
    import urllib.request
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, method="POST",
                                 headers={"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # (never through a system proxy)
    try:
        with opener.open(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}"), None
    except urllib.error.HTTPError as e:
        try:
            return None, json.loads(e.read() or b"{}").get("error") or "HTTP %d" % e.code
        except ValueError:
            return None, "HTTP %d" % e.code
    except (OSError, ValueError) as e:
        return None, str(e)


def preview_check(req):
    """The request checked and the enemy saved, before anything starts: (enemy, scenario, character or None, close
    game?). Raises ValueError (the page shows it) with no file next to the game changed."""
    from hodlib import enemypreview
    eid = str(req.get("id", ""))
    ch = req.get("character")
    if ch in (None, "", "menus"):
        ch = None
    else:
        try:
            ch = -1 if isinstance(ch, bool) or (isinstance(ch, float) and not ch.is_integer()) else int(ch)
        except (TypeError, ValueError):
            ch = -1
        if not 0 <= ch < dev_character_count():
            raise ValueError("bad character (0-%d, or none for the one the menus pick)" % (dev_character_count() - 1))
    sc = enemypreview.room(str(req.get("layout") or "flat"), req.get("distance"), str(req.get("facing") or "toward"))
    with PREVIEW_LOCK:
        t = PREVIEW.get("thread")
        if t and t.is_alive():
            raise ValueError("a preview is starting already: wait for it")
    with BUILD_LOCK:
        t = BUILD.get("thread")
        if t and t.is_alive() and BUILD.get("id") == eid:
            raise ValueError("its modules are being built: preview it once the build is done")
        k = KIT.get("thread")
        if k and k.is_alive():
            raise ValueError("clone building is being set up: preview once it is done")
    if isinstance(req.get("enemy"), dict):   # (the page's current state, saved as its Save button does)
        if str(req["enemy"].get("id", "")) != eid:
            raise ValueError("the enemy sent is not the one asked for")
        enemylib.save(req["enemy"])
    e = enemylib.load(eid)
    if e["kind"] == "clone":
        prof = enemyproxy.runtime_of(library.PATHS.get("exe"))[1]
        if prof and prof not in customenemies.module_profiles(e["clone"]["name"]):
            raise ValueError("build its module for the game in use first (Build modules)")
    elif e["kind"] == "own":   # (made from scratch: a current build with the game in use's host library)
        why = own_ready(e, enemyproxy.runtime_of(library.PATHS.get("exe"))[1])
        if why:
            raise ValueError(why)
    close = req.get("close_game") is True
    if not close and _game_running():
        raise GameRunning("the game is running: Preview in game closes it and starts it again in the Play slot")
    return e, sc, ch, close


class GameRunning(ValueError):
    pass


def preview_room(e, sc):
    """Play's copy of the preview room for enemy `e` in scenario `sc` (also kept under work/enemy_preview)."""
    from hodlib import enemypreview
    if "tiles" not in _TILES:
        _TILES["tiles"] = enemypreview.pick_tiles(os.path.join(library.ROOT, "library", enemypreview.TILE_STAGE))
    tiles, back = _TILES["tiles"]
    entry, look = enemylib.to_level(e)
    proj = enemypreview.build(entry, look, sc, tiles, back, lambda floor: arena_enemy_y(e, floor))
    enemypreview.keep_copy(proj)
    return proj


def _preview_step(msg):
    PREVIEW["steps"].append(msg)


def preview_start(req, port):
    """Check, then install and start in the background (preview_status follows it)."""
    e, sc, ch, close = preview_check(req)
    draft = e.get("ai_error") and " (its AI is a draft that does not work yet: the room uses its base's AI)" or ""
    with PREVIEW_LOCK:
        t = PREVIEW.get("thread")
        if t and t.is_alive():
            raise ValueError("a preview is starting already: wait for it")
        with BUILD_LOCK:   # (checked again here: a build started since preview_check would race the Play install)
            b = BUILD.get("thread")
            if b and b.is_alive() and BUILD.get("id") == e["id"]:
                raise ValueError("its modules are being built: preview it once the build is done")
            k = KIT.get("thread")
            if k and k.is_alive():
                raise ValueError("clone building is being set up: preview once it is done")
        PREVIEW.update(id=e["id"], steps=[], error=None, code=None, result=None, started=time.time())

        def run():
            try:
                _preview_step("Making the room (%s) with %s…" % (sc["name"].lower(), e["name"]))
                proj = preview_room(e, sc)
                if close:
                    _preview_step("Closing the running game…")
                    _loopback(port, "/api/game/stop", {})
                _preview_step("Installing it as chapter 32 (the Play slot)…")
                x, err = _loopback(port, "/api/export", proj)
                if err:
                    PREVIEW.update(error="Play can't install the room: " + err if not err.startswith("Play") else err,
                                   code="export")
                    return
                stage = x["result"]["stage"]
                path = "/api/play?stage=%s&difficulty=normal" % urllib.parse.quote(stage)
                if ch is not None:
                    path += "&character=%d" % ch
                _preview_step("Starting the game straight into the room…")
                p, err = _loopback(port, path, {})
                if err:
                    PREVIEW.update(error=err, code="play")
                    return
                pw = p.get("warnings") or []
                warn = [w for w in (x["result"].get("warnings") or []) if not any(w in y for y in pw)] + pw
                PREVIEW["result"] = {"stage": stage, "warnings": list(dict.fromkeys(warn)), "character": ch,
                                     "layout": sc["id"], "distance": sc["distance"], "face": sc["face"],
                                     "draft": draft.strip(" ()")}
            except Exception as ex:  # noqa: BLE001  (reported to the page)
                PREVIEW.update(error="%s: %s" % (type(ex).__name__, ex), code="error")
        th = threading.Thread(target=run, daemon=True)
        PREVIEW["thread"] = th
        th.start()
    return {"started": True, "layout": sc["id"], "distance": sc["distance"], "face": sc["face"], "character": ch}


def preview_status(port):
    """Where the preview is: its steps, an error, and once Play runs, Play's own status (as the editor's Play)."""
    t = PREVIEW.get("thread")
    running = bool(t and t.is_alive())
    out = {"id": PREVIEW["id"], "running": running, "steps": PREVIEW["steps"][-10:], "error": PREVIEW["error"],
           "code": PREVIEW["code"], "result": PREVIEW["result"],
           "seconds": int(time.time() - PREVIEW["started"]) if PREVIEW["started"] else 0}
    if not running and PREVIEW["result"]:
        st, err = _loopback(port, "/api/play/status", {}, timeout=20)
        out["play"] = st or {"error": err}
    return out


# (play_chapter.py --character takes these numbers: dev_unlock_lib.CHARACTERS, which needs Windows' process calls to
# import; the same list here)
CHARACTERS = ["Soma", "Alucard", "Jonathan", "Julius", "Richter", "Shanoa", "Charlotte", "Yoko", "Maria", "Simon",
              "Getsu Fuma"]


def preview_characters():
    """[{id, name, pack}] in the preview's menu order: id = play_chapter.py's --character number (the lobby's), pack:
    the character pack's package number (None: in the base game)."""
    from hodlib import aiscenarios
    return [{"id": c[0], "name": c[1], "pack": c[2]} for c in aiscenarios.CHARACTERS if c[1] == CHARACTERS[c[0]]]


def dev_character_count():
    return len(CHARACTERS)


# ------------------------------------------------------------------------------------------------ routing
_SOUND_RE = re.compile(r"^[ \t]*sound[ \t]+([0-9]+)(?![0-9A-Za-z_])", re.M)


def _sound_names(req):
    """The names of the enemy's own sounds the page sends with its AI ("sounds": [{"name"}] or [name]), for
    `sound "NAME"` (hodlib/enemysounds.py); damaged entries are left out (the save checks them)."""
    out = []
    for s in req.get("sounds") or [] if isinstance(req.get("sounds"), list) else []:
        n = s.get("name") if isinstance(s, dict) else s
        if isinstance(n, str) and n:
            out.append(n)
    return out


def own_sound_import(req):
    """Sounds section: an audio file (wav, mp3, ogg, flac, m4a...) the page sends as a data URL -> a WAV in the assets
    folder named from the enemy's id and a counter (hodlib/enemysounds.import_sound; ffmpeg needed). -> {file, seconds}."""
    import tempfile
    from hodlib import enemysounds
    eid = re.sub(r"[^A-Za-z0-9]", "", str(req.get("id") or ""))[:12] or "enemy"
    ext = os.path.splitext(str(req.get("filename") or ""))[1].lower()
    if ext not in enemysounds.IMPORT_EXT:
        raise ValueError("pick an audio file (%s)" % ", ".join(enemysounds.IMPORT_EXT[:5]))
    data = _decode_data_url(req.get("data", ""))
    if len(data) > 64 * 1024 * 1024:
        raise ValueError("the audio file is larger than 64 MB")
    n = 1
    while os.path.exists(os.path.join(enemylib.ASSETS, "snd_%s_%d.wav" % (eid, n))):
        n += 1
    tmp = tempfile.mkdtemp(prefix="hodesrc_")
    try:
        src = os.path.join(tmp, "in" + ext)
        with open(src, "wb") as f:
            f.write(data)
        try:
            name, secs = enemysounds.import_sound(src, enemylib.ASSETS, "snd_%s_%d" % (eid, n))
        except enemysounds.SoundError as ex:
            raise ValueError(str(ex))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return {"file": name, "seconds": secs}


def own_sounds_info(sounds, own=None):
    """The Sounds section's numbers: each file's length and the voice bank's size (one language) against its limit.
    (2026-12-05) A ROM sound {name, rom} counts too when `own` (the enemy's own section) has its ROM on this PC: its
    length under "rom:<name>"; else that key is None and "rom_missing" says so."""
    from hodlib import enemysounds
    out = {"seconds": {}, "bytes": 0, "max_bytes": enemysounds.MAX_BANK_BYTES}
    clips = []
    roms = [s for s in sounds if isinstance(s, dict) and isinstance(s.get("rom"), dict)
            and isinstance(s.get("name"), str)] if isinstance(sounds, list) else []
    if roms:
        from hodlib.scratch import ownedit, ownrom
        try:
            o = ownedit.validate(own) if isinstance(own, dict) else None
            if not o or not o.get("rom"):
                raise ownrom.RomError("it has no ROM block")
            got = ownrom.sound_clips(o["rom"], [s["rom"] for s in roms], ownrom.reader(o))
            for s, (data, n) in zip(roms, got):
                out["seconds"]["rom:" + s["name"]] = round(n / enemysounds.RATE, 2)
                clips.append((data, n))
        except (ownedit.OwnEditError, ownrom.RomError, OSError) as ex:
            for s in roms:
                out["seconds"]["rom:" + s["name"]] = None
            out["rom_missing"] = str(ex)
    for s in sounds if isinstance(sounds, list) else []:
        f = s.get("file") if isinstance(s, dict) else None
        if not isinstance(f, str) or not enemysounds.FILE_RE.match(f):
            continue
        try:
            data, n = enemysounds.read_wav(os.path.join(enemylib.ASSETS, f))
        except enemysounds.SoundError as ex:
            out["seconds"][f] = None
            out["error"] = str(ex)
            continue
        out["seconds"][f] = round(n / enemysounds.RATE, 2)
        clips.append((data, n))
    if clips and len(clips) <= enemysounds.MAX_SOUNDS:
        out["bytes"] = enemysounds.bank_bytes(clips)
    return out


def sound_warnings(script):
    """`sound N` lines whose number plays nothing in this game (no cue of that name in its sound bank): said, not
    refused. Nothing when the game's sound files can't be read (the picker says so)."""
    from hodlib import gamesounds
    try:
        known = {s["id"] for s in gamesounds.catalog()}
    except Exception:   # noqa: BLE001  (the sound bank's trouble never takes the AI check down)
        return []
    if not known:
        return []
    out = []
    for m in _SOUND_RE.finditer(script or ""):
        n = int(m.group(1))
        if n not in known:
            line = script.count(chr(10), 0, m.start()) + 1
            name = gamesounds.name_of(n)
            out.append("line %d: sound %d%s plays nothing in this game (its sound bank has no such sound): pick one "
                       "with Sounds..." % (line, n, " (%s)" % name if name else ""))
    return out


def handle_get(h, url, q):
    """True when the request was one of the Enemy Maker's."""
    if url.path in ("/enemies", "/enemies.html"):
        h.send_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "enemies.html"))
        return True
    if url.path == "/api/enemylib":
        h.send_json(state())
        return True
    if url.path == "/api/enemylib/build_status":
        h.send_json(build_status())
        return True
    if url.path == "/api/enemylib/kit_status":
        h.send_json(kit_status())
        return True
    if url.path == "/api/enemylib/kit_plan":
        h.send_json(kit_plan())
        return True
    if url.path.startswith("/api/enemylib/sound/") and url.path.endswith(".mp3"):   # the sound picker's preview
        from hodlib import gamesounds
        n = url.path[len("/api/enemylib/sound/"):-4]
        p = gamesounds.preview(int(n)) if n.isascii() and n.isdigit() and len(n) <= 5 else None
        if not p:
            h.send_error(404)
            return True
        h.send_file(p, cache=False)
        return True
    if url.path.startswith("/api/enemylib/ownsound/"):   # an enemy's own sound (its WAV in projects/assets), to play
        from hodlib import enemysounds
        f = urllib.parse.unquote(url.path[len("/api/enemylib/ownsound/"):])
        p = os.path.join(enemylib.ASSETS, f)
        if not enemysounds.FILE_RE.match(f) or not os.path.isfile(p):
            h.send_error(404)
            return True
        with open(p, "rb") as fh:
            data = fh.read()
        h.send_response(200)
        h.send_header("Content-Type", "audio/wav")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return True
    if url.path.startswith("/enemyexports/"):
        p = h.safe_join(EXPORTS, urllib.parse.unquote(url.path[len("/enemyexports/"):]))
        if not p or not os.path.isfile(p):
            h.send_error(404)
            return True
        data = open(p, "rb").read()
        h.send_response(200)
        h.send_header("Content-Type", "application/octet-stream")
        h.send_header("Content-Disposition", 'attachment; filename="%s"' % os.path.basename(p))
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return True
    return False


def handle_post(h, url, q):
    if not url.path.startswith("/api/enemylib/"):
        return False
    req = json.loads(h.body() or b"{}")
    op = url.path[len("/api/enemylib/"):]
    try:
        if op == "new":
            out = {"enemy": enemylib.new(str(req.get("base", "")), req.get("kind") if req.get("kind") in ("clone", "own") else "variant",
                                         library.CONTENT, library.CONTENT)}
        elif op == "save":
            out = {"enemy": enemylib.save(req.get("enemy") or {})}
        elif op == "variant":   # (a quick variant, T-em-quick-variants; dry: the dialog's live values, nothing saved)
            out = {"enemy": enemylib.make_variant(req.get("source") or {}, req.get("spec") or {}, library.CONTENT,
                                                  library.CONTENT, save_it=not req.get("dry"))}
        elif op == "duplicate":   # (a variant or base-game copy: a new id and a new uuid)
            out = {"enemy": enemylib.duplicate(str(req.get("id", "")))}
        elif op == "new_identity":   # (a copy made outside the tools: its own uuid, design 12 D3)
            out = {"enemy": enemylib.new_identity(str(req.get("id", "")))}
        elif op == "delete":
            eid = str(req.get("id", ""))
            e = enemylib.load(eid)
            enemylib.delete(eid)
            out = {"ok": True}
            if e["kind"] in ("clone", "own"):   # (its build, when nothing else uses it: the page offers to remove it)
                name = e[e["kind"]]["name"]
                if any(n == name for n, _ in enemylib.stored_builds()):
                    who = enemylib.build_users(library.CONTENT).get(name.lower(), [])
                    out["build"] = {"name": name, "users": who}
        elif op == "leftovers":   # kept builds nothing uses (each holds one of the 32 guest addresses)
            with BUILD_LOCK:   # (never the build being made now)
                t = BUILD.get("thread")
                busy = enemylib.clone_name(BUILD["id"]) if t and t.is_alive() else None
            out = {"builds": enemylib.leftover_builds(library.CONTENT), "slots_used": len(enemylib.used_slots(library.CONTENT)),
                   "work_bytes": sum(b for _, b in enemylib.leftover_work(busy))}
        elif op == "remove_builds":
            names = req.get("names") or []
            if not isinstance(names, list):
                raise ValueError("names must be a list")
            with BUILD_LOCK:   # (never the build being made now)
                t = BUILD.get("thread")
                busy = enemylib.clone_name(BUILD["id"]) if t and t.is_alive() else None
                res = enemylib.remove_builds([n for n in names if n != busy], library.CONTENT)
                if busy and busy in names:
                    res["kept"][busy] = "its modules are being built now"
                if req.get("work") is True:   # (leftover build folders of earlier builds)
                    res["work_freed"] = enemylib.sweep_work(busy)
            out = res
        elif op == "build":
            with BUILD_LOCK:
                t = KIT.get("thread")
                if t and t.is_alive():
                    raise ValueError("clone building is being set up: build once it is done")
            start_build(str(req.get("id", "")))
            out = {"ok": True}
        elif op == "kit_start":
            kit_start(req.get("allow") or [], req.get("answer"))
            out = {"ok": True}
        elif op == "kit_clear":
            out = kit_clear()
        elif op == "kit_cancel":
            out = kit_cancel(req.get("run"))
        elif op == "kit_remove":
            out = kit_remove(req.get("tag"), bool(req.get("msvc")), bool(req.get("unknown")))
        elif op == "art":
            out = art(str(req.get("base", "")))
        elif op == "sprite":
            out = sprite(str(req.get("base", "")), req.get("art") or {}, req.get("anim") or 0)
        elif op == "page":
            out = page(str(req.get("base", "")), str(req.get("csr", "")), req.get("image", ""))
        elif op == "own_import":   # made from scratch: a frame picture or a sheet into projects/assets
            out = own_import(req)
        elif op == "own_pack":     # made from scratch: the packed view (nothing saved)
            out = own_pack(req.get("enemy"))
        elif op == "own_sprite":   # made from scratch: the level editor's map sprite (its animation 0)
            out = own_level_sprite(str(req.get("name") or ""), req.get("version") if isinstance(req.get("version"), str) else None)
        elif op == "own_start":    # made from scratch: "Start from…" one piece of an installed base (nothing saved)
            from hodlib.scratch import ownstart
            out = ownstart.start(req.get("base"), req.get("piece"), req.get("enemy"), library.CONTENT)
        elif op in ("own_rom_games", "own_rom_take", "own_rom_enemies", "own_rom_use", "own_rom_sounds",
                    "own_rom_listen", "own_rom_sound"):   # made from scratch: a ROM
            from hodlib.scratch import ownrom
            try:
                out = own_rom_games() if op == "own_rom_games" else globals()[op](req)
            except ownrom.RomError as ex:
                raise ValueError(str(ex))
        elif op == "export":
            out = export(str(req.get("id", "")))
        elif op == "import":
            try:
                out = enemylib.import_pack(_decode_data_url(req.get("data", "")), replace=req.get("replace") is True)
            except enemylib.ReplaceQuestion as q:   # (the page asks, then sends the file again with replace: true)
                out = {"ask": str(q)}
        elif op == "arena":
            with BUILD_LOCK:   # (its modules are being written: a test room now could pack half a build)
                t = BUILD.get("thread")
                if t and t.is_alive() and BUILD.get("id") == str(req.get("id", "")):
                    raise ValueError("its modules are being built: test it once the build is done")
            e = enemylib.load(str(req.get("id", "")))
            if e["kind"] == "own":   # (made from scratch: Play packs its build, which must be current)
                why = own_ready(e, enemyproxy.runtime_of(library.PATHS.get("exe"))[1])
                if why:
                    raise ValueError(why)
            out = {"project": arena(str(req.get("id", "")), req.get("enemy"))}
        elif op == "ai" and req.get("sheets") and req.get("base") == customenemies.OWN_BASE:   # made from scratch
            out = ai_sheets("", {}, req.get("character"))   # (the character's; "no base" for the enemy, replaced:)
            try:
                out["enemy"] = own_sheet(req.get("own"))
            except (ValueError, OSError, IndexError, TypeError) as e:
                out["enemy"] = {"error": str(e) or e.__class__.__name__}
        elif op == "ai" and req.get("sheets"):   # the preview's pictures: the enemy's and the character's sprites
            out = ai_sheets(str(req.get("base") or ""), req.get("art") or {}, req.get("character"))
        elif op == "ai":   # an AI checked: its HoD Script, its size, and a short run in a simple world
            from hodlib import enemyai
            from hodlib.scratch import aicomp
            preview = {}
            is_own = req.get("base") == customenemies.OWN_BASE   # (made from scratch: aicomp's check, its own sprites)
            try:
                own_sh = _req_own_shots(req) if is_own else None   # (M5: its own projectiles, the only ones it shoots)
                if is_own:
                    clean, script, blob = aicomp.check_ai(req.get("ai") or {}, own_sh, _sound_names(req))
                else:
                    clean, script, blob = enemyai.check(req.get("ai") or {}, str(req.get("base") or "") or None,
                                                        _sound_names(req))
            except enemyai.ScriptError as e:
                out = {"error_text": str(e), "line": e.line, "script": _safe_script(req.get("ai") or {})}
            else:
                try:   # (the preview never fails the check: a script it cannot run shows no trace)
                    secs = float(req.get("seconds") or 10)
                    from hodlib import enemyclone
                    base, mode = str(req.get("base") or ""), (req.get("ai") or {}).get("mode")
                    # (Dracula beside his own AI gets the box at once in the engine, unchecked: his probe is his own)
                    own_probe = enemyclone.COLLISION.get(base) == 686 and mode != "replace"
                    flies = bool(base) and not is_own and enemyclone_flies(base, mode)
                    if is_own and blob and req.get("scenario") is not None:   # (its own frames, box and animations)
                        trace, preview = own_room_preview(blob, req, min(30.0, max(1.0, secs if secs == secs else 10.0)))
                    elif blob and req.get("scenario") is not None:   # (the page's preview: a room, a character, sprites)
                        trace, preview = ai_room_preview(blob, req, base, mode, flies, own_probe,
                                                         min(30.0, max(1.0, secs if secs == secs else 10.0)))
                    else:
                        trace = enemyai.simulate(blob, seconds=min(30.0, max(1.0, secs if secs == secs else 10.0)),
                                                 player_x=float(300 if req.get("player_x") is None else req.get("player_x")),
                                                 flyer=flies,
                                                 no_collision=base in customenemies.BASE_GAME_NO_COLLISION,
                                                 box_check=not own_probe, half_width=preview_half_width(base, flies),
                                                 loops=customenemies.BASE_GAME_LOOPS.get(base) if mode == "replace" else None,
                                                 gravity_k=customenemies.effective_gravity(base, req.get("gravity"), mode),
                                                 step_cap=base not in customenemies.BASE_GAME_NO_STEP_CAP,
                                                 attack_own=enemyai.attack_own_preview(base, mode),
                                                 exe=base in customenemies.BASE_GAME) if blob else []
                    json.dumps(trace, allow_nan=False)
                except (enemyai.ScriptError, ArithmeticError, ValueError, TypeError):
                    trace, preview = [], {}
                meta = enemyai.compile_script(script, base=str(req.get("base") or "") or None,
                                              sounds=_sound_names(req), own_shots=own_sh or None)[1] if blob else {"states": []}
                out = {"script": script, "bytes": len(blob or b""), "code_bytes": meta.get("code_bytes", 0),
                       "states": meta["states"], "trace": trace,
                       "pc_lines": meta.get("lines", []),   # (the Timeline tab's playhead: a trace row's pc -> line)
                       "move_warnings": enemyai.move_warnings(script, str(req.get("base") or ""), req.get("gravity"),
                                                        clean.get("mode")) +
                       enemyai.turn_warnings(script, str(req.get("base") or "")) + sound_warnings(script)}
                out.update(preview)   # (the room preview: room, character, box, anim lengths)
                if str(req.get("base") or "") in customenemies.BASE_GAME:   # (what the proxy's engine does not do there)
                    out["basegame_warnings"] = enemyai.basegame_warnings(script, str(req.get("base")), clean.get("mode"))
        elif op == "ai_timeline":   # a script read back into the Timeline tab, or why not (hodlib/enemytimeline.py)
            from hodlib import enemytimeline
            out = enemytimeline.read_back(str(req.get("script") or "")[:40000])
        elif op == "ai_presets":
            from hodlib import enemyai
            # (group: "basic", "enemy" or "boss"; name: the menu's name; imitates / base / needs: the official enemy,
            # the base it fits best, the DLC whose projectile it shoots)
            out = {"presets": [dict({"group": "basic", "name": k}, **(p[2] if len(p) > 2 else {}), id=k, title=p[0], ai=p[1])
                               for k, p in enemyai.PRESETS.items()],
                   "sensors": list(enemyai.SENSOR_IDS),
                   "actions": {k: v for k, v in enemyai.ACTIONS.items() if k != "spawn"},   # (not in the game: minions are shots)
                   "moves": list(enemyai.MOVES),
                   "functions": enemyai.FUNCTIONS, "shots": {k: v[2] for k, v in enemyai.SHOTS.items()},
                   "reserved": sorted(set(enemyai.ACTIONS) | set(enemyai.SENSORS) | set(enemyai.EXT_VALUES) |
                                      {"room", "placement"}),   # (what enemyai._ident refuses)
                   # (made from scratch: what its compiler refuses, in aicomp's own words: the page greys these out)
                   "own_refusals": _own_refusals()}
        elif op == "own_sound_import":   # {id, data: data URL, filename} -> a WAV in projects/assets: {file, seconds}
            out = own_sound_import(req)
        elif op == "own_sounds_info":    # {sounds: [{name, file}]} -> {seconds: {file: s}, bytes, max_bytes, error?}
            out = own_sounds_info(req.get("sounds"), req.get("own"))
        elif op == "sounds":   # the sound picker: the game's sound effects by number and name (hodlib/gamesounds.py)
            from hodlib import gamesounds
            out = {"sounds": gamesounds.catalog()}
        elif op == "ai_original":   # (the base's own AI as a summary and in HoD Script: shown, never run)
            from hodlib import aioriginals
            out = aioriginals.for_base(str(req.get("base") or ""))
        elif op == "preview_options":   # Preview in game: its layouts (hodlib/aiscenarios.py) and the characters
            from hodlib import aiscenarios
            out = {"scenarios": [{"id": i, "name": n} for i, n in aiscenarios.SCENARIOS],
                   "distance": {"min": aiscenarios.DIST_MIN, "max": aiscenarios.DIST_MAX, "default": aiscenarios.DIST_DEFAULT},
                   "facings": ["toward", "away"], "characters": preview_characters(), "character_choice": True}
        elif op == "preview_room":   # the room Preview in game would install, as aiscenarios gives it (nothing written)
            from hodlib import enemypreview
            out = enemypreview.room(str(req.get("layout") or "flat"), req.get("distance"), str(req.get("facing") or "toward"))
        elif op == "preview_in_game":   # {id, character, layout, distance (px), facing, enemy?, close_game?}
            try:
                out = preview_start(req, h.server.server_address[1])
            except GameRunning as g:   # (the page asks, then sends close_game: true)
                h.send_json({"error": str(g), "code": "game_running"}, 409)
                return True
        elif op == "preview_status":
            out = preview_status(h.server.server_address[1])
        elif op == "proxy":
            p = enemyproxy.plan(library.PATHS.get("exe"), library.CONTENT)
            out = {"profile": p["profile"], "modules": [i["name"] for _, i, _ in p["modules"]], "problems": p["problems"]}
        else:
            h.send_error(404)
            return True
    except (enemylib.EnemyLibError, customenemies.CustomEnemyError, spritepages.PageError, clonekit.KitError, ValueError,
            TypeError, AttributeError, ArithmeticError) as e:   # (a damaged request or file, Infinity: a message, not a crash)
        h.send_json({"error": str(e)}, 400)
        return True
    h.send_json(dict(out, ok=True) if isinstance(out, dict) else out)
    return True
