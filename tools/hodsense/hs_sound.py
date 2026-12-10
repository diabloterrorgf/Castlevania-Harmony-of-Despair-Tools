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
# in use when +0x100 is non-zero. Addresses at or above 0xE0000000 sit 0x1000 higher in host memory (the SDK offset).
BANK_LISTS = (("sb", 0x8291CCF4, 0x8291CCF8), ("wb", 0x8291CCEC, 0x8291CCF0))


def _h(a):
    return a + 0x1000 if a >= 0xE0000000 else a


def banks(mem):
    """{"sb": [loaded sound-bank names], "wb": [wave-bank names]} (a kit `read banks`)."""
    out = {}
    for nm, cap_at, ptr_at in BANK_LISTS:
        cap, arr = mem.u32(_h(cap_at)), mem.u32(_h(ptr_at))
        names = []
        for j in range(min(cap or 0, 64)):
            e = arr + j * 0x10C
            if arr and mem.u32(_h(e + 0x100)):
                names.append(mem.cstr(_h(e), 0x100))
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
# the sound thread, so a slot shows which name was asked for, not that a loaded bank had it [inferred: the sound
# thread frees a slot (+0 = 0) when its cue ends or fails; the name stays until the slot is claimed again].
CUE_SLOTS, CUE_COUNT, CUE_GEN, CUE_SIZE, CUE_NAME = 0x8291CCD4, 0x8291CCE0, 0x8291CCCC, 0x364, 6
CUE_MAX = 512


def cues(mem, name=None):
    """{"gen": the start counter, "last": the newest start's name field (the slot whose +4 is the counter), "active":
    the name fields of slots in use (+0 != 0), "slots": the count, "hits": [[start number, +0, name], ...] of the slots
    whose name field starts with `name`} (a kit `read cues` / `watch cues`; `name` is the step's "name": one name or a
    list, case as the game has it; the longest that matches wins). Fields are raw: one may carry an old tail (no NUL is
    copied). None when the table is not there yet."""
    names = sorted([name] if isinstance(name, str) else list(name or []), key=len, reverse=True)
    arr, n = mem.u32(_h(CUE_SLOTS)), mem.u32(_h(CUE_COUNT))
    g = mem.raw(_h(CUE_GEN), 2)
    if not arr or not n or n > CUE_MAX or not g:
        return None
    raw = mem.raw(_h(arr), n * CUE_SIZE)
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
    freed slot keeps its name and number, so a watch also sees starts made before it: `before` (a `read cues` value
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
    img.blocks[_h(arr)] = bytes(3 * 0x10C)
    img.put(0x8291CCF4, ">II", 3, arr)
    for j, (nm, used) in enumerate((("VX_ENEMY_O_EMbos", 1), ("old", 0), ("SE_COMMON", 1))):
        img.put(_h(arr) + j * 0x10C, ">%ds" % len(nm), nm.encode())
        img.put(_h(arr) + j * 0x10C + 0x100, ">I", used)
    b = banks(hs.Mem(img))
    assert b == {"sb": ["VX_ENEMY_O_EMbos", "SE_COMMON"], "wb": []}, b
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
