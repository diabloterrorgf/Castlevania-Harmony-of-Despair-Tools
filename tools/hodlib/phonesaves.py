"""The save zip of OpenHoD's Android app: "Export saves" there, "Import a save" here, and the other way round.

Its form (recompfork/android/java/.../SaveZip.java):
  openhod_saves.txt                       (since the app of 1.0.0) every file has the time it was saved at; without it, the time of the export
  OpenHoD/<XUID>/58410A7A/00000001/<save>/savedata.dat
  OpenHoD/hodmods/                        what is kept beside the saves, as in the content folder of a PC: <uuid32>-SAVES, _profiles, ...
  OpenHoD/0000000000000000/58410A7A/      installed levels, music packs, the mods' packages and DLC, with Headers/

The folder is called harmonyrecomp in zips of apps before 1.0.0; the zip may have everything in one top folder, and the game's assets beside it
(HoD Tools' own zip for a phone). So OpenHoD/ is a content folder like a PC's: unpack() puts what belongs to the saves into a temporary one, and
the usual import and export work on that (saveremap, modstores). What is only named and not brought in: levels, music packs, mods, DLC (rest()).
"""
import datetime
import json
import os
import re
import time
import zipfile

from . import buildtarget, chapterpack, modpackage, modstores, musicpack, officialdlc, saveremap, ziputil

TOP, OLD_TOP, ASSETS = buildtarget.FOLDER, "harmonyrecomp", "assets"
TIMES = "openhod_saves.txt"
TIMES_TEXT = b"The saves of OpenHoD for Android. Each file has the time it was saved at.\n"
SHARED = "0" * 16
PHONE_XUID = "B13EBABEBABEBABE"   # (the app's game plays with this one alone, as OpenHoD on a PC does without another profile)
MOST_FILES, MOST_FILE, MOST_ALL = 300000, 16 << 20, 256 << 20   # (entries in the zip; of one file, and of all, that belong to the saves)
SAVE_RE = re.compile(r"((?!0{16})[0-9A-Fa-f]{16})/58410A7A/00000001/[^/]+/savedata\.dat\Z")
PLAYER_RE = re.compile(r"((?!0{16})[0-9A-Fa-f]{16})/58410A7A/00000001/")
PACKAGE_RE = re.compile(SHARED + r"/58410A7A/00000002/([^/]+)/(.+)\Z")
LEFT_OUT = ("store.lock", modstores.BACKUPS + "/")   # (in hodmods)
PER_PLAYER = (modstores.PROFILES, "_chapters", "_characters", "_save_ext")   # (folders in hodmods with one for each player)


def inside(name):
    """An entry's name below OpenHoD/ ("" for one that lies elsewhere), as the app reads it (SaveZip.inside)."""
    parts = name.replace("\\", "/").split("/")
    for i in range(len(parts) - 1):
        if parts[i] == ASSETS:
            return ""
        if parts[i] == OLD_TOP or parts[i] == TOP and parts[i + 1] not in (ASSETS, OLD_TOP):
            rest = parts[i + 1:]
            return "" if any(p in ("", ".", "..") or ":" in p or "\0" in p for p in rest) or rest[0] == "cache" else "/".join(rest)
    return ""


def _open(src):
    return ziputil.SafeZip(src, max_entries=MOST_FILES)


def is_one(src):
    """Whether src is such a zip with a save or mods' own saves in it. Never raises."""
    try:
        if not zipfile.is_zipfile(src):
            return False
        with _open(src) as z:
            names = z.namelist()
            return saveremap.BUNDLE_SAVE not in names and any(SAVE_RE.match(n) or n.startswith(modstores.FOLDER + "/") for n in map(inside, names))
    except (OSError, ValueError, zipfile.BadZipFile):
        return False


def _time(info):
    try:
        return time.mktime(datetime.datetime(*info.date_time).timetuple())
    except (ValueError, OverflowError):
        return 0


def unpack(src, folder):
    """What belongs to the saves, into `folder` as a content folder. -> whether its files' times are the times they were saved at.
    Raises saveremap.RemapError."""
    try:
        with _open(src) as z:
            total = 0
            names = z.namelist()
            times = TIMES in names or any(n.replace("\\", "/").endswith(ASSETS + "/default.xex") for n in names)
            for info in z.infolist():
                n = inside(info.filename)
                if info.is_dir() or not (PLAYER_RE.match(n) or n.startswith(modstores.FOLDER + "/")) or n.split("/", 1)[1].startswith(LEFT_OUT):
                    continue
                total += info.file_size
                if info.file_size > MOST_FILE or total > MOST_ALL:
                    raise saveremap.RemapError("%s in the zip is too large for a save" % n)
                data, p = z.read(info), os.path.join(folder, *n.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(data)
                t = _time(info)
                if t > 0:
                    os.utime(p, (t, t))
            return times
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        if isinstance(e, saveremap.RemapError):
            raise
        raise saveremap.RemapError("the zip can't be read (%s): export the saves on the phone again, or copy the zip again" % e) from None


def saves(root):
    """The players' saves in an unpacked one, the newest first: [{"xuid", "path", "time"}]."""
    out = []
    for x in os.listdir(root) if os.path.isdir(root) else []:
        top = os.path.join(root, x, "58410A7A", "00000001")
        for d in os.listdir(top) if os.path.isdir(top) else []:
            p = os.path.join(top, d, saveremap.BUNDLE_SAVE)
            if os.path.isfile(p):
                out.append({"xuid": x.upper(), "path": p, "time": os.path.getmtime(p)})
    newest = {}
    for s in sorted(out, key=lambda s: s["time"]):   # (a player has one save folder: the game knows no other name)
        newest[s["xuid"]] = s
    return sorted(newest.values(), key=lambda s: (-s["time"], s["xuid"]))


def _title(z, info):
    try:
        if info is None or info.file_size > 4 << 20:
            return ""
        t = json.loads(z.read(info).decode("utf-8"))["title"]
        return " ".join(t.split())[:60] if isinstance(t, str) else ""
    except (OSError, ValueError, KeyError, TypeError, RecursionError, zipfile.BadZipFile):
        return ""


def rest(src):
    """What the zip holds beside the saves, which the import only names: {"chapters": [title], "music": [...], "mods": [...], "dlc": [...], "game": bool}."""
    out = {"chapters": [], "music": [], "mods": [], "dlc": [], "game": False}
    with _open(src) as z:
        found = {}
        for info in z.infolist():
            m = PACKAGE_RE.match(inside(info.filename))
            if m:
                found.setdefault(m[1], {})[m[2]] = info
            elif info.filename.replace("\\", "/").endswith(ASSETS + "/default.xex"):
                out["game"] = True
        for name, files in sorted(found.items()):
            if not any(re.match(r"000info/package\d+\.dat\Z", f) for f in files):
                continue
            title = _title(z, files.get("mod.json") or files.get("editor_project.json")) or name
            if name.startswith((chapterpack.MOD_PREFIX, "HoDEditor_")):
                out["chapters"].append(title)
            elif name.startswith(musicpack.PREFIX):
                out["music"].append(title)
            elif modpackage.FOLDER_RE.match(name):
                out["mods"].append(title)
            elif not name.startswith("HoDTitles_"):
                n = next((int(m[1]) for m in (re.match(r"000info/package(\d+)\.dat\Z", f) for f in files) if m), 0)
                d = getattr(officialdlc, "BY_NUMBER", {}).get(n)
                out["dlc"].append(d.title if d else name)
    return out


def _for_the_phone(path, rel, xuid):
    """A file's bytes in the zip: chapters.json names its player, the others don't."""
    with open(path, "rb") as f:
        b = f.read()
    if rel.startswith("_chapters/") and xuid.upper() != PHONE_XUID:
        try:
            d = json.loads(b.decode("utf-8"))
            if isinstance(d, dict) and "xuid" in d:
                b = json.dumps(dict(d, xuid=PHONE_XUID), indent=1).encode("utf-8") + b"\n"
        except (ValueError, RecursionError):   # (damaged: as it is)
            pass
    return b


def export(root, save_path, xuid, dest):
    """This PC's save for the app: the player's save folder and what is kept beside it, in the app's own form and under the number the phone's
    game plays with, each file with its own time. No levels, mods or DLC: the app adds those by themselves. -> {"path", "files"}."""
    files, mods, me = [], modstores.base(root), xuid.upper()
    title = os.path.dirname(os.path.dirname(os.path.dirname(save_path)))      # (<XUID>/58410A7A)
    for part in ("00000001", "Headers/00000001"):
        top = os.path.join(title, *part.split("/"))
        for d, dirs, names in os.walk(top):
            dirs.sort()
            files += [(os.path.join(d, n), "%s/58410A7A/%s/%s" % (PHONE_XUID, part, os.path.relpath(os.path.join(d, n), top).replace(os.sep, "/")), "") for n in sorted(names)]
    for d, dirs, names in os.walk(mods) if os.path.isdir(mods) else ():
        dirs.sort()
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(d, n), mods).replace(os.sep, "/")
            parts = rel.split("/")
            if len(parts) > 2 and parts[1].upper() == me and (modstores.SAVES_RE.match(parts[0]) or parts[0] in PER_PLAYER):
                files.append((os.path.join(d, n), "/".join([modstores.FOLDER, parts[0], PHONE_XUID] + parts[2:]), rel))
            elif len(parts) == 2 and modstores.SAVES_RE.match(parts[0]) and n == modstores.OWNER and any(x.upper() == me for x in os.listdir(d)):
                files.append((os.path.join(d, n), "%s/%s" % (modstores.FOLDER, rel), rel))
    tmp = dest + ".part"
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            z.writestr(TIMES, TIMES_TEXT)
            for p, n, rel in files:
                info = zipfile.ZipInfo.from_file(p, "%s/%s" % (TOP, n), strict_timestamps=False)
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, _for_the_phone(p, rel, xuid))
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return {"path": dest, "files": len(files)}
