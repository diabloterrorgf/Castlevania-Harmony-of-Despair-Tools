"""hodsense part: video recordings of a game window, with the game's own sound (H.264 + AAC MP4).

  hodsense.py record [--window OpenHoD] [--seconds 60] [--out F.mp4] [--fps 30]   a named window (title part;
                                                                                         default the game)
  hodsense.py record --pid N | --hwnd N ...                                              a process's / a window handle's
  hodsense.py record --build                                                             (re)build the helper
  hodsense.py --selftest record                                                          offline: build, pipeline + A/V
                                                                                         sync, a real capture of a window
  (the same as: py -3.12 -I tools/hodsense/hs_record.py ...)

Without --seconds a recording runs until Ctrl+C. Kits record with `"record": true` (hs_run: one file per case and per
game window, next to the run's results); code uses `Recorder(hwnd, pid, out).start()` ... `.stop()` -> stats.

How: tools/hodsense/recorder/hsrec.cpp, a small helper built with the repo's MSVC (tools/vsenv.cmd) into
tools/bin/hsrec/hsrec.exe on first use (rebuilt when the source is newer). It captures ONLY the given window through
Windows Graphics Capture (a covered window records what it draws; it is never focused; no screen grab), only the given
process tree's audio through WASAPI process loopback (never the system mix), and pipes both to the tools' ffmpeg,
which encodes while the capture runs: NVENC / AMF / QSV when the GPU has one, else x264 veryfast. A fixed clock emits
one frame per tick, so the file's length is wall time and the sound stays in sync; ticks the recorder reached late are
counted as `dropped` (copies of the last image) and frames the game did not redraw as `repeated`. Per-frame times go
to F.frames.csv (tick, target ms, written ms, the game frame's present ms, kind) and the summary to F.json.
Nothing is installed; Windows 10 2004+.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
COMPILED = "__compiled__" in globals()   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
if COMPILED:
    HERE = os.path.join(HERE, "hodsense")
if HERE not in sys.path:
    sys.path.insert(0, HERE)              # (the selftest imports hs_run; -I leaves the script's folder out)
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.path.join(HERE, "recorder", "hsrec.cpp")
OUT_DIR = os.path.join(ROOT, "tools", "bin", "hsrec")
EXE = os.path.join(OUT_DIR, "hsrec.exe")
FFMPEG = os.path.join(ROOT, "tools", "ffmpeg", "ffmpeg.exe")
VSENV = os.path.join(ROOT, "tools", "vsenv.cmd")
NOWIN = 0x08000000
LIBS = "d3d11.lib dxgi.lib dwmapi.lib windowsapp.lib mmdevapi.lib ole32.lib user32.lib gdi32.lib"

# encoder args by name; "auto" takes the first hardware one that encodes a test clip, else x264
ENCODERS = {
    "nvenc": "-c:v h264_nvenc -preset p4 -tune ll -rc vbr -cq 23 -b:v 0",
    "amf": "-c:v h264_amf -quality balanced -rc cqp -qp_i 22 -qp_p 24",
    "qsv": "-c:v h264_qsv -preset veryfast -global_quality 23",
    "x264": "-c:v libx264 -preset veryfast -crf 23",
}
_ENC_CACHE = os.path.join(tempfile.gettempdir(), "hodsense_hsrec_encoder.json")


# --------------------------------------------------------------------------------------------------------- build
def _built():
    return os.path.isfile(EXE) and os.path.isfile(SRC) and os.path.getmtime(EXE) >= os.path.getmtime(SRC)


def _have_msvc():
    """vsenv.cmd's own test, without running it: VS set to a folder with vcvars64.bat, or vswhere.exe present."""
    vs = os.environ.get("VS")
    if vs and os.path.isfile(os.path.join(vs, "VC", "Auxiliary", "Build", "vcvars64.bat")):
        return True
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf and os.path.isfile(os.path.join(pf, "Microsoft Visual Studio", "Installer", "vswhere.exe")):
            return True
    return False


def unavailable(force_build=False):
    """Why recording can't run here (None when it can). Checked before anything is created: in the package
    (hodtools) recording is not offered, since its paths would land in the game folder."""
    if COMPILED:
        return ("recording is not in the package: it needs the source folder with Build Tools for Visual Studio "
                "and tools/ffmpeg/ffmpeg.exe")
    if not os.path.isfile(FFMPEG):
        return "recording needs %s (not found)" % FFMPEG
    if (force_build or not _built()) and not (os.path.isfile(VSENV) and os.path.isfile(SRC) and _have_msvc()):
        return ("recording needs Build Tools for Visual Studio (\"Desktop development with C++\") to build "
                "hsrec.exe (not found)")
    return None


def build(force=False, out=print):
    """hsrec.exe from its source (only when missing or older than the source). Returns its path."""
    why = unavailable(force)
    if why:
        raise RuntimeError(why)
    if not force and _built():
        return EXE
    if os.path.isjunction(os.path.dirname(OUT_DIR)):
        raise RuntimeError("tools/bin is a link into another checkout here: `py -3 -I tools/worktree_data.py on` gives this worktree its own")
    os.makedirs(OUT_DIR, exist_ok=True)
    bat = os.path.join(OUT_DIR, "build_hsrec.cmd")
    script = ('@echo off\r\ncall "%s" || exit /b 1\r\n'
              'cl /nologo /EHsc /std:c++17 /permissive- /O2 /MT /W3 /DUNICODE /D_UNICODE /Fo"%s\\\\" "%s" '
              '/link %s /OUT:"%s" || exit /b 1\r\n' % (VSENV, OUT_DIR, SRC, LIBS, EXE))
    with open(bat, "w", encoding="mbcs", newline="") as f:
        f.write(script)
    r = subprocess.run(["cmd", "/c", bat], cwd=OUT_DIR, capture_output=True, text=True, errors="replace",
                       creationflags=NOWIN)
    if r.returncode or not os.path.isfile(EXE) or os.path.getmtime(EXE) < os.path.getmtime(SRC):
        tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-25:])
        raise RuntimeError("building hsrec.exe failed (exit %d):\n%s" % (r.returncode, tail))
    out("built %s (%.0f KB)" % (EXE, os.path.getsize(EXE) / 1024))
    return EXE


def pick_encoder(name="auto"):
    """(name, ffmpeg args). auto: the first of nvenc/amf/qsv that encodes a short test clip here, else x264."""
    if name != "auto":
        return name, ENCODERS[name]
    try:
        with open(_ENC_CACHE, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("ffmpeg_mtime") == os.path.getmtime(FFMPEG) and c.get("name") in ENCODERS:
            return c["name"], ENCODERS[c["name"]]
    except (OSError, ValueError):
        pass
    pick = "x264"
    for n in ("nvenc", "amf", "qsv"):
        cmd = [FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i",
               "testsrc2=s=320x240:r=30:d=0.5"] + ENCODERS[n].split() + ["-pix_fmt", "yuv420p", "-f", "null", "-"]
        try:
            if subprocess.run(cmd, capture_output=True, timeout=30, creationflags=NOWIN).returncode == 0:
                pick = n
                break
        except (OSError, subprocess.TimeoutExpired):
            pass
    try:
        with open(_ENC_CACHE, "w", encoding="utf-8") as f:
            json.dump({"name": pick, "ffmpeg_mtime": os.path.getmtime(FFMPEG)}, f)
    except OSError:
        pass
    return pick, ENCODERS[pick]


# ------------------------------------------------------------------------------------------------------ windows
def _u32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.GetWindowTextLengthW.argtypes = [wt.HWND]
    u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u.IsWindowVisible.argtypes = [wt.HWND]
    u.IsWindow.argtypes = [wt.HWND]
    u.GetWindow.argtypes = [wt.HWND, ctypes.c_uint]
    u.GetWindow.restype = wt.HWND
    u.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    return u


def windows():
    """[(hwnd, pid, title, client w*h)] of visible top-level windows (nothing is focused)."""
    u = _u32()
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, _):
        if u.IsWindowVisible(h) and not u.GetWindow(h, 4):
            n = u.GetWindowTextLengthW(h)
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            p = wt.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            r = wt.RECT()
            u.GetClientRect(h, ctypes.byref(r))
            found.append((h, p.value, buf.value, r.right * r.bottom))
        return True
    u.EnumWindows(cb, 0)
    return found


def find_window(name=None, pid=None, hwnd=None):
    """(hwnd, pid) by window handle, by pid (its largest window) or by a title part (the largest match)."""
    if hwnd:
        p = wt.DWORD()
        _u32().GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        return hwnd, p.value
    ws = [w for w in windows() if (pid and w[1] == pid) or (name and name.lower() in w[2].lower())]
    if not ws:
        return None, None
    best = max(ws, key=lambda w: w[3])
    return best[0], best[1]


LOOK_SIZE = (1920, 1080)   # (the client size LOOK stills and clips are taken at, unless a kit says "size")


def client_size(hwnd):
    r = wt.RECT()
    _u32().GetClientRect(hwnd, ctypes.byref(r))
    return r.right, r.bottom


def set_client_size(hwnd, w=None, h=None):
    """Size a window's CLIENT area to w*h without focusing, raising or moving it (SWP_NOACTIVATE | NOZORDER |
    NOMOVE). Returns (w, h) as it is after. Does nothing for a maximized/minimized window or one already that size."""
    w, h = w or LOOK_SIZE[0], h or LOOK_SIZE[1]
    u = _u32()
    u.IsZoomed.argtypes = u.IsIconic.argtypes = [wt.HWND]
    u.AdjustWindowRectEx.argtypes = [ctypes.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD]
    u.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    u.GetWindowLongW.restype = ctypes.c_long
    u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    # physical pixels whatever the display scale: this thread acts as per-monitor-v2 DPI aware while it sizes
    old = None
    try:
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        old = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    try:
        cur = client_size(hwnd)
        if cur == (w, h) or u.IsZoomed(hwnd) or u.IsIconic(hwnd):
            return cur
        style = u.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF
        ex = u.GetWindowLongW(hwnd, -20) & 0xFFFFFFFF
        r = wt.RECT(0, 0, w, h)
        u.AdjustWindowRectEx(ctypes.byref(r), style, False, ex)
        # (+ SWP_ASYNCWINDOWPOS 0x4000: a loading or hung game window must not block the run)
        u.SetWindowPos(hwnd, None, 0, 0, r.right - r.left, r.bottom - r.top, 0x0002 | 0x0004 | 0x0010 | 0x4000)
        for _ in range(20):                # (the game redraws at its new size within a few frames)
            time.sleep(0.1)
            if client_size(hwnd) == (w, h):
                break
        return client_size(hwnd)
    finally:
        if old:
            u.SetThreadDpiAwarenessContext(old)


# ----------------------------------------------------------------------------------------------------- recorder
class Recorder:
    """One recording: hsrec.exe in the background. start() returns once it runs; stop() ends it and returns its
    stats dict (ok, frames, fresh, repeated, dropped, audio, error, ...)."""

    def __init__(self, hwnd, pid, out, fps=30, seconds=None, encoder="auto", frames_csv=True):
        self.hwnd, self.pid, self.out, self.fps, self.seconds = hwnd, pid, os.path.abspath(out), fps, seconds
        self.encoder, self.frames_csv = encoder, frames_csv
        self.proc = None
        self.stats = None
        self.extra = []          # (selftest: --synthetic / --demo-window instead of --hwnd)

    def cmd(self):
        enc_name, enc = pick_encoder(self.encoder)
        self.enc_name = enc_name
        base = os.path.splitext(self.out)[0]
        c = [build(), "--out", self.out, "--ffmpeg", FFMPEG, "--fps", str(self.fps), "--venc", enc,
             "--stats", base + ".json", "--stop-on-stdin"]
        c += self.extra or ["--hwnd", str(int(self.hwnd))]
        if self.pid:
            c += ["--pid", str(self.pid)]
        if self.seconds:
            c += ["--seconds", "%g" % self.seconds]
        if self.frames_csv:
            c += ["--frames-csv", base + ".frames.csv"]
        return c

    def start(self):
        c = self.cmd()                  # (builds or refuses first: nothing is made when recording can't run)
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        self.proc = subprocess.Popen(c, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     creationflags=NOWIN)
        self.t_start = time.time()
        return self

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self, timeout=180):
        """End the recording (if still running) and wait for the MP4 to be finished."""
        if self.proc is None:
            return self.stats
        if self.stats is not None:
            return self.stats
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write(b"q\n")
                self.proc.stdin.flush()
        except OSError:
            pass
        try:
            so, se = self.proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            so, se = self.proc.communicate()
        line = [ln for ln in so.decode("utf-8", "replace").splitlines() if ln.startswith("{")]
        try:
            self.stats = json.loads(line[-1]) if line else None
        except ValueError:
            self.stats = None
        if self.stats is None:
            self.stats = {"ok": False, "out": self.out, "error": "hsrec exit %s: %s" % (
                self.proc.returncode, se.decode("utf-8", "replace").strip()[-400:])}
        self.stats["encoder"] = getattr(self, "enc_name", None)
        return self.stats

    def wait(self):
        """Wait for a --seconds recording to end by itself."""
        if self.proc is not None:
            self.proc.wait()
        return self.stop()


def summary(st):
    """One line for logs and results."""
    if not st:
        return "no recording"
    if not st.get("ok"):
        return "recording failed: %s (%s)" % (st.get("error"), st.get("out"))
    try:
        return ("%s: %dx%d %d fps %.1f s, %d frames (%d fresh, %d repeated, %d dropped, late max %.0f ms), audio %s, %s" % (
            st["out"], st["width"], st["height"], st["fps"], st["seconds"], st["frames"], st["fresh"], st["repeated"],
            st["dropped"], st["late_max_ms"], st["audio"], st.get("encoder")))
    except (KeyError, TypeError, ValueError):
        return "recording: %s" % json.dumps(st)


# ------------------------------------------------------------------------------------------------------ checking
def probe(path):
    """{video_frames, video_s, audio_s, codecs} read back with ffmpeg (no ffprobe in the tools)."""
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", path, "-map", "0", "-c", "copy", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace", creationflags=NOWIN)
    txt = r.stderr
    info = {"h264": "Video: h264" in txt, "aac": "Audio: aac" in txt}
    import re
    # the last progress line: frame=  120 ... time=00:00:04.00
    fr = re.findall(r"frame=\s*(\d+)", txt)
    info["video_frames"] = int(fr[-1]) if fr else 0
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", txt)
    info["duration_s"] = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0.0
    return info


def _decode(path, args):
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-i", path] + args + ["-"],
                       capture_output=True, creationflags=NOWIN)
    return r.stdout


def stream_seconds(path, fps):
    """(video s, audio s, 8x8 grey frames, 8 kHz mono samples) from the decoded streams."""
    v = _decode(path, ["-map", "0:v", "-vf", "scale=8:8", "-pix_fmt", "gray", "-f", "rawvideo"])
    a = _decode(path, ["-map", "0:a", "-ac", "1", "-ar", "8000", "-f", "s16le"])
    return len(v) / 64.0 / fps, len(a) / 2 / 8000.0, v, a


# ------------------------------------------------------------------------------------------------------ selftest
def _selftest_size():
    """set_client_size on a throw-away window (STATIC class, hidden-from-focus: SW_SHOWNOACTIVATE)."""
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.CreateWindowExW.restype = wt.HWND
    u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, wt.HANDLE, wt.HANDLE, ctypes.c_void_p]
    u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    u.DestroyWindow.argtypes = [wt.HWND]
    u.GetForegroundWindow.restype = wt.HWND
    h = u.CreateWindowExW(0, "STATIC", "hs size selftest", 0x00CF0000, 50, 50, 640, 480, None, None, None, None)
    assert h, ctypes.get_last_error()
    try:
        u.ShowWindow(h, 8)                                   # SW_SHOWNA: not activated
        fg = u.GetForegroundWindow()
        for want in ((1920, 1080), (1280, 720), (1920, 1080)):
            got = set_client_size(h, *want)
            assert got == want, (want, got)
        assert set_client_size(h) == LOOK_SIZE
        assert u.GetForegroundWindow() == fg and fg != h, "the resize took the focus"
    finally:
        u.DestroyWindow(h)
    print("record: window sizing ok (1920x1080 client, focus untouched)")


def selftest():
    import array
    import unittest
    _selftest_size()
    why = unavailable()
    if why:
        raise unittest.SkipTest(why)
    tmp = os.path.join(tempfile.gettempdir(), "hodsense_record_selftest")
    os.makedirs(tmp, exist_ok=True)
    build(out=lambda s: print("record: " + s))
    enc = pick_encoder()[0]
    print("record: encoder %s" % enc)

    # 1. pipeline + A/V sync: synthetic frames (white at each whole second) and a 1 kHz beep at each whole second
    for e in sorted({enc, "x264"}):
        out = os.path.join(tmp, "synthetic_%s.mp4" % e)
        r = Recorder(None, 0, out, fps=30, seconds=4, encoder=e)
        r.extra = ["--synthetic", "320x240"]
        st = r.start().wait()
        assert st.get("ok"), st
        assert st["frames"] == 120 and st["dropped"] == 0, st
        pi = probe(out)
        assert pi["h264"] and pi["aac"], pi
        vs, as_, v, a = stream_seconds(out, 30)
        assert abs(vs - 4.0) < 0.05 and abs(as_ - 4.0) < 0.1, (vs, as_)
        flashes = [i / 30.0 for i in range(int(vs * 30)) if sum(v[i * 64:(i + 1) * 64]) / 64 > 200]
        s = array.array("h", a[:len(a) // 2 * 2])
        beeps, on = [], False
        for i in range(0, len(s) - 80, 80):                 # 10 ms blocks
            loud = max(abs(x) for x in s[i:i + 80]) > 3000
            if loud and not on:
                beeps.append(i / 8000.0)
            on = loud
        assert len(flashes) == 4 and len(beeps) == 4, (flashes, beeps)
        worst = max(abs(f - b) for f, b in zip(flashes, beeps))
        assert worst < 0.045, (flashes, beeps)
        print("record: synthetic %s ok: 120 frames, %.2f s video / %.2f s audio, A/V offset max %.0f ms" % (
            e, vs, as_, worst * 1000))

    # 2. a real Windows Graphics Capture of a window (this helper's own, off-screen) with its process loopback
    out = os.path.join(tmp, "demo_window.mp4")
    r = Recorder(None, 0, out, fps=30, seconds=3)
    r.extra = ["--demo-window", "--pid", "self"]
    st = r.start().wait()
    assert st.get("ok"), st
    assert st["frames"] == 90 and st["fresh"] >= 60, st
    assert 0 <= st.get("t0_unix", 0) - r.t_start < 10, (st.get("t0_unix"), r.t_start)   # (video 0 on time.time()'s clock)
    assert st["audio"] == "process loopback" and st["channels"] in (1, 2), st     # (silence: nothing plays)
    vs, as_, v, a = stream_seconds(out, 30)
    assert abs(vs - 3.0) < 0.05 and abs(as_ - 3.0) < 0.1, (vs, as_)
    levels = {v[i * 64 + 27] // 16 for i in range(int(vs * 30))}
    assert len(levels) >= 4, levels                      # (the window's colour changes every 50 ms)
    with open(os.path.splitext(out)[0] + ".frames.csv", encoding="utf-8") as f:
        rows = f.read().splitlines()
    assert rows[0].startswith("n,target_ms") and len(rows) == 91, len(rows)
    print("record: window capture ok: %s" % summary(st))

    # 3. the stop path (no --seconds): stop() ends a running recording cleanly
    out = os.path.join(tmp, "stop.mp4")
    r = Recorder(None, 0, out, fps=60)
    r.extra = ["--synthetic", "320x240"]          # (NVENC refuses tiny frames)
    r.start()
    time.sleep(1.5)
    st = r.stop()
    assert st.get("ok") and 60 <= st["frames"] <= 150 and st["ended_by"] == "stop", st
    assert probe(out)["aac"]
    print("record: stop ok (%d frames at 60 fps)" % st["frames"])
    # 3b. a case that ends at once (B-sense-recorder-next-case): two window recordings in a row, each stopped right
    # after start, end within seconds with a short video (once a deadlock until stop()'s 180 s kill)
    for k in range(2):
        out = os.path.join(tmp, "instant_%d.mp4" % k)
        r = Recorder(None, 0, out, fps=30)
        r.extra = ["--demo-window", "--pid", "self"]
        t = time.time()
        st = r.start().stop(timeout=30)
        took = time.time() - t
        assert st.get("ok") and st["frames"] >= 1 and took < 15, (st, took)
        assert probe(out)["h264"], out
    print("record: instant stop ok (2 in a row, %d frame(s), %.1f s)" % (st["frames"], took))
    # 4. which kit cases record (hs_run): the case, else the launch, else the kit; --video all; never a needs case
    import types
    import hs_run
    a0, a1 = types.SimpleNamespace(video=False), types.SimpleNamespace(video=True)
    assert not hs_run.wants_video({}, {}, {"id": "A"}, a0)
    assert hs_run.wants_video({"record": True}, {}, {"id": "A"}, a0)
    assert not hs_run.wants_video({"record": True}, {}, {"id": "A", "record": False}, a0)
    assert hs_run.wants_video({}, {"record": True}, {"id": "A"}, a0)
    assert hs_run.wants_video({}, {}, {"id": "A"}, a1) and not hs_run.wants_video({}, {}, {"id": "A", "needs": "user"}, a1)
    assert hs_run.wants_video({}, {}, {"id": "A"}, types.SimpleNamespace(video=False, record="x.mp4"))
    ln, ca, cb = {"id": "L"}, {"id": "A"}, {"id": "B"}
    assert hs_run.video_path(a0, "R", ln, ca, "", 1) == os.path.join("R", "L_A.mp4")
    ar = types.SimpleNamespace(record=os.path.join(tmp, "f.mp4"))
    assert hs_run.video_path(ar, "R", ln, ca, "", 1) == os.path.join(tmp, "f.mp4")
    assert hs_run.video_path(ar, "R", ln, cb, "", 1) == os.path.join(tmp, "f_B.mp4")
    assert hs_run.video_path(types.SimpleNamespace(record=tmp), "R", ln, ca, "i2", 2) == os.path.join(tmp, "L_A_i2.mp4")
    print("record: kit switches ok")
    print("record selftest ok")


# ----------------------------------------------------------------------------------------------------------- CLI
def add_args(s):
    g = s.add_mutually_exclusive_group()
    g.add_argument("--window", help="a part of the window title (the largest match)")
    g.add_argument("--pid", dest="rec_pid", type=int, help="the process's largest window, and its audio")
    g.add_argument("--hwnd", type=lambda v: int(v, 0))
    g.add_argument("--build", action="store_true", help="(re)build the helper and pick the encoder")
    g.add_argument("--list", action="store_true", help="visible windows with their pids")
    s.add_argument("--out", help="the MP4 (default work/recordings/<window>_<time>.mp4)")
    s.add_argument("--seconds", type=float, help="stop after this long (default: Ctrl+C)")
    s.add_argument("--fps", type=int, default=30)
    s.add_argument("--encoder", default="auto", choices=["auto"] + sorted(ENCODERS))
    s.add_argument("--no-audio", action="store_true")


def run(args):
    why = unavailable(args.build) if (args.build or not args.list) else None
    if why:
        print("FAIL record: " + why)
        return 1
    if args.build:
        build(force=True)
        print("encoder: %s" % pick_encoder()[0])
        return 0
    if args.list:
        for h, p, t, a in windows():
            if t:
                print("hwnd 0x%X  pid %d  %s" % (h, p, t))
        return 0
    pid = args.rec_pid or getattr(args, "pid", None)
    if not (args.window or pid or args.hwnd):
        args.window = "openhod"                   # (default: the game)
    hwnd, pid = find_window(args.window, pid, args.hwnd)
    if not hwnd and args.window == "openhod":   # (a build from before train-23 has another title)
        args.window = "harmonyrecomp"
        hwnd, pid = find_window(args.window, pid, args.hwnd)
    if not hwnd:
        raise SystemExit("record: no such window")
    out = args.out or os.path.join(ROOT, "work", "recordings", "%s_%s.mp4" % (
        "".join(c if c.isalnum() else "_" for c in (args.window or "pid%d" % pid))[:40], time.strftime("%Y%m%d_%H%M%S")))
    r = Recorder(hwnd, 0 if args.no_audio else pid, out, args.fps, args.seconds, args.encoder).start()
    print("recording 0x%X (pid %d) -> %s%s" % (hwnd, pid, r.out, "" if args.seconds else "  (Ctrl+C to stop)"))
    try:
        while r.running():
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    st = r.stop()
    print(summary(st))
    return 0 if st.get("ok") else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--selftest"]:
        selftest()
        return 0
    p = argparse.ArgumentParser(prog="hs_record.py")
    add_args(p)
    return run(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
