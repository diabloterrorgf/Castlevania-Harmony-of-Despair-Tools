"""hodsense part 11: the sound meter. Per-process audio peak (Windows Core Audio IAudioMeterInformation of each audio
session, the same calls as work/gameport_check/peakmeter.cpp) from Python ctypes, sampled on the hit timeline.

  hodsense.py sound [--seconds 5] [--hz 20] [--pid N]   peak per sample for the game (or every session: --all)
  hodsense.py sound --list                               every audio session now: device, pid, peak
  hodsense.py sound --selftest                           offline (fake meter) + a live enumeration if COM works

Facts: Core Audio API [docs MS]: peak 0..1 of the session's last period (about 10 ms); a session exists only once the
process has opened audio. Reads no game memory.
"""
import ctypes
import ctypes.wintypes as wt
import time
import uuid

HRESULT = ctypes.c_long


def _guid(s):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(s).bytes_le)


CLSID_ENUM = "BCDE0395-E52F-467C-8E3D-C4579291692E"
IID_ENUM = "A95664D2-9614-4F35-A746-DE8DB63617E6"
IID_SM2 = "77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"
IID_CTL2 = "BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"
IID_METER = "C02216F6-8C67-4B5B-9D00-D008E73E0064"


def _call(obj, idx, *args, argtypes=()):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    fn = ctypes.WINFUNCTYPE(HRESULT, ctypes.c_void_p, *argtypes)(vtbl[idx])
    return fn(obj, *args)


def _release(obj):
    if obj:
        _call(obj, 2)


# The game's sound-bank and wave-bank lists [data: docs/start_here/enemy_maker_scripts/run_snd.py _dump, hodai_sound.h
# addresses; game-checked with the Enemy Maker's sound runs]: (count, array) words, entries of 0x10C bytes, name at +0,
# in use when +0x100 is non-zero. Addresses at or above 0xE0000000 sit phys_offset() higher in host memory.
BANK_LISTS = (("sb", 0x8291CCF4, 0x8291CCF8), ("wb", 0x8291CCEC, 0x8291CCF0))


def phys_offset(mem):
    """What the running build adds in host memory to a guest address from 0xE0000000 up: 0x1000 on the stock recomp
    (and for a snapshot with no process), 0 on an OpenHoD build (openhod.json beside its exe: its ReXGlue v0.14
    Windows SDK has REX_PHYSICAL_OFFSET_IN_CODE=0, fork commit 539fe2e). A reader may carry .phys to say so itself."""
    r = mem.m
    r = getattr(r, "inner", r)        # (a Recorder around the live reader)
    off = getattr(r, "phys", None)
    if off is None:
        off, pid = 0x1000, getattr(r, "pid", None)
        if pid:
            import os
            import sys
            tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if tools not in sys.path:
                sys.path.insert(0, tools)
            from hodlib import enemyproxy, procs
            exe = procs.image_path(pid)
            if not exe:
                return off            # (unreadable now: assume stock, ask again next time)
            if enemyproxy.is_fork(exe):
                off = 0
            r.phys = off
    return off


def _h(a, off=0x1000):
    return a + off if a >= 0xE0000000 else a


def banks(mem):
    """{"sb": [loaded sound-bank names], "wb": [wave-bank names]} (a kit `read banks`)."""
    out, off = {}, phys_offset(mem)
    for nm, cap_at, ptr_at in BANK_LISTS:
        cap, arr = mem.u32(_h(cap_at, off)), mem.u32(_h(ptr_at, off))
        names = []
        for j in range(cap if cap and arr and arr + cap * 0x10C <= 1 << 32 else 0):   # (OpenHoD's lists grow)
            e = arr + j * 0x10C
            if mem.u32(_h(e + 0x100, off)):
                names.append(mem.cstr(_h(e, off), 0x100))
        out[nm] = names
    return out


# The game's music manager M = [0x8291D9D0] [code: docs/research/MUSIC_SWITCH.md "States", tools/hodproxy/musicstate.h]:
# +4 state (2 the stage's bank loaded: its own cue plays once +76 >= 0; 3 a switch fading; 4 a track's bank loading;
# 5 a switched track playing), +36 the fade byte the bosses write, +40/+44/+48 the stage/boss/extra slots' tracks,
# +52 the slot a switch goes to (-1 stage, 0 boss, 1 extra), +68 the playing cue's handle, +76 the track playing (-1 none).
# The stage flow's state 8 (0x8247A640) plays the stage's cue (sub_82591818) and stores its handle at +68 each time it runs.
MUSIC_MGR = 0x8291D9D0


def music(mem):
    """The music manager's fields (a kit `read music` / `watch music`), None when there is no manager."""
    import hodsense as hs
    m = mem.u32(MUSIC_MGR)
    if not hs.is_ptr(m):
        return None
    return {"state": mem.u32(m + 4), "fade": mem.u8(m + 36), "stage": mem.s32(m + 40), "boss": mem.s32(m + 44),
            "extra": mem.s32(m + 48), "slot": mem.s32(m + 52), "cue": mem.u32(m + 68), "playing": mem.s32(m + 76)}


# The menus' Sound Settings (page 21, Gear row 6; handler 823EF768 -> 823F0158) [code read 2026-12-22, not seen live yet].
# Its data: +248 where the pad is, each part with a cursor of its own: 0 the options (+252 of +264), 1 the cleared
# chapters' tracks (+256 of +268; +316 a vector of {chapter - 1, slot} byte pairs), 2 the track list (+260 of +272).
# A goes 0 -> 1 on option row 4 (only there when a chapter is cleared: byte +291), 1 -> 2, and in 2 it stores the track;
# B goes back one part, from 0 it leaves the page. The list is the music manager's table: a vector (+12) of tracks, each
# +4 the key, +8 a string (+12 the text, or its address when the capacity +32 is 16 or more; +28 its length), the title
# that 823F1D60 draws.
SOUND_PAGE = 21
SOUND_PARTS = {0: "options", 1: "chapters", 2: "tracks"}
SOUND_OPTIONS = ["volume 1", "volume 2", "volume 3", "switch", "chapter music", "defaults", "done"]
# OpenHoD's own rows (fork src/hod/ports/sound_page.h): after the switch the cursor is 7 (the output device,
# T-recomp-fork-sound-output-device), then 8 (Character voices, builds with the feature character-voices). The rows keep their
# numbers; Down goes through them in this order. (Both stand on the left page since fork branch sound-rows-24.) A game without one of them passes it over: Driver.move_to says "skipped".
SOUND_DEVICE_ROW, SOUND_VOICES_ROW = 7, 8
SOUND_OWN = ["output device", "character voices"]
SOUND_ORDER = [0, 1, 2, 3, SOUND_DEVICE_ROW, SOUND_VOICES_ROW, 4, 5, 6]
MUSIC_SLOTS = ("stage", "boss", "extra")


def track_titles(mem):
    """The titles of every music track in the game, in the track list's order (index = the music manager's track number);
    None when there is no table, None for a track that can't be read."""
    import struct
    import hodsense as hs
    m = mem.u32(MUSIC_MGR)
    raw = hs.vector(mem, m + 12) if hs.is_ptr(m) else None
    if raw is None:
        return None
    out = []
    for (e,) in struct.iter_unpack(">I", raw):
        n, cap = (mem.u32(e + 28), mem.u32(e + 32)) if hs.is_ptr(e) else (0, 0)
        at = mem.u32(e + 12) if cap >= 16 else e + 12
        d = mem.raw(at, n) if 0 < n <= cap and hs.is_ptr(at) else (b"" if hs.is_ptr(e) and n == 0 else None)
        out.append(None if d is None else d.decode("utf-8", "replace"))
    return out


def sound_page(mem, data):
    """Sound Settings: {part, cursor_off, rows}, None when the page's words make no sense."""
    import hodsense as hs
    part = SOUND_PARTS.get(mem.s32(data + 248))
    if part == "options":
        return dict(part=part, cursor_off=252, rows=SOUND_OPTIONS[:max(0, mem.s32(data + 264))] + SOUND_OWN,
                    order=SOUND_ORDER)
    if part == "chapters":
        raw = hs.vector(mem, data + 316, 2)
        if raw is None:
            return None
        return dict(part=part, cursor_off=256, rows=["ch%d %s" % (raw[i] + 1, MUSIC_SLOTS[raw[i + 1]] if raw[i + 1] < 3 else raw[i + 1])
                                                     for i in range(0, len(raw), 2)])
    if part == "tracks":
        return dict(part=part, cursor_off=260, rows=[t if t is not None else "?" for t in track_titles(mem) or []])
    return None


class Meter:
    """meters() -> [(device, pid, meter)]; peak(pid) = the highest of that pid's sessions now (0.0 if none)."""

    def __init__(self):
        ole = ctypes.OleDLL("ole32")
        try:
            ole.CoInitializeEx(None, 0)
        except OSError:
            pass   # (already initialised in another mode on this thread: fine for these calls)
        self.ole = ctypes.windll.ole32
        self.items = []
        self.refresh()

    def refresh(self):
        for _, _, m in self.items:
            _release(m)
        self.items = []
        enum = ctypes.c_void_p()
        hr = self.ole.CoCreateInstance(ctypes.byref(_guid(CLSID_ENUM)), None, 0x17, ctypes.byref(_guid(IID_ENUM)),
                                       ctypes.byref(enum))
        if hr != 0:
            raise OSError("CoCreateInstance(MMDeviceEnumerator) 0x%08X" % (hr & 0xFFFFFFFF))
        coll = ctypes.c_void_p()
        hr = _call(enum, 3, 0, 1, ctypes.byref(coll),
                   argtypes=(ctypes.c_int, wt.DWORD, ctypes.POINTER(ctypes.c_void_p)))
        if hr != 0 or not coll:
            _release(enum)
            raise OSError("EnumAudioEndpoints 0x%08X" % (hr & 0xFFFFFFFF))
        n = wt.UINT()
        if _call(coll, 3, ctypes.byref(n), argtypes=(ctypes.POINTER(wt.UINT),)) != 0:
            n.value = 0
        for i in range(n.value):
            dev = ctypes.c_void_p()
            if _call(coll, 4, i, ctypes.byref(dev), argtypes=(wt.UINT, ctypes.POINTER(ctypes.c_void_p))) != 0:
                continue
            sm = ctypes.c_void_p()
            if _call(dev, 3, ctypes.byref(_guid(IID_SM2)), 0x17, None, ctypes.byref(sm),
                     argtypes=(ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))) == 0:
                se = ctypes.c_void_p()
                if _call(sm, 5, ctypes.byref(se), argtypes=(ctypes.POINTER(ctypes.c_void_p),)) == 0:
                    k = ctypes.c_int()
                    _call(se, 3, ctypes.byref(k), argtypes=(ctypes.POINTER(ctypes.c_int),))
                    for j in range(k.value):
                        c = ctypes.c_void_p()
                        if _call(se, 4, j, ctypes.byref(c), argtypes=(ctypes.c_int, ctypes.POINTER(ctypes.c_void_p))):
                            continue
                        c2, pid, m = ctypes.c_void_p(), wt.DWORD(), ctypes.c_void_p()
                        if _call(c, 0, ctypes.byref(_guid(IID_CTL2)), ctypes.byref(c2),
                                 argtypes=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))) == 0:
                            _call(c2, 14, ctypes.byref(pid), argtypes=(ctypes.POINTER(wt.DWORD),))
                            _release(c2)
                        if pid.value and _call(c, 0, ctypes.byref(_guid(IID_METER)), ctypes.byref(m),
                                               argtypes=(ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))) == 0:
                            self.items.append((i, pid.value, m))
                        _release(c)
                    _release(se)
                _release(sm)
            _release(dev)
        _release(coll)
        _release(enum)

    def peak_of(self, m):
        f = ctypes.c_float()
        return f.value if _call(m, 3, ctypes.byref(f), argtypes=(ctypes.POINTER(ctypes.c_float),)) == 0 else 0.0

    def peaks(self):
        """{pid: peak} over every session now."""
        out = {}
        for _, pid, m in self.items:
            out[pid] = max(out.get(pid, 0.0), self.peak_of(m))
        return out

    def peak(self, pid):
        return self.peaks().get(pid, 0.0)


class SoundTrack:
    """Edges of one pid's peak for a timeline, over a slow baseline (so music under the effects doesn't hide them):
    'sound on' when the peak rises `rise` above the baseline, 'sound off' when it falls back within `fall` of it.
    Re-enumerates the sessions once a second while the pid has none (the game opens audio after start-up)."""

    def __init__(self, meter, pid, rise=0.05, fall=0.02, alpha=0.02, now=None):
        import time as _t
        self.meter, self.pid, self.rise, self.fall, self.alpha = meter, pid, rise, fall, alpha
        self.playing, self.base, self.now, self.last_refresh = False, None, now or _t.monotonic, 0.0

    def sample(self):
        peaks = self.meter.peaks() if hasattr(self.meter, "peaks") else {self.pid: self.meter.peak(self.pid)}
        if self.pid not in peaks and hasattr(self.meter, "refresh") and self.now() - self.last_refresh >= 1.0:
            self.last_refresh = self.now()
            self.meter.refresh()
            peaks = self.meter.peaks()
        p = peaks.get(self.pid, 0.0)
        if self.base is None:
            self.base = p
        ev = None
        if not self.playing and p - self.base >= self.rise:
            self.playing, ev = True, "sound on peak=%.3f base=%.3f" % (p, self.base)
        elif self.playing and p - self.base < self.fall:
            self.playing, ev = False, "sound off"
        if not self.playing:
            self.base += self.alpha * (p - self.base)
        return p, ev


# The game's cue slots [code read 2026-12-08, T-gs-voice-check; docs/research/ai_copies/VOICE_CUES.md section 7]: every
# play by name (82591818, which every by-name, by-id and voice play ends in, after 825919B0's VX_ / VXJ_ swap) claims a
# slot in 825CE970: the first slot of the table [0x8291CCD4] (count [0x8291CCE0], 0x364 bytes each) whose +0 is 0,
# then +0 = -1, the cue's name copied to +6, and +4 = the global start counter u16 [0x8291CCCC] + 1 (1 again after
# 0x7FFF). Its handle is (+4 << 16 | slot). The copy is strncpy(+6, name, strlen(name)) (82755D90): no NUL, so a
# shorter name over a longer one keeps the old tail ("VX_PROS_ATK" over "VXJ_PROS_ATK" reads "VX_PROS_ATKK") unless
# the slot was cleared; names are matched as a prefix. 825CEA80 then only queues the start (message 0x80000001) for
# the sound thread, so a slot shows which name was asked for, not that a loaded bank had it. When the cue stops, the
# sound thread (825CD368) clears the slot by 825CD040: +0, the start number and the name [code read 2026-12-24; seen in
# run sense_api31_20261224-031459, case A5]. So watch a cue while it plays: a read afterwards finds nothing of it.
CUE_SLOTS, CUE_COUNT, CUE_GEN, CUE_SIZE, CUE_NAME = 0x8291CCD4, 0x8291CCE0, 0x8291CCCC, 0x364, 6
CUE_MAX = 0xFFFF   # (a handle's 16 bits; 96 slots at first, on OpenHoD more when all are taken: src/hod/ports/soundcues.h)


def cues(mem, name=None):
    """{"gen": the start counter, "last": the newest start's name field (the slot whose +4 is the counter), "active":
    the name fields of slots in use (+0 != 0), "slots": the count, "hits": [[start number, +0, name], ...] of the slots
    whose name field starts with `name`} (a kit `read cues` / `watch cues`; `name` is the step's "name": one name or a
    list, case as the game has it; the longest that matches wins). Fields are raw: one may carry an old tail (no NUL is
    copied). None when the table is not there yet."""
    names = sorted([name] if isinstance(name, str) else list(name or []), key=len, reverse=True)
    off = phys_offset(mem)
    arr, n = mem.u32(_h(CUE_SLOTS, off)), mem.u32(_h(CUE_COUNT, off))
    g = mem.raw(_h(CUE_GEN, off), 2)
    if not arr or not n or n > CUE_MAX or not g:
        return None
    raw = mem.raw(_h(arr, off), n * CUE_SIZE)
    if not raw or len(raw) < n * CUE_SIZE:
        return None
    gen = int.from_bytes(g, "big")
    last, active, hits = None, [], []
    for j in range(n):
        e = raw[j * CUE_SIZE:(j + 1) * CUE_SIZE]
        state = int.from_bytes(e[0:4], "big", signed=True)
        sg = int.from_bytes(e[4:6], "big")
        nm = e[CUE_NAME:CUE_NAME + 0x80].split(b"\0")[0].decode("latin-1")
        if not nm:
            continue
        if sg == gen:
            last = nm
        if state:
            active.append(nm)
        hit = next((x for x in names if nm.startswith(x)), None)
        if hit is not None:
            hits.append([sg, state, hit])
    return {"gen": gen, "last": last, "active": sorted(active), "slots": n, "hits": sorted(hits)}


def starts(samples, name=None, before=None):
    """The distinct starts (start numbers) over a `watch cues` (or one `read cues`) value: of every name the step asked
    for, or only of `name`. Each claim of a slot gets a new number, so a number seen in many samples is one start. A
    slot keeps its name and number until its cue stops, so a watch also sees starts made before it: `before` (a `read cues` value
    taken just before, with the same names) leaves those out."""
    if isinstance(samples, dict):
        samples = [samples]
    got = {h[0] for s in (samples or []) if s for h in s.get("hits") or [] if name is None or h[2] == name}
    return sorted(got - set(starts(before, name)) if before is not None else got)


def cmd(args):
    m = Meter()
    if args.list:
        for dev, pid, mm in m.items:
            print("device %d pid %d peak %.3f" % (dev, pid, m.peak_of(mm)))
        print("%d sessions" % len(m.items))
        return 0
    end = time.monotonic() + args.seconds
    while time.monotonic() < end:
        ps = m.peaks()
        if args.pid and args.pid not in ps:
            m.refresh()
            ps = m.peaks()
        sel = {k: v for k, v in ps.items() if args.all or k == args.pid}
        print("%.3f %s" % (time.time() % 1000, " ".join("pid %d %.3f" % kv for kv in sorted(sel.items())) or
                           "no audio session for pid %s" % args.pid), flush=True)
        time.sleep(1.0 / args.hz)
    return 0


class FakeMeter:
    def __init__(self, seq):
        self.seq, self.i = seq, 0

    def peak(self, pid):
        v = self.seq[min(self.i, len(self.seq) - 1)]
        self.i += 1
        return v


def selftest():
    tr = SoundTrack(FakeMeter([0, 0.001, 0.3, 0.2, 0.004, 0.0]), 1234)
    evs = [tr.sample()[1] for _ in range(6)]
    assert evs[2].startswith("sound on peak=0.300") and evs[4] == "sound off" and evs.count(None) == 4, evs
    steady = SoundTrack(FakeMeter([0.4] * 30 + [0.6, 0.6, 0.41, 0.4]), 1234)   # (effects over steady music)
    evs = [steady.sample()[1] for _ in range(34)]
    assert [e and e.split()[1] for e in evs if e] == ["on", "off"], evs
    import hodsense as hs      # banks: two sound banks (one unused) in a synthetic image, the array above 0xE0000000
    img, _ = hs.synth()
    arr = 0xE0100000
    img.blocks[0x8291C000] = bytes(0x1000)
    img.blocks[_h(arr)] = bytes(100 * 0x10C)
    img.put(0x8291CCF4, ">II", 100, arr)   # (longer than the game's 64: OpenHoD's grow)
    for j, nm, used in ((0, "VX_ENEMY_O_EMbos", 1), (1, "old", 0), (99, "SE_COMMON", 1)):
        img.put(_h(arr) + j * 0x10C, ">%ds" % len(nm), nm.encode())
        img.put(_h(arr) + j * 0x10C + 0x100, ">I", used)
    b = banks(hs.Mem(img))
    assert b == {"sb": ["VX_ENEMY_O_EMbos", "SE_COMMON"], "wb": []}, b
    img.phys = 0               # (an OpenHoD build: no host offset; the same lists laid out 0x1000 lower)
    img.blocks[arr] = img.blocks.pop(_h(arr))
    assert phys_offset(hs.Mem(img)) == 0 and banks(hs.Mem(img)) == b, banks(hs.Mem(img))
    img.blocks[_h(arr)] = img.blocks.pop(arr)
    del img.phys
    assert phys_offset(hs.Mem(img)) == 0x1000
    assert music(hs.Mem(img)) is None, "no manager pointer yet"
    mm = 0x46000000      # music: a manager in state 5 playing the boss slot's track 3 (stage 2), cue handle 0xC0DE
    img.blocks[mm] = bytes(0x60)
    img.put(MUSIC_MGR, ">I", mm)
    img.put(mm + 4, ">I", 5)
    img.put(mm + 36, ">B", 1)
    img.put(mm + 40, ">iiii", 2, 3, -1, 0)
    img.put(mm + 68, ">I", 0xC0DE)
    img.put(mm + 76, ">i", 3)
    mu = music(hs.Mem(img))
    assert mu == {"state": 5, "fade": 1, "stage": 2, "boss": 3, "extra": -1, "slot": 0, "cue": 0xC0DE, "playing": 3}, mu
    vec, e1, e2, long_ = mm + 0x100, mm + 0x200, mm + 0x240, mm + 0x300   # track titles: a short one, one of 16 and more
    assert track_titles(hs.Mem(img)) is None, "a manager with no table"
    img.blocks[mm] = img.blocks[mm] + bytes(0x400)
    img.put(mm + 12, ">II", vec, vec + 8)
    img.put(vec, ">II", e1, e2)
    img.put(e1 + 12, ">5s", b"Tune\0")
    img.put(e1 + 28, ">II", 4, 15)
    img.put(e2 + 12, ">I", long_)
    img.put(e2 + 28, ">II", 18, 31)
    img.put(long_, ">18s", "Caf\u00e9 at Midnight 1".encode()[:18])
    assert track_titles(hs.Mem(img)) == ["Tune", "Caf\u00e9 at Midnight "[:17]], track_titles(hs.Mem(img))
    pg = 0x46100000      # Sound Settings' three parts, each with its own cursor word
    img.blocks[pg] = bytes(0x400)
    img.put(pg + 264, ">i", 7)
    img.put(pg + 316, ">II", pg + 0x300, pg + 0x304)
    img.put(pg + 0x300, ">4B", 0, 0, 11, 1)
    got = []
    for k in (0, 1, 2, 3):
        img.put(pg + 248, ">i", k)
        got.append(sound_page(hs.Mem(img), pg))
    assert [g and (g["part"], g["cursor_off"], len(g["rows"])) for g in got] == [("options", 252, 7 + len(SOUND_OWN)), ("chapters", 256, 2), ("tracks", 260, 2), None], got
    assert got[1]["rows"] == ["ch1 stage", "ch12 boss"], got
    assert cues(hs.Mem(img)) is None, "no cue table yet"
    ct = 0xE0200000      # cues: 3 slots: a free stale VX_PROS_ATK (start 7), VXJ_PROS_ATK in use (start 9 = newest),
    img.blocks[_h(ct)] = bytes(3 * CUE_SIZE)   # one never used
    img.put(CUE_SLOTS, ">I", ct)
    img.put(CUE_COUNT, ">I", 3)
    img.put(CUE_GEN, ">H", 9)
    img.put(_h(ct), ">iH13s", 0, 7, b"VX_PROS_ATKK")   # (no NUL copied: an old VXJ_ name's tail stays)
    img.put(_h(ct) + CUE_SIZE, ">iH13s", -1, 9, b"VXJ_PROS_ATK")
    cu = cues(hs.Mem(img), "VXJ_PROS_ATK")
    assert cu == {"gen": 9, "last": "VXJ_PROS_ATK", "active": ["VXJ_PROS_ATK"], "slots": 3,
                  "hits": [[9, -1, "VXJ_PROS_ATK"]]}, cu
    assert cues(hs.Mem(img), "VX_PROS_ATK")["hits"] == [[7, 0, "VX_PROS_ATK"]] and cues(hs.Mem(img))["hits"] == []
    both = cues(hs.Mem(img), ["VX_PROS_ATK", "VXJ_PROS_ATK"])
    assert starts(both, "VX_PROS_ATK") == [7] and starts(both, "VXJ_PROS_ATK") == [9] and starts(both) == [7, 9], both
    assert cues(hs.Mem(img), ["VX_PROS", "VX_PROS_ATK"])["hits"] == [[7, 0, "VX_PROS_ATK"]]   # (the longest wins)
    later = dict(cu, hits=[[9, 0, "VXJ_PROS_ATK"], [12, -1, "VXJ_PROS_ATK"]])   # (a later sample: 9 ended, 12 began)
    assert starts([cu, later, None]) == [9, 12] and starts(cu) == [9] and starts([]) == []
    assert starts([cu, later], "VXJ_PROS_ATK", before=cu) == [12] and starts(later, before=None) == [9, 12]
    img.put(CUE_COUNT, ">I", CUE_MAX + 1)
    assert cues(hs.Mem(img)) is None, "a count past CUE_MAX: not believed"
    try:
        m = Meter()
        live = "live COM: %d audio sessions enumerated" % len(m.items)
        for _, pid, mm in m.items:
            v = m.peak_of(mm)
            assert 0.0 <= v <= 1.0, v
    except OSError as e:
        live = "live COM unavailable (%s)" % e
    print("sound: ok (on/off edges; %s)" % live)
    return 0
