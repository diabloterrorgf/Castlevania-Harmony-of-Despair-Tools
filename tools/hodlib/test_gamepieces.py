"""Pieces of the game's levels by name (hodlib/gamepieces.py): on a made-up stage, and the shipped examples: that they hold no
copy of the game, and are with the player's game the levels they always were.
  .venv/Scripts/python.exe -I tools/hodlib/test_gamepieces.py"""
import base64
import copy
import glob
import hashlib
import io
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import gamepieces, sharepack  # noqa: E402


def own_tileset():
    """The made-up levels' own tileset "mine", in a folder of its own: a level isn't shared without its tilesets (tilesets.rom_troubles)."""
    import atexit
    import shutil
    from PIL import Image
    from hodlib import tilesets
    tilesets.ROOT = tempfile.mkdtemp(prefix="own_tileset_")
    atexit.register(shutil.rmtree, tilesets.ROOT, True)
    im = Image.new("RGBA", (64, 64))
    im.putdata([(x * 3, y * 3, (x // 16 + y // 16 * 4) * 9, 255) for y in range(64) for x in range(64)])
    b = io.BytesIO()
    im.save(b, "PNG")
    tilesets.import_image("mine", b.getvalue(), None, "empty", "both")


own_tileset()


FAILS, SKIPPED = [], []
# sha256 of json.dumps(level, sort_keys=True) of the examples as they were with their copies (27 Dec 2026). A level that is changed on purpose: its new one.
WHOLE = {
    "Example Castle": "771e87685784a9c92f8f78b922e381c43e4f518de1cecd50dbc8af39a9c89960",
    "Castle Brawl Example": "567f223c9980f0210eedfcb23e7a139d251c0b35d3f74693a45c1a9d1eda66f3",
    "Crumbling Well Example": "db2050c587d80195f145936df8b24b4e01f9f8112525b7522a8ce9f48c92a73c",
    "Exploding Barrels Example": "3af4d072b5f8e1ecd73c0ceafc9b2ff59c86a648a22eed2e08a383ab87ca5972",
    "Group Switch Example": "c6e6851eda680bed978beb378b6f9fb8af19d25a4c36546610b78e013eaf7100",
    "Lever House Example": "81e33c6b73663f7b84319fc44a296cf93fbaf4ace66c5436dead701dd4dadaa5",
    "Long Rampart Example": "00c54a2bcd43f0f2b45a7ff3254d1d8b7bf09503bc011ad2b4ced90a19a6bb04",
    "Twenty Foes Example": "e83aecba77207443d8a33ddae8f08aa4bf43d38c3e933c33f65ed9fd91b6ac09",
}


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def refused(level, lib, what, said="This level"):
    try:
        gamepieces.fill(level, lib)
        check(False, what, "nothing raised")
    except gamepieces.PieceError as e:
        check(str(e).startswith(said) and str(e).endswith("."), what, str(e))


def b64(a, t):
    return base64.b64encode(a.astype(t).tobytes()).decode()


def made_up(d):
    """A library of one stage, 40 x 30, every cell another tile, and a level of 24 x 20 that borrows two parts of it."""
    rng = np.random.default_rng(5)
    fg, bg = (rng.permutation(1200).reshape(30, 40) for _ in range(2))      # (0 is an empty cell)
    hit = rng.integers(0, 4, (30, 40)) | rng.integers(1, 9, (30, 40)) << 8
    os.makedirs(os.path.join(d, "stage00_07"))
    with open(os.path.join(d, "stage00_07", "cells.bin"), "wb") as f:
        f.write(fg.astype("<u4").tobytes() + bg.astype("<u4").tobytes() + hit.astype("<u2").tobytes())
    foe = {"x": (16 * 12 + 8) * 2 + 1, "y": 16 * 9 | 1 << 14, "name": "zombi", "flags": 0, "params": "00" * 8}
    far = dict(foe, x=(16 * 30) * 2)
    box = {"x": 16 * 13, "y": 16 * 9, "name": "treasureBox", "params": "00000004", "mid": "00", "flags": 0}
    with open(os.path.join(d, "stage00_07", "stage.json"), "w", encoding="utf-8") as f:
        json.dump({"width": 40, "height": 30, "normal": {"enemies": [far, foe], "gimmicks": [dict(box, name="moveFloor"), box]}}, f)
    a, b, c = np.zeros((20, 24), int), np.zeros((20, 24), int), np.full((20, 24), 3)
    a[2:12, 1:15] = np.where(fg > 0, fg | 2 << 24, 0)[5:15, 10:24]           # (the level's second tileset)
    a[12:20, 4:16] = np.where(fg > 0, fg | 2 << 24, 0)[20:28, 2:14]
    b[:, :] = np.where(bg > 0, bg | 2 << 24 | 0x800000, 0)[3:23, 7:31]
    a[4, 6:9], a[0, 0], c[1, 1] = 1 << 24 | 5, 1 << 24 | 9, 0                # its own cells
    place = {"players": [[33, 40]], "enemies": [dict(foe, x=(16 * 3 + 8) * 2 + 1, y=16 * 6 | 1 << 14), dict(foe, name="bat")],
             "gimmicks": [dict(box, x=16 * 4, y=16 * 6)], "spawners": []}
    return {"name": "T", "width": 24, "height": 20, "tilesets": ["custom:mine", "stage00_07"], "fg": b64(a, "<u4"), "bg": b64(b, "<u4"),
            "hit": b64(c, "<u2"), "normal": place, "hard": copy.deepcopy(place), "title": "Tö \0 \\u0000 \"x\"\n"}


def format_():
    with tempfile.TemporaryDirectory(prefix="gamepieces_") as d:
        whole = made_up(d)
        linked = gamepieces.link(whole, d)
        check([(p["rect"], p["at"], p["layers"]) for p in linked["game_pieces"] if p["layers"] == ["bg"]] == [([7, 3, 24, 20], [0, 0], ["bg"])], "a copied layer becomes one piece", linked["game_pieces"])
        check("fg" not in linked and "bg" not in linked and linked["hit"] == whole["hit"], "... the copy is gone, the level's own layer stays")
        check(gamepieces.fill(linked, d) == whole and json.loads(gamepieces.dumps(linked)) == linked, "... and the level is the same, through its file too")
        check(gamepieces.fill(whole, d) is whole and gamepieces.link(dict(whole, tilesets=["custom:mine", "custom:other"]), d)["fg"] == whole["fg"],
              "a level without pieces stays as it is")
        named = gamepieces.link(whole, d, [{"stage": "stage00_07", "rect": [10, 5, 14, 10], "at": [1, 2], "layers": ["fg", "placements"]}])
        check(len(named["normal"]["enemies"]) == len(named["hard"]["enemies"]) == 1 and not named["normal"]["gimmicks"] and gamepieces.fill(named, d) == whole,
              "placements of the piece: its enemy and its chest, moved, on both difficulties", named["normal"])
        p = next(q for q in linked["game_pieces"] if q["layers"] == ["bg"])
        refused(dict(linked, game_pieces=[dict(p, stage="stage00_08")]), d, "a stage the library lacks: one sentence", "This level uses a part of the game's own stage00_08")
        for what, bad in (("outside the stage", dict(p, rect=[30, 3, 24, 20])), ("outside the level", dict(p, at=[1, 1])), ("no numbers", dict(p, rect=[0, 0, 1.5, 1])),
                          ("a path for a name", dict(p, stage="../stage00_07")), ("no text for a name", dict(p, stage=["x"])), ("another layer", dict(p, layers=["far"])), ("a layer named again and again", dict(p, layers=["placements"] * 2000))):
            refused(dict(linked, game_pieces=[bad]), d, "refused: " + what)
        for what, bad in (("a run past the edge", {"fg": [[20, 0, 9, 1]]}), ("a number too large", {"fg": [[0, 0, 1, 1 << 32]]}), ("a layer without pieces", {"hit": [[0, 0, 1, 1]]}), ("no list", 5)):
            refused(dict(linked, own_cells=bad), d, "refused: " + what)
        refused(dict(linked, width=0), d, "refused: no size")
        full = {"stage": "stage00_07", "rect": [9, 5, 14, 10], "at": [0, 0], "layers": ["placements"]}
        few = dict(whole, normal=dict(whole["normal"]), hard=dict(whole["hard"]))
        refused(dict(few, game_pieces=[full] * 5000), d, "refused: thousands of parts one over the other")
        tiny = dict(full, rect=[0, 0, 1, 1])
        refused(dict(few, game_pieces=[tiny] * (gamepieces.MAX_PIECES + 1)), d, "refused: more parts than MAX_PIECES, however small")
        refused(dict(linked, own_cells={"bg": [[0, 0, 24, 1]] * 21}), d, "refused: own cells written again and again")
        keep, gamepieces.MAX_PLACED = gamepieces.MAX_PLACED, 9
        refused(dict(few, game_pieces=[full] * 5), d, "refused: more enemies than MAX_PLACED")
        gamepieces.MAX_PLACED = keep
        refused(dict(few, game_pieces=[full], hard={"enemies": 5}), d, "refused: placements that are no list")
        refused(dict(linked, tilesets=["custom:%d" % i for i in range(260)] + ["stage00_07"]), d, "refused: a tileset past the last number")
        refused(dict(linked, game_pieces=None), d, "refused: no pieces")
        keep = sharepack.PROJECTS, gamepieces.LIB
        try:   # (a level file with pieces that was put into the levels' folder and is shared before it was saved)
            sharepack.PROJECTS, gamepieces.LIB = d, d
            gamepieces.write(os.path.join(d, "T.json"), linked)
            import zipfile
            with zipfile.ZipFile(sharepack.export("T", os.path.join(d, "t.zip"), private=True)) as z:
                sent = json.loads(z.read("project.json"))
            check(gamepieces.fill(sent, d)["fg"] == whole["fg"] and gamepieces.fill(sent, d)["bg"] == whole["bg"], "a shared level is the same one (test_sharepieces.py)")
        finally:
            sharepack.PROJECTS, gamepieces.LIB = keep


def builds():
    """A build gets the whole level, also from a file as it is (Game-sense's kits give build and export the file)."""
    from hodlib import build_package
    seen, keep, lib = [], build_package._build_locked, gamepieces.LIB
    with tempfile.TemporaryDirectory(prefix="gamepieces_") as d:
        whole = made_up(d)
        try:
            gamepieces.LIB = d
            build_package._build_locked = lambda project, *a: seen.append(project) or {}
            build_package.build(whole)
            build_package.build(gamepieces.link(whole, d))
            sets = whole["tilesets"] + ["stage00_77"]     # (a tile of a stage that isn't here, painted by hand)
            fg = np.frombuffer(base64.b64decode(whole["fg"]), "<u4").copy()
            fg[0] = len(sets) << 24 | 5
            r = build_package.build(dict(whole, tilesets=sets, fg=base64.b64encode(fg.tobytes()).decode()))
        finally:
            build_package._build_locked, gamepieces.LIB = keep, lib
    fg[0] = 0
    gone = seen.pop()
    check(gone["fg"] == base64.b64encode(fg.tobytes()).decode() and any("1 tile from the game's own stage00_77 is missing" in w for w in r["warnings"]), "a tile of a stage that isn't here: its cell is empty in the build, with a word", r["warnings"])
    try:
        build_package._borrowed_far("stage00_77")
        check(False, "a far background that isn't here is refused")
    except ValueError as e:
        check("far background" in str(e) and "the game's own stage00_77" in str(e) and "missing here" in str(e), "a far background that isn't here is refused by its owner's name", str(e))
    check(len(seen) == 2 and seen[0] == seen[1] and seen[1]["fg"] == whole["fg"], "a build of the file with named parts gets the whole level")


def examples():
    files = [os.path.join(ROOT, "examples", "Example Castle.json")] + sorted(glob.glob(os.path.join(ROOT, "examples", "levels", "*.json")))
    check({os.path.basename(f)[:-5] for f in files} == set(WHOLE), "every example level is known here", files)
    for f in files:
        name = os.path.basename(f)[:-5]
        with open(f, encoding="utf-8") as fh:
            level = json.load(fh)
        check(gamepieces.has_pieces(level), name + " names its parts of the game")
        if name == "Example Castle":
            check(not {"fg", "bg", "hit"} & set(level) and os.path.getsize(f) < 20000 and not any(e["name"] == "brau" for m in ("normal", "hard") for e in level[m]["enemies"]),
                  "... and holds no layer of the castle")
        stages = {p["stage"] for p in level["game_pieces"]}
        if not all(os.path.isfile(os.path.join(gamepieces.LIB, s, "cells.bin")) for s in stages):
            print("skip: %s with the game (no library here)" % name)
            SKIPPED.append(name)
            continue
        whole = gamepieces.fill(level)
        check(hashlib.sha256(json.dumps(whole, sort_keys=True).encode()).hexdigest() == WHOLE[name], "... with the game it is the level it was, cell for cell")
        for n in ("fg", "bg"):   # (a copy put back would be found)
            if n in level:
                check(not any(p["layers"] == [n] for p in gamepieces.find(whole)), "... its %s, which is in the file, is a drawing of its own" % n)


if __name__ == "__main__":
    format_()
    builds()
    examples()
    print("%d failed" % len(FAILS) if FAILS else "all ok, but %d levels NOT compared: this checkout has no library" % len(SKIPPED) if SKIPPED else "all ok")
    sys.exit(bool(FAILS))
