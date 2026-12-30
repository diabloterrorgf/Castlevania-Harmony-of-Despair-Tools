"""The zip OpenHoD's Android app takes (FilesActivity.java, "Choose a zip"): the player's own extracted game as assets/
(the folder with default.xex) and, if wanted, their saves as OpenHoD/ (without the cache). For the player's own use:
it holds the files of their own game copy. Used by the Mod Loader (Settings) and tools/recompfork/android_app.py zip."""
import os
import zipfile

from .buildtarget import FOLDER


def find_assets(folder):
    """folder itself when it holds default.xex, else its assets folder when that does; else None."""
    for d in (folder, os.path.join(folder, "assets")):
        if d and os.path.isfile(os.path.join(d, "default.xex")):
            return os.path.abspath(d)
    return None


def _raise(error):
    raise error   # (a folder that can't be read: no zip with files missing)


def make(assets, out, saves=None, progress=None):
    """Writes OUT (through OUT.part, removed on failure). progress(count) every 200 files. Gives {path, files, mb, zip_mb}."""
    found = find_assets(assets)
    if not found:
        raise ValueError("no default.xex in %s or its assets folder" % assets)
    parts = [(found, "assets")]
    if saves:
        if not os.path.isdir(saves):
            raise ValueError("no save folder %s" % saves)
        parts.append((os.path.abspath(saves), FOLDER))
    out = os.path.abspath(out)
    part = out + ".part"
    for top, _ in parts:
        if os.path.normcase(out).startswith(os.path.normcase(os.path.join(top, ""))):
            raise ValueError("put the zip outside %s" % top)
    count = size = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=1, strict_timestamps=False) as z:
            for top, name in parts:
                for folder, dirs, files in os.walk(top, onerror=_raise):
                    dirs.sort()
                    rel = os.path.relpath(folder, top).replace(os.sep, "/")
                    inside = name if rel == "." else name + "/" + rel
                    if inside == FOLDER + "/cache" or inside.startswith(FOLDER + "/cache/"):
                        dirs[:] = []
                        continue
                    for f in sorted(files):
                        path = os.path.join(folder, f)
                        z.write(path, inside + "/" + f)
                        count += 1
                        size += os.path.getsize(path)
                        if progress and count % 200 == 0:
                            progress(count)
        os.replace(part, out)
    except BaseException:
        if os.path.exists(part):
            os.remove(part)   # (no half zip left behind)
        raise
    return {"path": out, "files": count, "mb": size >> 20, "zip_mb": os.path.getsize(out) >> 20}
