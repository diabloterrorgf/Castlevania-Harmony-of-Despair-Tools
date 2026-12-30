"""Castlevania: Circle of the Moon enemies' voice banks for HoD (the CotM enemies mod's `cotm-voice-bank` converter,
CATACOMBS_PORT.md §5, C4/C6, Q8), made from the player's own USA ROM: VX_ENEMY_<NAME>.xsb/.xwb and the VXJ_ twin, as
the official DLC bosses ship theirs (8-bit Dracula's VX_ENEMY_FC_DRACULA, Beelzebub's VX_ENEMY_BEELZEBUB). An enemy
module returns its bank's name from vtable slot 103 and plays a cue by appending {cue name, x, y} to its list at
module +0xFC (CATACOMBS_NOTES.md:539).

  cerberus         VX_ENEMY_CERBERUS / VXJ_ENEMY_CERBERUS, Dana's seven cues in Dana's order:
                   0x163 howl, 0x164 leap, 0x165 growl, 0x167 landing, 0x166 laser hum (cut to 3 s), 0x169 orb flare,
                   0x186 death howl
  skeleton_bomber  VX_ENEMY_SBOMBER / VXJ_ENEMY_SBOMBER, one cue: 0x18A the bomb's explosion (SKELETON_BOMBER_SPEC:
                   0xC5 << 1). New: Dana has no bomber bank (CATACOMBS_NOTES.md:583); the names are ours (Q6's
                   DLL_SBomb), parameters of voice_bank()

A clean port of DanaCrysalis's mods/catacombs/tools/cerberus_audio.py (CVHDmods, ported with permission), read from
its source and never run: the bank layout (wavebank(), soundbank()) and cue table are Dana's, byte for byte for the
same PCM (test_cotm_enemy_audio.py checks it against a transcription), with:
  - mono 22050 Hz PCM16 as Dana's; the sounds come from our m4a renderer through cotm_nathan_audio.render_clips (its
    convert, Dana's trim scaled to the rate, the 5 ms fade-out), not from agbplay's 48 kHz renders, so the PCM (and
    the sha256s) cannot match Dana's. Acceptance by ear plus length and loudness (Q8, as Nathan Q3).
  - a cut clip (MAX_SECONDS: the laser hum) is cut to its length after the trim, as Dana's, then faded out again
  - one gain for all of a bank's clips so the loudest peaks at PEAK (29000, -1.06 dBFS: Dana's "-1 dBFS"), CotM's
    mix between the clips kept; rounded half to even (numpy's round) and clipped to 16 bits as Dana's
  - category 7 (as VX_ENEMY_FC_DRACULA's sound), volume byte 110 (Dana's final value, user 2026-11-21)
Dana's XSB has checksum 0 at 0x08 (the game loads it); kept, as the layout is Dana's.

Reuse: gba_m4a.render_song and cotm_nathan_audio.render_clips (rendering, trim, fade), cotm_nathan_audio.wavebank
(Dana's wave bank layout: for 22050 Hz mono it is cerberus_audio.wavebank exactly). cotm_nathan_audio.soundbank has
Nathan's cue names (<prefix>_NAT_S<id>), categories and volume 90 built in, so soundbank() here is cerberus_audio's:
the same layout with cue names, category and volume as parameters (checked to give cotm_nathan_audio.soundbank's
bytes for Nathan's names, categories and volume).

Public:
  VOICE_BANKS                         {enemy: {"banks", "cues", "max_seconds"}}
  voice_bank(rom, enemy, ...)         -> ({<bank>.xsb/.xwb, <bank_jp>.xsb/.xwb: bytes}, report)
  voice_banks(rom, ...)               every enemy's banks in one dict, and the reports
  bank_clips(rom, cues, ...)          the clips of one bank (rendered, cut, one gain)
  soundbank(name, cue_names, category, volume, near), verify(xsb, xwb, cue_names, ...)
  DISTANCE_RPC, near_volume(volume)   the game's distance block, and the volume byte that makes up for its cost
Standard library only (gba_m4a, cotm_nathan, cotm_nathan_audio). Nothing is written.
"""
import hashlib
import math
import re
import struct
from array import array

from . import cotm_nathan_audio as ca

__all__ = ["CotmAudioError", "VOICE_BANKS", "LABELS", "RATE", "CHANNELS", "CATEGORY", "VOLUME", "PEAK",
           "RENDER_SECONDS", "DISTANCE_RPC", "PLACELESS", "near_volume", "bank_clips", "soundbank", "verify", "voice_bank", "voice_banks", "apply_gain"]

CotmAudioError = ca.CotmAudioError
_need = ca._need

RATE, CHANNELS = 22050, 1
CATEGORY = 7                 # as VX_ENEMY_FC_DRACULA's sound
VOLUME = 110                 # XACT byte (FAudio curve: 80 = -14 dB, 110 = -8.6 dB, 180 = 0 dB); Dana's, after
                             # the user's "a bit quiet" at 80 (2026-11-21). Dracula's bank 64, Nathan's 90
PEAK = 29000                 # the loudest clip of a bank peaks here (-1.06 dBFS)
RENDER_SECONDS = 20.0        # render cap (the death howl 0x186 runs about 12 s)

VOICE_BANKS = {
    "cerberus": {
        "banks": ("VX_ENEMY_CERBERUS", "VXJ_ENEMY_CERBERUS"),
        "cues": (("VX_EN_CERB_HOWL", 0x163), ("VX_EN_CERB_LEAP", 0x164), ("VX_EN_CERB_GROWL", 0x165),
                 ("VX_EN_CERB_LAND", 0x167), ("VX_EN_CERB_LASER", 0x166), ("VX_EN_CERB_FLARE", 0x169),
                 ("VX_EN_CERB_DEATH", 0x186)),
        "max_seconds": {0x166: 3.0},           # the laser hum loops in CotM (stopped after the sweep)
    },
    "skeleton_bomber": {
        "banks": ("VX_ENEMY_SBOMBER", "VXJ_ENEMY_SBOMBER"),
        "cues": (("VX_EN_SBOMBER_BLAST", 0x18A),),
        "max_seconds": {},
    },
}
LABELS = {0x163: "Cerberus howl (before each attack)", 0x164: "Cerberus leap", 0x165: "Cerberus growl (shakes, B0, D0)",
          0x166: "Cerberus laser hum", 0x167: "Cerberus landing thud", 0x169: "Cerberus orb flare",
          0x186: "Cerberus death howl", 0x18A: "Skeleton Bomber bomb explosion"}

_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,63}$")


def _check_name(name, what):
    _need(isinstance(name, str) and _NAME_RE.match(name), "%s %r: 1 to 63 letters, digits or _" % (what, name))


def _check_cues(cue_names):
    _need(isinstance(cue_names, (list, tuple)) and 0 < len(cue_names) <= 0xFFFE, "cue names must be a non-empty list")
    for n in cue_names:
        _check_name(n, "cue name")
    _need(len(set(cue_names)) == len(cue_names), "a cue name is listed twice")


def _per_cue(value, count, what):
    """An int for every cue, or one per cue (a list)."""
    vals = list(value) if isinstance(value, (list, tuple)) else [value] * count
    _need(len(vals) == count and all(isinstance(v, int) and 0 <= v <= 0xFFFF for v in vals),
          "%s: one 16-bit value, or one per cue" % what)
    return vals


# The game's distance block (B-tools-mod-sounds-no-distance): the five volume curves of DHD_Sound.xgs, one per camera
# zoom (CameraMode_01_Small ... 05_All). At each start the game (sub_82591D70) sets the current zoom's variable to the
# distance in pixels from the middle of the picture; a sound WITHOUT the block ignores it and is as loud at the other
# end of the map. Every stage sound of the game's own characters and enemies has it.
DISTANCE_RPC = bytes.fromhex("0017050000021f0000023f0000025f0000027f0000029f")
# (the block alone costs 4.13 dB however close the sound is: -4.00 of the "All" curve and -0.13 of the "Small" one at
# distance 0. near_volume makes that up, so a bank sounds close by as it did before it had the block)
NEAR_COST_DB = 4.13
# (categories of DHD_Sound.xgs that belong to no place: Music, the BGMs, SE_System, SE_Cursol)
PLACELESS = frozenset((2, 3, 4, 5, 17, 18))


def near_volume(volume):
    """The volume byte that is as loud close by with the distance block as `volume` is without it (255 at most; 0
    stays silent). XACT's byte: 39.69 dB a decade."""
    return min(255, round(volume * 10 ** (NEAR_COST_DB / 39.69)))


def far_volume(volume):
    """near_volume the other way: the byte that is as loud without the block as `volume` is with it, close by."""
    return round(volume / 10 ** (NEAR_COST_DB / 39.69))


def _per_near(near, count):
    vals = list(near) if isinstance(near, (list, tuple)) else [near] * count
    _need(len(vals) == count and all(isinstance(v, bool) for v in vals), "near: true or false, or one per cue")
    return vals


def soundbank(name, cue_names, category=CATEGORY, volume=VOLUME, near=False):
    """cerberus_audio.soundbank (nathan_audio_assets.soundbank's layout with our cue names, category and volume): one
    simple sound per wave (wave i of bank 0), one simple cue per sound, every hash bucket left 0 with the names
    chained. category: one for all cues (Dana's) or one per cue. near (one or one per cue): the sound fades with the
    distance (DISTANCE_RPC, at near_volume(volume)); False is Dana's layout byte for byte, heard everywhere."""
    _check_name(name, "bank name")
    _check_cues(cue_names)
    count = len(cue_names)
    cats = _per_cue(category, count, "category")
    _need(isinstance(volume, int) and 0 <= volume <= 255, "volume is a byte")
    nears = _per_near(near, count)
    raw = name.encode("ascii")
    sound_offset = 202
    sizes = [12 + (len(DISTANCE_RPC) if n else 0) for n in nears]
    cue_offset = sound_offset + sum(sizes)
    hash_offset = cue_offset + count * 5
    index_offset = hash_offset + 32
    name_offset = index_offset + count * 6
    sound, cue, indexes, strings = bytearray(), bytearray(), bytearray(), bytearray()
    for i, label in enumerate(cue_names):
        cue.extend(struct.pack(">BI", 4, sound_offset + len(sound)))
        sound.extend(struct.pack(">BHBhBHHB", 2 if nears[i] else 0, cats[i], near_volume(volume) if nears[i] else volume,
                                 0, 255, sizes[i], i, 0) + (DISTANCE_RPC if nears[i] else b""))
        indexes.extend(struct.pack(">IH", name_offset + len(strings), i + 1 if i < count - 1 else 0xFFFF))
        strings.extend(label.encode("ascii") + b"\0")
    header = bytearray(b"KBDS" + struct.pack(">HHH", 46, 43, 0) + bytes(8) + b"\x03")
    header.extend(struct.pack(">HHHHBHHH", count, 0, 0, 16, 1, count, 0, len(strings)))
    header.extend(struct.pack(">10I", cue_offset, 0xFFFFFFFF, name_offset, 0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF, 138,
                              hash_offset, index_offset, sound_offset))
    header.extend(raw.ljust(64, b"\0"))
    return bytes(header) + raw.ljust(64, b"\0") + bytes(sound) + bytes(cue) + bytes(32) + bytes(indexes) + \
        bytes(strings)


def verify(xsb, xwb, cue_names, category=CATEGORY, volume=VOLUME, channels=CHANNELS, near=False):
    """cotm_nathan_audio.verify's checks with exact cue names, category, volume and distance block (near, as
    soundbank's): raises CotmAudioError on a bank
    pair that does not hold one simple cue per wave in this layout."""
    try:
        _need(xsb[:4] == b"KBDS" and xwb[:4] == b"DNBW", "not an XACT sound/wave bank pair")
        n = struct.unpack_from(">H", xsb, 19)[0]
        cue = struct.unpack_from(">I", xsb, 34)[0]
        ix = struct.unpack_from(">I", xsb, 66)[0]
        _need(n == len(cue_names), "cue count")
        cats = _per_cue(category, n, "category")
        nears = _per_near(near, n)
        for i in range(n):
            flags, sound = struct.unpack_from(">BI", xsb, cue + i * 5)
            cat, = struct.unpack_from(">H", xsb, sound + 1)
            waveid = struct.unpack_from(">H", xsb, sound + 9)[0]
            vol = near_volume(volume) if nears[i] else volume
            _need(flags == 4 and waveid == i and xsb[sound + 3] == vol and cat == cats[i], "cue %d" % i)
            block = DISTANCE_RPC if nears[i] else b""
            _need(xsb[sound] == (2 if nears[i] else 0) and xsb[sound + 12:sound + 12 + len(block)] == block,
                  "cue %d's distance block" % i)
            off, nxt = struct.unpack_from(">IH", xsb, ix + i * 6)
            _need(xsb[off:].split(b"\0")[0] == cue_names[i].encode("ascii"), "cue name %d" % i)
            _need(nxt == (i + 1 if i < n - 1 else 0xFFFF), "name chain %d" % i)
        count = struct.unpack_from(">I", xwb, 56)[0]
        _need(count == n, "wave count")
        waveoff, wavelen = struct.unpack_from(">II", xwb, 44)
        for i in range(n):
            dur, fmt, off, size, loop, loops = struct.unpack_from(">6I", xwb, 148 + i * 24)
            _need(size == (dur >> 4) * 2 * channels and off + size <= wavelen and fmt & 3 == 0 and not loops,
                  "wave %d" % i)
        _need(waveoff + wavelen == len(xwb), "wave data does not end the file")
    except struct.error as e:
        raise CotmAudioError("bank too short (%s)" % e) from None


def _from_big_endian(data):
    a = array("h")
    a.frombytes(data)
    if array("h", [1]).tobytes()[0] == 1:
        a.byteswap()
    return a


def apply_gain(samples, gain):
    """Dana's pcm16: each sample times gain, rounded half to even (numpy's round), clipped to 16 bits."""
    return array("h", [max(-32768, min(32767, round(v * gain))) for v in samples])


def _db(v):
    return round(20 * math.log10(v / 32768.0), 2) if v else None


def bank_clips(rom, cues, max_seconds=None, renders=None, peak=PEAK):
    """One bank's clips: each sound rendered (cotm_nathan_audio.render_clips: mono 22050 Hz, trimmed, faded), cut to
    max_seconds[id] (then faded again), then one gain for all so the loudest peaks at `peak` -> (clips [(big-endian
    PCM16, frames)], gain, per-cue reports). cues: [(cue name, sound id)]. renders: {id: 44.1 kHz stereo
    little-endian PCM16} to use instead of rendering (the ROM is then not read)."""
    cues = list(cues)
    _need(cues and all(isinstance(c, (list, tuple)) and len(c) == 2 for c in cues), "cues: [(cue name, sound id)]")
    names = [c for c, _ in cues]
    ids = [s for _, s in cues]
    _check_cues(names)
    max_seconds = dict(max_seconds or {})
    _need(all(s in ids and isinstance(v, (int, float)) and 0 < v <= RENDER_SECONDS for s, v in max_seconds.items()),
          "max_seconds: {sound id of this bank: seconds}")
    _need(isinstance(peak, int) and 0 < peak <= 32767, "peak out of range")
    rendered = ca.render_clips(rom, ids, RATE, CHANNELS, renders, RENDER_SECONDS)
    raw, reports = [], []
    for (name, sid), c in zip(cues, rendered):
        s = _from_big_endian(c["pcm"])
        rep = dict(c["report"], cue=name, label=LABELS.get(sid, c["report"].get("label", "")), cut=False)
        if sid in max_seconds and len(s) > int(max_seconds[sid] * RATE):
            s = s[:int(max_seconds[sid] * RATE)]
            rep["fade_frames"] = ca.fade_out(s, CHANNELS, RATE)
            rep["cut"] = True
        raw.append(s)
        reports.append(rep)
    loudest = max(max(abs(v) for v in s) for s in raw)
    _need(loudest > 0, "every clip is silent")
    gain = peak / loudest
    clips = []
    for s, rep in zip(raw, reports):
        out = apply_gain(s, gain)
        pk = max(abs(v) for v in out)
        rms = math.sqrt(sum(v * v for v in out) / len(out))
        rep.update(frames=len(out), seconds=round(len(out) / RATE, 4), peak_dbfs=_db(pk), rms_dbfs=_db(rms))
        clips.append((ca._big_endian(out), len(out)))
    return clips, gain, reports


def voice_bank(rom, enemy=None, banks=None, cues=None, max_seconds=None, renders=None, category=CATEGORY,
               volume=VOLUME):
    """One enemy's voice banks -> ({bank.xsb, bank.xwb, bank_jp.xsb, bank_jp.xwb: bytes}, report). enemy: a key of
    VOICE_BANKS (its banks, cues and cuts), or give banks (name, JP twin), cues [(cue name, sound id)] and max_seconds
    yourself. The twin holds the same waves and cue names (as Dana's). rom: bytes or an opened GbaRom."""
    if enemy is not None:
        _need(enemy in VOICE_BANKS, "no voice bank for %r (%s)" % (enemy, ", ".join(sorted(VOICE_BANKS))))
        spec = VOICE_BANKS[enemy]
        banks = spec["banks"] if banks is None else banks
        cues = spec["cues"] if cues is None else cues
        max_seconds = spec["max_seconds"] if max_seconds is None else max_seconds
    _need(isinstance(banks, (list, tuple)) and len(banks) == 2 and banks[0] != banks[1], "banks: (name, JP twin)")
    for b in banks:
        _check_name(b, "bank name")
    _need(cues is not None, "no cues")
    cues = list(cues)
    if hasattr(rom, "read_range") and not (isinstance(renders, dict) and all(s in renders for _, s in cues)):
        rom = rom.read_range(0, rom.size)
    clips, gain, reports = bank_clips(rom, cues, max_seconds, renders)
    names = [c for c, _ in cues]
    files = {}
    for b in banks:
        xwb = ca.wavebank(b, clips, RATE, CHANNELS)
        xsb = soundbank(b, names, category, volume, True)   # (an enemy's sounds: they fade with the distance)
        verify(xsb, xwb, names, category, volume, CHANNELS, True)
        files[b + ".xsb"], files[b + ".xwb"] = xsb, xwb
    report = {"enemy": enemy, "banks": list(banks), "rate": RATE, "channels": CHANNELS, "category": category,
              "volume_byte": volume, "gain_db": round(20 * math.log10(gain), 2), "peak_target": PEAK,
              "cues": reports, "wave_bank_bytes": len(files[banks[0] + ".xwb"]),
              "seconds": round(sum(f for _, f in clips) / RATE, 3),
              "files": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())}}
    return files, report


def voice_banks(rom, enemies=None, renders=None):
    """Every enemy's banks (default all of VOICE_BANKS) -> ({file: bytes}, {enemy: report})."""
    enemies = sorted(VOICE_BANKS) if enemies is None else list(enemies)
    if hasattr(rom, "read_range"):
        rom = rom.read_range(0, rom.size)
    files, reports = {}, {}
    for e in enemies:
        f, r = voice_bank(rom, e, renders={k: v for k, v in (renders or {}).items()
                                            if k in {s for _, s in VOICE_BANKS.get(e, {}).get("cues", ())}} or None)
        _need(not set(f) & set(files), "two enemies' banks share a name")
        files.update(f)
        reports[e] = r
    return files, reports
