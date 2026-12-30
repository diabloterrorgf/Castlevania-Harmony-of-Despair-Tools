"""ffmpeg (decodes MP3, OGG, FLAC, M4A, WMA, ... for music imports, and makes XMA previews): found, or fetched for the
player.

The tools never ship ffmpeg. The Music tab can:
  - find it: a path the player set (ffmpeg.json), the tools' own copy (tools/ffmpeg), the checkout's toolchain, an
    ffmpeg.exe beside the tools, or one on PATH;
  - get it, when the player asks: download the gyan.dev "essentials" build of a fixed ffmpeg release from its GitHub
    release (github.com/GyanD/codexffmpeg, ~115 MB zip; its size and SHA-256 are checked), and unpack only ffmpeg.exe
    and its license into the tools' own folder. Nothing is installed into Windows.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request
import zipfile

from . import library, saveio, ziputil

VERSION = "9.0.2"
FILE = "ffmpeg-%s-essentials_build.zip" % VERSION
URL = "https://github.com/GyanD/codexffmpeg/releases/download/%s/%s" % (VERSION, FILE)
PAGE = "https://www.gyan.dev/ffmpeg/builds/"
SIZE = 114768076
SHA256 = "60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba"   # (GitHub's digest of that release file)
MAX_EXE = 256 << 20   # (ffmpeg.exe of that build: about 100 MB)
HOME = os.path.join(library.ROOT, "tools", "ffmpeg")      # the tools' own copy (ffmpeg.exe and its license only)
SETTINGS = os.path.join(library.ROOT, "projects", "music", "ffmpeg.json")
OTHERS = [os.path.join(library.ROOT, "toolchain", "ffmpeg", "bin", "ffmpeg.exe"), os.path.join(library.ROOT, "ffmpeg.exe")]


class FfmpegError(ValueError):
    pass


def _exe_in(path):
    """ffmpeg.exe when `path` is that file, or a folder holding it (or its bin folder)."""
    if not path:
        return None
    path = os.path.abspath(str(path).strip().strip('"'))
    for cand in (path, os.path.join(path, "ffmpeg.exe"), os.path.join(path, "bin", "ffmpeg.exe")):
        if os.path.isfile(cand) and os.path.basename(cand).lower() == "ffmpeg.exe":
            return cand
    return None


def _setting():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return str(json.load(f).get("path") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def find():
    """{"found", "path", "how", "set"}: ffmpeg from the player's setting, the tools' own copy, the toolchain, beside
    the tools, or PATH."""
    set_path = _setting()
    cands = [("set", set_path), ("tools", HOME)] + [("beside", p) for p in OTHERS] + [("path", shutil.which("ffmpeg"))]
    for how, p in cands:
        exe = _exe_in(p)
        if exe:
            return {"found": True, "path": exe, "how": how, "set": set_path}
    return {"found": False, "path": "", "how": "", "set": set_path}


def path():
    """ffmpeg.exe's path, or None."""
    return find()["path"] or None


# What ffmpeg may take a file somebody else made for. It looks at the content, not the name: a DASH, HLS or concat list
# named .mp3 would make it open the files (and network shares) the list names, whatever -protocol_whitelist says.
SOUND_FORMATS = ("aac,ac3,adx,aiff,amr,ape,asf,au,avi,caf,eac3,dts,flac,flv,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,mp3,mpeg,"
                 "mpegts,ogg,oma,tta,voc,w64,wav,wv,xma,xwma")


def input_args(path, formats=SOUND_FORMATS):
    """The arguments that name an input file: only that file, only as one of `formats`."""
    return ["-protocol_whitelist", "file", "-format_whitelist", formats, "-i", "file:" + path]


def set_path(p):
    """The player's own ffmpeg: ffmpeg.exe or its folder ("" forgets it)."""
    p = str(p or "").strip().strip('"')
    if p and not _exe_in(p):
        raise FfmpegError("no ffmpeg.exe there: choose ffmpeg.exe itself, or the folder (or its bin folder) holding it")
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    saveio.write_whole(SETTINGS, json.dumps({"path": p}).encode("utf-8"))
    return find()


# ---------------------------------------------------------------- getting it (only when the player asks)
_JOB = {"state": "idle", "step": "", "done": 0, "total": SIZE, "error": ""}
_LOCK = threading.Lock()


def job():
    with _LOCK:
        return dict(_JOB)


def _set(**kw):
    with _LOCK:
        _JOB.update(kw)


def plan():
    """What getting ffmpeg will do, for the page's question before anything is downloaded."""
    return {"url": URL, "page": PAGE, "size": SIZE, "sha256": SHA256, "file": FILE, "version": VERSION, "to": HOME,
            "steps": ["download %s (%.0f MB) from github.com (gyan.dev's ffmpeg builds)" % (FILE, SIZE / 1e6),
                      "check its size and SHA-256",
                      "unpack only ffmpeg.exe and its license into %s; nothing is installed into Windows" % HOME,
                      "delete the downloaded zip"]}


def start(agreed):
    """Download and unpack ffmpeg in the background (the page polls job()). `agreed`: the page asked the player."""
    if not agreed:
        raise FfmpegError("getting ffmpeg downloads from GitHub: the page has to ask first")
    with _LOCK:
        if _JOB["state"] == "running":
            return dict(_JOB)
        _JOB.update(state="running", step="starting", done=0, total=SIZE, error="")
    threading.Thread(target=_run, daemon=True).start()
    return job()


def _version_of(exe):
    """ffmpeg's first version line, or "" when it does not run."""
    try:
        r = subprocess.run([exe, "-hide_banner", "-version"], capture_output=True, text=True, errors="replace",
                           timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return ""
    line = (r.stdout or "").splitlines()[:1]
    return line[0] if r.returncode == 0 and line and line[0].startswith("ffmpeg version") else ""


def _download(dest):
    h = hashlib.sha256()
    req = urllib.request.Request(URL, headers={"User-Agent": "HoD-Editor-Tools"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
        done = 0
        while True:
            b = resp.read(1 << 20)
            if not b:
                break
            done += len(b)
            if done > SIZE:
                raise FfmpegError("the download is larger than that ffmpeg release: stopped")
            f.write(b)
            h.update(b)
            _set(done=done)
    if done != SIZE or h.hexdigest() != SHA256:
        raise FfmpegError("the download is not the ffmpeg %s build that was checked (its size or SHA-256 differs): "
                          "nothing was unpacked" % VERSION)


def _unpack(zip_path, dest):
    """bin/ffmpeg.exe and LICENSE out of the release zip, into folder `dest`."""
    with zipfile.ZipFile(zip_path) as z:
        names = [i for i in z.infolist() if not i.is_dir()]
        exe = [i for i in names if i.filename.replace("\\", "/").lower().endswith("/bin/ffmpeg.exe")]
        lic = [i for i in names if i.filename.replace("\\", "/").lower().rsplit("/", 1)[-1] == "license"]
        if len(exe) != 1:
            raise FfmpegError("ffmpeg.exe is not in the downloaded zip where it should be")
        os.makedirs(dest, exist_ok=True)
        for info, name in [(exe[0], "ffmpeg.exe")] + ([(lic[0], "LICENSE.txt")] if lic else []):
            data = ziputil.bounded_read(z, info, MAX_EXE)
            with open(os.path.join(dest, name), "wb") as f:
                f.write(data)


def _run():
    work = os.path.join(library.ROOT, "work")
    tmp = None
    try:
        tmp = tempfile.mkdtemp(prefix="ffmpeg_", dir=work if os.path.isdir(work) else None)
        z = os.path.join(tmp, FILE)
        _set(step="downloading from GitHub")
        _download(z)
        _set(step="unpacking ffmpeg.exe")
        new, old = HOME + ".new", HOME + ".old"
        for d in (new, old):
            if os.path.isdir(d):
                shutil.rmtree(d)
        _unpack(z, new)
        if not _version_of(os.path.join(new, "ffmpeg.exe")):
            raise FfmpegError("the unpacked ffmpeg.exe does not run")
        _set(step="putting ffmpeg in place")
        if os.path.isdir(HOME):   # (aside first: a locked file fails here cleanly, and the old copy stays whole)
            try:
                os.replace(HOME, old)
            except OSError:
                shutil.rmtree(new, ignore_errors=True)
                raise FfmpegError("the tools' ffmpeg is in use (wait for imports to finish), so it was not replaced")
        try:
            os.replace(new, HOME)
        except OSError:
            if os.path.isdir(old) and not os.path.exists(HOME):
                os.replace(old, HOME)   # (the old copy back: never no ffmpeg at all)
            raise
        shutil.rmtree(old, ignore_errors=True)
        _set(state="done", step="ffmpeg %s is ready" % VERSION, done=SIZE)
        try:   # (tracks and packs made without ffmpeg get their previews now)
            from . import musicpack
            musicpack.build_missing_previews()
        except Exception:  # noqa: BLE001  (a preview that fails stays missing; ffmpeg itself is in place)
            pass
    except Exception as e:  # noqa: BLE001  (the page shows why)
        _set(state="error", error=str(e) or type(e).__name__)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(HOME + ".new", ignore_errors=True)
