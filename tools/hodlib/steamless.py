"""Steamless (atom0s's open-source SteamStub remover, github.com/atom0s/Steamless): fetched for the player when they
agree, and run on a COPY of a game's program, so the tools can read what they need from the game's own code (the
Inti Creates games' file keys, hodlib/inti.find_keys).

The tools never ship Steamless or an unpacked program. When the player agrees (the Mod Loader asks first, saying
what will happen), get() downloads the fixed Steamless release zip from its GitHub release page (its size and SHA-256
are checked) and unpacks only its command-line program and the unpackers it needs into the tools' own folder
(tools/steamless). unpack(exe) copies the program into a fresh folder under the tools' work folder, runs Steamless on
the copy there (never in the game's install) and returns the unpacked copy's path; the caller deletes that folder when
it has read what it needs. Nothing is installed into Windows.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request
import zipfile

from . import library, ziputil

VERSION = "3.1.0.5"
FILE = "Steamless.v%s.-.by.atom0s.zip" % VERSION
URL = "https://github.com/atom0s/Steamless/releases/download/v%s/%s" % (VERSION, FILE)
PAGE = "https://github.com/atom0s/Steamless/releases"
SIZE = 610646
SHA256 = "e3e2d22e098ff3fb359b2876aa2bed9596f0501e6ff588cbffae90a76d2dc4f5"   # (the release file, checked 2026-12-05)
HOME = os.path.join(library.ROOT, "tools", "steamless")
CLI = os.path.join(HOME, "Steamless.CLI.exe")
WANT = ("Steamless.CLI.exe", "Steamless.CLI.exe.config", "Plugins/Steamless.API.dll", "Plugins/SharpDisasm.dll",
        "Plugins/Steamless.Unpacker.Variant31.x86.dll", "Plugins/Steamless.Unpacker.Variant31.x64.dll",
        "Plugins/Steamless.Unpacker.Variant30.x86.dll", "Plugins/Steamless.Unpacker.Variant30.x64.dll")
MAX_PART = 4 << 20
MAX_PROGRAM = 256 << 20


class SteamlessError(ValueError):
    pass


def have():
    return all(os.path.isfile(os.path.join(HOME, *w.split("/"))) for w in WANT)


def plan(program=None):
    """What getting and running Steamless will do, for the Mod Loader's question before anything happens."""
    steps = [] if have() else [
        "download %s (%d KB) from github.com (atom0s's Steamless releases: %s)" % (FILE, SIZE // 1024, PAGE),
        "check its size and SHA-256",
        "unpack only Steamless.CLI.exe and its unpacker plug-ins into %s; nothing is installed into Windows" % HOME]
    steps += ["copy the game's program%s into the tools' work folder (the game's install is only read)" % (
        " (%s)" % os.path.basename(program) if program else ""),
              "run Steamless on that copy to remove its Steam wrapper (SteamStub)",
              "read the game's file keys from the unpacked copy, keep them in the tools' folder, and delete both copies"]
    return {"url": URL, "page": PAGE, "size": SIZE, "sha256": SHA256, "file": FILE, "version": VERSION, "to": HOME,
            "have": have(), "steps": steps}


_LOCK = threading.Lock()


def _download(dest):
    h = hashlib.sha256()
    req = urllib.request.Request(URL, headers={"User-Agent": "HoD-Editor-Tools"})
    done = 0
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as f:
        while True:
            b = resp.read(1 << 16)
            if not b:
                break
            done += len(b)
            if done > SIZE:
                raise SteamlessError("the download is larger than that Steamless release: stopped")
            f.write(b)
            h.update(b)
    if done != SIZE or h.hexdigest() != SHA256:
        raise SteamlessError("the download is not the Steamless %s release that was checked (its size or SHA-256 "
                             "differs): nothing was unpacked" % VERSION)


def get():
    """Download and unpack Steamless into the tools' folder (the caller has asked the player)."""
    with _LOCK:
        if have():
            return HOME
        work = os.path.join(library.ROOT, "work")
        tmp = tempfile.mkdtemp(prefix="steamless_", dir=work if os.path.isdir(work) else None)
        try:
            z = os.path.join(tmp, "steamless.zip")
            _download(z)
            new = HOME + ".new"
            shutil.rmtree(new, ignore_errors=True)
            with zipfile.ZipFile(z) as zf:
                byname = {i.filename.replace("\\", "/"): i for i in zf.infolist() if not i.is_dir()}
                for w in WANT:
                    if w not in byname:
                        raise SteamlessError("%s is not in the Steamless zip where it should be" % w)
                    d = os.path.join(new, *w.split("/"))
                    os.makedirs(os.path.dirname(d), exist_ok=True)
                    with open(d, "wb") as f:
                        f.write(ziputil.bounded_read(zf, byname[w], MAX_PART))
            shutil.rmtree(HOME, ignore_errors=True)
            os.replace(new, HOME)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return HOME


def unpack(program):
    """(folder, unpacked copy's path): Steamless run on a copy of `program` in a fresh folder under the tools' work
    folder. The caller deletes the folder (shutil.rmtree) when done."""
    if not have():
        raise SteamlessError("Steamless is not in the tools' folder yet")
    if not os.path.isfile(program) or os.path.getsize(program) > MAX_PROGRAM:
        raise SteamlessError("that is not a game's program")
    work = os.path.join(library.ROOT, "work")
    os.makedirs(work, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="unpack_", dir=work)
    try:
        copy = os.path.join(folder, "program.exe")
        shutil.copyfile(program, copy)
        try:
            r = subprocess.run([CLI, "--quiet", copy], capture_output=True, text=True, errors="replace", timeout=300,
                               cwd=HOME, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as e:
            raise SteamlessError("Steamless did not run (%s)" % e) from None
        out = copy + ".unpacked.exe"
        if not os.path.isfile(out):
            last = [ln for ln in (r.stdout or "").splitlines() if ln.strip()][-1:] or ["no output"]
            raise SteamlessError("Steamless could not unpack the program (%s)" % last[0].strip()[:200])
        return folder, out
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
