"""Microsoft's XACT audio tools (from XNA Game Studio 4.0 Refresh): found, or fetched for the player.

XACT builds Xbox 360 sound and wave banks, with XMA compression: the sound quality of the game's own music. The
tools never ship it. The Music tab can:
  - find it: the tools' own copy (tools/xna), a path the player set (xna.json), or a full XNA Game Studio install;
  - get it, when the player asks: download XNAGS40_setup.exe from Microsoft (download.microsoft.com, ~41 MB; its
    Microsoft signature and SHA-256 are checked), and unpack only XACT from it into the tools' own folder (7-Zip for
    the outer layers: Windows' expand can't read its LZX cabinet; msiexec /a for the shared files package: an
    administrative extract, nothing is installed into Windows, no admin rights and no Visual Studio needed).
What was found (docs/research/MUSIC_PACKS.md section 4): XACT is in the "shared files" package (xnags_shared), not the
platform tools one; XactBld3 builds content version 46 (the game's) for /XBOX360.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
import urllib.request

from . import library, saveio

URL = "https://download.microsoft.com/download/E/C/6/EC68782D-872A-4D58-A8D3-87881995CDD4/XNAGS40_setup.exe"
PAGE = "https://www.microsoft.com/download/details.aspx?id=27599"
SIZE = 42809792
SHA256 = "e905f67edefb228ebb58277f8d24e1ec3460ead5d0ab57bd544246cb4465154b"
HOME = os.path.join(library.ROOT, "tools", "xna")          # the tools' own copy (unpacked XACT only)
SETTINGS = os.path.join(library.ROOT, "projects", "music", "xna.json")
TOOLS_SUB = os.path.join("Program Files", "Microsoft XNA", "XNA Game Studio", "v4.0", "Tools")
NAMES = ("XactBld3.exe", "Xact3.exe")
INSTALLED = [os.path.join(os.environ.get(v, ""), "Microsoft XNA", "XNA Game Studio", "v4.0", "Tools")
             for v in ("ProgramFiles(x86)", "ProgramFiles") if os.environ.get(v)]
SEVEN_ZIP = [os.path.join(os.environ.get(v, ""), "7-Zip", "7z.exe") for v in ("ProgramFiles", "ProgramFiles(x86)")
             if os.environ.get(v)]


class XnaError(ValueError):
    pass


def _tools_in(folder):
    """The folder holding XactBld3.exe, when `folder` is that folder, the XACT exe itself, or an unpacked tree."""
    if not folder:
        return None
    folder = os.path.abspath(str(folder).strip().strip('"'))
    if os.path.isfile(folder) and os.path.basename(folder).lower() in (n.lower() for n in NAMES):
        folder = os.path.dirname(folder)
    for cand in (folder, os.path.join(folder, TOOLS_SUB), os.path.join(folder, "Tools")):
        if os.path.isfile(os.path.join(cand, "XactBld3.exe")):
            return cand
    return None


def find():
    """{"found", "folder", "build", "gui", "how"}: XACT here, from the player's setting, the tools' own copy, or an
    XNA Game Studio install."""
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            set_path = str(json.load(f).get("path") or "")
    except (OSError, ValueError, AttributeError):
        set_path = ""
    for how, folder in (("set", set_path), ("tools", HOME)) + tuple(("installed", p) for p in INSTALLED):
        t = _tools_in(folder)
        if t:
            gui = os.path.join(t, "Xact3.exe")
            return {"found": True, "folder": t, "build": os.path.join(t, "XactBld3.exe"),
                    "gui": gui if os.path.isfile(gui) else "", "how": how}
    return {"found": False, "folder": "", "build": "", "gui": "", "how": "", "set": set_path}


def set_path(path):
    """The player's own XACT: the folder or exe ("" forgets it). Only XactBld3.exe is needed, not all of XNA."""
    path = str(path or "").strip().strip('"')
    if path and not _tools_in(path):
        raise XnaError("no XactBld3.exe there: choose the folder with XactBld3.exe (XNA Game Studio 4.0's "
                       "Tools folder), or that file itself")
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    saveio.write_whole(SETTINGS, json.dumps({"path": path}).encode("utf-8"))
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
    """What getting XACT will do, for the page's question before anything is downloaded."""
    return {"url": URL, "page": PAGE, "size": SIZE, "sha256": SHA256, "file": "XNAGS40_setup.exe",
            "to": HOME, "publisher": "Microsoft Corporation",
            "steps": ["download XNAGS40_setup.exe (%.1f MB) from download.microsoft.com" % (SIZE / 1e6),
                      "check its Microsoft signature and SHA-256",
                      "unpack only XACT (about 9 MB) into %s; nothing is installed into Windows" % HOME,
                      "delete the downloaded installer"]}


def start(agreed):
    """Download and unpack XACT in the background (the page polls job()). `agreed`: the page asked the player."""
    if not agreed:
        raise XnaError("getting XACT downloads from Microsoft: the page has to ask first")
    with _LOCK:
        if _JOB["state"] == "running":
            return dict(_JOB)
        _JOB.update(state="running", step="starting", done=0, total=SIZE, error="")
    threading.Thread(target=_run, daemon=True).start()
    return job()


SYSTEM32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
POWERSHELL = os.path.join(SYSTEM32, "WindowsPowerShell", "v1.0", "powershell.exe")
MSIEXEC = os.path.join(SYSTEM32, "msiexec.exe")


def _signed_by_microsoft(path):
    """Windows' own check of the file's Authenticode signature (PowerShell Get-AuthenticodeSignature). The path goes
    in through an environment variable, never inside the command text."""
    if not os.path.isfile(POWERSHELL):
        raise XnaError("checking the download needs Windows PowerShell; on this system, install XNA Game Studio 4.0 "
                       "yourself and give the path of its Tools folder")
    ps = "$s = Get-AuthenticodeSignature -LiteralPath $env:HOD_SIGNED_FILE; \"$($s.Status)|$($s.SignerCertificate.Subject)\""
    r = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True,
                       errors="replace",
                       timeout=120, env=dict(os.environ, HOD_SIGNED_FILE=path),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (r.stdout or "").strip()
    return out.startswith("Valid|") and "O=Microsoft Corporation" in out, out


# An XACT project for one music track (the form XACT's own window saves: the "Cache" block on the wave is what makes
# XactBld3 apply the XMA preset; without it the wave goes in as PCM, checked 2026-11-22). The loop comes from the
# WAV's 'smpl' chunk, which XactBld3 keeps (aligned to XMA's blocks).
XAP = 'Signature = XACT3;\nVersion = 18;\nContent Version = 46;\nRelease = February 2010;\n\nOptions\n{\n    Verbose Report = 0;\n    Generate C/C++ Headers = 0;\n}\n\nGlobal Settings\n{\n    Xbox File = Xbox\\track.xgs;\n    Windows File = Win\\track.xgs;\n    Header File = track.h;\n    Exclude Category Names = 0;\n    Exclude Variable Names = 0;\n    Last Modified Low = 0;\n    Last Modified High = 0;\n\n    Category\n    {\n        Name = Global;\n        Public = 1;\n        Background Music = 0;\n        Volume = 0;\n\n        Category Entry\n        {\n        }\n\n        Instance Limit\n        {\n            Max Instances = 255;\n            Behavior = 0;\n\n            Crossfade\n            {\n                Fade In = 0;\n                Fade Out = 0;\n                Crossfade Type = 0;\n            }\n        }\n    }\n\n    Category\n    {\n        Name = Default;\n        Public = 1;\n        Background Music = 0;\n        Volume = 0;\n\n        Category Entry\n        {\n            Name = Global;\n        }\n\n        Instance Limit\n        {\n            Max Instances = 255;\n            Behavior = 0;\n\n            Crossfade\n            {\n                Fade In = 0;\n                Fade Out = 0;\n                Crossfade Type = 0;\n            }\n        }\n    }\n\n    Compression Preset\n    {\n        Name = XMA Music;\n        Xbox Format Tag = 357;\n        Target Sample Rate = %(rate)d;\n        XMA Quality = %(quality)d;\n        Find Best Quality = 0;\n        High Freq Cut = 0;\n        Loop = 0;\n        PC Format Tag = 2;\n        Samples Per Block = 128;\n    }\n}\n\nWave Bank\n{\n    Name = track;\n    Xbox File = Xbox\\track.xwb;\n    Windows File = Win\\track.xwb;\n    Xbox Bank Path Edited = 0;\n    Windows Bank Path Edited = 0;\n    Seek Tables = 1;\n    Compression Preset Name = XMA Music;\n    Bank Last Revised Low = 0;\n    Bank Last Revised High = 0;\n\n    Wave\n    {\n        Name = track;\n        File = track.wav;\n        Build Settings Last Modified Low = 0;\n        Build Settings Last Modified High = 0;\n\n        Cache\n        {\n            Format Tag = 0;\n            Channels = %(channels)d;\n            Sampling Rate = %(rate)d;\n            Bits Per Sample = 1;\n            Play Region Offset = %(data_off)d;\n            Play Region Length = %(data_len)d;\n            Loop Region Offset = 0;\n            Loop Region Length = 0;\n            File Type = 1;\n            Last Modified Low = 0;\n            Last Modified High = 0;\n        }\n    }\n}\n\nSound Bank\n{\n    Name = track;\n    Xbox File = Xbox\\track.xsb;\n    Windows File = Win\\track.xsb;\n    Xbox Bank Path Edited = 0;\n    Windows Bank Path Edited = 0;\n\n    Sound\n    {\n        Name = track;\n        Volume = 0;\n        Pitch = 0;\n        Priority = 0;\n\n        Category Entry\n        {\n            Name = Default;\n        }\n\n        Track\n        {\n            Volume = 0;\n            Use Filter = 0;\n\n            Play Wave Event\n            {\n                Break Loop = 0;\n                Use Speaker Position = 0;\n                Use Center Speaker = 1;\n                New Speaker Position On Loop = 1;\n                Speaker Position Angle = 0.000000;\n                Speaker Position Arc = 0.000000;\n\n                Event Header\n                {\n                    Timestamp = 0;\n                    Relative = 0;\n                    Random Recurrence = 0;\n                    Random Offset = 0;\n                }\n\n                Wave Entry\n                {\n                    Bank Name = track;\n                    Bank Index = 0;\n                    Entry Name = track;\n                    Entry Index = 0;\n                    Weight = 255;\n                    Weight Min = 0;\n                }\n            }\n        }\n    }\n\n    Cue\n    {\n        Name = track;\n\n        Variation\n        {\n            Variation Type = 3;\n            Variation Table Type = 1;\n            New Variation on Loop = 0;\n        }\n\n        Sound Entry\n        {\n            Name = track;\n            Index = 0;\n            Weight Min = 0;\n            Weight Max = 255;\n        }\n    }\n}\n'


def _wav_layout(path):
    """(channels, rate, offset of the PCM data, its length) of a 16-bit PCM WAV."""
    import struct
    with open(path, "rb") as f:
        head = f.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise XnaError("not a WAV file")
        ch = rate = 0
        p = 12
        while True:   # (chunk by chunk: a large chunk before the audio is skipped, not read)
            f.seek(p)
            h = f.read(8)
            if len(h) < 8:
                raise XnaError("no audio data in the WAV")
            cid, size = h[:4], struct.unpack_from("<I", h, 4)[0]
            if cid == b"fmt ":
                fmt = f.read(min(size, 64))
                if len(fmt) < 16:
                    raise XnaError("damaged WAV format")
                tag, ch, rate = struct.unpack_from("<HHI", fmt, 0)
                bits = struct.unpack_from("<H", fmt, 14)[0]
                if tag != 1 or bits != 16:
                    raise XnaError("XACT needs 16-bit PCM")
            elif cid == b"data":
                if not ch:
                    raise XnaError("the WAV's format comes after its audio")
                return ch, rate, p + 8, size
            p += 8 + size + (size & 1)


def build_xma(wav, quality=60):
    """XMA wave bank bytes of a 16-bit PCM WAV (with an optional 'smpl' loop), built by XactBld3 for Xbox 360."""
    f = find()
    if not f["found"]:
        raise XnaError("XACT is not set up: Get XACT from Microsoft, or give the folder that has XactBld3.exe")
    ch, rate, off, size = _wav_layout(wav)
    work = tempfile.mkdtemp(prefix="xact_")
    try:
        shutil.copyfile(wav, os.path.join(work, "track.wav"))
        for d in ("Xbox", "Win"):
            os.makedirs(os.path.join(work, d))
        with open(os.path.join(work, "track.xap"), "w", encoding="ascii", newline="\r\n") as fh:
            fh.write(XAP % {"rate": rate, "channels": ch, "data_off": off, "data_len": size,
                            "quality": int(max(1, min(100, quality)))})
        # (an argument list, never a shell: "/XBOX360" must reach XactBld3 as it is)
        try:
            r = subprocess.run([f["build"], "/XBOX360", "/F", "/X:HEADER", "/X:CUELIST", "/X:REPORT", "track.xap"],
                               capture_output=True, text=True, errors="replace", cwd=work, timeout=900,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise XnaError("XACT took more than 15 minutes on the track: stopped")
        except OSError as e:
            raise XnaError("XACT could not be started (%s)" % e)
        out = os.path.join(work, "Xbox", "track.xwb")
        if r.returncode or not os.path.isfile(out):
            text = [l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip()]
            lines = [l for l in text if any(k in l.lower() for k in ("error", "cannot", "exceed", "too large", "failed"))]
            why = (lines or text[-1:] or [""])[-1][-200:]
            if "8m" in why.lower() or "exceed" in why.lower():
                why += " (XMA music plays from memory only up to 8 MB: make the track shorter)"
            raise XnaError("XACT could not build the track%s" % (": " + why if why else " (exit code %d)" % r.returncode))
        with open(out, "rb") as fh:
            return fh.read()
    finally:
        shutil.rmtree(work, ignore_errors=True)


def open_gui():
    """Start XACT's own window (Xact3.exe), for building XMA tracks by hand."""
    f = find()
    if not f["gui"]:
        raise XnaError("XACT is not set up here")
    subprocess.Popen([f["gui"]], cwd=f["folder"], creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
    return True


def _unpack(src, dest, names, tmp):
    """Files `names` out of a cabinet-style archive (the setup exe, an MSI's streams): 7-Zip when present."""
    z = next((p for p in SEVEN_ZIP if os.path.isfile(p)), None)
    if not z:
        raise XnaError("unpacking the installer needs 7-Zip (https://www.7-zip.org); install it, or install XNA "
                       "Game Studio 4.0 yourself and set the path to its Tools folder")
    r = subprocess.run([z, "x", "-y", "-o" + dest, src] + list(names), capture_output=True, text=True, errors="replace",
                       timeout=600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    missing = [n for n in names if not os.path.isfile(os.path.join(dest, n))]
    if r.returncode > 1 or missing:   # (7-Zip's exit code 1 is a warning: the files came out)
        raise XnaError("could not unpack %s from the installer (%s)" % (", ".join(missing) or "it",
                                                                      (r.stderr or r.stdout or "").strip()[-200:]))


def _run():
    tmp = tempfile.mkdtemp(prefix="xna_", dir=os.path.join(library.ROOT, "work") if os.path.isdir(
        os.path.join(library.ROOT, "work")) else None)
    try:
        exe = os.path.join(tmp, "XNAGS40_setup.exe")
        _set(step="downloading from Microsoft")
        h = hashlib.sha256()
        req = urllib.request.Request(URL, headers={"User-Agent": "HoD-Editor-Tools"})
        with urllib.request.urlopen(req, timeout=60) as resp, open(exe, "wb") as f:
            done = 0
            while True:
                b = resp.read(1 << 20)
                if not b:
                    break
                f.write(b)
                h.update(b)
                done += len(b)
                if done > SIZE:
                    raise XnaError("the download is larger than XNA Game Studio's installer: stopped")
                _set(done=done)
        if h.hexdigest() != SHA256:
            raise XnaError("the download is not the XNA Game Studio 4.0 Refresh installer that was checked (its "
                           "SHA-256 differs): nothing was unpacked")
        _set(step="checking its signature")
        ok, who = _signed_by_microsoft(exe)
        if not ok:
            raise XnaError("the installer's signature is not a valid Microsoft one (%s): nothing was unpacked" % who)
        _set(step="unpacking XACT")
        _unpack(exe, tmp, ["redists.msi"], tmp)
        _unpack(os.path.join(tmp, "redists.msi"), tmp, ["SharedFilesInstaller_File"], tmp)
        msi = os.path.join(tmp, "xnags_shared.msi")
        os.replace(os.path.join(tmp, "SharedFilesInstaller_File"), msi)
        ok, who = _signed_by_microsoft(msi)
        if not ok:
            raise XnaError("the XACT package's signature is not a valid Microsoft one (%s)" % who)
        target = os.path.join(tmp, "admin")
        # (msiexec wants TARGETDIR="..." quoted its own way: a command line, not an argument list)
        r = subprocess.run('"%s" /a "%s" /qn TARGETDIR="%s"' % (MSIEXEC, msi, target), capture_output=True, timeout=600)
        tools = _tools_in(target)
        if r.returncode or not tools:
            raise XnaError("unpacking the XACT package failed (msiexec exit %d)" % r.returncode)
        _set(step="putting XACT in place")
        new, old = HOME + ".new", HOME + ".old"
        for d in (new, old):
            if os.path.isdir(d):
                shutil.rmtree(d)
        shutil.copytree(tools, os.path.join(new, "Tools"))
        if os.path.isdir(HOME):   # (aside first: a locked file fails here cleanly, and the old copy stays whole)
            try:
                os.replace(HOME, old)
            except OSError:
                shutil.rmtree(new, ignore_errors=True)
                raise XnaError("the tools' XACT is in use (close XACT first), so it was not replaced")
        try:
            os.replace(new, HOME)
        except OSError:
            if os.path.isdir(old) and not os.path.exists(HOME):
                os.replace(old, HOME)   # (the old copy back: never no XACT at all)
            raise
        shutil.rmtree(old, ignore_errors=True)
        _set(state="done", step="XACT is ready", done=SIZE)
    except Exception as e:  # noqa: BLE001  (the page shows why)
        _set(state="error", error=str(e) or type(e).__name__)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
