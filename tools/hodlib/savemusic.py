"""The music the game's save remembers for each chapter, put right when a chapter's music changes.

The save (savedata.dat, 15,104 bytes) keeps three music keys per chapter (u32 at 13520 + 12*ch + 4*slot; slot 0 the
stage music, 1 the boss music, 2 the extra one) and a flag byte each (13913 + 3*ch + slot). A key is the game's hash of
a cue name (FNV-1 32 bit, sub_825BFF28; 0 for no cue). The first time the game sees a chapter it writes the stage's
own music there (sub_823F27A8 -> sub_82592760, flag 1), and from then on the stage starts with the saved key
(sub_82593438) for as long as a track of that name is in the game. So after a level's music changes, the chapter
keeps playing the old music whenever the old track still exists somewhere (a shipped track such as BGM_1_1, a music
pack's, another level's): a new package number doesn't help, another chapter number does.

refresh() clears, for the chapters an install put in, every saved key that isn't the music the chapter has now (key 0
and flag 0: the game takes the stage's own music again and saves that). That includes a pick from the game's music
menu, which can't be told from a key left by earlier music (a save stuck before this fix included).

An OpenHoD save (the stock block plus its extension area, saveconvert.py) keeps a mod chapter's keys in the area by the
chapter's UUID (CHUU: read first, unchecked against the stage), and the stock block's records under the numbers of its
OHMT list; both are put right the same way, nothing else of the area changes."""
import glob
import json
import os
import shutil
import struct
import time
import uuid

from . import identity, saveconvert, saveio
from .stage import StageDef

SAVE_SIZE = 15104
KEYS = 13520      # + 12*ch + 4*slot: u32 cue key
FLAGS = 13913     # + 3*ch + slot: u8, set once the key is written
MAX_CHAPTER = 32  # (the save's arrays hold 32 chapters)
TITLE_ID = "58410A7A"


def cue_key(cue):
    """The game's key of a cue name (sub_825992C0 / sub_825BFF28): FNV-1, 0 for an empty name."""
    if not cue:
        return 0
    h = 0x811C9DC5
    for b in cue.encode("ascii", "replace"):
        h = ((h * 0x01000193) & 0xFFFFFFFF) ^ b
    return h


def chapter_music(content_dir):
    """{chapter: (stage cue, boss cue, extra cue)} of the stages installed in a DLC folder (the first of a chapter)."""
    out = {}
    for d in sorted(glob.glob(os.path.join(glob.escape(content_dir), "*", "data", "stage", "stage[0-9]*_def.dat"))):
        folder = os.path.dirname(os.path.dirname(os.path.dirname(d)))
        name = os.path.basename(folder)
        if name.endswith(".old") or name.startswith("hodmod_") or \
                os.path.basename(d) != "stage%s_def.dat" % name.rpartition("_")[2]:   # (a package's own def file only)
            continue
        try:
            with open(d, "rb") as f:
                defs = StageDef.parse_all(f.read())
        except (OSError, ValueError, struct.error):
            continue
        for sd in defs:
            out.setdefault(sd.chapter, (sd.bgm or "", sd.bgm_boss or "", sd.bgm_extra or ""))
    return out


def chapter_uuids(content_dir):
    """{chapter: uuid} of the levels installed in a DLC folder (the Mod Loader's mod.json, else the editor's project)."""
    out = {}
    for d in sorted(glob.glob(os.path.join(glob.escape(content_dir), "*", "data", "stage", "stage[0-9]*_def.dat"))):
        folder = os.path.dirname(os.path.dirname(os.path.dirname(d)))
        name = os.path.basename(folder)
        if name.endswith(".old") or name.startswith("hodmod_") or os.path.basename(d) != "stage%s_def.dat" % name.rpartition("_")[2]:
            continue
        try:
            with open(d, "rb") as f:
                defs = StageDef.parse_all(f.read())
            note = next((p for p in (os.path.join(folder, n) for n in ("mod.json", "editor_project.json"))
                         if os.path.isfile(p)), None)
            if not note:
                continue
            with open(note, encoding="utf-8") as f:
                u = json.load(f).get("uuid")
        except (OSError, ValueError, AttributeError, struct.error, RecursionError):
            continue
        if identity.is_uuid(u):
            for sd in defs:
                out.setdefault(sd.chapter, identity.parse(u))
    return out


def _refresh_openhod(data, chapters, after, uuids):
    """refresh()'s change to an OpenHoD save's bytes, or None when nothing changes. ConvertError: its area can't be
    read (then the file is left alone)."""
    out = bytearray(data)
    chunks = saveconvert.split_save(bytes(data))[1]
    numbers, chuu, at = None, [], saveconvert.STOCK_SIZE + 12
    for tag, version, _flags, d in chunks:
        at += 12
        if tag == saveconvert.OHMT:
            numbers = {u: n for k, n, u in saveconvert.decode_ohmt(d)["numbers"] if k == saveconvert.KIND_CHAPTER}
        elif tag == saveconvert.CHUU:
            if version != 1:
                raise saveconvert.ConvertError("CHUU version %d" % version)
            for k, e in enumerate(saveconvert.decode_chuu(d)):
                chuu.append((e, at + k * saveconvert.ENTRY_SIZE))
        at += len(d)
    for ch in dict.fromkeys(chapters):
        if not isinstance(ch, int) or ch not in after:
            continue
        u = uuids.get(ch) and str(uuids[ch])
        for e, p in chuu:
            if e["uuid"] != u:
                continue
            for s in range(3):
                if (e["bgm"][s] or e["bgm_flags"][s]) and e["bgm"][s] != cue_key(after[ch][s]):
                    struct.pack_into(">I", out, p + 32 + 4 * s, 0)
                    out[p + 44 + s] = 0
        # (the stock block is in the numbers of OHMT, which may not be today's; without it, today's is all there is)
        n = numbers.get(u) if numbers is not None and u and ch >= saveconvert.FIRST_MOD else ch
        if n is not None and 1 <= n <= MAX_CHAPTER:
            for s in stale_slots(out, n, after[ch]):
                struct.pack_into(">I", out, KEYS + 12 * n + 4 * s, 0)
                out[FLAGS + 3 * n + s] = 0
    return out if out != data else None


def save_files(content_dir):
    """Every save of the game whose DLC folder is `content_dir` (<root>/<profile>/58410A7A/00000001/<name>/savedata.dat)."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(content_dir))))
    return sorted(p for p in glob.glob(os.path.join(glob.escape(root), "*", TITLE_ID, "00000001", "*", "savedata.dat"))
                  if os.path.isfile(p))


def stale_slots(data, chapter, new):
    """The slots (0-2) of `chapter` whose saved key must go: `new` is the chapter's (stage, boss, extra) cues after the
    install."""
    out = []
    for s in range(3):
        key = struct.unpack_from(">I", data, KEYS + 12 * chapter + 4 * s)[0]
        flag = data[FLAGS + 3 * chapter + s]
        if not key and not flag:
            continue   # (nothing saved: the game takes the stage's own music)
        if key == cue_key(new[s]):
            continue   # (already the chapter's music)
        out.append(s)
    return out


BACKUPS_KEPT = 20   # (the newest save backups stay; each is a whole save file)


def _trim_backups(backup_dir, keep=BACKUPS_KEPT):
    """Keep the `keep` newest of the backups refresh() makes (savedata_*_music.dat). The other savedata_*.dat files there
    are Clear Save Data's, which are never pruned (savebackups.py)."""
    try:
        files = sorted((os.path.join(backup_dir, f) for f in os.listdir(backup_dir)
                        if f.startswith("savedata_") and f.endswith("_music.dat")),
                       key=lambda p: (os.path.getmtime(p), p), reverse=True)
    except OSError:
        return
    for p in files[keep:]:
        try:
            os.remove(p)
        except OSError:
            pass


def refresh(content_dir, chapters, backup_dir=None, saves=None):
    """After an install: clear the saved music of `chapters` wherever it isn't the chapter's music now. Returns the
    saves changed. OSError when a save can't be written (the install itself stands: say so)."""
    after, uuids = chapter_music(content_dir), None
    changed = []
    for path in save_files(content_dir) if saves is None else saves:
        try:
            with open(path, "rb") as f:
                data = bytearray(f.read())
        except OSError:
            continue
        hit = False
        if len(data) != SAVE_SIZE:
            uuids = chapter_uuids(content_dir) if uuids is None else uuids
            try:
                new = _refresh_openhod(data, chapters, after, uuids) if len(data) > SAVE_SIZE else None
            except (saveconvert.ConvertError, struct.error):   # (not an OpenHoD save this tool can read: left alone)
                new = None
            if new is None:
                continue
            data, hit = new, True
        for ch in dict.fromkeys(chapters) if len(data) == SAVE_SIZE else ():
            if not (isinstance(ch, int) and 1 <= ch <= MAX_CHAPTER) or ch not in after:
                continue
            for s in stale_slots(data, ch, after[ch]):
                struct.pack_into(">I", data, KEYS + 12 * ch + 4 * s, 0)
                data[FLAGS + 3 * ch + s] = 0
                hit = True
        if not hit:
            continue
        if backup_dir:
            os.makedirs(backup_dir, exist_ok=True)
            shutil.copyfile(path, os.path.join(backup_dir, "savedata_%s_%s_music.dat" % (time.strftime("%Y%m%d-%H%M%S"),
                                                                                    uuid.uuid4().hex[:6])))
            _trim_backups(backup_dir)
        tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
        try:
            with open(tmp, "wb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())   # (on the disk before it takes the save's place: a power cut)
            saveio.replace(tmp, path)   # (a sync client may hold the save for a moment)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        changed.append(path)
    return changed


def refresh_note(content_dir, chapters, warnings, backup_dir=None):
    """refresh(), a failure added to `warnings` (the install is in either way)."""
    try:
        return refresh(content_dir, chapters, backup_dir)
    except OSError as e:
        warnings.append("installed, but the game's save could not be told about the new music (%s): if the chapter "
                        "still plays its old music, use the mod loader's Clear chapter save data on it" % (e.strerror or e))
        return []
