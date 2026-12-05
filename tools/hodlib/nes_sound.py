"""NES sounds from the player's own Castlevania NES ROMs, played by each game's own sound driver
(docs/research/ROM_ART_RECIPES.md section 14, rom-sound; the rom-sound format "nes-sound").

The NES has no recorded sounds: the 2A03's APU makes them (two pulse waves, a triangle, noise and 1-bit delta PCM
samples), and a game's sound driver writes its registers each frame. So a sound is played the way an NSF player
does: a 6502 (hodlib/nes_cpu.py) runs the game's own "play sound n" routine once, then its per-frame update routine
60 times a second, with the ROM banked in as the game banks it when it calls them; the APU register writes, timed by
the CPU's cycles, drive an APU model rendered at 44.1 kHz. (Castlevania III (USA)'s MMC5 cart has two more pulse
waves at $5000-$5015, but its driver never writes them: checked on every sound; the Japanese release's VRC6 isn't
read.)

The drivers (Konami's), found by tracing each game's NMI handler and its sound-request routine (GAMES):
  CV1  UNROM, PRG bank 0 at $8000: play $8187 (A = the sound, 0 stops all), update $838A (NMI: JSR $C1D6 bank 0)
  CV2  MMC1, PRG bank 0 at $8000: play $A29B, update $967D (NMI: JSR $C0FB)
  CV3  MMC5 PRG mode 2, $5115 = $98 (8 KB banks $18-$19 at $8000): play $8837, update $89DE (NMI via $E23A)
Sounds and music share one number space in each game, 1 to GAMES' "last" (the driver's own bound: CV1's table ends
at $54, CV2 plays $5D-$5F and $61 as commands, CV3's $6D and up are commands); a song loops until `seconds` ends it."""
import math
from array import array

from . import nes_cpu

CPU_HZ = 1789773            # (NTSC 2A03)
FRAME_CYCLES = 29780.5      # (an NTSC frame: the NMI's rate, 60.0988 Hz)
OUT_RATE = 44100
MAX_SECONDS = 20.0

LENGTHS = (10, 254, 20, 2, 40, 4, 80, 6, 160, 8, 60, 10, 14, 12, 26, 14,
           12, 16, 24, 18, 48, 20, 96, 22, 192, 24, 72, 26, 16, 28, 32, 30)
DUTIES = ((0, 1, 0, 0, 0, 0, 0, 0), (0, 1, 1, 0, 0, 0, 0, 0), (0, 1, 1, 1, 1, 0, 0, 0), (1, 0, 0, 1, 1, 1, 1, 1))
TRIANGLE = tuple(range(15, -1, -1)) + tuple(range(16))
NOISE_PERIODS = (4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068)
DMC_PERIODS = (428, 380, 340, 320, 286, 254, 226, 214, 190, 160, 142, 128, 106, 84, 72, 54)
QUARTERS4 = (7457, 14913, 22371, 29829)        # (the frame counter's quarter-frame clocks, 4-step mode)
QUARTERS5 = (7457, 14913, 22371, 37281)        # (5-step: the 4th step, 29829, clocks nothing)

# (each game's driver: the mapper, its bank state when the game calls the driver (CV3's $5116 bank: $9E, as $E2DA
# sets it; $87 holds the same DPCM samples), the two routines, the last sound number)
GAMES = {
    "NES-CV1-USA": {"mapper": 2, "bank": 0, "play": 0x8187, "update": 0x838A, "last": 0x54, "prg": 0x20000},
    "NES-CV2-USA": {"mapper": 1, "bank": 0, "play": 0xA29B, "update": 0x967D, "last": 0x5B, "prg": 0x20000},
    "NES-CV3-USA": {"mapper": 5, "mode": 2, "banks": {0x5115: 0x98, 0x5116: 0x9E, 0x5117: 0xFF},
                    "play": 0x8837, "update": 0x89DE, "last": 0x6C, "prg": 0x40000},
}


class NesSoundError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise NesSoundError(what)


# ------------------------------------------------------------------------------------------------ the bus
class Bus:
    """The CPU's memory while the driver runs: 2 KB RAM (mirrored), 8 KB PRG-RAM at $6000, the PRG banked by the
    game's mapper (UNROM, MMC1 or MMC5's PRG modes), the APU's registers (each write logged with its cycle), MMC5's
    multiplier. PPU and controller reads give 0, other writes are dropped. differs: PRG ranges [lo, hi) the driver
    must not read (the Anniversary Collection's patched copies, nes_gfx.differs): a read there stops the run."""

    def __init__(self, prg, game, differs=()):
        self.prg = prg
        self.differs = tuple((lo, hi) for lo, hi in differs if lo < len(prg))
        self.ram = bytearray(0x800)
        self.wram = bytearray(0x2000)
        self.cpu = None
        self.log = []                # [(cycle, register, value)]
        self.m = game["mapper"]
        self.n16 = len(prg) // 0x4000
        self.mul = [0xFF, 0xFF]
        self.apu_status = 0
        if self.m == 2:
            self.bank = game["bank"]
        elif self.m == 1:
            self.shift, self.count = 0, 0
            self.ctrl, self.prgreg = 0x0C, game["bank"]
        elif self.m == 5:
            self.mode = game["mode"]
            self.r = {0x5113: 0, 0x5114: 0xFF, 0x5115: 0xFF, 0x5116: 0xFF, 0x5117: 0xFF}
            self.r.update(game["banks"])
        else:
            raise NesSoundError("mapper %d is not one the NES sound player banks" % self.m)

    def _prg8(self, n):
        n %= len(self.prg) // 0x2000
        return n * 0x2000

    def prg_offset(self, a):
        """The PRG offset of CPU address a ($8000-$FFFF). (MMC5's bank registers' bit 7, RAM or ROM, is not read:
        every bank these drivers use is ROM.)"""
        if self.m == 2:
            return ((self.bank % self.n16) * 0x4000 if a < 0xC000 else (self.n16 - 1) * 0x4000) + (a & 0x3FFF)
        if self.m == 1:
            mode = (self.ctrl >> 2) & 3
            b = self.prgreg & 0x0F
            if mode < 2:
                return ((b & 0x0E) % self.n16) * 0x4000 + (a - 0x8000)
            if mode == 2:
                return (0 if a < 0xC000 else (b % self.n16) * 0x4000) + (a & 0x3FFF)
            return ((b % self.n16) * 0x4000 if a < 0xC000 else (self.n16 - 1) * 0x4000) + (a & 0x3FFF)
        r, mode = self.r, self.mode
        if mode == 0:
            return self._prg8(r[0x5117] & 0x7C) + (a - 0x8000)
        if mode == 1:
            reg = r[0x5115] if a < 0xC000 else r[0x5117]
            return self._prg8(reg & 0x7E) + (a & 0x3FFF)
        if mode == 2:
            if a < 0xC000:
                return self._prg8(r[0x5115] & 0x7E) + (a & 0x3FFF)
            reg = r[0x5116] if a < 0xE000 else r[0x5117]
        else:
            reg = r[0x5114 + ((a - 0x8000) >> 13)]
        return self._prg8(reg & 0x7F) + (a & 0x1FFF)

    def read(self, a):
        if a < 0x2000:
            return self.ram[a & 0x7FF]
        if a >= 0x8000:
            o = self.prg_offset(a)
            for lo, hi in self.differs:
                _need(not lo <= o < hi, "the sound driver reads 0x%X, where the Castlevania Anniversary Collection's "
                      "copy differs from the USA cartridge: this sound needs the cartridge ROM" % o)
            return self.prg[o]
        if a >= 0x6000:
            return self.wram[a - 0x6000]
        if a == 0x4015:
            return self.apu_status
        if self.m == 5 and a in (0x5205, 0x5206):
            p = self.mul[0] * self.mul[1]
            return p & 0xFF if a == 0x5205 else p >> 8
        return 0

    def write(self, a, v):
        if a < 0x2000:
            self.ram[a & 0x7FF] = v
        elif 0x4000 <= a <= 0x4017 and a != 0x4014 and a != 0x4016:
            self.log.append((self.cpu.cycles, a, v))
        elif 0x6000 <= a < 0x8000:
            self.wram[a - 0x6000] = v
        elif self.m == 5 and a in (0x5205, 0x5206):
            self.mul[a - 0x5205] = v
        elif self.m == 5 and a == 0x5100:
            self.mode = v & 3
        elif self.m == 5 and 0x5113 <= a <= 0x5117:
            self.r[a] = v
        elif a >= 0x8000:
            if self.m == 2:
                self.bank = v & 0x0F
            elif self.m == 1:
                if v & 0x80:
                    self.shift, self.count, self.ctrl = 0, 0, self.ctrl | 0x0C
                    return
                self.shift |= (v & 1) << self.count
                self.count += 1
                if self.count == 5:
                    if a < 0xA000:
                        self.ctrl = self.shift
                    elif a >= 0xE000:
                        self.prgreg = self.shift
                    self.shift, self.count = 0, 0


# ------------------------------------------------------------------------------------------------ the APU
class _Env:
    def __init__(self):
        self.start, self.div, self.decay = False, 0, 0

    def clock(self, reg):
        if self.start:
            self.start, self.decay, self.div = False, 15, reg & 0x0F
        elif self.div == 0:
            self.div = reg & 0x0F
            if self.decay:
                self.decay -= 1
            elif reg & 0x20:
                self.decay = 15
        else:
            self.div -= 1

    def volume(self, reg):
        return reg & 0x0F if reg & 0x10 else self.decay


class _Pulse:
    def __init__(self, ones, sweep=True):
        self.ones, self.has_sweep = ones, sweep
        self.r0 = self.r1 = 0
        self.timer = 0
        self.length = 0
        self.enabled = False
        self.env = _Env()
        self.phase = 0.0            # (sequencer steps, as a float: 8 a cycle)
        self.sw_div, self.sw_reload = 0, False

    def write(self, i, v):
        if i == 0:
            self.r0 = v
        elif i == 1:
            self.r1, self.sw_reload = v, True
        elif i == 2:
            self.timer = (self.timer & 0x700) | v
        else:
            self.timer = (self.timer & 0xFF) | ((v & 7) << 8)
            if self.enabled:
                self.length = LENGTHS[v >> 3]
            self.phase = 0.0
            self.env.start = True

    def target(self):
        c = self.timer >> (self.r1 & 7)
        if self.r1 & 8:
            return self.timer - c - (1 if self.ones else 0)
        return self.timer + c

    def muted(self):
        return self.timer < 8 or (self.has_sweep and self.target() > 0x7FF)

    def quarter(self):
        self.env.clock(self.r0)

    def half(self):
        if self.length and not self.r0 & 0x20:
            self.length -= 1
        if not self.has_sweep:
            return
        if self.sw_div == 0 and self.r1 & 0x80 and self.r1 & 7 and not self.muted():
            self.timer = max(0, self.target())
        if self.sw_div == 0 or self.sw_reload:
            self.sw_div, self.sw_reload = (self.r1 >> 4) & 7, False
        else:
            self.sw_div -= 1

    def render(self, cycles):
        """The mean output (0-15) over the next `cycles` CPU cycles: the duty wave integrated (a box filter)."""
        period = 2.0 * (self.timer + 1)
        x0 = self.phase
        x1 = x0 + cycles / period
        self.phase = x1 % 8.0
        if not self.length or self.muted():
            return 0.0
        vol = self.env.volume(self.r0)
        if not vol:
            return 0.0
        seq = DUTIES[self.r0 >> 6]
        return vol * (_cum(seq, x1) - _cum(seq, x0)) / (x1 - x0)


def _cum(seq, x):
    """The integral of a step sequence (repeating) from 0 to x steps."""
    n = len(seq)
    whole, frac = divmod(x, 1.0)
    whole = int(whole)
    cyc, k = divmod(whole, n)
    tot = _SUMS[seq]
    return cyc * tot[n] + tot[k] + frac * seq[k]


_SUMS = {}
for _s in DUTIES + (TRIANGLE,):
    _acc = [0]
    for _v in _s:
        _acc.append(_acc[-1] + _v)
    _SUMS[_s] = _acc


class _Triangle:
    def __init__(self):
        self.r0 = 0
        self.timer = 0
        self.length = 0
        self.enabled = False
        self.linear, self.reload = 0, False
        self.phase = 0.0
        self.last = 0.0

    def write(self, i, v):
        if i == 0:
            self.r0 = v
        elif i == 2:
            self.timer = (self.timer & 0x700) | v
        elif i == 3:
            self.timer = (self.timer & 0xFF) | ((v & 7) << 8)
            if self.enabled:
                self.length = LENGTHS[v >> 3]
            self.reload = True

    def quarter(self):
        if self.reload:
            self.linear = self.r0 & 0x7F
        elif self.linear:
            self.linear -= 1
        if not self.r0 & 0x80:
            self.reload = False

    def half(self):
        if self.length and not self.r0 & 0x80:
            self.length -= 1

    def render(self, cycles):
        # (it stops where it is when silenced, holding its level; ultrasonic periods hold the middle, as emulators do)
        if not self.length or not self.linear:
            return self.last
        if self.timer < 2:
            self.last = 7.5
            return self.last
        x0 = self.phase
        x1 = x0 + cycles / (self.timer + 1.0)
        self.phase = x1 % 32.0
        self.last = (_cum(TRIANGLE, x1) - _cum(TRIANGLE, x0)) / (x1 - x0)
        return self.last


class _Noise:
    def __init__(self):
        self.r0 = self.r2 = 0
        self.length = 0
        self.enabled = False
        self.env = _Env()
        self.lfsr = 1
        self.acc = 0.0

    def write(self, i, v):
        if i == 0:
            self.r0 = v
        elif i == 2:
            self.r2 = v
        elif i == 3:
            if self.enabled:
                self.length = LENGTHS[v >> 3]
            self.env.start = True

    def quarter(self):
        self.env.clock(self.r0)

    def half(self):
        if self.length and not self.r0 & 0x20:
            self.length -= 1

    def render(self, cycles):
        period = NOISE_PERIODS[self.r2 & 0x0F]
        bit = 6 if self.r2 & 0x80 else 1
        self.acc += cycles
        steps = int(self.acc // period)
        self.acc -= steps * period
        vol = self.env.volume(self.r0) if self.length else 0
        on = 0
        n = max(steps, 1)
        for _ in range(steps):
            fb = (self.lfsr ^ (self.lfsr >> bit)) & 1
            self.lfsr = (self.lfsr >> 1) | (fb << 14)
            on += not self.lfsr & 1
        if steps == 0:
            on = not self.lfsr & 1
        return vol * on / n


class _Dmc:
    def __init__(self, bus):
        self.bus = bus
        self.r0 = 0
        self.level = 0
        self.addr_reg = self.len_reg = 0
        self.addr = 0xC000
        self.left = 0
        self.shift, self.bits, self.silent = 0, 0, True
        self.acc = 0.0

    def write(self, i, v):
        if i == 0:
            self.r0 = v
        elif i == 1:
            self.level = v & 0x7F
        elif i == 2:
            self.addr_reg = v
        else:
            self.len_reg = v

    def restart(self):
        self.addr = 0xC000 + self.addr_reg * 64
        self.left = self.len_reg * 16 + 1

    def render(self, cycles):
        period = DMC_PERIODS[self.r0 & 0x0F]
        self.acc += cycles
        total, n = 0.0, 0
        while self.acc >= period:
            self.acc -= period
            if self.bits == 0:
                self.bits = 8
                if self.left:
                    self.shift = self.bus.read(self.addr)
                    self.addr = 0x8000 if self.addr == 0xFFFF else self.addr + 1
                    self.left -= 1
                    self.silent = False
                    if not self.left and self.r0 & 0x40:
                        self.restart()
                else:
                    self.silent = True
            if not self.silent:
                if self.shift & 1:
                    if self.level <= 125:
                        self.level += 2
                elif self.level >= 2:
                    self.level -= 2
            self.shift >>= 1
            self.bits -= 1
            total += self.level
            n += 1
        return total / n if n else float(self.level)


class Apu:
    """The 2A03's APU driven by a log of register writes, rendered at OUT_RATE."""

    def __init__(self, bus):
        self.p1, self.p2 = _Pulse(True), _Pulse(False)
        self.tri, self.noise, self.dmc = _Triangle(), _Noise(), _Dmc(bus)
        self.five = False
        self.fc = 0.0              # (cycles into the frame counter's sequence)

    def write(self, a, v):
        if a < 0x4004:
            self.p1.write(a - 0x4000, v)
        elif a < 0x4008:
            self.p2.write(a - 0x4004, v)
        elif a < 0x400C:
            self.tri.write(a - 0x4008, v)
        elif a < 0x4010:
            self.noise.write(a - 0x400C, v)
        elif a < 0x4014:
            self.dmc.write(a - 0x4010, v)
        elif a == 0x4015:
            for ch, bit in ((self.p1, 1), (self.p2, 2), (self.tri, 4), (self.noise, 8)):
                ch.enabled = bool(v & bit)
                if not ch.enabled:
                    ch.length = 0
            if v & 0x10:
                if not self.dmc.left:
                    self.dmc.restart()
            else:
                self.dmc.left = 0
        elif a == 0x4017:
            self.five = bool(v & 0x80)
            self.fc = 0.0
            if self.five:
                self._quarter()
                self._half()

    def _quarter(self):
        self.p1.quarter()
        self.p2.quarter()
        self.tri.quarter()
        self.noise.quarter()

    def _half(self):
        self.p1.half()
        self.p2.half()
        self.tri.half()
        self.noise.half()

    def status(self):
        return sum(b for ch, b in ((self.p1, 1), (self.p2, 2), (self.tri, 4), (self.noise, 8)) if ch.length) | \
            (0x10 if self.dmc.left else 0)

    def _advance(self, cycles):
        """Run the frame counter over `cycles`."""
        q = QUARTERS5 if self.five else QUARTERS4
        end = self.fc + cycles
        for i, at in enumerate(q):
            if self.fc < at <= end:
                self._quarter()
                if i in (1, 3):
                    self._half()
        period = 37282 if self.five else 29830
        if end >= period:
            end -= period
            for i, at in enumerate(q):
                if at <= end:
                    self._quarter()
                    if i in (1, 3):
                        self._half()
        self.fc = end

    def sample(self, cycles):
        """One output sample over the next `cycles` CPU cycles: the 2A03's mixer, 0..1."""
        self._advance(cycles)
        p = self.p1.render(cycles) + self.p2.render(cycles)
        t, n, d = self.tri.render(cycles), self.noise.render(cycles), self.dmc.render(cycles)
        out = 95.88 / (8128.0 / p + 100.0) if p > 0 else 0.0
        tnd = t / 8227.0 + n / 12241.0 + d / 22638.0
        if tnd > 0:
            out += 159.79 / (1.0 / tnd + 100.0)
        return out


# ------------------------------------------------------------------------------------------------ playing a sound
def prg_of(body, code):
    """The PRG of a ROM body (the PRG then the CHR): its first GAMES[code]["prg"] bytes."""
    _need(code in GAMES, "no NES sound driver is known for %s" % code)
    prg = GAMES[code]["prg"]
    _need(len(body) >= prg, "the ROM body is shorter than its PRG (%d bytes)" % prg)
    return bytes(body[:prg])


class Player:
    """A game's sound driver on the CPU, with its APU: play(n), then frames."""

    def __init__(self, prg, code, differs=()):
        _need(code in GAMES, "no NES sound driver is known for %s" % code)
        self.game = GAMES[code]
        self.bus = Bus(prg, self.game, differs)
        self.cpu = nes_cpu.Cpu(self.bus)
        self.bus.cpu = self.cpu
        self.apu = Apu(self.bus)
        for a, v in ((0x4015, 0x0F), (0x4017, 0x40)):
            self.apu.write(a, v)
        self.t = 0.0                 # (the CPU cycle the next output sample starts at)
        self.frame_at = 0.0

    def _call(self, addr, a=0):
        self.cpu.cycles = int(self.frame_at)
        self.bus.apu_status = self.apu.status()
        try:
            self.cpu.call(addr, a=a, max_cycles=200_000)
        except nes_cpu.NesCpuError as e:
            raise NesSoundError("the sound driver: %s" % e) from None

    def play(self, n):
        self._call(self.game["play"], a=n)

    def render(self, seconds):
        """array('f') mono at OUT_RATE: `seconds` of frames, the driver's update run at each frame's start."""
        out = array("f")
        total = int(seconds * OUT_RATE)
        step = CPU_HZ / float(OUT_RATE)
        pending = []
        while len(out) < total:
            self._call(self.game["update"])
            pending.extend(self.bus.log)
            self.bus.log = []
            self.frame_at += FRAME_CYCLES
            while self.t < self.frame_at and len(out) < total:
                while pending and pending[0][0] <= self.t:
                    _c, a, v = pending.pop(0)
                    self.apu.write(a, v)
                out.append(self.apu.sample(step))
                self.t += step
        return out


def render(body, code, n, seconds):
    """array('h') mono at OUT_RATE: sound n of the game's driver, `seconds` long (a high-pass as the NES's own output
    filters, then scaled to 16 bits). The Anniversary Collection's patched copy of a game plays when the driver reads
    none of the bytes the copy changed (nes_gfx.differs), else NesSoundError."""
    _need(0 < seconds <= MAX_SECONDS, "seconds 0 to %g" % MAX_SECONDS)
    _need(code in GAMES and 1 <= n <= GAMES[code]["last"], "sound is 1 to %d in %s" % (
        GAMES.get(code, {}).get("last", 0), code))
    from . import nes_gfx
    p = Player(prg_of(body, code), code, nes_gfx.differs(body))
    p.play(n)
    raw = p.render(seconds)
    # (the NES's output filters: high-pass at 90 Hz and 440 Hz, low-pass at 14 kHz; the DC the mixer leaves goes)
    out = array("h")
    a90 = math.exp(-2 * math.pi * 90.0 / OUT_RATE)
    a440 = math.exp(-2 * math.pi * 440.0 / OUT_RATE)
    b14 = 1 - math.exp(-2 * math.pi * 14000.0 / OUT_RATE)
    x1 = y1 = x2 = y2 = lp = 0.0
    prev = raw[0] if raw else 0.0
    x1 = prev
    for x in raw:
        y1 = a90 * (y1 + x - x1)
        x1 = x
        y2 = a440 * (y2 + y1 - x2)
        x2 = y1
        lp += b14 * (y2 - lp)
        v = int(round(lp * 40000.0))
        out.append(32767 if v > 32767 else -32768 if v < -32768 else v)
    return out
