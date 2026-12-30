"""Discover every stage available to the editor: the six base chapters and each installed stage DLC."""
import glob
import json
import os
import struct

from dataclasses import dataclass

from . import gamepaths, officialdlc, pkgnum
from .stage import StageDef

ROOT = gamepaths.ROOT
PATHS = gamepaths.detect()   # (dev checkout, tools placed next to the game's exe, or HarmonyRecomp's defaults)
GAME_DATA = PATHS["game_data"] or os.path.join(ROOT, "game", "game-data")
CONTENT_ROOT = PATHS["content_root"] or os.path.join(ROOT, "game", "content")
CONTENT = os.path.join(CONTENT_ROOT, "0000000000000000", "58410A7A", "00000002")
IMAGE = os.path.join(ROOT, "work", "re", "default_image.bin")
BASE_DEFS_ADDR = 0x821040F8      # six built-in 0x98-byte stage defs in the TU2 image
IMAGE_BASE = 0x82000000


@dataclass
class StageSource:
    key: str          # stage name, unique across packages (stage00_00 ...)
    package: int      # 0 = base game
    content_id: str   # content folder name, "" for base
    root: str         # folder that contains data/
    sdef: StageDef

    def path(self, *parts):
        return os.path.join(self.root, "data", *parts)

    @property
    def arc_fg(self):
        return self.path("arc", self.key + "_fg.arc")

    @property
    def arc_bg(self):
        return self.path("arc", self.key + "_bg.arc")

    @property
    def hit(self):
        return self.path("stage", self.key + "_hit.hit2")

    @property
    def set_normal(self):
        return self.path("stage", self.key + "_set.dat")

    @property
    def set_hard(self):
        return self.path("stage", self.key + "_set_hard.dat")

    @property
    def far(self):
        return self.path("stage", self.key + "_far.dds")

    @property
    def minimap(self):
        return self.path("stage", self.sdef.map + ".dds")


# The six built-in chapters' defs (they live in default.xex, not in a data file): stage, map, chapter, text id,
# four layout values, stage and boss music. Read from the dumped TU2 guest image when there is one.
BASE_DEFS = [
    ("stage00_00", "map00_00", 1, 0xC0069, 406, 97, 0, 0, "BGM_1_1", "BGM_1_B1", ""),
    ("stage00_01", "map00_01", 2, 0xC006A, 274, 197, 0, 0, "BGM_1_2", "BGM_1_B1", ""),
    ("stage00_02", "map00_02", 3, 0xC006B, 239, 251, 0, 0, "BGM_1_3", "BGM_1_B2", ""),
    ("stage00_05", "map00_05", 4, 0xC006E, 416, 130, 1, 0, "BGM_2_3", "BGM_2_B2", ""),
    ("stage00_07", "map00_07", 5, 0xC0070, 273, 127, 1, 0, "BGM_3_2", "BGM_3_B1", ""),
    ("stage00_08", "map00_08", 6, 0xC0071, 57, 116, 2, 0, "BGM_3_3", "BGM_3_B2", "BGM_3_B3"),
]


def base_defs():
    """The six built-in chapter defs (from the dumped guest image when present, else the table above)."""
    if not os.path.exists(IMAGE):
        return [StageDef(*d) for d in BASE_DEFS]
    with open(IMAGE, "rb") as f:
        f.seek(BASE_DEFS_ADDR - IMAGE_BASE)
        return StageDef.parse_all(f.read(StageDef.SIZE * 6))


def package_number(folder):
    return pkgnum.of_folder(folder)


def official_folders():
    """Installed official DLC content folders (never editor levels or mod-loader installs): the only DLC the
    editor takes assets from. A DLC that is there twice, under two names, counts once, as in the game."""
    spare = officialdlc.spares(CONTENT)
    return [f for f in sorted(glob.glob(os.path.join(glob.escape(CONTENT), "*")))
            if os.path.isdir(f) and os.path.basename(f) not in spare and gamepaths.is_official(os.path.basename(f)) and package_number(f) is not None]


def loader_chapters():
    """Chapters installed by the mod loader: [{package, stage, chapter, title, editor_id}] (they take chapter slots)."""
    out = []
    for f in sorted(glob.glob(os.path.join(glob.escape(CONTENT), "HoDMod_*"))):
        pkg = package_number(f)
        d = os.path.join(f, "data", "stage", "stage%02d_def.dat" % pkg) if pkg is not None else ""
        if f.endswith(".old") or not os.path.exists(d):
            continue
        try:
            info = json.load(open(os.path.join(f, "mod.json"), encoding="utf-8"))
            title, editor_id, u = info.get("title"), info.get("editor_id") or "", info.get("uuid") or ""
        except (OSError, ValueError, AttributeError):
            title, editor_id, u = None, "", ""
        try:
            defs = StageDef.parse_all(open(d, "rb").read())
        except (OSError, ValueError, struct.error):   # (a damaged install: the loader shows it as such)
            continue
        for sd in defs:
            out.append({"package": pkg, "stage": sd.stage, "chapter": sd.chapter, "title": title or os.path.basename(f),
                        "editor_id": editor_id, "uuid": u})
    return out


def stages():
    """The base game's and official DLC's stages (the editor's sources)."""
    out = [StageSource(d.stage, 0, "", GAME_DATA, d) for d in base_defs()]
    for folder in official_folders():
        cid = os.path.basename(folder)
        pkg = package_number(folder)
        def_path = os.path.join(folder, "data", "stage", "stage%02d_def.dat" % pkg)
        if not os.path.exists(def_path):
            continue
        for d in StageDef.parse_all(open(def_path, "rb").read()):
            out.append(StageSource(d.stage, pkg, cid, folder, d))
    return out


def package_drive_folders():
    """package number -> content folder, for resolving assets that live in a specific package."""
    out = {}
    for folder in glob.glob(os.path.join(glob.escape(CONTENT), "*")):
        pkg = package_number(folder) if not folder.endswith(".old") else None   # (backups of an install swap)
        if pkg is not None:
            out[pkg] = folder
    return out


