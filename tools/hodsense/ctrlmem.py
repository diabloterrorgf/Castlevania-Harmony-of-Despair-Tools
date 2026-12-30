"""Player-controller reads for game tests: named fields of player 1-4's entity, controller (ctrl) and body, read from a
running game_mi process (or a saved snapshot), so a check reads ctrl+708 instead of guessing from screenshots.

  py -3.12 -I ctrlmem.py <pid> [--base HEX] [--players 1,2] [--watch SECONDS [--every MS]] [field ...]
  py -3.12 -I ctrlmem.py --snapshot FILE [--players ...] [field ...]   (offline: a file --save wrote)
  py -3.12 -I ctrlmem.py <pid> --save FILE                            (keeps the blocks the path reads, for later)
  py -3.12 -I ctrlmem.py --selftest

Fields: names below, or base+offset[:type] (base entity/ctrl/body, offset decimal or 0x hex, type f float, i s32,
u u32, x hex; default x+float). No fields: the default set (state, next, hurt_kind, gravity, body_g, ma_*).

The path (HarmonyRecomp v0.6.0; [code] = read in the recompiled code, [proxy] = the proxy's game-tested helpers at HEAD):
  list    = u32 *(0x8291D968)                 [code] the stage's player list (0 outside a stage); sub_8228C830 counts
  handles = u32 *(list + 0x14)                [code]  the non-zero words of this 6-word array (lis -32110 / -9880,
                                                      +20); the stage set-up allocs 24 bytes and zeroes 6 words
  owner   = entity_of(handles[k])             [proxy] the words are entity handles (hod.players, shieldrod share_buff)
                                              [code] *(0x8291D9F0)+0xAC = table; entry = table + (handle & 0xFFFF)*16;
                                                      entry+0 == handle -> entry+4 is the object (sub at 0x82233228)
  player? = owner+8 bit 0x2                   [code] same site (rlwinm. 31,31,31 of +8), and gc::player_of [proxy]
  number  = s32 owner+0x938; player i = slot_of(number): number i-1 offline, online 32 -> 9 up (65 after a rejoin -> 66)
  ctrl    = u32 owner+0x924                   [proxy] gc::player_of, charhost kCtrlAt
  body    = u32 ctrl+0x58                     [proxy] features.h speed/jump/gravity (also gc::stats_of: HP at +4)
  equip   = u32 owner+0x9C8                   [code] the equipment object (8245F528 / 8245F690 lwz 2504(player)); its
                                                      15 words +4*slot are the equipped item ids (8245A400 lwzx slot*4)
  (body is also the status block the ability reader reads: 82452ED0 calls ctrl vt+340, which is in each character
   DLL (dllSoma 830A6098, dllCharlotte 831C4C40): lfsx f1 at *(ctrl+88) + 4 * (101 + id), floats [code])
Field offsets are from the proxy and the API batch (branch api-batch-1206), see FIELDS.
"""
import ctypes
import ctypes.wintypes as wt
import struct
import sys
import time

PLAYER_LIST = 0x8291D968
ENTITY_MANAGER = 0x8291D9F0

# name: (base, offset, type, source)
FIELDS = {
    "number": ("entity", 0x938, "i", "player number (0-3 offline) [proxy]"),
    "local": ("entity", 0x930, "i", "1 = this machine's player [proxy]"),
    "x": ("entity", 0x8D4, "f", "position x [batch PF_BOX_LEFT]"),
    "y": ("entity", 0x8D8, "f", "position y, the feet's for some characters only: feet_y() [batch PF_FEET_Y]"),
    "box_l": ("entity", 0x980, "f", "body box left [batch]"),
    "box_t": ("entity", 0x984, "f", "body box top [guess: between +0x980 and +0x98C]"),
    "box_r": ("entity", 0x988, "f", "body box right [guess: between +0x980 and +0x98C]"),
    "box_b": ("entity", 0x98C, "f", "body box bottom [batch]"),
    "hit_lock": ("entity", 0x9A0, "x", "hit lock after a reaction hit [batch spec; type unknown]"),
    "state": ("ctrl", 572, "i", "current state [proxy charhost kStateAt]"),
    "prev": ("ctrl", 576, "i", "previous state [proxy kPrevAt]"),
    "next": ("ctrl", 580, "i", "next state [proxy kNextAt]"),
    "motion": ("ctrl", 584, "i", "current motion id (= entity+0x38) [game CHARACTER_VIEWER_DESIGN 8, CV-G1]"),
    "attack_phase": ("ctrl", 612, "i", "the attack's phase: a held rule's \"phase\" writes it (2 held, 3 release) [code "
                     "charhost templates' attack_phase, test_charhost]"),
    "frame_id": ("entity", 0x3C, "x", "high half = the motion's frame id (the viewer's opd field) [game CV-G1]"),
    "facing": ("ctrl", 0x250, "i", "1 = facing left [proxy]"),
    "hurt_kind": ("ctrl", 692, "i", "hurt kind 1-13 [batch bh_mod.h]"),
    "gravity": ("ctrl", 708, "f", "gravity, stock 580.0 [batch, game-measured C5]"),
    "ma_on": ("ctrl", 352, "i", "martial art started flag [batch features.h]"),
    "ma_state": ("ctrl", 356, "i", "martial art command's state [batch]"),
    "ma_art": ("ctrl", 364, "i", "martial art id [batch]"),
    "ma_cost": ("ctrl", 376, "i", "martial art cost [batch; type guess]"),
    "thief_ring": ("body", 404 + 4 * 14, "f", "ability 14 (Thief Ring count): body +404 + 4 id, the ctrl vt+340 "
                   "reader's block [code dllSoma 830A6098]"),
    "equip0": ("equip", 0, "u", "equipment slot 0 (the weapon) item id [code 8245A400]"),
    "hp": ("body", 4, "f", "HP [proxy gc::alive]"),
    "mp": ("body", 8, "f", "MP [proxy set_mp]"),
    "vx": ("body", 336, "f", "velocity x [batch]"),
    "vy": ("body", 340, "f", "velocity y [batch]"),
    "body_ax": ("body", 344, "f", "acceleration x [batch]"),
    "body_g": ("body", 348, "f", "y acceleration (gravity copy in an air arc) [batch]"),
}
DEFAULT = ["state", "next", "hurt_kind", "gravity", "body_g", "ma_on", "ma_state", "ma_art"]


# The game maps its 4 GB at the first free power of two from 1 << 32 up [code rexglue memory.cpp GuestAddressSpace::
# Initialize; game log "Guest memory mapped at virtual base 0x..."], so two games, or one game twice, may differ.
BASES = [1 << n for n in range(32, 47)]   # (47 bits: the end of a process's address space)
BASE_SIGN = ((0x821CBA90, b"\x41\xc0\x00\x00"), (0x821F8940, b"\x40\x00\x00\x00"))   # the exe's read-only 24.0f and
#                                           2.0f [code ENEMY_AI.md]: there from the moment the image is loaded
BASE_WAIT = 30.0   # (s after the process's start in which a missing base is "not loaded yet", not an error)


_told = set()   # (process ids whose missing base was printed)


class BaseNotFound(RuntimeError):
    """The process runs, but its guest memory is at none of the bases the game can use: nothing can be read."""


def find_base(read_host, bases=None):
    """The base whose exe image holds BASE_SIGN, or None. read_host(host address, n) -> bytes or None."""
    for b in bases or BASES:
        if all(read_host(b + a, len(v)) == v for a, v in BASE_SIGN):
            return b
    return None


class Live:
    """A game process's guest memory (guest address G at host base + G). The base is found in the process itself at
    the first read (find_base); given (--base), it is checked the same way. Until the game has loaded its image a read
    is None; a game older than BASE_WAIT without a base raises BaseNotFound: never a read at a wrong place."""

    def __init__(self, pid, base=None):
        self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k.OpenProcess.restype = wt.HANDLE
        self.k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                             ctypes.POINTER(ctypes.c_size_t)]
        self.h = self.k.OpenProcess(0x410, False, pid)
        if not self.h:
            raise SystemExit("cannot open process %d (error %d)" % (pid, ctypes.get_last_error()))
        self.given, self.base, self.pid = base, None, pid

    def age(self):
        """Seconds since the process started, or None when it has ended (or can't be asked)."""
        code, t, now = wt.DWORD(), [wt.FILETIME() for _ in range(4)], wt.FILETIME()
        self.k.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
        self.k.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(wt.FILETIME)] * 4
        if not self.k.GetExitCodeProcess(self.h, ctypes.byref(code)) or code.value != 259 or \
                not self.k.GetProcessTimes(self.h, *[ctypes.byref(x) for x in t]):   # (259: STILL_ACTIVE)
            return None
        self.k.GetSystemTimeAsFileTime(ctypes.byref(now))
        a, b = [(x.dwHighDateTime << 32) | x.dwLowDateTime for x in (t[0], now)]
        return (b - a) / 1e7

    def find(self):
        """The base, found once; None while the game is still loading or has ended; BaseNotFound otherwise."""
        if self.base is None:
            self.base = find_base(self._host, None if self.given is None else [self.given])
            if self.base is None:
                age = self.age()
                if age is not None and age > BASE_WAIT:
                    why = ("the game's memory was not found in process %d (looked at %s): no read is "
                                       "possible; its log says where (\"Guest memory mapped at virtual base\")" % (
                                           self.pid, "--base 0x%X" % self.given if self.given is not None else
                                           "every base from 0x%X to 0x%X" % (BASES[0], BASES[-1])))
                    if self.pid not in _told:   # (said once even where a polling loop swallows the exception)
                        _told.add(self.pid)
                        print("FAIL: " + why, flush=True)
                    raise BaseNotFound(why)
        return self.base

    def read(self, a, n):
        return None if self.find() is None else self._host(self.base + a, n)

    def _host(self, at, n):
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        if not self.k.ReadProcessMemory(self.h, at, buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def write(self, a, data):
        """hodsense's only guest writes (hs_run's end_stage, boss_hp, remove_enemy and poison_kill steps: the stage manager's
        time limit, one huge-HP boss's HP, one non-boss enemy's delete byte, one enemy's HP and poison fields, `lobby char`'s three lobby-character bytes, and hs_menu's Hard unlock byte while the Create Team form opens). Opens its own
        short-lived handle (PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_QUERY_INFORMATION) at the same host
        address as read() (base + a), writes, closes it, and reads the bytes back. True when they held."""
        if self.find() is None:
            return False
        k = self.k
        k.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                         ctypes.POINTER(ctypes.c_size_t)]
        k.CloseHandle.argtypes = [wt.HANDLE]
        h = k.OpenProcess(0x0008 | 0x0020 | 0x0400, False, self.pid)
        if not h:
            raise OSError("cannot open process %d for writing (error %d)" % (self.pid, ctypes.get_last_error()))
        try:
            done = ctypes.c_size_t()
            ok = k.WriteProcessMemory(h, self.base + a, bytes(data), len(data), ctypes.byref(done))
        finally:
            k.CloseHandle(h)
        return bool(ok) and done.value == len(data) and self.read(a, len(data)) == bytes(data)


class Image:
    """Guest blocks from a snapshot file ({address: bytes}); unknown addresses read as None."""

    def __init__(self, blocks):
        self.blocks = blocks

    def read(self, a, n):
        for start, data in self.blocks.items():
            if start <= a and a + n <= start + len(data):
                return data[a - start:a - start + n]
        return None

    @staticmethod
    def load(path):
        raw, blocks, i = open(path, "rb").read(), {}, 8
        if raw[:8] != b"CTRLMEM1":
            raise SystemExit("%s is not a ctrlmem snapshot" % path)
        while i < len(raw):
            a, n = struct.unpack_from(">II", raw, i)
            blocks[a] = raw[i + 8:i + 8 + n]
            i += 8 + n
        return Image(blocks)


class Recorder:
    """Wraps a reader and keeps every block read, for --save."""

    def __init__(self, inner):
        self.inner, self.blocks = inner, {}

    def read(self, a, n):
        d = self.inner.read(a, n)
        if d is not None:
            self.blocks[a] = d
        return d

    def write(self, a, data):
        """Passed through to the wrapped reader (only Live and hodsense's MemImage can write)."""
        return self.inner.write(a, data)

    def save(self, path):
        with open(path, "wb") as f:
            f.write(b"CTRLMEM1")
            for a, d in sorted(self.blocks.items()):
                f.write(struct.pack(">II", a, len(d)) + d)


def u32(m, a):
    d = m.read(a, 4) if a else None
    return struct.unpack(">I", d)[0] if d else 0


def entity_of(m, handle):
    mgr = u32(m, ENTITY_MANAGER)
    if not mgr or not handle:
        return 0
    table, end = u32(m, mgr + 0xAC), u32(m, mgr + 0xB0)
    off = (handle & 0xFFFF) << 4
    if not table or end < table or end - table > 65536 * 16 or off + 16 > end - table:
        return 0
    return u32(m, table + off + 4) if u32(m, table + off) == handle else 0


def feet_y(y, bottom):
    """The y of the floor a player at position y stands on, from the bottom edge of their own body box (entity+0x98C,
    the character module's entry 164, copied every frame): the game's floor probe is the pixel row floor(y + bottom)
    [code sub_82455AD0, COLLISION_SHAPES.md], the last one above the floor [game, floor at 736: Soma 736 - 1, Alucard
    711 + 24]. So it holds for every character, a mod's too. NaN when either is unreadable."""
    return float("nan") if y is None or bottom is None else y + bottom + 1.0


def slot_of(number):
    """The key (1 up) of a player number, each number its own: offline 0-7 -> 1-8, online members from 32 -> 9 up to 16
    (both as always), and any other number -> number + 1 (an online member gets a new number each time it joins: 65 after
    one restart, so there is no last one), with 8-15 on the keys 32-39 would have. None for no number."""
    if number is None or int(number) < 0:
        return None
    n = int(number)
    return (n - 24 if 32 <= n < 40 else n + 24 if 8 <= n < 16 else n) + 1


def players(m):
    """{player (slot_of its number): (entity, ctrl, body)} of the stage's player list (the game's 6 places); {} outside
    a stage."""
    lst = u32(m, PLAYER_LIST)
    handles = u32(m, lst + 0x14) if lst else 0
    out = {}
    for k in range(6):
        h = u32(m, handles + 4 * k) if handles else 0
        e = entity_of(m, h)
        if not e or not (u32(m, e + 8) & 2):
            continue
        n = struct.unpack(">i", struct.pack(">I", u32(m, e + 0x938)))[0]
        slot = slot_of(n)
        if slot is None or slot in out:
            continue
        ctrl = u32(m, e + 0x924)
        out[slot] = (e, ctrl, u32(m, ctrl + 0x58) if ctrl else 0)
    return out


def bases(m, pl):
    """A players() entry (entity, ctrl, body) -> {base name: address} for the field bases (0: not there)."""
    e, ctrl, body = pl
    return {"entity": e, "ctrl": ctrl, "body": body, "equip": u32(m, e + 0x9C8) if e else 0}


def parse_field(spec):
    if spec in FIELDS:
        return spec, FIELDS[spec][:3]
    try:
        where, typ = (spec.split(":") + ["x+f"])[:2]
        base, off = where.split("+")
        if base not in ("entity", "ctrl", "body", "equip") or typ not in ("f", "i", "u", "x", "x+f"):
            raise ValueError
        return spec, (base, int(off, 0), typ)
    except ValueError:
        raise SystemExit("unknown field %r: a name (%s) or entity|ctrl|body|equip+offset[:f|i|u|x]" %
                         (spec, ", ".join(FIELDS)))


def show(m, d, typ):
    raw = m.read(d, 4) if d else None
    if raw is None:
        return "?"
    u, = struct.unpack(">I", raw)
    i, = struct.unpack(">i", raw)
    f, = struct.unpack(">f", raw)
    return {"f": "%.4g" % f, "i": "%d" % i, "u": "%u" % u, "x": "0x%X" % u}.get(typ, "0x%X/%.4g" % (u, f))


def line(m, who, fields):
    ps = players(m)
    if not ps:
        return "no players (not in a stage, or the list is empty)"
    out = []
    for p in who or sorted(ps):
        if p not in ps:
            out.append("P%d -" % p)
            continue
        e, ctrl, body = ps[p]
        bs = bases(m, ps[p])
        vals = " ".join("%s=%s" % (name, show(m, bs[b] + o if bs[b] else 0, t)) for name, (b, o, t) in fields)
        out.append("P%d ent=%08X ctrl=%08X body=%08X %s" % (p, e, ctrl, body, vals))
    return "\n".join(out)


def selftest():
    """A synthetic guest image built the way the code lays it out: two players (numbers 0 and 1) in list words 0 and
    2, an enemy handle in word 1 (no +8 bit 2), a stale handle in word 3."""
    blk = {}

    def put(a, fmt, *v):
        blk[a] = struct.pack(fmt, *v)
    mgr, table, lst, hs = 0x40000000, 0x40100000, 0x40200000, 0x40200100
    ents = {0x0005: 0x41000000, 0x0007: 0x41001000, 0x0009: 0x41002000}
    put(ENTITY_MANAGER, ">I", mgr)
    put(mgr + 0xAC, ">II", table, table + 0x100 * 16)
    put(PLAYER_LIST, ">I", lst)
    put(lst + 0x14, ">I", hs)
    put(hs, ">6I", 0x00030005, 0x00030007, 0x00030009, 0x0004000B, 0, 0)
    for idx, e in ents.items():
        put(table + idx * 16, ">II", 0x00030000 | idx, e)
    put(table + 0xB * 16, ">II", 0x0005000B, 0x41003000)   # (stale: the entry's handle has another serial)
    for e, flags, num, ctrl in ((0x41000000, 2, 0, 0x42000000), (0x41001000, 1, 0, 0), (0x41002000, 3, 1, 0x42001000)):
        put(e + 8, ">I", flags)
        put(e + 0x924, ">I", ctrl)
        put(e + 0x938, ">i", num)
    for ctrl, body, g, st in ((0x42000000, 0x43000000, 290.0, 26), (0x42001000, 0x43001000, 580.0, 3)):
        put(ctrl + 0x58, ">I", body)
        put(ctrl + 708, ">f", g)
        put(ctrl + 572, ">i", st)
        put(body + 348, ">f", g if st == 26 else 0.0)
    put(0x41000000 + 0x9C8, ">I", 0x44000000)   # (player 1's equipment object: slot 0 = item 100; player 2 has none)
    put(0x44000000, ">I", 100)
    put(0x43000000 + 460, ">f", 1.0)            # (player 1's thief ring count, body +404 + 4 * 14)
    m = Image(blk)
    ps = players(m)
    assert sorted(ps) == [1, 2], ps
    assert ps[1] == (0x41000000, 0x42000000, 0x43000000) and ps[2] == (0x41002000, 0x42001000, 0x43001000), ps
    for num, key in ((33, 10), (65, 66), (255, 256), (0x7FFFFFFF, 0x80000000)):   # (online; 65: a member who joined again)
        put(0x41002000 + 0x938, ">i", num)
        assert sorted(players(Image(blk))) == [1, key] and players(Image(blk))[key] == ps[2], (num, players(Image(blk)))
    put(0x41002000 + 0x938, ">i", -1)
    assert sorted(players(Image(blk))) == [1]
    put(0x41002000 + 0x938, ">i", 1)
    out = line(m, [1, 2, 3], [parse_field(f) for f in ("gravity", "state", "body_g", "ctrl+0x2C4:f")])
    assert "P1 ent=41000000 ctrl=42000000 body=43000000 gravity=290 state=26 body_g=290" in out, out
    assert "P2 " in out and "gravity=580" in out and "state=3" in out and "P3 -" in out, out
    assert "ctrl+0x2C4:f=290" in out, out    # (708 = 0x2C4)
    eq = line(m, [1, 2], [parse_field(f) for f in ("equip0", "equip+0x4:u", "thief_ring")])
    assert "equip0=100 " in eq and "thief_ring=1" in eq and "P2 " in eq and "equip0=? " in eq.split("P2 ")[1], eq
    # the snapshot format round-trips
    import os
    import tempfile
    rec = Recorder(m)
    line(rec, None, [parse_field(f) for f in DEFAULT])
    path = os.path.join(tempfile.mkdtemp(), "s.bin")
    rec.save(path)
    assert line(Image.load(path), None, [parse_field(f) for f in DEFAULT]) == line(m, None, [parse_field(f) for f in DEFAULT])
    assert line(Image({}), None, []) .startswith("no players")
    print(out)
    print("selftest ok")


def main(argv):
    if argv[:1] == ["--selftest"]:
        return selftest()
    opts, rest, i = {}, [], 0
    while i < len(argv):
        if argv[i] in ("--base", "--players", "--watch", "--every", "--snapshot", "--save"):
            opts[argv[i]] = argv[i + 1]
            i += 2
        else:
            rest.append(argv[i])
            i += 1
    if "--snapshot" in opts:
        m = Image.load(opts["--snapshot"])
    elif rest:
        m = Live(int(rest.pop(0)), int(opts["--base"], 16) if "--base" in opts else None)
    else:
        raise SystemExit(__doc__)
    fields = [parse_field(f) for f in rest or DEFAULT]
    who = [int(x) for x in opts["--players"].split(",")] if "--players" in opts else None
    if "--save" in opts:
        rec = Recorder(m)
        print(line(rec, who, [parse_field(f) for f in FIELDS]))
        rec.save(opts["--save"])
        return print("saved %d blocks to %s" % (len(rec.blocks), opts["--save"]))
    if "--watch" not in opts:
        return print(line(m, who, fields))
    end, every = time.time() + float(opts["--watch"]), int(opts.get("--every", "100")) / 1000.0
    last = None
    while time.time() < end:
        now = line(m, who, fields)
        if now != last:   # (only changes: a frame sequence of the fields)
            print("%.3f %s" % (time.time() % 1000, now.replace("\n", " | ")), flush=True)
            last = now
        time.sleep(every)


if __name__ == "__main__":
    main(sys.argv[1:])
