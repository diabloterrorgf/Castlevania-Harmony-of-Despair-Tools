"""hodsense part 15: the game's own audio, captured, and which voice it played. A machine verdict where a check used
to say "by ear".

  hodsense.py listen --seconds 6 [--wav out.wav] [--rate 16000] [--pid N]       capture the game's audio (only that
                                                                                process tree, never other programs)
  hodsense.py listen --seconds 600 --wav C:\\share\\out\\a.wav --detach         the same in a child process (returns
                                                                                at once: a box-side capture while the
                                                                                kit goes on)
  hodsense.py listen --wav a.wav --match soma:28,29,83 [--min 8]             which of those voices a capture holds
                                                                                (soma: alone = every voice of his)
  hodsense.py --selftest audio                                                 offline: the matcher on synthetic
                                                                                mixes (and on the player's own voice
                                                                                bank when the game files are there)

Capture: Windows process loopback (ActivateAudioInterfaceAsync on VAD\\Process_Loopback with the game's pid,
AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK, include the process tree) [docs MS, Windows 10 2004+]. The stream is
asked for 16-bit PCM at the capture rate (AUTOCONVERTPCM). Gaps (the game silent) are filled with silence from the
packets' QPC time, so a capture is as long as the wall-clock time it covered. Plain ctypes, nothing installed.

Match: the reference is the cue's own wave from the player's game files (hodlib.charviewer: the character's voice
table id -> cue name, sound_wav -> WAV through the tools' ffmpeg; nothing of the game is in the tools). Both sides
become log energies in 32 bands (120-7000 Hz, 32 ms frames, 10 ms hop); the score at each offset is the correlation of
the reference's band-centred pattern with the capture's window (1.0 = the same sound; music or effects mixed under
lower it). The game's voice events may change pitch at random (XACT PlayWave variation, type 4 [code
gamesounds._first_wave]), so each reference is also tried 3% and 6% faster and slower. `detect` lists the
non-overlapping offsets where one reference scores at least `min`, best first.
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import struct
import subprocess
import sys
import threading
import time
import wave

from hs_sound import HRESULT, _call, _guid, _release

IID_UNKNOWN = "00000000-0000-0000-C000-000000000046"
IID_HANDLER = "41D949AB-9862-444A-80F6-C261334DA5EB"     # IActivateAudioInterfaceCompletionHandler
IID_AGILE = "94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90"       # IAgileObject (the handler is called on a worker thread)
IID_CLIENT = "1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"      # IAudioClient
IID_CAPTURE = "C8ADBD64-E71E-48A0-A4DE-185C395CD317"     # IAudioCaptureClient
VAD_LOOPBACK = "VAD\\Process_Loopback"
E_NOINTERFACE = -2147467262
STREAM_FLAGS = 0x00020000 | 0x00040000 | 0x80000000 | 0x08000000   # loopback, event, auto-convert PCM, good SRC
SILENT = 0x2
RATE = 16000
REF_RATE = 16000
SPEEDS = (0.94, 0.97, 1.0, 1.03, 1.06)
FLOOR = 5.0          # (log10 units under the loudest band value)


class PROPVARIANT(ctypes.Structure):   # (VT_BLOB: cbSize at +8, pBlobData at +16 on x64)
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort),
                ("cb", ctypes.c_ulong), ("pad", ctypes.c_ulong), ("p", ctypes.c_void_p)]


class LOOPBACK(ctypes.Structure):      # AUDIOCLIENT_ACTIVATION_PARAMS with the process loopback member
    _fields_ = [("kind", ctypes.c_int), ("pid", wt.DWORD), ("mode", ctypes.c_int)]


class WFX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("tag", wt.WORD), ("ch", wt.WORD), ("rate", wt.DWORD), ("avg", wt.DWORD), ("align", wt.WORD),
                ("bits", wt.WORD), ("cb", wt.WORD)]


QI_T = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
REF_T = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
DONE_T = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, ctypes.c_void_p)


class _Handler:
    """A static COM object for ActivateAudioInterfaceAsync: answers IUnknown / the handler / IAgileObject, keeps the
    activation's result (hr, interface) and sets an event."""

    def __init__(self):
        self.done, self.hr, self.client = threading.Event(), None, None
        ok = {bytes(_guid(x)) for x in (IID_UNKNOWN, IID_HANDLER, IID_AGILE)}

        def qi(this, riid, ppv):
            if ctypes.string_at(riid, 16) in ok:
                ppv[0] = this
                return 0
            ppv[0] = None
            return E_NOINTERFACE

        def completed(this, op):
            hr, unk = HRESULT(), ctypes.c_void_p()
            r = _call(op, 3, ctypes.byref(hr), ctypes.byref(unk),
                      argtypes=(ctypes.POINTER(HRESULT), ctypes.POINTER(ctypes.c_void_p)))
            self.hr, self.client = (r if r else hr.value), unk.value
            self.done.set()
            return 0
        self.fns = (QI_T(qi), REF_T(lambda this: 1), REF_T(lambda this: 1), DONE_T(completed))
        self.vtbl = (ctypes.c_void_p * 4)(*[ctypes.cast(f, ctypes.c_void_p).value for f in self.fns])
        self.obj = ctypes.c_void_p(ctypes.addressof(self.vtbl))

    @property
    def ptr(self):
        return ctypes.addressof(self.obj)


class ProcessCapture:
    """start() / stop() -> (rate, bytes of 16-bit mono PCM) of one process tree's audio."""

    def __init__(self, pid, rate=RATE):
        self.pid, self.rate = pid, rate
        self.buf, self.err, self.ready, self.stop_ev = bytearray(), None, threading.Event(), threading.Event()
        self.th = None
        self.channels = 1

    def start(self, timeout=5.0):
        self.th = threading.Thread(target=self._run, daemon=True)
        self.th.start()
        if not self.ready.wait(timeout):
            raise OSError("process loopback: no answer in %.0f s" % timeout)
        if self.err:
            raise OSError(self.err)
        return self

    def stop(self):
        self.stop_ev.set()
        if self.th:
            self.th.join(5)
        if self.err and not self.buf:
            raise OSError(self.err)
        return self.rate, bytes(self.buf)

    def _activate(self):
        h = _Handler()
        params = LOOPBACK(1, self.pid, 0)     # (PROCESS_LOOPBACK, include the target's process tree)
        pv = PROPVARIANT(vt=65, cb=ctypes.sizeof(params), p=ctypes.addressof(params))   # (VT_BLOB)
        fn = ctypes.WinDLL("Mmdevapi").ActivateAudioInterfaceAsync
        fn.argtypes = [wt.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(PROPVARIANT), ctypes.c_void_p,
                       ctypes.POINTER(ctypes.c_void_p)]
        fn.restype = HRESULT
        op = ctypes.c_void_p()
        hr = fn(VAD_LOOPBACK, _guid(IID_CLIENT), ctypes.byref(pv), h.ptr, ctypes.byref(op))
        if hr:
            raise OSError("ActivateAudioInterfaceAsync 0x%08X" % (hr & 0xFFFFFFFF))
        if not h.done.wait(5):
            raise OSError("process loopback activation did not complete")
        _release(op.value)
        if h.hr or not h.client:
            raise OSError("process loopback activation 0x%08X (pid %d)" % ((h.hr or 0) & 0xFFFFFFFF, self.pid))
        return h.client

    def _init(self, client, ch):
        f = WFX(1, ch, self.rate, self.rate * 2 * ch, 2 * ch, 16, 0)
        return _call(client, 3, 0, STREAM_FLAGS, 2000000, 0, ctypes.byref(f), None,
                     argtypes=(ctypes.c_int, wt.DWORD, ctypes.c_longlong, ctypes.c_longlong, ctypes.c_void_p,
                               ctypes.c_void_p))

    def _run(self):
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateEventW.restype = wt.HANDLE
        k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        client = cap = ev = None
        try:
            try:
                ctypes.OleDLL("ole32").CoInitializeEx(None, 0)
            except OSError:
                pass
            client = self._activate()
            hr = self._init(client, 1)
            if hr:                         # (mono refused: stereo, then the left channel is kept)
                _release(client)
                client = self._activate()
                hr = self._init(client, 2)
                self.channels = 2
            if hr:
                raise OSError("IAudioClient.Initialize 0x%08X" % (hr & 0xFFFFFFFF))
            ev = k32.CreateEventW(None, False, False, None)
            _call(client, 13, ev, argtypes=(wt.HANDLE,))
            c = ctypes.c_void_p()
            hr = _call(client, 14, _guid(IID_CAPTURE), ctypes.byref(c),
                       argtypes=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)))
            if hr or not c.value:
                raise OSError("GetService(IAudioCaptureClient) 0x%08X" % (hr & 0xFFFFFFFF))
            cap = c.value
            q, fq = ctypes.c_longlong(), ctypes.c_longlong()
            k32.QueryPerformanceFrequency(ctypes.byref(fq))
            k32.QueryPerformanceCounter(ctypes.byref(q))
            t0 = q.value * 10000000 // fq.value        # (100 ns units, as GetBuffer's QPC position)
            hr = _call(client, 10)
            if hr:
                raise OSError("IAudioClient.Start 0x%08X" % (hr & 0xFFFFFFFF))
            self.ready.set()
            frame = 2 * self.channels
            while not self.stop_ev.is_set():
                k32.WaitForSingleObject(ev, 100)
                while True:
                    n = ctypes.c_uint32()
                    if _call(cap, 5, ctypes.byref(n), argtypes=(ctypes.POINTER(ctypes.c_uint32),)) or not n.value:
                        break
                    data, frames, flags = ctypes.c_void_p(), ctypes.c_uint32(), wt.DWORD()
                    dev, qpc = ctypes.c_uint64(), ctypes.c_uint64()
                    if _call(cap, 3, ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), ctypes.byref(dev),
                             ctypes.byref(qpc), argtypes=(ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_uint32),
                                                          ctypes.POINTER(wt.DWORD), ctypes.POINTER(ctypes.c_uint64),
                                                          ctypes.POINTER(ctypes.c_uint64))):
                        break
                    at = max(0, (qpc.value - t0) * self.rate // 10000000) if qpc.value else len(self.buf) // 2
                    if at * 2 > len(self.buf) + 2 * self.rate // 25:       # (a gap over 40 ms: silence up to it)
                        self.buf.extend(bytes(at * 2 - len(self.buf)))
                    if flags.value & SILENT or not data.value:
                        self.buf.extend(bytes(2 * frames.value))
                    else:
                        raw = ctypes.string_at(data.value, frame * frames.value)
                        self.buf.extend(raw if self.channels == 1 else _left(raw))
                    _call(cap, 4, frames.value, argtypes=(ctypes.c_uint32,))
            _call(client, 11)
        except Exception as e:  # noqa: BLE001  (the reason goes to start() / stop())
            self.err = "%s: %s" % (type(e).__name__, e)
            self.ready.set()
        finally:
            _release(cap)
            _release(client)
            if ev:
                k32.CloseHandle(ev)


def _left(raw):
    import array
    a = array.array("h")
    a.frombytes(raw)
    return a[0::2].tobytes()


def record(pid, seconds, rate=RATE):
    c = ProcessCapture(pid, rate).start()
    time.sleep(seconds)
    return c.stop()


def write_wav(path, rate, pcm):
    """Written whole under a temporary name, then renamed: a reader waiting for the file never sees half of it."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part"
    with wave.open(tmp, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    os.replace(tmp, path)
    return path


def read_wav(path_or_bytes):
    """(rate, float32 mono -1..1) of a 16-bit PCM WAV (the first channel)."""
    import io
    import numpy as np
    f = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else open(path_or_bytes, "rb")
    with f, wave.open(f, "rb") as w:
        n, ch, sw, rate = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw != 2:
        raise ValueError("only 16-bit WAV")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    return rate, x[::ch] if ch > 1 else x


# ------------------------------------------------------------------------------------------------ matching
def resample(x, rate, to=REF_RATE, speed=1.0):
    """x at `rate` -> `to` Hz, played `speed` times faster (pitch and length, as a pitch variation does)."""
    import numpy as np
    if not len(x):
        return x
    n = max(1, int(round(len(x) * to / (rate * speed))))
    return np.interp(np.arange(n) * (rate * speed / to), np.arange(len(x)), x).astype(np.float32)


_BANDS = {}


def features(x, sr=REF_RATE, frame=512, hop=160):
    """(frames, 32) log10 band energies."""
    import numpy as np
    if len(x) < frame:
        x = np.concatenate([x, np.zeros(frame - len(x), np.float32)])
    n = 1 + (len(x) - frame) // hop
    idx = np.arange(frame)[None, :] + hop * np.arange(n)[:, None]
    mag = np.abs(np.fft.rfft(x[idx] * np.hanning(frame).astype(np.float32), axis=1)) ** 2
    if (sr, frame) not in _BANDS:
        edges = np.geomspace(120, min(7000, sr / 2 - 1), 33)
        bins = np.fft.rfftfreq(frame, 1.0 / sr)
        m = np.zeros((len(bins), 32), np.float32)
        for b in range(32):
            sel = (bins >= edges[b]) & (bins < edges[b + 1])
            if not sel.any():
                sel[np.argmin(np.abs(bins - (edges[b] + edges[b + 1]) / 2))] = True
            m[sel, b] = 1.0
        _BANDS[(sr, frame)] = m
    f = np.log10(1e-9 + mag @ _BANDS[(sr, frame)])
    return np.maximum(f, f.max() - FLOOR)     # (a 50 dB range: silence and hiss don't make up the pattern)


def trim(f, below=4.0):
    """Features without the leading and trailing frames 40 dB under the loudest one (a reference's silent ends)."""
    import numpy as np
    e = f.max(axis=1)
    keep = np.nonzero(e >= e.max() - below)[0]
    return f[keep[0]:keep[-1] + 1] if len(keep) else f


def score_curve(ref_f, cap_f):
    """Correlation of the reference's band-centred pattern with each capture window: array over frame offsets."""
    import numpy as np
    tr, tc = len(ref_f), len(cap_f)
    if tc < tr:
        cap_f = np.concatenate([cap_f, np.full((tr - tc, cap_f.shape[1]), -9.0, np.float32)])
        tc = tr
    r = ref_f - ref_f.mean(axis=0)
    rn = float((r * r).sum())
    if rn <= 0:
        return np.zeros(tc - tr + 1)
    n = 1 << int(np.ceil(np.log2(tc + tr)))
    num = np.fft.irfft((np.fft.rfft(cap_f, n, axis=0) * np.conj(np.fft.rfft(r, n, axis=0))).sum(axis=1), n)[:tc - tr + 1]
    c1 = np.concatenate([np.zeros((1, cap_f.shape[1])), np.cumsum(cap_f, axis=0)])
    c2 = np.concatenate([np.zeros((1, cap_f.shape[1])), np.cumsum(cap_f.astype(np.float64) ** 2, axis=0)])
    s1, s2 = c1[tr:] - c1[:-tr], c2[tr:] - c2[:-tr]
    den = (s2 - s1 * s1 / tr).sum(axis=1)
    return num / np.sqrt(rn * np.maximum(den, 0.1 * rn))   # (a near-flat window, e.g. silence at the floor: no match)


def resample_fft(x, rate, to=REF_RATE):
    """x at `rate` -> `to` Hz by the FFT (band-limited: keeps the waveform for the matched filter)."""
    import numpy as np
    if rate == to or not len(x):
        return np.asarray(x, np.float32)
    n = max(1, int(round(len(x) * to / rate)))
    X = np.fft.rfft(x)
    m = n // 2 + 1
    Y = np.zeros(m, complex)
    k = min(m, len(X))
    Y[:k] = X[:k]
    return (np.fft.irfft(Y, n) * (n / len(x))).astype(np.float32)


def wave_curve(ref, cap, cap_fft=None):
    """(curve, active): the normalised cross-correlation of the reference's samples with each capture window (the
    matched filter: 1.0 = the same samples at any volume; an unrelated sound or music stays near 0), and which windows
    hold sound (not near-silent: their spread is what chance reaches)."""
    import numpy as np
    tr, tc = len(ref), len(cap)
    if tc < tr:
        cap = np.concatenate([cap, np.zeros(tr - tc, np.float32)])
        tc = tr
    r = ref - ref.mean()
    rn = float((r.astype(np.float64) ** 2).sum())
    if rn <= 0:
        return np.zeros(tc - tr + 1), np.zeros(tc - tr + 1, bool)
    n = 1 << int(np.ceil(np.log2(tc + tr)))
    cf = cap_fft(n) if cap_fft else np.fft.rfft(cap, n)
    num = np.fft.irfft(cf * np.conj(np.fft.rfft(r, n)), n)[:tc - tr + 1]
    c2 = np.concatenate([[0.0], np.cumsum(cap.astype(np.float64) ** 2)])
    c1 = np.concatenate([[0.0], np.cumsum(cap.astype(np.float64))])
    s1, s2 = c1[tr:] - c1[:-tr], c2[tr:] - c2[:-tr]
    var = s2 - s1 * s1 / tr
    c = num / np.sqrt(rn * np.maximum(var, 1e-4 * rn))   # (a silent window: no match)
    live = var > 1e-4 * rn
    active = var > 0.01 * float(np.median(var[live])) if live.any() else live
    return c, active


class Refs:
    """Voice references by (character key, voice id): cue name, samples at REF_RATE (silent ends trimmed) and, for
    the spectral method, features at each speed."""

    def __init__(self, loader=None):
        self.loader = loader or _voice_wav
        self.cache = {}

    def get(self, char, vid):
        k = (char, int(vid))
        if k not in self.cache:
            got = self.loader(char, int(vid))
            if got is None:
                self.cache[k] = None
            else:
                cue, rate, x = got
                self.cache[k] = {"cue": cue, "rate": rate, "x": x, "wave": _trim_wave(resample_fft(x, rate)),
                                 "spec": None}
        r = self.cache[k]
        if r is not None and r["spec"] is None:
            r["spec"] = [trim(features(resample(r["x"], r["rate"], speed=s))) for s in SPEEDS]
        return r


def _trim_wave(x, below=0.01):
    import numpy as np
    loud = np.nonzero(np.abs(x) >= below * max(1e-9, float(np.abs(x).max())))[0]
    return x[loud[0]:loud[-1] + 1] if len(loud) else x


def _voice_wav(char, vid):
    """(cue, rate, samples) of a character's voice id from the player's own voice bank, or None."""
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from hodlib import charviewer as cv
    voices = cv.base_data(char)[0].get("voices") or {}
    cue = voices.get(str(vid))
    if not cue:
        return None
    try:
        rate, x = read_wav(cv.sound_wav(char, "@voice", cue))
    except cv.ViewError:        # (a name the module lists with no cue in the bank: the game plays nothing for it)
        return None
    return cue, rate, x


def _samples(cap):
    """(rate, float32 mono) of a capture: {"rate", "pcm"} / {"wav": path} / path / (rate, samples)."""
    import numpy as np
    if isinstance(cap, dict) and cap.get("pcm") is not None:
        return cap["rate"], np.frombuffer(cap["pcm"], dtype="<i2").astype(np.float32) / 32768.0
    if isinstance(cap, dict):
        return read_wav(cap["wav"])
    if isinstance(cap, str):
        return read_wav(cap)
    return cap


def capture_wave(cap):
    if isinstance(cap, dict) and cap.get("_x") is not None:
        return cap["_x"]
    rate, x = _samples(cap)
    y = resample_fft(x, rate)
    if isinstance(cap, dict):
        cap["_x"] = y
    return y


def capture_features(cap):
    if isinstance(cap, dict) and cap.get("_f") is not None:
        return cap["_f"]
    rate, x = _samples(cap)
    f = features(resample(x, rate))
    if isinstance(cap, dict):
        cap["_f"] = f
    return f


def _curves(cap, r, method):
    """[(curve, step seconds, length in steps, active windows or None)] of one reference."""
    if method == "spec":
        cf = capture_features(cap)
        return [(score_curve(f, cf), 0.01, len(f), None) for f in r["spec"]]
    x = capture_wave(cap)
    ffts = cap.setdefault("_F", {}) if isinstance(cap, dict) else {}

    def cap_fft(n):          # (one FFT of a long capture per transform size, shared by every reference)
        import numpy as np
        if n not in ffts:
            ffts.clear()
            ffts[n] = np.fft.rfft(x, n)
        return ffts[n]
    c, active = wave_curve(r["wave"], x, cap_fft)
    return [(c, 1.0 / REF_RATE, len(r["wave"]), active)]


MIN = {"wave": 12.0, "spec": 0.45}       # (default bars: wave is a prominence z (a 10-minute capture of music alone
                                         # reached z 8.4), spec a correlation; module notes)
MIN_WAVE_SCORE = 0.1     # (and a matched-filter peak must also reach this correlation: a tonal sound in a short,
                         # mostly silent capture reached z 12 at 0.087; true voices under loud stage music: 0.13+)


def _sigma(c, active=None):
    """The curve's robust spread (1.4826 x the median absolute deviation) over the windows that hold sound: what
    chance alone reaches, so a peak's prominence z = peak / sigma (music alone: z 5-6 on the game's own BGM,
    2026-12-06 bench). Silent windows are left out: their flat zeros would make any chance peak look prominent."""
    import numpy as np
    if active is not None and active.sum() >= 50:
        c = c[active]
    return max(1e-3, 1.4826 * float(np.median(np.abs(c - np.median(c)))))


def voice_ids(char):
    """Every voice id the character's voice table names (the player's own module and bank)."""
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from hodlib import charviewer as cv
    return sorted(int(k) for k in (cv.base_data(char)[0].get("voices") or {}))


def scores(cap, char, ids, refs, method="wave"):
    """[{id, cue, score, z, t}] best first: each voice id's best score anywhere in the capture (t: seconds); ids None:
    all the character's voices."""
    ids = voice_ids(char) if ids is None else ids
    out = []
    for vid in ids:
        r = refs.get(char, vid)
        if r is None:
            continue
        best, at, z = -1.0, 0.0, 0.0
        for c, step, _, active in _curves(cap, r, method):
            i = int(c.argmax())
            if c[i] > best:
                best, at, z = float(c[i]), i * step, float(c[i]) / _sigma(c, active)
        out.append({"id": int(vid), "cue": r["cue"], "score": round(best, 3), "z": round(z, 1), "t": round(at, 2)})
    key = "z" if method == "wave" else "score"
    return sorted(out, key=lambda d: -d[key])


def detect(cap, char, ids, refs, min_score=None, method="wave"):
    """[{id, cue, score, t}] in time order: offsets where a reference scores >= min_score, the best one where several
    overlap (each found sound blocks its own length)."""
    import numpy as np
    min_score = MIN[method] if min_score is None else min_score
    ids = voice_ids(char) if ids is None else ids
    cands = []
    for vid in ids:
        r = refs.get(char, vid)
        if r is None:
            continue
        cs = _curves(cap, r, method)
        m = max(len(c) for c, _, _, _ in cs)
        best = np.full(m, -1.0)
        for c, _, _, _ in cs:
            best[:len(c)] = np.maximum(best[:len(c)], c)
        if method == "wave":
            raw = best
            best = best / _sigma(best, cs[0][3])
            best = np.where(raw >= MIN_WAVE_SCORE, best, 0.0)
        step, length = cs[0][1], cs[0][2]
        w = max(3, int(0.03 / step))
        for i in np.nonzero(best >= min_score)[0]:
            if best[i] >= best[max(0, i - w):i + w + 1].max():
                cands.append((float(best[i]), int(i), length, step, int(vid), r["cue"]))
    taken, out = [], []
    for s, i, length, step, vid, cue in sorted(cands, reverse=True):
        t0, t1 = i * step, (i + length) * step
        if any(t0 < b1 and b0 < t1 for b0, b1 in taken):
            continue
        taken.append((t0, t1))
        out.append({"id": vid, "cue": cue, ("z" if method == "wave" else "score"): round(s, 3 if method == "spec" else 1),
                    "t": round(t0, 2)})
    return sorted(out, key=lambda d: d["t"])


def voice(cap, char, ids, refs, min_score=None, margin=None, method="wave"):
    """The one voice id the capture holds among ids (best score >= min_score and clearly above the next), else None."""
    min_score = MIN[method] if min_score is None else min_score
    s = scores(cap, char, ids, refs, method)
    if method == "wave":    # (z: the best clears the bar and the next one stays under it and under 80% of the best)
        margin = 0.8 if margin is None else margin
        s = [d for d in s if d["score"] >= MIN_WAVE_SCORE] + [d for d in s if d["score"] < MIN_WAVE_SCORE]
        if s and s[0]["z"] >= min_score and s[0]["score"] >= MIN_WAVE_SCORE and (
                len(s) == 1 or s[1]["z"] < min_score or s[1]["score"] < MIN_WAVE_SCORE or s[1]["z"] <= margin * s[0]["z"]):
            return s[0]["id"]
        return None
    margin = 0.05 if margin is None else margin
    if s and s[0]["score"] >= min_score and (len(s) == 1 or s[0]["score"] - s[1]["score"] >= margin):
        return s[0]["id"]
    return None


def tones(cap, hz, share=0.3, min_len=0.25, frame=0.1, hop=0.05):
    """[(start s, length s)] where a pure tone at hz is in a capture: frames whose spectral power within 12 Hz of hz is
    at least `share` of the whole frame's power (and not silence), joined, kept when >= min_len. For test tones of
    different pitch (E236b: hurt 440, death 660, shot 880) that may sound under swing noise."""
    import numpy as np
    rate, x = _samples(cap)
    n, step = int(rate * frame), int(rate * hop)
    if n <= 0 or len(x) < n:
        return []
    win = np.hanning(n)
    bins = np.fft.rfftfreq(n, 1.0 / rate)
    near = np.abs(bins - hz) <= 12.0
    hits = []
    for i in range(0, len(x) - n + 1, step):
        seg = x[i:i + n]
        if float(np.sqrt((seg ** 2).mean())) < 0.01:
            continue
        pw = np.abs(np.fft.rfft(seg * win)) ** 2
        if float(pw[near].sum()) >= share * float(pw.sum()):
            hits.append(i / float(rate))
    out = []
    for t in hits:
        if out and t - (out[-1][0] + out[-1][1] - frame) <= hop * 1.5:
            out[-1][1] = t - out[-1][0] + frame
        else:
            out.append([t, frame])
    return [(round(s, 2), round(ln, 2)) for s, ln in out if ln >= min_len]


def loudness(cap, window=1.0):
    """[rms of each window seconds] of a capture (0..1): music gaps and silence show as near 0."""
    import numpy as np
    rate, x = _samples(cap)
    n = int(rate * window)
    k = len(x) // n
    return [round(float(np.sqrt((x[i * n:(i + 1) * n] ** 2).mean())), 4) for i in range(k)]


# ------------------------------------------------------------------------------------------------ game sounds
# The game's own sound effects (hodlib.gamesounds' numbers: the id the exe's sound call 82250AD8 takes, e.g. 8-14
# SE_PL_LAND_1..6 / SE_PL_LANDING, the landing a player module queues). Their cues vary the pitch at random (XACT
# type 4 PlayWave, -100..+100 cents in SE_PL_LAND_1's event), so each reference is tried at SE_SPEEDS.
SE_SPEEDS = tuple(round(0.94 + 0.0025 * i, 4) for i in range(49))
# Both sides are whitened first (SE_WHITEN: an FIR from the capture's own average spectrum), so the matched filter
# weighs each band by how little music is in it. Unwhitened, stage music (2/3 of its energy under 400 Hz) swamped the
# landing thud (3/4 of it 400-1600 Hz, played about 12 dB under the music): the real nathan_ndj capture of 2026-12-07
# (NDJ2DR) held its one SE_PL_LAND_1 at 1.804 s with a whitened corr 0.254, z 12.9, unwhitened not even among the
# top 4 peaks (<= 0.14), so every case listed none.
SE_WHITEN = 512           # (taps: 32 ms at REF_RATE, 31 Hz bands)
SE_MIN, SE_Z = 0.18, 9.0  # (a copy's whitened correlation and prominence z, both needed. That capture: the copy
                          # 0.254 / 12.9; a second copy put in 17 ms after it at another pitch, 0.20-0.24 / 10.7-12.5;
                          # the best other find in the landing window (no copy) 0.136 / 7.3; time-reversed landing
                          # cues (no copy anywhere) over 78 windows of five stage captures: corr >= 0.18 with
                          # z >= 9 in 6, all from a capture full of enemy hit and death sounds)
SE_MERGE, SE_NEAR, SE_SHARE = 0.004, 0.1, 0.35   # (a find within SE_MERGE s of an earlier copy of the same sound, or
                          # within SE_NEAR s and under SE_SHARE of its amplitude, is that copy's remainder: a pitch
                          # between the grid's steps leaves one; two plays of one cue have like amplitudes)


def _se_wav(n):
    """(cue, rate, samples) of game sound n from the player's own SE_Presets bank, or None."""
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from hodlib import charviewer as cv
    from hodlib import gamesounds
    cue = gamesounds.name_of(int(n))
    if not cue:
        return None
    try:
        rate, x = read_wav(cv.sound_wav("se", "@se", cue))
    except cv.ViewError:        # (a number whose name has no cue in the bank: the game plays nothing for it)
        return None
    return cue, rate, x


def _whitener(x, taps=SE_WHITEN):
    """A zero-phase FIR (`taps` long, unit energy) that flattens x's average spectrum (Welch, half-overlapping Hann
    frames; a floor at 1e-3 of the median band keeps near-empty bands from being blown up)."""
    import numpy as np
    win = np.hanning(taps)
    p, k = np.zeros(taps // 2 + 1), 0
    for i in range(0, len(x) - taps + 1, taps // 2):
        p += np.abs(np.fft.rfft(x[i:i + taps] * win)) ** 2
        k += 1
    if not k:
        h = np.zeros(taps)
        h[taps // 2] = 1.0
        return h
    p /= k
    h = np.fft.fftshift(np.fft.irfft(1.0 / np.sqrt(p + 1e-3 * float(np.median(p)) + 1e-20), taps)) * win
    return h / np.sqrt(float((h * h).sum()))


def _fir(x, h, full=False):
    """x filtered by h through the FFT: the full convolution, or (full=False) the part centred on x (len(x))."""
    import numpy as np
    m = len(x) + len(h) - 1
    n = 1 << int(np.ceil(np.log2(max(m, 1))))
    y = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)[:m]
    return y if full else y[len(h) // 2:len(h) // 2 + len(x)]


def se_copies(cap, ids, start=0.0, end=None, min_corr=SE_MIN, min_z=SE_Z, most=8, loader=None):
    """[{id, cue, t, speed, corr, z, amp}] in time order: every copy of game sounds `ids` in the capture (from `start`
    to `end` seconds), one at a time (matching pursuit): the best (sound, speed, offset) by the matched filter, then
    its least-squares share is taken out of the capture and the next best is looked for, until none reaches both
    min_corr and min_z. Capture and references are whitened by the capture's own spectrum first (SE_WHITEN; corr is
    the whitened correlation). "Best" is the most prominent (z). So one sound queued twice a frame apart (two copies
    17 ms apart, mixed into one thud) counts 2. A find near an earlier copy of the same sound that is that copy's
    remainder (SE_MERGE, SE_NEAR, SE_SHARE) is taken out but not listed. A reference must fit inside start..end: give
    the window the longest sound's length."""
    import numpy as np
    x = np.asarray(capture_wave(cap), np.float64)
    h = _whitener(x)
    half = len(h) // 2      # (a whitened reference starts half the filter before its sound)
    a0 = max(0, int(start * REF_RATE))
    a1 = len(x) if end is None else min(len(x), int(end * REF_RATE))
    res = _fir(x, h)[a0:a1].copy()
    refs = []
    for n in ids:
        got = (loader or _se_wav)(n)
        if got is None:
            continue
        cue, rate, w = got
        base = resample_fft(w, rate)
        for s in SE_SPEEDS:
            r = _fir(_trim_wave(resample(base, REF_RATE, speed=s)).astype(np.float64), h, full=True)
            refs.append((int(n), cue, s, r - r.mean()))
    out = []
    for _ in range(most * 3):
        ffts = {}

        def cap_fft(m):
            if m not in ffts:
                ffts[m] = np.fft.rfft(res, m)
            return ffts[m]
        best = None
        for n, cue, s, r in refs:
            if len(r) > len(res):
                continue
            c, active = wave_curve(r, res, cap_fft)
            i = int(c.argmax())
            if c[i] < min_corr:
                continue
            z = float(c[i]) / _sigma(c, active)   # (the most prominent first: z weighs a long cue's lower peak fairly)
            if best is None or z > best[1]:
                best = (float(c[i]), z, i, n, cue, s, r)
        if best is None:
            break
        corr, z, i, n, cue, s, r = best
        if z < min_z:
            break
        amp = float(res[i:i + len(r)] @ r / (r @ r))
        res[i:i + len(r)] -= amp * r
        t = (a0 + i + half) / REF_RATE
        if any(d["id"] == n and (abs(d["t"] - t) < SE_MERGE or (abs(d["t"] - t) < SE_NEAR and
                                                                  abs(amp) < SE_SHARE * abs(d["amp"]))) for d in out):
            continue
        out.append({"id": n, "cue": cue, "t": round(t, 4), "speed": s, "corr": round(corr, 3), "z": round(z, 1),
                    "amp": round(amp, 3)})
        if len(out) >= most:
            break
    return sorted(out, key=lambda d: d["t"])


# The player module's sound queue, read in memory (Simon's module, the base class's code: 0x1D9C8 appends an id,
# ctrl vtable entry 278 (0x14820) hands the exe the next one (824470B8 -> 82453918 -> 82250AD8, the sound at the
# player), and ctrl vtable entry 2 (0x11E48) empties it as the next update starts): a vector of u32 sound ids at
# ctrl+812 (begin) / ctrl+816 (end). Read between two updates it holds what the last update queued.
SQ_BEGIN, SQ_END, SQ_MOST = 812, 816, 32


def sound_queue(m, ctrl):
    """[ids] the player's last update queued (m: a memory reader with read(addr, n) -> bytes or None), or None."""
    if not ctrl:
        return None
    raw = m.read(ctrl + SQ_BEGIN, 8)
    if raw is None:
        return None
    b, e = struct.unpack(">II", raw)
    if e < b or (e - b) % 4 or (e - b) // 4 > SQ_MOST:
        return None
    n = (e - b) // 4
    if not n:
        return []
    raw = m.read(b, 4 * n)
    return list(struct.unpack(">%dI" % n, raw)) if raw is not None else None


def queued_frames(w, ids, key=("state", "ctrl+568:f")):
    """[(t, state, queue)] of the updates in watch w (samples with "sound_queue" and the `key` fields: state and time
    in state tell two updates apart; one update sampled twice counts once) whose queue held one of `ids`."""
    out, seen = [], set()
    for s in w or ():
        q = s.get("sound_queue") or []
        if not any(i in q for i in ids):
            continue
        k = tuple(s.get(f) for f in key) + (tuple(q),)
        if k in seen:
            continue
        seen.add(k)
        out.append((s.get("t"), s.get("state"), q))
    return out


def clusters(copies, gap=0.05):
    """copies (se_copies' list) grouped where each starts within `gap` s of the previous: [[copy, ...], ...]; one
    landing's thuds are one group."""
    out = []
    for d in sorted(copies, key=lambda d: d["t"]):
        if out and d["t"] - out[-1][-1]["t"] <= gap:
            out[-1].append(d)
        else:
            out.append([d])
    return out


FOUND_IN = 0.3


def find_in(cap, track, seconds=4.0):
    """Where the capture's loudest stretch (`seconds`) sits inside a long known track (a WAV path or (rate, samples)):
    {"score", "z", "t"}: score >= FOUND_IN means the capture is that track's audio (e.g. the stage music is the test
    track); a different piece of music stays well under it."""
    import numpy as np
    x = capture_wave(cap)
    n = int(seconds * REF_RATE)
    if len(x) < n:
        return {"score": 0.0, "z": 0.0, "t": None}
    e = np.convolve(x.astype(np.float64) ** 2, np.ones(REF_RATE // 4), "valid")[::REF_RATE // 4]
    best = int(np.argmax([e[i:i + int(seconds * 4)].sum() for i in range(max(1, len(e) - int(seconds * 4)))]))
    seg = x[best * (REF_RATE // 4):best * (REF_RATE // 4) + n]
    rate, y = (read_wav(track) if isinstance(track, str) else track)
    c, active = wave_curve(seg, resample_fft(y, rate))
    i = int(c.argmax())
    return {"score": round(float(c[i]), 3), "z": round(float(c[i]) / _sigma(c, active), 1), "t": round(i / REF_RATE, 2)}


def crush_start(char, partner, flag, table=None):
    """The voice id the character's state 34 should play [code, charviewer scan cases]: 81 + partner when ctrl+0x2A8
    (partner) is a case of this character, else 28 when byte ctrl+0x290 (flag) is set, else 29."""
    cases = table if table is not None else _crush_cases(char, 34)
    for vid, when in cases:
        if "(ctrl+0x2A8 = %d)" % partner in when:
            return vid
    want = "set" if flag else "clear"
    return next((vid for vid, when in cases if when.endswith("ctrl+0x290 " + want)), 28 if flag else 29)


def crush_stage(char, index, table=None):
    """State 36's voice id for ctrl+0x29C = index (cases 18-25, 27) [code], or None."""
    cases = table if table is not None else _crush_cases(char, 36)
    return next((vid for vid, when in cases if when == "ctrl+0x29C = %d" % index), None)


def _crush_cases(char, state):
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if tools not in sys.path:
        sys.path.insert(0, tools)
    from hodlib import charviewer as cv
    for s in cv.states_table()["characters"][char]["states"]:
        if s.get("id") == state:
            for snd in (s.get("scan") or {}).get("sounds") or []:
                if snd.get("kind") == "voice" and snd.get("cases"):
                    return [tuple(c) for c in snd["cases"]]
    return []


CRUSH_START_IDS = [28, 29] + list(range(82, 93))
CRUSH_STAGE_IDS = [18, 19, 20, 21, 22, 23, 24, 25, 27]


# ------------------------------------------------------------------------------------------------ command
def add_parser(sub):
    s = sub.add_parser("listen", help="capture the game's own audio; which voice it played")
    s.add_argument("--seconds", type=float, default=0, help="capture this long (0: --wav is an existing capture)")
    s.add_argument("--wav", help="write the capture here (or read it, with --seconds 0)")
    s.add_argument("--rate", type=int, default=RATE)
    s.add_argument("--detach", action="store_true", help="capture in a child process and return at once")
    s.add_argument("--match", help="CHAR:ID,ID,... voices to look for (e.g. soma:28,29,83)")
    s.add_argument("--min", type=float, help="the score bar (default: %s)" % MIN)
    s.add_argument("--method", choices=["wave", "spec"], default="wave",
                   help="wave: the matched filter (the exact samples; voices play unpitched); spec: band patterns "
                        "(tolerates a pitch change)")


def cmd(args):
    if args.detach:
        if not args.wav or not args.seconds:
            raise SystemExit("listen --detach needs --seconds and --wav")
        here = os.path.dirname(os.path.abspath(__file__))
        if os.path.isfile(args.wav):    # (an older capture of the same name: a waiting reader must not take it)
            os.remove(args.wav)
        if "__compiled__" in globals():   # (hodtools: the program itself, its hodsense command)
            c = [sys.argv[0], "hodsense"]
        else:
            c = [sys.executable, "-I", os.path.join(here, "hodsense.py")]
        c += ["--pid", str(_pid(args)), "listen", "--seconds", str(args.seconds), "--wav", os.path.abspath(args.wav),
              "--rate", str(args.rate)]
        p = subprocess.Popen(c, cwd=here, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=0x00000008 | 0x00000200)   # (detached, own group)
        print(json.dumps({"detached": p.pid, "wav": os.path.abspath(args.wav), "seconds": args.seconds}))
        return 0
    if args.seconds:
        rate, pcm = record(_pid(args), args.seconds, args.rate)
        cap = {"rate": rate, "pcm": pcm}
        if args.wav:
            write_wav(args.wav, rate, pcm)
    elif args.wav:
        cap = {"wav": args.wav}
    else:
        raise SystemExit("listen: --seconds to capture, or --wav to read a capture")
    out = {"wav": args.wav}
    try:
        lv = loudness(cap)
    except ImportError:          # (the sandbox's Python has no numpy: the capture is the result, judged on the host)
        print(json.dumps(dict(out, seconds=round(len(cap.get("pcm") or b"") / 2.0 / cap.get("rate", RATE), 1))))
        return 0
    out["seconds"] = round(len(loudness(cap, 0.1)) / 10.0, 1)
    out["rms_max"], out["loud_fraction"] = (max(lv) if lv else 0.0), (sum(v > 0.005 for v in lv) / len(lv) if lv else 0.0)
    if args.match:
        char, _, ids = args.match.partition(":")
        refs = Refs()
        ids = [int(i, 0) for i in ids.split(",") if i] or None
        out["scores"] = scores(cap, char, ids, refs, args.method)[:6]
        out["detected"] = detect(cap, char, ids, refs, args.min, args.method)
    print(json.dumps(out))
    return 0


def _pid(args):
    if getattr(args, "pid", None):
        return args.pid
    import hodsense as hs
    sys.path.insert(0, os.path.join(hs.REPO, "tools"))
    from hodlib import procs
    pid = procs.find_pid(getattr(args, "exe", None) or "harmonyrecomp.exe")
    if pid is None:
        raise SystemExit("game not running: pass --pid")
    return pid


# ------------------------------------------------------------------------------------------------ selftest
def _synth_voice(seed, sr=REF_RATE, seconds=0.9):
    """A voice-like test sound: a gliding harmonic tone with a seeded pitch track and formant-ish envelope."""
    import numpy as np
    rng = np.random.default_rng(seed)
    t = np.arange(int(sr * seconds)) / sr
    f0 = rng.uniform(140, 320) * (1 + 0.25 * np.sin(2 * np.pi * rng.uniform(0.6, 2.5) * t + rng.uniform(0, 6)))
    ph = 2 * np.pi * np.cumsum(f0) / sr
    x = sum(rng.uniform(0.2, 1.0) / k * np.sin(k * ph) for k in range(1, 9))
    env = np.minimum(1, t / 0.03) * np.minimum(1, (seconds - t) / 0.1) * (0.6 + 0.4 * np.sin(2 * np.pi * rng.uniform(2, 7) * t))
    return (0.3 * x * env).astype(np.float32)


def _music(sr, seconds, seed=99):
    import numpy as np
    rng = np.random.default_rng(seed)
    t = np.arange(int(sr * seconds)) / sr
    x = np.zeros_like(t)
    for _ in range(6):
        f = rng.choice([110, 147, 165, 196, 220, 262, 294, 330])
        x += 0.05 * np.sin(2 * np.pi * f * t) * (0.5 + 0.5 * np.sin(2 * np.pi * rng.uniform(0.2, 1) * t))
    return (x + 0.01 * rng.standard_normal(len(t))).astype(np.float32)


def selftest():
    import numpy as np
    sr = REF_RATE
    # tones(): 440 Hz 0.5 s, silence, 880 Hz 0.4 s under noise; the 660 Hz one is absent
    t = lambda hz, s: 0.5 * np.sin(2 * np.pi * hz * np.arange(int(sr * s)) / sr)
    noise = np.random.RandomState(1).randn(int(sr * 0.4)) * 0.05
    sig = np.concatenate([t(440, 0.5), np.zeros(int(sr * 0.5)), t(880, 0.4) + noise]).astype(np.float32)
    cap = (sr, sig)
    a, b, c = tones(cap, 440), tones(cap, 880), tones(cap, 660)
    assert len(a) == 1 and 0.4 <= a[0][1] <= 0.55 and len(b) == 1 and 0.9 <= b[0][0] <= 1.1 and not c, (a, b, c)
    voices = {i: _synth_voice(i) for i in range(18, 30)}
    refs = Refs(lambda char, vid: ("SYN_%d" % vid, sr, voices[vid]) if vid in voices else None)
    ids = sorted(voices)
    base = _music(sr, 8.0)
    # the matched filter: the exact samples over louder music (voice rms about half the music's), any volume
    for vid, gain, at in ((21, 0.5, 2.0), (27, 1.0, 5.1), (18, 0.7, 0.4)):
        mix = base.copy()
        v = voices[vid] * gain
        i = int(at * sr)
        mix[i:i + len(v)] += v
        cap = (sr, mix)
        s = scores(cap, "x", ids, refs)
        assert voice(cap, "x", ids, refs) == vid, (vid, s[:3])
        assert abs(s[0]["t"] - at) < 0.01 and s[0]["z"] >= MIN["wave"], s[:2]   # (a tonal test sound: a broad peak, lower z than speech)
    s = scores((sr, base + 0.05 * np.random.default_rng(5).standard_normal(len(base)).astype(np.float32)), "x", ids, refs)
    assert s[0]["z"] < MIN["wave"], s[:2]
    # the spectral method: a pitched copy (+3%, -5%) still found
    for vid, speed, at in ((21, 1.03, 2.0), (27, 0.95, 5.1)):
        mix = base.copy()
        v = resample(voices[vid], sr, speed=speed)
        i = int(at * sr)
        mix[i:i + len(v)] += v
        cap = (sr, mix)
        assert voice(cap, "x", ids, refs, method="spec") == vid, (vid, scores(cap, "x", ids, refs, "spec")[:3])
    s = scores((sr, base), "x", ids, refs, "spec")
    assert s[0]["score"] < MIN["spec"], s[:2]
    # two voices in one capture: detect lists both in order
    mix = base.copy()
    for vid, at in ((28, 1.0), (19, 4.0)):
        v = voices[vid]
        mix[int(at * sr):int(at * sr) + len(v)] += v
    d = detect((sr, mix), "x", ids, refs)
    assert [x["id"] for x in d] == [28, 19] and abs(d[0]["t"] - 1.0) < 0.01, d
    # loudness: 8 windows of music, then silence shows as 0
    lv = loudness((sr, np.concatenate([base, np.zeros(2 * sr, np.float32)])))
    assert len(lv) == 10 and min(lv[:8]) > 0.01 and max(lv[8:]) == 0.0, lv
    # find_in: 4 s of a capture located inside the long track it came from (and not in another track)
    def noisy(seed, secs):      # (broadband, like recorded music; the tonal _music shares its notes across seeds)
        g = np.random.default_rng(seed)
        y = np.convolve(g.standard_normal(int(secs * sr)), np.hanning(9), "same") * 0.05
        return (y * (0.6 + 0.4 * np.sin(np.arange(len(y)) / sr * 2 * np.pi * 0.7))).astype(np.float32)
    track = noisy(1, 60.0)
    cap = (sr, track[int(31.5 * sr):int(39.5 * sr)] * 0.4 + 0.02 * np.random.default_rng(9).standard_normal(8 * sr).astype(np.float32))
    f = find_in(cap, (sr, track))
    assert f["score"] >= FOUND_IN and 31.0 < f["t"] < 36.0, f
    g = find_in(cap, (sr, noisy(7, 60.0)))
    assert g["score"] < FOUND_IN, g
    # Dual Crush rules from the scan's case text
    t34 = [(82, "partner Soma (ctrl+0x2A8 = 1)"), (88, "partner Charlotte (ctrl+0x2A8 = 7)"),
           (28, "no other partner, ctrl+0x290 set"), (29, "no other partner, ctrl+0x290 clear")]
    assert crush_start("x", 7, 0, t34) == 88 and crush_start("x", 10, 1, t34) == 28 and crush_start("x", 0, 0, t34) == 29
    assert crush_stage("x", 8, [(27, "ctrl+0x29C = 8"), (18, "ctrl+0x29C = 0")]) == 27
    # WAV round trip
    import tempfile
    d = tempfile.mkdtemp(prefix="hsaudio_")
    p = write_wav(os.path.join(d, "a.wav"), sr, (base * 32767).astype("<i2").tobytes())
    r, y = read_wav(p)
    assert r == sr and len(y) == len(base) and abs(float(y[1000]) - float(base[1000])) < 1e-3
    os.remove(p)
    os.rmdir(d)
    # se_copies: a game sound queued once or twice a frame apart (17 ms, each at its own random pitch), under music
    # and another sound at the same moment: 1 and 2 copies; none without it; clusters groups one landing's
    g = np.random.default_rng(11)
    thud = (g.standard_normal(int(0.11 * sr)) * np.exp(-np.arange(int(0.11 * sr)) / (0.03 * sr)) * 0.5).astype(np.float32)
    other = (g.standard_normal(int(0.3 * sr)) * np.exp(-np.arange(int(0.3 * sr)) / (0.1 * sr)) * 0.2).astype(np.float32)
    se = lambda n: ("SE_TEST", sr, thud) if n == 8 else None
    for copies in ([], [(1.5, 1.0)], [(1.5, 0.97), (1.5167, 1.04)], [(1.5, 1.0), (1.5167, 1.0)], [(0.6, 1.02), (2.5, 0.95)]):
        mix = noisy(3, 3.6)
        mix[int(1.49 * sr):int(1.49 * sr) + len(other)] += other
        for at, speed in copies:
            v = resample(thud, sr, speed=speed)
            mix[int(at * sr):int(at * sr) + len(v)] += v
        got = se_copies((sr, mix), [8, 9], loader=se)
        assert len(got) == len(copies) and all(abs(d["t"] - at) < 0.002 for d, (at, _) in zip(got, copies)), (copies, got)
        assert [len(c) for c in clusters(got)] == ([] if not copies else [2] if copies[1:] and copies[1][0] - copies[0][0] < 0.05
                                                   else [1] * len(copies)), (copies, clusters(got))
    assert len(se_copies((sr, mix), [8], start=1.0, end=2.0, loader=se)) == 0   # (the window: neither of the two)
    # the same thud 17 dB under loud low music (as the real stage music, which hides it unwhitened): 0, 1 and 2
    for copies in ([], [(1.5, 1.03)], [(1.5, 0.97), (1.5167, 1.04)]):
        mix = _music(sr, 3.6, seed=5) * 2
        for at, speed in copies:
            v = resample(thud, sr, speed=speed) * 0.1
            mix[int(at * sr):int(at * sr) + len(v)] += v
        got = se_copies((sr, mix), [8], loader=se)
        assert len(got) == len(copies) and all(abs(d["t"] - at) < 0.002 for d, (at, _) in zip(got, copies)), (copies, got)
    # sound_queue / queued_frames: the vector at ctrl+812/+816 read from memory; one update sampled twice counts once
    class _Mem:
        def __init__(self, d):
            self.d = d

        def read(self, a, n):
            return self.d.get((a, n))
    m = _Mem({(0x1000 + SQ_BEGIN, 8): struct.pack(">II", 0x2000, 0x2008), (0x2000, 8): struct.pack(">II", 3, 8)})
    assert sound_queue(m, 0x1000) == [3, 8] and sound_queue(_Mem({}), 0x1000) is None and sound_queue(m, 0) is None
    assert sound_queue(_Mem({(0x1000 + SQ_BEGIN, 8): struct.pack(">II", 0x2008, 0x2000)}), 0x1000) is None
    w = [{"t": 0.0, "state": 12, "ctrl+568:f": 0.5, "sound_queue": []},
         {"t": 0.015, "state": 23, "ctrl+568:f": 0.52, "sound_queue": [8]},
         {"t": 0.02, "state": 23, "ctrl+568:f": 0.52, "sound_queue": [8]},
         {"t": 0.03, "state": 17, "ctrl+568:f": 0.0, "sound_queue": [8]},
         {"t": 0.045, "state": 17, "ctrl+568:f": 0.016, "sound_queue": []}]
    assert [f[1] for f in queued_frames(w, range(8, 15))] == [23, 17], queued_frames(w, range(8, 15))
    real = _real_bank_check()
    print("audio: ok (matcher on synthetic voices over music, pitch +-6%%, detect, loudness, Dual Crush rules; game "
          "sound copies a frame apart, the sound queue; %s)" % real)
    return 0


def _real_bank_check():
    """With the player's game files: Soma's crush stage voices 18-25/27 (the most alike set: one actor, one kind of
    shout) each found among the others at half volume over another of his voices."""
    try:
        import numpy as np
        refs = Refs()
        got = {}
        for vid in CRUSH_STAGE_IDS:
            w = _voice_wav("soma", vid)
            if w is None:
                return "real bank: voice %d missing" % vid
            got[vid] = resample_fft(w[2], w[1])
        noise = got[CRUSH_STAGE_IDS[0]]
        bad, worst = [], 1.0
        for vid in CRUSH_STAGE_IDS[1:]:
            mix = np.zeros(REF_RATE * 7, np.float32)
            mix[REF_RATE:REF_RATE + len(noise)] += noise
            v = got[vid] * 0.5
            mix[2 * REF_RATE:2 * REF_RATE + len(v)] += v
            s = scores((REF_RATE, mix), "soma", CRUSH_STAGE_IDS[1:], refs)
            worst = min(worst, s[0]["z"] - (s[1]["z"] if len(s) > 1 else 0))
            if s[0]["id"] != vid:
                bad.append((vid, s[:2]))
        assert not bad, bad
        return "real bank: Soma's 8 stage voices each picked under another at +6 dB, worst z margin %.1f" % worst
    except AssertionError:
        raise
    except Exception as e:  # noqa: BLE001  (no game files or no ffmpeg here: the synthetic part still ran)
        return "real bank not checked (%s: %s)" % (type(e).__name__, e)
