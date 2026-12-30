"""The tools' game mods that are part of OpenHoD (docs/research/BUILT_IN_MODS_DESIGN.md; the user, 2026-12-26: "Build it
all in"): Enhanced Level Editor Features, Gamepad on message boxes, Bigger sound and object memory. On an OpenHoD build
that does their work they are in no list and nobody turns them on: the first goes into a start when something here uses
it (Use), the other two never (the game does it itself). On any other game they are game mods as before.
Survival arena is one of them on a build with "survival-chapters": Survival's chapter is chosen in the game (SURVIVAL_CHAPTERS.md)."""
import glob
import json
import os
import re

from . import enemyproxy, hodmod, itemslots, levelrefs, savedormant, saveconvert

LEVELS = levelrefs.ELEF_UUID                 # Enhanced Level Editor Features: the levels' extras and the boots
PAD = hodmod.PAD_MESSAGE_BOX_UUID
HEAP = hodmod.SOUND_HEAP_UUID
ARENA = "131f25c7-ad81-5d56-90fa-abfdab4e49ea"   # (Survival arena)
IDS = {"collision-shapes": LEVELS, "pad-message-box": PAD, "sound-heap": HEAP, "survival-arena": ARENA}
BOOTS = ("baba0f77-e5ec-4b96-bbc5-0a0252485b81", "dc63a87a-cf30-4920-bee4-ded3f0825280")   # (Jump Boots, Speed Boots)
# (their numbers in a level before a start gave them one, from the end of the consumables: each start and each opening of the
# level moves an item's word to its number by uuid, itemwords.py and levelrefs.prepare)
PLACES = {u: ("consumable", itemslots.KINDS["consumable"].count - 1 - i) for i, u in enumerate(BOOTS)}
WHERE = "part of OpenHoD now: nothing to turn on"
WHERE_ARENA = "part of OpenHoD now: choose the chapter in the game, in Survival (Host Lobby, or Preparations)"

NEED_IDS = frozenset(("collision-shapes", "hidden-warp")) | frozenset(levelrefs.FOLDED_IDS)
_UUIDS = tuple(str(u).lower() for u in (LEVELS, *levelrefs.FOLDED_UUIDS, *BOOTS))
_UUID_RE = re.compile("|".join(re.escape(u) for u in _UUIDS), re.I)


def built_in(exe):
    """The uuids of the mods that are part of the game `exe` (an OpenHoD build whose stamp says so); none for another."""
    if not exe:
        return frozenset()
    from . import gamepaths
    try:
        exe = gamepaths.game_exe(exe) or exe
        if not enemyproxy.fork_host(exe):
            return frozenset()
        out = {PAD}
        if enemyproxy.heap_grows(exe):
            out.add(HEAP)
        if enemyproxy.fork_has_feature(exe, "kinds") and enemyproxy.fork_has_feature(exe, "behaviour"):
            out.add(LEVELS)
        if hodmod.fork_survival_chapters(exe):
            out.add(ARENA)
        return frozenset(out)
    except (OSError, ValueError):
        return frozenset()


def is_built_in(exe, mod_id=None, uuid=None):
    """Whether a mod named by its uuid, else by its id (an old folded id too), is part of the game `exe`."""
    u = str(uuid).lower() if uuid else None
    if u:
        u = str(levelrefs.FOLDED_UUIDS.get(u, u))
    elif mod_id:
        u = IDS.get(levelrefs.folded_id(mod_id))
    return bool(u) and u in built_in(exe)


def names(exe):
    """Every uuid and id that is_built_in takes for a mod that is part of the game `exe`, sorted: for the phone's page, which reads
    its mods without Python (modloader/phone.py, ModList.java)."""
    own = met(exe)
    if LEVELS in own:
        own = own | set(levelrefs.FOLDED_IDS) | {str(u).lower() for u in levelrefs.FOLDED_UUIDS}
    return sorted(str(n) for n in own)


def names_it(text):
    """Whether a text (a level, a manifest, a script) names Enhanced Level Editor Features or a boot by uuid."""
    return bool(_UUID_RE.search(text))


def level_uses(text):
    """Whether an installed level's json text needs the levels' extras or gives a boot."""
    if names_it(text):
        return True
    if '"needs_hodmods"' not in text:
        return False
    try:
        needs = json.loads(text).get("needs_hodmods")
    except (ValueError, AttributeError, RecursionError):   # (damaged: the start's own checks say so)
        return False
    return isinstance(needs, list) and any(isinstance(h, str) and h in NEED_IDS for h in needs)


def save_uses(data):
    """Whether a save's bytes hold a boot (one only seen, bit 0 of its byte, is not held)."""
    if len(data) <= saveconvert.STOCK_SIZE:
        return False
    return any(str(u).lower() in BOOTS and it["copies"] & ~1 for u, it in savedormant.read_save(data)["items"].items())


def met(exe):
    """The uuids and ids of the mods that are part of this game, for hodmod.conflicts: a mod that needs one has it."""
    own = built_in(exe)
    return own | {i for i, u in IDS.items() if u in own}


def mod_uses(m, files=None):
    """Whether another mod names Enhanced Level Editor Features or a boot: m: its parsed manifest (hodmod.Patch.m); files:
    {path: bytes}, whose Lua scripts are looked at too."""
    if any(p.lower().endswith(".lua") and names_it(bytes(b).decode("utf-8", "replace")) for p, b in (files or {}).items()):
        return True
    if "collision-shapes" in (m.get("requires") or []):
        return True
    return names_it(json.dumps({k: v for k, v in m.items() if k not in ("conflicts", "conflicts_with", "load_after", "load_before")},
                               default=repr))   # (repr: a format 2 mod's own objects, "mod2")


class Use:
    """Asks whether anything here uses the levels' extras; each file is read again only when it changed."""

    def __init__(self):
        self._seen = {}

    def _file(self, path, fn, mode):
        try:
            st = os.stat(path)
            key = (st.st_mtime_ns, st.st_size)
            hit = self._seen.get(path)
            if hit is None or hit[0] != key:
                with open(path, "rb") as f:
                    data = f.read()
                hit = self._seen[path] = (key, bool(fn(data.decode("utf-8", "replace") if mode == "t" else data)))
            return hit[1]
        except OSError:
            self._seen.pop(path, None)
            return False

    def levels(self, market):
        """Whether an installed chapter, editor level or Play copy uses them. market: the installed packages' folder."""
        from . import chapterpack, levelscript
        try:
            names = sorted(os.listdir(market)) if market and os.path.isdir(market) else []
        except OSError:
            return False
        for name in names:
            if not name.startswith((chapterpack.MOD_PREFIX, "HoDEditor")) or name.endswith(".old"):
                continue
            d = os.path.join(market, name)
            if any(self._file(os.path.join(d, f), level_uses, "t") for f in ("mod.json", "editor_project.json")) or \
                    self._file(os.path.join(d, levelscript.FILE), names_it, "t"):
                return True
        return False

    def saves(self, folders):
        """Whether a save in one of [(name, folder)] holds a boot."""
        return any(self._file(p, save_uses, "b") for _n, d in folders or ()
                   for p in glob.glob(os.path.join(glob.escape(d), "savedata.dat")))
