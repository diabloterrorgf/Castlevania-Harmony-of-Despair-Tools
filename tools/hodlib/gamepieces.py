"""Pieces of the game's own levels in a level file, by name instead of as a copy.

A level that borrows a part of a stage says which part, and the part is taken from the player's own game (the editor's library,
which was read from it) when the level is opened or built. The file then holds no copy of it:

  "game_pieces": [{"stage": "stage00_05", "rect": [x, y, w, h], "at": [x, y], "layers": ["fg", "bg", "hit"]}, ...]
      rect: cells of the stage; at: the cell of the level where its corner goes. Later pieces lie over earlier ones.
      layers: fg, bg (the drawn layers; "bg>fg", "fg>bg": painted into the other one; "both>fg", "both>bg": both into
      one, the background where the foreground is empty), hit (collision and room numbers), collision
      (without the room numbers: a copied room has its own), placements (the enemies and chests that stand in the piece on
      Normal, for both difficulties, before the level's own)
  "own_cells": {"fg": [[x, y, how many to the right, value], ...], ...}
      what the level changes on a layer with pieces. A layer that is in the file as well lies under its pieces.
      A piece with "under": true only fills cells that are empty. "value": the stage_sha of the stage it was copied from, in a piece
      that is passed on; one without is from the stage that the share pack's manifest names ("stages": its last maker's own)
  "missing_pieces": {"size": [w, h], "pieces": [...]}
      in a saved level: the pieces whose stage this PC didn't have when the level came, or not as its maker has it. They stay in the level, are said each time it
      opens, go along when it is shared, and are filled in when the stage is there (refill), but not over what was built there since

  fill(level)          -> the whole level, as the editor and the build know it (a level without pieces: as it is)
  link(level)          -> the level with its copies of the game's stages named instead: found by comparing
  strip(level)         -> the same for a level that goes to other people (sharepack.py): quick, the copied cells are emptied
  refill(level)        -> what an earlier fill had to leave empty, once its stage is there
  read(path)           -> fill of a file

  python tools/hodlib/gamepieces.py link|fill FILE [OUT]
"""
import base64
import collections
import copy
import hashlib
import json
import os
import re
import struct
import sys
import time
import uuid

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LIB = os.path.join(ROOT, "library")
KINDS = {"fg": "<u4", "bg": "<u4", "hit": "<u2"}
FROM_TO = {"fg": ("fg", "fg"), "bg": ("bg", "bg"), "bg>fg": ("bg", "fg"), "fg>bg": ("fg", "bg"),
           "both>fg": ("both", "fg"), "both>bg": ("both", "bg"), "hit": ("hit", "hit"), "collision": ("hit", "hit")}
BG_ATLAS = 0x800000            # a tile number of the background's own atlas
MAX_CELLS = 1 << 24            # (a shared level may be 4096 x 4096: sharepack.py)
MAX_STAGES = 64                # named by their value in one file
MAX_PIECES = 16384             # (Long Rampart Example has 468)
MAX_PLACED = 4096              # enemies and chests out of all pieces together
MAX_OVER = 16                  # all pieces together: so many times the level's cells (a file from a stranger must not cost memory or minutes)
BLOCKS = ((4, 3), (12, 1))     # link: copies are looked for in blocks of these sizes (cells across and down), one after the other ...
MIN_TILES = 6                  # ... with this many different tiles (less is a wall or a sky anybody would draw so)
MIN_SHARE = 0.5                # ... and a layer less than half made of copies stays as it is: a drawing of its own
GAME_STAGE = re.compile(r"stage\d\d_\d\d")
CHESTS = ("treasureBox",)      # objects whose settings hold no place of the stage, so they can be moved
BAND = 512                     # strip: rows of the level looked at in one go (memory)
SAME = 16                      # ... how many places of a stage count for one block
FEW = 3                        # ... blocks that must agree on a place
LARGE = 60000                  # ... cells of a place past which the largest pieces aren't looked for (slow): it goes in rows at once
SECONDS = 20                   # ... how long an export may look
SURE = 12                      # ... and that must for the other layer to be looked at there too
LEAST = 3                      # ... tiles in the smallest piece
AROUND = 32                    # ... cells around the blocks that agree, where the room may go on
MANY = 8                       # ... large pieces looked for at one place; what is left of a copy with many changes goes in rows
MISSING = "This level uses a part of %s, and the editor's library doesn't have it. Start the Level Editor with your game set up, so that it reads the game."


class PieceError(ValueError):
    """A sentence for the player."""


def _need(cond, what):
    if not cond:
        raise PieceError("This level can't be opened: %s." % what)


def _ints(v, n):
    return isinstance(v, list) and len(v) == n and all(type(k) is int for k in v)


class Stages:
    """The stages of a library, each read once."""

    def __init__(self, lib=None):
        self.lib, self.seen = lib or LIB, {}

    def __call__(self, key):
        _need(isinstance(key, str) and key.replace("_", "").isalnum() and key.isascii(), "a part of the game in it has no proper name")
        if key not in self.seen:
            folder = os.path.join(self.lib, key)
            try:
                with open(os.path.join(folder, "stage.json"), encoding="utf-8") as f:
                    meta = json.load(f)
                with open(os.path.join(folder, "cells.bin"), "rb") as f:
                    raw = f.read()
                w, h = meta["width"], meta["height"]
                n, at, out = w * h, 0, {}
                for k, t in KINDS.items():
                    out[k] = np.frombuffer(raw, t, n, at).reshape(h, w)
                    at += n * out[k].itemsize
            except (OSError, ValueError, KeyError, TypeError):
                raise MissingStage(MISSING % stage_owner(key)) from None
            self.seen[key] = (meta, out)
        return self.seen[key]

    def cells(self, key, layer, slot, part=(slice(None), slice(None))):
        """A layer (or a part of it) as a level holds it, whose tileset number `slot` (from 0) is this stage."""
        if layer == "both":
            f = self.cells(key, "fg", slot, part)
            return np.where(f > 0, f, self.cells(key, "bg", slot, part))
        a = self(key)[1][layer][part]
        if layer == "hit":
            return a
        return np.where(a > 0, a | np.uint32((slot + 1) << 24 | (BG_ATLAS if layer == "bg" else 0)), np.uint32(0))


class MissingStage(PieceError):
    """The library doesn't have the stage."""


def has_pieces(level):
    return isinstance(level, dict) and ("game_pieces" in level or "own_cells" in level)


def _placements(meta, rect, at):
    """The piece's enemies and chests on Normal, moved to the level (words: x of an enemy is pixels * 2 + facing; y keeps its top bits)."""
    x0, y0, w, h = rect
    dx, dy = 16 * (at[0] - x0), 16 * (at[1] - y0)

    def moved(e, half, mask):
        x, y = e["x"] >> half, e["y"] & mask
        if not (16 * x0 <= x < 16 * (x0 + w) and 16 * y0 <= y < 16 * (y0 + h)):
            return None
        return dict(copy.deepcopy(e), x=e["x"] + (dx << half), y=e["y"] & ~mask | y + dy)
    normal = meta["normal"]
    return ([m for m in (moved(e, 1, 0x3FFF) for e in normal["enemies"]) if m],
            [m for m in (moved(g, 0, 0xFFFF) for g in normal["gimmicks"] if g["name"] in CHESTS) if m])


def fill(level, lib=None, missing=None, shas=None):
    """The level with its pieces taken from the player's game. Raises PieceError (a plain sentence). missing: a list that gets the
    stages this PC doesn't have, whose pieces then stay empty and are kept in the level ("missing_pieces"); without it a missing
    stage is a PieceError. shas: {stage: stage_sha} of the level's maker, for pieces without a "value": where the stage is another one
    here, the piece counts as missing."""
    here, shas = {}, shas or {}
    if not has_pieces(level):
        return level
    out, kept = {k: v for k, v in level.items() if k not in ("game_pieces", "own_cells", "missing_pieces")}, []
    pieces, own = level.get("game_pieces"), level.get("own_cells", {})
    w, h, sets = level.get("width"), level.get("height"), level.get("tilesets")
    _need(type(w) is int and type(h) is int and 0 < w and 0 < h and w * h <= MAX_CELLS and isinstance(sets, list), "its size is damaged")
    _need(isinstance(pieces, list) and all(isinstance(p, dict) for p in pieces) and isinstance(own, dict) and set(own) <= set(KINDS) and
          len(pieces) <= MAX_PIECES,
          "its list of parts of the game is damaged")
    stages, layers, first, placed, room = Stages(lib), {}, [], 0, MAX_OVER * w * h
    whose = {}                                    # (which piece each cell is from, where some may stay empty: a later piece or an own cell takes it)
    def owns(to, part, k):
        if missing is not None:
            if to not in whose:
                whose[to] = np.zeros((h, w), np.int32)
            whose[to][part] = k
    wide = bool(out.get("hit32"))                 # (a level with a room number above 255: roomids.py)

    def under(n):
        """The layer as the file holds it, or an empty one."""
        t, v = "<u4" if n == "hit" and wide else KINDS[n], out.get("hit32" if n == "hit" and wide else n)
        if v is None or v == "":
            return np.zeros((h, w), t)
        try:
            return np.frombuffer(base64.b64decode(v, validate=True), t).reshape(h, w).copy()
        except (TypeError, ValueError):
            raise PieceError("This level can't be opened: its %s layer is damaged." % n) from None
    for k, p in enumerate(pieces, 1):
        key, rect, at, names = p.get("stage"), p.get("rect"), p.get("at"), p.get("layers")
        _need(_ints(rect, 4) and _ints(at, 2) and isinstance(names, list) and names and all(isinstance(n, str) and (n in FROM_TO or n == "placements") for n in names) and
              len(set(names)) == len(names), "a part of the game in it is damaged")
        try:
            meta = stages(key)[0]
            value = _value(p) or shas.get(key)
            if key not in here:
                here[key] = stage_sha(key, lib)
            if missing is not None and value and here[key] != value:
                raise MissingStage(MISSING % stage_owner(key))
        except MissingStage:
            if missing is None:
                raise
            if key not in missing:
                missing.append(key)
            _need(GAME_STAGE.fullmatch(key) and min(rect[2:]) > 0 and min(rect[:2]) >= 0 and min(at) >= 0 and at[0] + rect[2] <= w and at[1] + rect[3] <= h, "a part of the game in it lies outside")
            room -= rect[2] * rect[3] * len(names)
            _need(room >= 0, "it names far more parts of the game than it has room for")
            kept.append((k, key, rect, at, names, _value(p) or shas.get(key)))
            for n in names:
                if n != "placements":
                    if FROM_TO[n][1] not in layers:
                        layers[FROM_TO[n][1]] = under(FROM_TO[n][1])
                    owns(FROM_TO[n][1], (slice(at[1], at[1] + rect[3]), slice(at[0], at[0] + rect[2])), k)
            continue
        (x, y, pw, ph), (ax, ay) = rect, at
        _need(pw > 0 and ph > 0 and x >= 0 and y >= 0 and ax >= 0 and ay >= 0 and ax + pw <= w and ay + ph <= h, "a part of the game in it lies outside")
        _need(x + pw <= meta["width"] and y + ph <= meta["height"], "it uses a part of %s that isn't there, so this PC's copy of the game differs from its maker's" % stage_owner(key))
        room -= pw * ph * len(names)
        _need(room >= 0, "it names far more parts of the game than it has room for")
        for n in names:
            if n == "placements":
                first.append(_placements(meta, rect, at))
                placed += len(first[-1][0]) + len(first[-1][1])
                _need(placed <= MAX_PLACED, "it takes too many enemies from the game")
                continue
            src, to = FROM_TO[n]
            _need(src == "hit" or key in sets[:254], "it doesn't list the tiles of %s" % key)
            if to not in layers:
                layers[to] = under(to)
            cells = stages.cells(key, src, sets.index(key) if src != "hit" else 0, (slice(y, y + ph), slice(x, x + pw)))
            part = layers[to][ay:ay + ph, ax:ax + pw]
            high = np.array(np.iinfo(part.dtype).max - 0xFF, part.dtype)
            new = part & high | cells & 0xFF if n == "collision" else cells
            if p.get("under") is True and src == "hit":     # (walls and room numbers each where there is none yet)
                new = np.where(part & 0xFF, part, new) & 0xFF | np.where(part & high, part, new) & high
            elif p.get("under") is True:
                new = np.where(part, part, new)
            part[...] = new
            owns(to, (slice(ay, ay + ph), slice(ax, ax + pw)), 0)
    for n, runs in own.items():
        _need((n in layers or missing) and isinstance(runs, list), "its own cells are damaged")
        if n not in layers:
            layers[n] = under(n)
        left = w * h                 # (no cell is there twice)
        for r in runs:
            _need(_ints(r, 4) and 0 <= r[0] and 0 < r[2] and r[0] + r[2] <= w and 0 <= r[1] < h and 0 <= r[3] <= np.iinfo(layers[n].dtype).max,
                  "its own cells are damaged")
            left -= r[2]
            _need(left >= 0, "its own cells are damaged")
            layers[n][r[1], r[0]:r[0] + r[2]] = r[3]
            owns(n, (r[1], slice(r[0], r[0] + r[2])), 0)
    for n, a in layers.items():
        out["hit32" if n == "hit" and wide else n] = base64.b64encode(a.tobytes()).decode()
    if first:
        for mode in ("normal", "hard"):
            place = out.get(mode)
            _need(isinstance(place, dict) and all(isinstance(place.get(k, []), list) for k in ("enemies", "gimmicks")), "its placements are damaged")
            out[mode] = dict(place, enemies=[copy.deepcopy(e) for es, _ in first for e in es] + place.get("enemies", []),
                             gimmicks=[copy.deepcopy(g) for _, gs in first for g in gs] + place.get("gimmicks", []))
    if kept:
        note = {}                                 # (what is really empty of each: not where the maker has cells of their own, empty ones too)
        for k, key, (x, y, pw, ph), (ax, ay), names, value in kept:
            for n in names:
                mine = np.ones((ph, pw), bool) if n == "placements" else whose[FROM_TO[n][1]][ay:ay + ph, ax:ax + pw] == k
                for rx, ry, rw, rh in [(0, 0, pw, ph)] if mine.all() else _rects(mine):
                    note.setdefault((key, x + rx, y + ry, rw, rh, ax + rx, ay + ry, value), []).append(n)
        out["missing_pieces"] = {"size": [w, h], "pieces": [dict({"stage": q[0], "rect": list(q[1:5]), "at": list(q[5:7]), "layers": n, "under": True}, **({"value": q[7]} if q[7] else {}))
                                                          for q, n in note.items()][:MAX_PIECES]}
    # (the keys in the order of a saved level)
    order = [k for k in ("uuid", "name", "title", "width", "height", "tilesets", *KINDS) if k in out]
    return {k: out[k] for k in order + [k for k in out if k not in order]}


def _value(p):
    v = p.get("value")
    return v if isinstance(v, str) and re.fullmatch("[0-9a-f]{64}", v) else None


def _note(level):
    """The pieces of "missing_pieces" by stage and the stage's value, {(stage, value or None): [...]}, or None for no note, a damaged one, or one of another size."""
    note = level.get("missing_pieces") if isinstance(level, dict) else None
    if not isinstance(note, dict) or not isinstance(note.get("pieces"), list) or note.get("size") != [level.get("width"), level.get("height")]:
        return None
    by = {}
    for p in note["pieces"][:MAX_PIECES]:
        if isinstance(p, dict) and isinstance(p.get("stage"), str) and GAME_STAGE.fullmatch(p["stage"]) and _ints(p.get("rect"), 4) and _ints(p.get("at"), 2) and \
                isinstance(p.get("layers"), list) and p["layers"] and all(isinstance(n, str) and (n in FROM_TO or n == "placements") for n in p["layers"]):
            by.setdefault((p["stage"], _value(p)), []).append(dict(p, under=True))
    return dict(list(by.items())[:MAX_STAGES]) or None


def lacking(level):
    """The stages of which a saved level lacks parts."""
    note = _note(level)
    return list(dict.fromkeys(k for k, _ in note)) if note else []


def lacks(level):
    """... for a sentence: "the DLC Origins and the DLC Lord of Flies", or ""."""
    return owners(lacking(level))


def owners(keys):
    of = list(dict.fromkeys(stage_owner(k) for k in keys))
    return " and ".join(of[:5]) + (" and %d more" % (len(of) - 5) if len(of) > 5 else "")


def built_over(level):
    """The stages of lacking() in whose empty places the level has tiles or walls of its own now: nothing is filled in or sent on
    there without the player's word, or the two would be mixed."""
    note, out = _note(level), []
    if not note:
        return out
    layers = {n: _layer(level, n) for n in ("fg", "bg") if level.get(n)}
    hit = "hit32" if level.get("hit32") else "hit"
    if level.get(hit):
        layers["hit"] = np.frombuffer(base64.b64decode(level[hit]), "<u4" if hit == "hit32" else "<u2").reshape(level["height"], level["width"]) & 0xFF
    for (key, _), pieces in note.items():
        if key not in out and any(layers[to][p["at"][1]:p["at"][1] + p["rect"][3], p["at"][0]:p["at"][0] + p["rect"][2]].any()
               for p in pieces if min(p["at"]) >= 0 for to in {FROM_TO[n][1] for n in p["layers"] if n in FROM_TO} if to in layers):
            out.append(key)
    return out


def refill(level, lib=None, force=False, filled=None):
    """A saved level with what it lacked filled in as far as this PC has it now. Only empty cells are touched, and a stage in whose
    places something of the player's own stands is left alone unless force is True or names it (built_over). What still lacks stays noted. filled: a list
    that gets the stages that are back. A damaged note goes; one for another size of the level fills nothing."""
    if not isinstance(level, dict) or level.get("missing_pieces") is None or has_pieces(level):
        return level
    note = _note(level)
    if note is None:
        v = level["missing_pieces"]
        ok = isinstance(v, dict) and isinstance(v.get("pieces"), list) and v["pieces"] and _ints(v.get("size"), 2)
        return level if ok else {k: x for k, x in level.items() if k != "missing_pieces"}
    try:
        over = [] if force is True else [k for k in built_over(level) if k not in (force or ())]
    except (ValueError, TypeError, KeyError, IndexError):      # (a damaged layer: the editor says it)
        return level
    rest, left = {k: v for k, v in level.items() if k != "missing_pieces"}, []
    here = {k: stage_sha(k, lib) for k in lacking(level)}
    for (key, value), pieces in note.items():      # (stage by stage: one of another size here doesn't take the others along)
        if key in over or not here[key] or value not in (None, here[key]):
            left += pieces
            continue
        try:
            rest = fill(dict(rest, game_pieces=pieces), lib)
            if filled is not None and key not in filled:
                filled.append(key)
        except (PieceError, TypeError, ValueError):
            left += pieces
    if left:
        rest["missing_pieces"] = {"size": level["missing_pieces"]["size"], "pieces": left}
    return rest


def _here(key, lib=None):
    return os.path.isfile(os.path.join(lib or LIB, key, "stage.json"))


def _listed(key, lib=None):
    try:
        with open(os.path.join(lib or LIB, "index.json"), encoding="utf-8") as f:
            return any(s["key"] == key for s in json.load(f)["stages"])
    except (OSError, ValueError, KeyError, TypeError):
        return True


def stages_here(lib=None):
    """The game's stages whose tiles are here."""
    try:
        return sorted(k for k in os.listdir(lib or LIB) if GAME_STAGE.fullmatch(k) and _here(k, lib))
    except OSError:
        return []


def absent_tiles(level, lib=None):
    """{stage: how many cells of the level are painted with its tiles} for the game's stages this PC doesn't have: single tiles, which
    no part names. The cells stay in the level and are seen again where the stage is."""
    sets, out = level.get("tilesets") or [], {}
    gone = {i + 1: k for i, k in enumerate(sets[:255]) if isinstance(k, str) and GAME_STAGE.fullmatch(k) and not _here(k, lib)}
    for n in ("fg", "bg") if gone else ():
        if level.get(n):
            slots, counts = np.unique(_layer(level, n) >> 24, return_counts=True)
            for s, c in zip(slots.tolist(), counts.tolist()):
                if s in gone:
                    out[gone[s]] = out.get(gone[s], 0) + c
    return out


def absent_far(level, lib=None):
    """The game's stage whose far background the level has and this PC doesn't, or "". (A build takes it from the game itself: a stage
    of a DLC that was taken out stays in the library, but not in its list.)"""
    key = level.get("far")
    return key if isinstance(key, str) and GAME_STAGE.fullmatch(key) and not level.get("far_image") and not level.get("far_rom") and not (_here(key, lib) and _listed(key, lib)) else ""


def without_absent(level, notes, lib=None):
    """The level as it can be built here: the cells of absent_tiles are empty in it, and notes gets a sentence. The saved level keeps them."""
    try:
        gone = absent_tiles(level, lib)
    except (ValueError, TypeError, KeyError):     # (a damaged layer: the build says it)
        gone = {}
    if not gone:
        return level
    out, slots = dict(level), [i + 1 for i, k in enumerate(level["tilesets"][:255]) if k in gone]
    for n in ("fg", "bg"):
        if level.get(n):
            a = _layer(level, n)
            out[n] = base64.b64encode(np.where(np.isin(a >> 24, slots), np.uint32(0), a).astype("<u4").tobytes()).decode()
    notes.append("%d tile%s from %s %s missing here: their cells are empty in the game" % (
        sum(gone.values()), "" if sum(gone.values()) == 1 else "s", owners(gone), "is" if sum(gone.values()) == 1 else "are"))
    return out


def missing_state(level, lib=None):
    """{stage: "absent", "other" (not the one its maker has) or "built" (it is here, but something of the player's stands there)}."""
    note, over = _note(level) or {}, built_over(level)
    out = {}
    for key, value in note:
        here = stage_sha(key, lib)
        now = "absent" if not here else "other" if value not in (None, here) else "built" if key in over else "absent"
        if out.get(key) != "built":              # (parts of two makers' copies: what can come back is said)
            out[key] = now
    return out


def _passed_on(level):
    """The parts a saved level lacks that go along when it is shared: all but those the maker has built over."""
    over = built_over(level)
    return [p for (key, _), pieces in (_note(level) or {}).items() if key not in over for p in pieces]


def with_missing(sent, level, notes=None):
    """A level for a share pack, with what the saved level lacks named in it, but for places the maker has built over. notes: gets a
    sentence when there is no room for all of it."""
    sent, mine = {k: v for k, v in sent.items() if k != "missing_pieces"}, _passed_on(level)
    have = sent.get("game_pieces") or []
    room = max(0, MAX_PIECES - len(have))
    if len(mine) > room and notes is not None:
        notes.append("The level lacks too many parts of %s to name them all: some of their places are empty for everybody who gets the file" % owners(p["stage"] for p in mine[room:]))
    mine = mine[:room]
    return dict(sent, game_pieces=have + mine) if mine else sent


def stage_sha(key, lib=None):
    """What a stage is, as one value: SHA-256 of its size and cells (tile numbers and collision), so of its contents only: the same
    for every language, region and folder name. "" when this PC doesn't have it."""
    try:
        with open(os.path.join(lib or LIB, key, "stage.json"), encoding="utf-8") as f:
            meta = json.load(f)
        with open(os.path.join(lib or LIB, key, "cells.bin"), "rb") as f:
            return hashlib.sha256(b"stage cells 1\0" + struct.pack("<II", meta["width"], meta["height"]) + f.read()).hexdigest()
    except (OSError, ValueError, KeyError, TypeError, struct.error):
        return ""


def changed(shas):
    """The stages that aren't the game's original ones on this PC."""
    return [k for k, v in shas.items() if ORIGINAL.get(k, v) != v]


def clean_shas(v):
    """{stage: value} of somebody's file; what isn't one is left out."""
    if not isinstance(v, dict) or len(v) > MAX_STAGES:
        return {}
    return {k: x for k, x in v.items() if GAME_STAGE.fullmatch(k) and isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x)}


def stage_shas(level, lib=None):
    """{stage: its value on this PC} for each of the game's stages the level uses: tilesets it paints with (walls too) and its far
    background. Tile numbers count through the whole stage, so they only mean the same where the stage is the same. What the level
    lacks here isn't in it: such parts and walls carry their own maker's value."""
    from . import gamelinks
    from . import ownwalls
    used = {k for k in gamelinks.stages_of(level) if GAME_STAGE.fullmatch(k)} | ownwalls.painted_stages(level)   # (pictures no wall uses yet, too)
    out = {k: stage_sha(k, lib) for k in sorted(used)}
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------- finding the copies

def _keys(a, bw, bh):
    """A number for each block of bw x bh cells, by its upper left cell."""
    h, w = max(0, a.shape[0] - bh + 1), max(0, a.shape[1] - bw + 1)
    r = np.zeros((h, w), np.uint64)
    for y in range(bh):
        for x in range(bw):
            r = r * np.uint64(1000003) + a[y:y + h, x:x + w].astype(np.uint64) + np.uint64(7)
    return r


def _varied(a, bw, bh):
    """Whether each block of _keys has MIN_TILES different tiles."""
    h, w = max(0, a.shape[0] - bh + 1), max(0, a.shape[1] - bw + 1)
    s = np.sort(np.stack([a[y:y + h, x:x + w] for y in range(bh) for x in range(bw)]), axis=0)
    return ((s[1:] != s[:-1]).sum(axis=0) + 1 - (s[0] == 0)) >= MIN_TILES


def _largest(mask, fresh):
    """The rectangle of true cells of `mask` with the most `fresh` ones: (how many, x, y, w, h)."""
    h, w = mask.shape
    best, up = (0, 0, 0, 0, 0), np.zeros(w, int)
    s = np.zeros((h + 1, w + 1), int)
    s[1:, 1:] = (fresh & mask).cumsum(0).cumsum(1)
    for y in range(h):
        up = np.where(mask[y], up + 1, 0)
        stack = []
        for x in range(w + 1):
            t, start = (int(up[x]) if x < w else 0), x
            while stack and stack[-1][1] >= t:
                x0, th = stack.pop()
                if th:
                    n = s[y + 1, x] - s[y + 1 - th, x] - s[y + 1, x0] + s[y + 1 - th, x0]
                    if n > best[0]:
                        best = (int(n), x0, y + 1 - th, x - x0, th)
                start = x0
            stack.append((start, t))
    return best


def _copies(a, key, layer, src, covered, bw, bh):
    """The pieces of the stage's layer src that the level's layer a holds outside `covered` (which then covers them too)."""
    ks, kv = _keys(src, bw, bh), _keys(a, bw, bh)
    where = collections.defaultdict(list)
    for y, x in np.argwhere(_varied(src, bw, bh)).tolist():
        where[int(ks[y, x])].append((x, y))
    votes, cells = collections.Counter(), {}      # (stage cell - level cell of each block that is the same: the most frequent are the pieces)
    for y, x in np.argwhere(_varied(a, bw, bh)).tolist():
        if not covered[y:y + bh, x:x + bw].all():
            for sx, sy in where.get(int(kv[y, x]), ()):
                votes[sx - x, sy - y] += 1
                cells.setdefault((y, x), []).append((sx - x, sy - y))
    out, (h, w) = [], a.shape
    while votes:
        (dx, dy), n = votes.most_common(1)[0]
        x0, y0 = max(0, -dx), max(0, -dy)
        x1, y1 = min(w, src.shape[1] - dx), min(h, src.shape[0] - dy)
        same = a[y0:y1, x0:x1] == src[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
        found, x, y, pw, ph = _largest(same, ~covered[y0:y1, x0:x1] & (a[y0:y1, x0:x1] > 0)) if n > 0 else (0, 0, 0, 0, 0)
        if found < bw * bh:
            del votes[dx, dy]
            continue
        x, y = x + x0, y + y0
        out.append({"stage": key, "rect": [x + dx, y + dy, pw, ph], "at": [x, y], "layers": [layer]})
        covered[y:y + ph, x:x + pw] = True
        for by in range(max(0, y - bh + 1), y + ph):      # (blocks that are covered whole vote no more)
            for bx in range(max(0, x - bw + 1), x + pw):
                if (by, bx) in cells and covered[by:by + bh, bx:bx + bw].all():
                    for o in cells.pop((by, bx)):
                        votes[o] -= 1
    return out


def find(level, lib=None):
    """The pieces of the game that the level holds as copies (what is said nowhere: link names them)."""
    stages, out = Stages(lib), []
    for n in ("fg", "bg"):
        a = _layer(level, n)
        covered, pieces = np.zeros(a.shape, bool), []
        for bw, bh in BLOCKS:
            for i, key in enumerate(level["tilesets"]):
                if GAME_STAGE.fullmatch(str(key)):      # (not the player's own tilesets)
                    pieces += _copies(a, key, n, stages.cells(key, n, i), covered, bw, bh)
        if (covered & (a > 0)).sum() >= MIN_SHARE * max(1, (a > 0).sum()):
            out += pieces
    return out


def _layer(level, n):
    return np.frombuffer(base64.b64decode(level[n]), KINDS[n]).reshape(level["height"], level["width"])


def _own(want, have):
    """The runs that turn the cells `have` into `want`."""
    out = []
    for y in np.flatnonzero((want != have).any(axis=1)):
        for x in np.flatnonzero(want[y] != have[y]):
            v = int(want[y, x])
            if out and out[-1][1] == y and out[-1][0] + out[-1][2] == x and out[-1][3] == v:
                out[-1][2] += 1
            else:
                out.append([int(x), int(y), 1, v])
    return out


def link(level, lib=None, pieces=None):
    """The level with its copies of the game named. pieces: the pieces, when they are known (a layer then gets these and no
    others; "placements" takes the level's first enemies and chests, which must be the piece's); else they are found."""
    stages = Stages(lib)
    if pieces is None:
        pieces = find(level, lib)
    if not pieces:
        return level
    names = {n for p in pieces for n in p["layers"]}
    out = {k: v for k, v in level.items() if k not in names}
    if "placements" in names:
        for mode in ("normal", "hard"):
            for k, i in (("enemies", 0), ("gimmicks", 1)):
                mine = [e for p in pieces if "placements" in p["layers"] for e in _placements(stages(p["stage"])[0], p["rect"], p["at"])[i]]
                if level[mode][k][:len(mine)] != mine:
                    raise ValueError("the level's first %s on %s aren't the piece's" % (k, mode))
                out[mode] = dict(out[mode], **{k: level[mode][k][len(mine):]})
    bare = fill(dict(out, game_pieces=pieces), lib)
    own = {n: _own(_layer(level, n), _layer(bare, n)) for n in KINDS if n in names}
    out.update(game_pieces=pieces, own_cells={n: r for n, r in own.items() if r})
    if fill(out, lib) != level:
        raise ValueError("the linked level isn't the same level")
    return out


# ---------------------------------------------------------------- a level for other people

def _blocks(a, bw, bh):
    """The blocks of a layer that tell something: (their keys, sorted; the row and column of each)."""
    if a.shape[0] < bh or a.shape[1] < bw:
        return np.zeros(0, np.uint64), np.zeros((0, 2), int)
    at = np.argwhere(_varied(a, bw, bh))
    ks = _keys(a, bw, bh)[at[:, 0], at[:, 1]]
    order = np.argsort(ks, kind="stable")
    return ks[order], at[order]


def _votes(level, stage, top, votes):
    """Counts which places of a stage the level's blocks are the same as: votes[(dx, dy)] = [how many, and the blocks' first x, y and
    last x, y in the level]. top: the row the level's blocks count from."""
    (kv, here), (ks, at) = level, stage
    lo, hi = np.searchsorted(ks, kv, "left"), np.searchsorted(ks, kv, "right")
    for k in range(int(min(SAME, (hi - lo).max(initial=0)))):   # (a block that the stage has many times: its first ones)
        ok = lo + k < hi
        mine = here[ok] + (top, 0)
        d = at[lo[ok] + k] - mine
        code = (d[:, 1] + (1 << 20)) << 24 | (d[:, 0] + (1 << 20))
        order = np.argsort(code, kind="stable")
        code, mine = code[order], mine[order]
        first = np.flatnonzero(np.r_[True, code[1:] != code[:-1]]) if len(code) else np.zeros(0, int)
        if not len(first):
            continue
        low, high, n = np.minimum.reduceat(mine, first), np.maximum.reduceat(mine, first), np.diff(np.r_[first, len(code)])
        for v, c, (y0, x0), (y1, x1) in zip(code[first].tolist(), n.tolist(), low.tolist(), high.tolist()):
            q = votes.setdefault(((v >> 24) - (1 << 20), (v & 0xFFFFFF) - (1 << 20)), [0, x0, y0, x1, y1])
            q[:] = q[0] + c, min(q[1], x0), min(q[2], y0), max(q[3], x1), max(q[4], y1)


def _rects(mask):
    """The true cells of a mask as rectangles (x, y, w, h): the runs of a row, joined with the same runs below."""
    out, open_ = [], {}
    rows = np.zeros((mask.shape[0] + 1, mask.shape[1] + 2), np.int8)
    rows[:-1, 1:-1] = mask
    edges = np.diff(rows, axis=1)
    for y in range(rows.shape[0]):
        runs = set(zip(np.flatnonzero(edges[y] == 1).tolist(), np.flatnonzero(edges[y] == -1).tolist()))
        for r in [r for r in open_ if r not in runs]:
            top = open_.pop(r)
            out.append((r[0], top, r[1] - r[0], y - top))
        for r in runs:
            open_.setdefault(r, y)
    return sorted(out, key=lambda r: (r[1], r[0]))


def _parts(same, some, x0, y0, x1, y1, until=None):
    """Rectangles (x, y, w, h) of cells that are all `same`, with at least LEAST that are `some`, each no larger than those. First
    the box x0, y0, x1, y1, grown as far as it goes: a copied room."""
    h, w = same.shape
    if x0 < x1 and y0 < y1 and same[y0:y1, x0:x1].all():
        grown = True
        while grown:
            grown = False
            while x0 and same[y0:y1, x0 - 1].all() and some[y0:y1, x0 - 1].any():
                x0, grown = x0 - 1, True
            while x1 < w and same[y0:y1, x1].all() and some[y0:y1, x1].any():
                x1, grown = x1 + 1, True
            while y0 and same[y0 - 1, x0:x1].all() and some[y0 - 1, x0:x1].any():
                y0, grown = y0 - 1, True
            while y1 < h and same[y1, x0:x1].all() and some[y1, x0:x1].any():
                y1, grown = y1 + 1, True
        if np.count_nonzero(some[y0:y1, x0:x1]) >= LEAST:
            yield x0, y0, x1 - x0, y1 - y0
            same, some = same.copy(), some.copy()
            same[y0:y1, x0:x1] = some[y0:y1, x0:x1] = False
    for _ in range(MANY if same.size <= LARGE else 0):
        if until and time.monotonic() > until:
            return
        if np.count_nonzero(same & some) < LEAST:
            return
        n, x, y, pw, ph = _largest(same, some)
        if n < LEAST:
            return
        ys, xs = np.nonzero(some[y:y + ph, x:x + pw])
        x, y, pw, ph = int(x + xs.min()), int(y + ys.min()), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1
        yield x, y, pw, ph
        same, some = same.copy(), some.copy()
        same[y:y + ph, x:x + pw] = some[y:y + ph, x:x + pw] = False
    for x, y, pw, ph in _rects(same):
        ys, xs = np.nonzero(some[y:y + ph, x:x + pw])
        if len(xs) >= LEAST:
            yield int(x + xs.min()), int(y + ys.min()), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1


def strip(level, lib=None, notes=None, most=None):
    """The level as it goes to other people: where it holds a part of one of the game's stages (a copied room), the cells are
    emptied and the part is named. As it is when it holds none, or when this PC's library can't tell. fill gives it back. A few single
    tiles beside the maker's own changes may stay. notes: gets a sentence when parts had to stay. most: how many parts it may name."""
    if level.get("missing_pieces") is not None and not has_pieces(level):   # (what this PC never had goes along by name)
        rest = {k: v for k, v in level.items() if k != "missing_pieces"}
        # (those first: a copied room that isn't named goes as tiles, but what is missing here would be gone)
        return with_missing(strip(rest, lib, notes, MAX_PIECES - len(_passed_on(level))), level, notes)
    w, h, stages, out = level["width"], level["height"], Stages(lib), dict(level)
    until, full = time.monotonic() + SECONDS, []
    tilesets = level.get("tilesets") or []
    sets = [(i, k) for i, k in enumerate(tilesets) if GAME_STAGE.fullmatch(str(k)) and tilesets.index(k) == i and i < 254]
    if has_pieces(level) or not w * h <= MAX_CELLS:
        return level
    found = {}                                    # (stage, x and y there, w, h, x and y here): the layers

    def take(name, key, dx, dy, x, y, pw, ph):
        """Notes a piece; False when there are too many."""
        q = key, x + dx, y + dy, pw, ph, x, y
        if q not in found and len(found) >= (MAX_PIECES if most is None else most):
            full.append(1)
            return False
        found.setdefault(q, []).append(name)
        return True
    seen = {}                                     # a layer: its cells, the stages' layers, and the places its blocks agree on
    for to in ("fg", "bg"):
        if not level.get(to):
            continue
        a, votes, froms = _layer(level, to).copy(), {}, {}
        for i, key in sets:
            for name, (src, t) in FROM_TO.items():
                if t == to:
                    try:
                        froms[name, key] = stages.cells(key, src, i)
                    except MissingStage:
                        break
        for bw, bh in BLOCKS:
            theirs = [(q, _blocks(cells, bw, bh)) for q, cells in froms.items()]
            for top in range(0, h, BAND):
                if time.monotonic() > until:
                    break
                mine = _blocks(a[top:top + BAND + bh - 1], bw, bh)
                for q, blocks in theirs:
                    _votes(mine, blocks, top, votes.setdefault((q, bw, bh), {}))
        order = sorted((-v[0], q, d, v[1], v[2], v[3] + bw, v[4] + bh) for (q, bw, bh), n in votes.items() for d, v in n.items() if v[0] >= FEW)
        seen[to] = a, froms, order
    for to, (a, froms, order) in seen.items():
        done = np.zeros((h, w), bool)
        # (then the places the other layer knows: a foreground too plain to tell where it is from)
        other = [(0, (to, q[1]), *rest) for t in seen if t != to for n, q, *rest in seen[t][2] if n <= -SURE and (to, q[1]) in froms]
        for _, (name, key), (dx, dy), vx0, vy0, vx1, vy1 in order + other:      # (the places most blocks agree on come first)
            if full or time.monotonic() > until:
                break
            src = froms[name, key]
            x0, y0 = max(0, -dx, vx0 - AROUND), max(0, -dy, vy0 - AROUND)
            x1, y1 = min(w, src.shape[1] - dx, vx1 + AROUND), min(h, src.shape[0] - dy, vy1 + AROUND)
            here = a[y0:y1, x0:x1]
            if not here[vy0 - y0:vy1 - y0, vx0 - x0:vx1 - x0].any():     # (taken already)
                continue
            same = ~done[y0:y1, x0:x1] & (here == src[y0 + dy:y1 + dy, x0 + dx:x1 + dx])      # (what is empty in both too)
            for x, y, pw, ph in _parts(same, here > 0, vx0 - x0, vy0 - y0, vx1 - x0, vy1 - y0, until):
                if take(name, key, dx, dy, x + x0, y + y0, pw, ph):
                    part = slice(y + y0, y + y0 + ph), slice(x + x0, x + x0 + pw)
                    a[part], done[part] = 0, True
        out[to] = base64.b64encode(a.tobytes()).decode()
    hit = "hit32" if level.get("hit32") else "hit"
    if found and level.get(hit):
        a = np.frombuffer(base64.b64decode(level[hit]), "<u4" if hit == "hit32" else "<u2").reshape(h, w).copy()
        done = np.zeros(a.shape, bool)
        for key, sx, sy, pw, ph, x, y in sorted(found, key=lambda q: -q[3] * q[4]):    # (where its tiles are, its walls are)
            box = slice(y, y + ph), slice(x, x + pw)
            solid = a[box] & 0xFF > 0
            if not solid.any():
                continue
            same = ~done[box] & (a[box] & 0xFF == stages.cells(key, "hit", 0)[sy:sy + ph, sx:sx + pw] & 0xFF)
            whole = same & (a[box] == stages.cells(key, "hit", 0)[sy:sy + ph, sx:sx + pw])      # (a copied stage: its room numbers too)
            if whole.all():
                if take("hit", key, sx - x, sy - y, x, y, pw, ph):
                    a[box], done[box] = 0, True
                continue
            for px, py, w1, h1 in _parts(same, solid, 0, 0, pw, ph, until):
                if take("collision", key, sx - x, sy - y, x + px, y + py, w1, h1):
                    part = slice(y + py, y + py + h1), slice(x + px, x + px + w1)
                    done[part] = True
                    a[part] &= ~np.array(0xFF, a.dtype)
        out[hit] = base64.b64encode(a.tobytes()).decode()
    if notes is not None and (full or time.monotonic() > until):
        notes.append("The level is too large to look for every room copied from the game: the file may carry the tiles of some")
    if not found:
        return level
    pieces = [{"stage": key, "rect": [sx, sy, pw, ph], "at": [x, y], "layers": names} for (key, sx, sy, pw, ph, x, y), names in found.items()]
    out.update(game_pieces=pieces)
    return out if fill(out, lib) == level else level


DLC_STAGES = {"stage00_04": 1, "stage00_03": 2, "stage00_09": 3, "stage00_10": 4, "stage00_11": 7}   # stage: the official DLC it comes with


# stage_sha of the stages of the game and its official DLC, as Konami sells them.
ORIGINAL = {
    "stage00_00": "752293a8b77f69b0af0703d433a011465499352d9d2cdf4d9bf85ae0a401fcc0",
    "stage00_01": "f4827974017dd7c3325f1d129cf767abc4c0238212d2179443f897aef93676d4",
    "stage00_02": "ba6ca1251b7c93803c5f121fff55743052106481d4868a5d49b4304ba03d150c",
    "stage00_03": "3983790d1aa045166bb041ba1ebcf1873a6441dfd0d64fb2fa98412553c5228b",
    "stage00_04": "111a1ffdc8d4711e25a484d02e9505d96763d4728af9deab7d5e27117f42a660",
    "stage00_05": "6d5cf671d10bc089febd1155a6ecbf7a49680f7df0f7c48720f961301e8061f3",
    "stage00_07": "b06815444045cc2874e16e61f8039068f044aa2025598aee450616a3e6f557ae",
    "stage00_08": "2710a9d48de43644df148cfd7b524c786cc14371e825aae07eae077b585553cf",
    "stage00_09": "c9e8e2d134474df8deb7f4c7a252c97729704415fb97a710315fda5a8affcbd4",
    "stage00_10": "b8e5ed97dd5b61433bea627ad22fac1b0cc365ecf3a5d188cd02a8e9b418de07",
    "stage00_11": "1293841065f269962c7bf1175d2b76aafb347f8eaf9bc838ac8e5a39601348ea",
}


def stage_owner(key):
    """What of the game a stage belongs to, for a sentence: "the game's own stage00_05", or the official DLC's name."""
    from . import gamepaths
    return "the DLC %s" % gamepaths.OFFICIAL_NAMES[DLC_STAGES[key]] if key in DLC_STAGES else "the game's own %s" % key[:40]


def dumps(level):
    """The file's text: as json with indent 1, but each piece and each row of numbers on one line."""
    marks, tag = {}, uuid.uuid4().hex

    def short(v):
        k = "%s %d" % (tag, len(marks))
        marks[json.dumps(k)] = json.dumps(v, ensure_ascii=False)
        return k
    out = dict(level)
    if "game_pieces" in out:
        out["game_pieces"] = [short(p) for p in out["game_pieces"]]
    if "own_cells" in out:
        out["own_cells"] = {n: short(r) for n, r in out["own_cells"].items()}
    lines = json.dumps(out, indent=1, ensure_ascii=False).split("\n")
    for i, line in enumerate(lines):
        if '"' + tag in line:
            head, mark = line[:line.index('"' + tag)], line[line.index('"' + tag):].rstrip(",")
            lines[i] = head + marks[mark] + ("," if line.endswith(",") else "")
    return "\n".join(lines) + "\n"


def read(path, lib=None):
    with open(path, encoding="utf-8") as f:
        return fill(json.load(f), lib)


def write(path, level):
    """Writes a level file; what is long in it stands on one line."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dumps(level))


def main(argv):
    if len(argv) not in (2, 3) or argv[0] not in ("link", "fill"):
        raise SystemExit(__doc__)
    with open(argv[1], encoding="utf-8") as f:
        level = json.load(f)
    try:
        write(argv[-1], link(fill(level)) if argv[0] == "link" else fill(level))
    except PieceError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main(sys.argv[1:])
