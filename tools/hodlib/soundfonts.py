"""General MIDI SoundFonts for rendering imported .mid music, fetched on request (nothing is bundled).

toolchain/soundfonts/<file>.sf2           a SoundFont (any .sf2 dropped here is usable too)
toolchain/soundfonts/<file>.LICENSE.txt   its licence, saved alongside

The catalogue lists only SoundFonts whose licences allow redistribution. Each download comes from a fixed
official URL and must match a pinned SHA-256; the Debian packages are unpacked (ar + data.tar.xz) here.
Rendering uses VLC's FluidSynth plugin (installed with VLC), headless: MIDI + SoundFont -> 16-bit WAV.
"""
import hashlib
import io
import os
import re
import subprocess
import tarfile
import threading
import urllib.request

from . import library, saveio

ROOT = os.path.join(library.ROOT, "toolchain", "soundfonts")
WORK = os.path.join(library.ROOT, "work", "soundfont_dl")
VLC = next((p for p in (os.path.join(os.environ.get(v, ""), "VideoLAN", "VLC", "vlc.exe") for v in ("ProgramFiles", "ProgramFiles(x86)"))
            if os.path.exists(p)), r"C:\Program Files\VideoLAN\VLC\vlc.exe")   # (VLC renders MIDI with a SoundFont)
NAME_RE = re.compile(r"^[A-Za-z0-9_\-. ]{1,64}\.sf2\Z")

CATALOG = [
    {"id": "generaluser", "name": "GeneralUser GS", "file": "GeneralUser-GS.sf2", "size_mb": 31,
     "author": "S. Christian Collins", "license": "GeneralUser GS License v2.0 (free use, modification, repackaging)",
     "homepage": "https://github.com/mrbumpy409/GeneralUser-GS", "note": "Balanced, small, very popular.",
     "kind": "raw",
     "url": "https://raw.githubusercontent.com/mrbumpy409/GeneralUser-GS/97049183643d5fc5a9322a69c5b09efb667c6c3a/GeneralUser-GS.sf2",
     "sha256": "9575028c7a1f589f5770fccc8cff2734566af40cd26ed836944e9a5152688cfe",
     "license_url": "https://raw.githubusercontent.com/mrbumpy409/GeneralUser-GS/97049183643d5fc5a9322a69c5b09efb667c6c3a/documentation/LICENSE.txt"},
    {"id": "fluidr3", "name": "FluidR3 GM", "file": "FluidR3_GM.sf2", "size_mb": 142,
     "author": "Frank Wen, Toby Smithe", "license": "MIT",
     "homepage": "https://packages.debian.org/sid/fluid-soundfont-gm", "note": "Large, rich orchestral sound.",
     "kind": "deb",
     "url": "https://deb.debian.org/debian/pool/main/f/fluid-soundfont/fluid-soundfont-gm_3.1-6_all.deb",
     "sha256": "9965fbcc6acee17d6f72b685d28c7f968ec64eba14645445b476d5c6cc2eee4c",
     "member": "./usr/share/sounds/sf2/FluidR3_GM.sf2", "license_member": "./usr/share/doc/fluid-soundfont-gm/copyright"},
    {"id": "timgm6mb", "name": "TimGM6mb", "file": "TimGM6mb.sf2", "size_mb": 6,
     "author": "Tim Brechbill", "license": "GPL-2",
     "homepage": "https://packages.debian.org/sid/timgm6mb-soundfont", "note": "Tiny, retro-ish.",
     "kind": "deb",
     "url": "https://deb.debian.org/debian/pool/main/t/timgm6mb-soundfont/timgm6mb-soundfont_1.3-5_all.deb",
     "sha256": "034abdfb296d9353433513dad5dbdcab46425ee6008fc02fe7039b46e75edc54",
     "member": "./usr/share/sounds/sf2/TimGM6mb.sf2", "license_member": "./usr/share/doc/timgm6mb-soundfont/copyright"},
]

_progress = {}          # id -> {"state": "downloading"|"done"|"error", "got": bytes, "total": bytes, "error": str}
_lock = threading.Lock()


def installed():
    os.makedirs(ROOT, exist_ok=True)
    return sorted(f for f in os.listdir(ROOT) if f.lower().endswith(".sf2") and os.path.isfile(os.path.join(ROOT, f)))


def list_all():
    have = set(installed())
    out = []
    for c in CATALOG:
        e = {k: c[k] for k in ("id", "name", "file", "size_mb", "author", "license", "homepage", "note")}
        e["installed"] = c["file"] in have
        e["progress"] = _progress.get(c["id"])
        out.append(e)
    known = {c["file"] for c in CATALOG}
    for f in sorted(have - known):        # user-supplied SoundFonts
        out.append({"id": None, "name": os.path.splitext(f)[0], "file": f, "installed": True, "license": "(your file)"})
    return out


def _fetch(url, pid, total_hint, track=True):
    req = urllib.request.Request(url, headers={"User-Agent": "HoD-Map-Editor"})
    buf = io.BytesIO()
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or total_hint)
        if track:
            _progress[pid].update(total=total)
        while chunk := r.read(1 << 20):
            buf.write(chunk)
            if track:
                _progress[pid]["got"] = buf.tell()
    return buf.getvalue()


def _ar_member(deb, prefix):
    if deb[:8] != b"!<arch>\n":
        raise ValueError("not a Debian package")
    o = 8
    while o < len(deb):
        name, size = deb[o:o + 16].decode().strip().rstrip("/"), int(deb[o + 48:o + 58])
        o += 60
        if name.startswith(prefix):
            return deb[o:o + size]
        o += size + (size & 1)
    raise ValueError("no %s in package" % prefix)


def _download(c):
    pid = c["id"]
    try:
        data = _fetch(c["url"], pid, c["size_mb"] << 20)
        if hashlib.sha256(data).hexdigest() != c["sha256"]:
            raise ValueError("checksum mismatch: the download is not the expected file")
        if c["kind"] == "deb":
            tar = tarfile.open(fileobj=io.BytesIO(_ar_member(data, "data.tar")))
            sf2 = tar.extractfile(c["member"]).read()
            lic = tar.extractfile(c["license_member"]).read()
        else:
            sf2 = data
            lic = _fetch(c["license_url"], pid, 4096, track=False)
        os.makedirs(ROOT, exist_ok=True)
        saveio.write_whole(os.path.join(ROOT, c["file"]), sf2)
        saveio.write_whole(os.path.join(ROOT, os.path.splitext(c["file"])[0] + ".LICENSE.txt"), lic)
        _progress[pid].update(state="done")
    except Exception as e:  # noqa: BLE001 - reported to the editor
        _progress[pid].update(state="error", error=str(e))


def start_download(sid):
    """Begin downloading catalogue entry `sid` in the background; poll list_all() for progress."""
    c = next((c for c in CATALOG if c["id"] == sid), None)
    if not c:
        raise ValueError("unknown SoundFont")
    with _lock:
        p = _progress.get(sid)
        if p and p["state"] == "downloading":
            return
        _progress[sid] = {"state": "downloading", "got": 0, "total": c["size_mb"] << 20, "error": ""}
    threading.Thread(target=_download, args=(c,), daemon=True).start()


def _known(file):
    if file not in installed() or os.path.basename(file) != file:
        raise ValueError("SoundFont %s is not installed" % file)


def remove(file):
    _known(file)
    for f in (file, os.path.splitext(file)[0] + ".LICENSE.txt"):
        p = os.path.join(ROOT, f)
        if os.path.exists(p):
            os.remove(p)


def render(midi_path, sf2_file, out_wav, rate=44100):
    """Render a MIDI file to 16-bit stereo WAV with VLC's FluidSynth plugin."""
    _known(sf2_file)
    if not os.path.exists(VLC):
        raise RuntimeError("VLC is needed to render MIDI with a SoundFont (not found at %s)" % VLC)
    sout = "#transcode{acodec=s16l,channels=2,samplerate=%d}:std{access=file,mux=wav,dst=%s}" % (rate, out_wav)
    cmd = [VLC, "-I", "dummy", "--dummy-quiet", "--no-video", "--play-and-exit", "--no-repeat", "--no-loop",
           "--soundfont=" + os.path.join(ROOT, sf2_file), midi_path, "--sout=" + sout]
    subprocess.run(cmd, capture_output=True, timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.exists(out_wav) or os.path.getsize(out_wav) < 1024:
        raise RuntimeError("VLC produced no audio for %s" % os.path.basename(midi_path))
    return out_wav
