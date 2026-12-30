"""Shield Rod and Familiars sound banks from the player's own Castlevania: Symphony of the Night (USA) disc.

Made after DanaCrysalis's CVHDmods (MIT, NOTICE.md). The two ports each get their own XACT bank (user, 2026-11-23): SE_SHIELDROD.xsb/.xwb and SE_FAMILIAR.xsb/.xwb.
They are new files, served by the redirects and loaded by the proxy feature the way CVHDmods does; nothing is appended
to the game's boot banks. This module makes them the way CVHDmods' builders do (build_shield_audio.py and
build_familiar_audio.py, read as a reference, nothing run), with our own parts:

  disc data      DRA.BIN: the common VAB (bank 0; header +0x1107C..+0x1407C, body +0x9B6A0..+0xDD350), the sound
                 table (+0x1F554, 7-byte rows: vab, program, note, volume, mode, tone, priority) and the sound scripts
                 (row vab 9: pointer table +0x21ECC indexed by program + 1, 6-byte events vab, program, note, tone,
                 volume, wait, ended by 0xFF, inside +0x2097C..+0x21ECC). SERVANT/SD_FAIRY, SD_DEVIL, SD_SWORD .VH/.VB:
                 the familiars' voices (loaded as sound bank 2).
  pitch          the SDK's _spu_note2pitch from the disc's own SLUS_000.67 (0x8002B13C), run in hodlib.r3000 as
                 CVHDmods runs it in Unicorn (a0 center, a1 fine, a2 note, a3 0; v0 clamped to 1..3FFFh). Every
                 value is cross-checked against ps1audio.note_to_pitch and the report flags any difference.
  register stream / render / trim    hodlib.ps1audio (vab_event_stream, render_stream, stream_end, trim_render): two
                 voices per event, two voice pairs, MVOL 1FFFh, dry; 44.1 kHz stereo PCM16, trimmed 20 ms after the
                 last frame louder than 2.
  banks          hodlib.xact, in CVHDmods' layout: one simple sound per clip (flags 2 = the game's distance RPC block,
                 pitch 0, priority 255), one complex single-sound cue per clip (instance limit 1, replace: flags
                 0x10, transition -1), 16 hash buckets all pointing at one chain through the cues, cues sorted by
                 sound id; the wave bank with name size 0, no seek-table segment and no padding after the last wave.

Public:
  shield_rod_bank(disc, ids=None)  -> ({"SE_SHIELDROD.xsb": bytes, "SE_SHIELDROD.xwb": bytes}, report)
  familiar_bank(disc)              -> ({"SE_FAMILIAR.xsb": bytes, "SE_FAMILIAR.xwb": bytes}, report)
  disc: a dumps.Ps1Disc, or a path to the .chd/.cue/.bin/.iso (opened and closed here).
  report: dict(bank, files (sha256), sources (sha256 of DRA.BIN / VABs / SLUS), cues: [per-cue dict as CVHDmods'
  manifest "effects" (id, cue, sound_table_row, voices, wav_sha256, frames, seconds, peak, register_stream_sha256)
  plus category, volume, bank, events, pitch_formula_mismatches, estimated_frames], seconds (build time)).

Known differences from CVHDmods' output (so their banks' sha256s cannot match ours):
  - PCM: ps1audio is a clean SPU implementation, not the PCSX/P.E.Op.S. core CVHDmods runs (see ps1audio's docstring:
    key-on timing, interpolation details, envelopes). The register streams are built the same way, so
    register_stream_sha256 is the value to compare when CVHDmods' manifest is at hand.
  - XSB checksum: xact.py writes the correct FCS-16 at 0x08; CVHDmods leaves 0 there. Everything else in the XSB is
    laid out as theirs.
"""
import hashlib
import os
import struct
import time

from . import ps1audio as P
from . import xact

__all__ = ["shield_rod_bank", "familiar_bank", "SotnSource", "sound_row", "sound_events", "build_clip",
           "pack_banks", "SHIELD_ROD_IDS", "SHIELD_ROD_EXTRA_IDS", "SHIELD_ROD_UNTRACED_IDS", "FAMILIAR_SOUNDS",
           "shield_rod_id_sites", "SotnAudioError"]

RATE = P.RATE

# ---- DRA.BIN layout (SotN USA; DRA.BIN loads at 0x800A0000)
DRA_BASE = 0x800A0000
VH_RANGE = (0x1107C, 0x1407C)
VB_RANGE = (0x9B6A0, 0xDD350)
SOUND_TABLE = 0x1F554
USA_EXE_SHA256 = "8f3e09b5b607a49aab94a5516ca742a3a1ca93b086d0e91a8067c79faeaeab08"   # SLUS_000.67 (CVHDmods' check)
# The other files the banks are made from, as on the USA disc (a patched disc, e.g. a randomizer, is refused by name)
USA_FILE_SHA256 = {
    "DRA.BIN": "6cb1383b5b94e0bcad041af9856853907226091c184071917a739b91734af66b",
    "SERVANT/SD_FAIRY.VH": "d1c205c59563d9b5063333edb56037736f140bcdbbd060461171d8366745b4ef",
    "SERVANT/SD_FAIRY.VB": "ad8a703c2ace9d8f65f09dc64d06a522d21fdb9665eff6fedbef0b40b47d8355",
    "SERVANT/SD_DEVIL.VH": "141de6a1224c0344187967ee9e47c779fa6adfe908c59b7c6ea8003082d89599",
    "SERVANT/SD_DEVIL.VB": "f9dd35a82d594d8c7893de8cf01ffbe42c70afb7c526e2d9c4a4f08737b8d86b",
    "SERVANT/SD_SWORD.VH": "fee1c5572b97ef24af7b1e108755435bd6e6907bf114e8c9ebad535f0b7f41cc",
    "SERVANT/SD_SWORD.VB": "c6aa64d4fd7f15abcbbf95f815d463fa132d4cebb477cc5217ad5af355a5b338",
}
ROW = 7
FIRST_ID = 0x600
SCRIPTS = (0x2097C, 0x21ECC)
SCRIPT_POINTERS = 0x21ECC
SCRIPT_VAB = 9
NOTE2PITCH = 0x8002B13C
TRAP = 0x801F0000

# ---- XACT parameters (CVHDmods)
EFFECT_CATEGORY, VOICE_CATEGORY = 9, 30
SHIELD_ROD_VOLUME = 68               # build_shield_audio.XACT_VOLUME
VOICE, EFFECT = (VOICE_CATEGORY, 90), (EFFECT_CATEGORY, 68)    # build_familiar_audio VOICE / EFFECT
HASH_BUCKETS = 16                    # CVHDmods writes 16 empty buckets whatever the cue count
WAVE_ALIGN = 0x800

# ---- Shield Rod: the fifteen effects of CVHDmods' bank (SHIELD_ROD_HANDOFF.md: "Fifteen effects: 062F, 0634, ...").
# Thirteen come from their traces of the 13 shield spells and their children; 0x634/0x64B (Axe Knight contact and
# footsteps) are added by hand (build_shield_audio.EXTRA_IDS). The traces are not rebuilt here: the list is fixed and
# checked against the disc (each id is an `ori a0, zero, id` immediate in a shield slot's code, see shield_rod_id_sites).
SHIELD_ROD_EXTRA_IDS = (0x634, 0x64B)
SHIELD_ROD_IDS = (0x62F, 0x634, 0x636, 0x63C, 0x641, 0x64B, 0x660, 0x668, 0x669, 0x66A, 0x689, 0x69D, 0x6B0, 0x6B1,
                  0x6B2)
# immediates the same scan finds in the shield slots whose code paths the traces never reached (not in their bank)
SHIELD_ROD_UNTRACED_IDS = (0x60C, 0x664)
SHIELD_SLOTS = (8, 9, 10, 11, 23, 24, 25, 26, 27, 28, 29, 52, 58)
WEAPON_SLOT, WEAPON_GFX = 0x7000, 0x4000      # BIN/WEAPON0.BIN: per slot 0x4000 graphics then 0x3000 code

# ---- Familiars: build_familiar_audio.SOUNDS (header constant -> (sound id, bank)); 'common' = DRA.BIN bank 0,
# otherwise the servant VAB loaded as bank 2.
FAMILIAR_SOUNDS = {
    'kFaerieCueHealing': (0x885, 'SD_FAIRY'), 'kFaerieCuePotion': (0x886, 'SD_FAIRY'),
    'kFaerieCueRegeneration': (0x887, 'SD_FAIRY'), 'kFaerieCueOhNo': (0x891, 'SD_FAIRY'),
    'kDemonCueFireSpear': (0x8A3, 'SD_DEVIL'), 'kDemonCueIceSpear': (0x8A4, 'SD_DEVIL'),
    'kDemonCueThunderSpear': (0x8A5, 'SD_DEVIL'),
    'kSwordCueSlash': (0x8B2, 'SD_SWORD'), 'kSwordCueSlice': (0x8B3, 'SD_SWORD'),
    'kSwordCueSweep': (0x672, 'common'), 'kSwordCueWingFlap': (0x6C6, 'common'),
    'kGhostCueGlassShards': (0x6B0, 'common'), 'kBatCueScreech': (0x64E, 'common'),
    'kSwordCueSwoosh': (0x63F, 'common'), 'kSwordCueBrothers': (0x8B6, 'SD_SWORD'),
    'kSwordCueMagicSwitch': (0x69D, 'common'),
    'kGhostCueHeal': (0x68E, 'common'),
}
FAMILIAR_KIND = {'kGhostCueGlassShards': (EFFECT_CATEGORY, 56)}   # the ring sound, quieter (CVHDmods, Nov 18)
SERVANT_SLOT = 2


class SotnAudioError(ValueError):
    pass


def _sha(b):
    return hashlib.sha256(b).hexdigest()


# ================================================================================================ disc data

def sound_row(dra, sid):
    """The 7-byte sound-table row of sound `sid` (0x600..): [vab, prog, note, volume, mode, tone, priority]."""
    if not isinstance(sid, int) or sid < FIRST_ID:
        raise SotnAudioError("sound id must be an integer >= 0x%X (got %r)" % (FIRST_ID, sid))
    at = SOUND_TABLE + (sid - FIRST_ID) * ROW
    if at + ROW > SCRIPTS[0] or at + ROW > len(dra):
        raise SotnAudioError("sound id 0x%X is past the sound table" % sid)
    return list(dra[at:at + ROW])


def sound_events(dra, sid):
    """(row, events) as CVHDmods' sound_events: one event for a plain row; the script's events for a row of vab 9.

    events: dicts vab, prog, note, volume, tone, tick (60 Hz). The row volume is scaled (127 * volume) >> 7 and a
    script event's volume is (that * event volume) >> 7; each event waits (its wait byte + 1) ticks.
    """
    row = sound_row(dra, sid)
    vab, prog, note, volume, _mode, tone, _priority = row
    effective = (127 * volume) >> 7
    if vab != SCRIPT_VAB:
        return row, [dict(vab=vab, prog=prog, note=note, volume=effective, tone=tone, tick=0)]
    pa = SCRIPT_POINTERS + (prog + 1) * 4
    if pa + 4 > len(dra):
        raise SotnAudioError("sound 0x%X: script %d's pointer is past DRA.BIN" % (sid, prog))
    at = struct.unpack_from("<I", dra, pa)[0] - DRA_BASE
    if not SCRIPTS[0] <= at < SCRIPTS[1]:
        raise SotnAudioError("sound 0x%X: script %d points outside the script area (0x%X)" % (sid, prog, at))
    events, tick = [], 0
    while dra[at] != 0xFF:
        if at + 6 > SCRIPTS[1]:
            raise SotnAudioError("sound 0x%X: script %d runs past the script area" % (sid, prog))
        v, p, n, t, vol, wait = dra[at:at + 6]
        events.append(dict(vab=v, prog=p, note=n, volume=(effective * vol) >> 7, tone=t, tick=tick))
        tick += wait + 1
        at += 6
    return row, events


class SotnSource:
    """The parts of one SotN USA disc the builders need, read once: DRA.BIN, SLUS_000.67, the VABs, the pitch routine."""

    def __init__(self, disc, check_exe=True):   # (check_exe=False: tests with a synthetic disc only)
        try:
            self.exe = disc.read_file("SLUS_000.67")
            self.dra = disc.read_file("DRA.BIN")
        except (OSError, ValueError) as e:   # (another region's disc, or a damaged one)
            raise SotnAudioError("SotN USA's files could not be read from this disc: another version, or a damaged "
                                 "image (%s)" % e) from None
        if check_exe and _sha(self.exe) != USA_EXE_SHA256:   # (as CVHDmods' installer: the USA program only)
            raise SotnAudioError("SLUS_000.67 is not SotN USA's (another version of the disc?)")
        if check_exe and USA_FILE_SHA256.get("DRA.BIN") and _sha(self.dra) != USA_FILE_SHA256["DRA.BIN"]:
            raise SotnAudioError("DRA.BIN differs from SotN USA's (a patched disc?)")
        self._check = check_exe
        self._disc = disc
        if len(self.dra) < VB_RANGE[1] or self.dra[VH_RANGE[0]:VH_RANGE[0] + 4] != b"pBAV":
            raise SotnAudioError("DRA.BIN is not SotN USA's (no VAB header at +0x%X)" % VH_RANGE[0])
        self.vabs, self.vab_sha = {}, {}
        self._cpu = None
        self._pitch = {}
        self.pitch_mismatches = []

    # -- banks
    def vab(self, bank):
        """'common' (DRA.BIN bank 0) or a SERVANT VAB name -> (Vab, SPU RAM image)."""
        if bank not in self.vabs:
            if bank == "common":
                vh, vb = self.dra[VH_RANGE[0]:VH_RANGE[1]], self.dra[VB_RANGE[0]:VB_RANGE[1]]
            else:
                try:
                    vh = self._disc.read_file("SERVANT/%s.VH" % bank)
                    vb = self._disc.read_file("SERVANT/%s.VB" % bank)
                except (OSError, ValueError) as e:
                    raise SotnAudioError("SERVANT/%s could not be read from the disc (%s)" % (bank, e)) from None
                for ext, b in (("VH", vh), ("VB", vb)):
                    want = USA_FILE_SHA256.get("SERVANT/%s.%s" % (bank, ext))
                    if self._check and want and _sha(b) != want:
                        raise SotnAudioError("SERVANT/%s.%s differs from SotN USA's (a patched disc?)" % (bank, ext))
            self.vabs[bank] = (P.parse_vab(vh, vb), P.vab_ram(vb))
            self.vab_sha[bank] = {"vh_sha256": _sha(vh), "vb_sha256": _sha(vb)}
        return self.vabs[bank]

    # -- pitch: the disc's own routine
    def pitch(self, center, fine, note):
        key = (center, fine, note)
        p = self._pitch.get(key)
        if p is None:
            if self._cpu is None:
                from . import r3000
                mem = r3000.Memory()
                r3000.load_psx_exe(mem, self.exe)
                self._cpu = r3000.R3000(mem, compat="unicorn")
            res = self._cpu.run_call(NOTE2PITCH, (center, fine, note, 0), ra_trap=TRAP, max_steps=10000,
                                     sp=0x801FF000)
            p = max(1, min(0x3FFF, res.v0))
            self._pitch[key] = p
            try:
                formula = max(1, min(0x3FFF, P.note_to_pitch(center, fine, note)))
            except ValueError:
                formula = None
            if formula != p:
                self.pitch_mismatches.append(dict(center=center, fine=fine, note=note, disc=p, formula=formula))
        return p

    def close(self):
        if self._cpu is not None:
            self._cpu.close()
            self._cpu = None

    def sources(self):
        out = {"dra_sha256": _sha(self.dra), "slus_sha256": _sha(self.exe)}
        for bank, s in sorted(self.vab_sha.items()):
            out[bank] = s
        return out


# ================================================================================================ one clip

def build_clip(src, sid, bank="common", slot=0):
    """Render sound `sid` from `bank` (its events must name VAB slot `slot`: 0 common, 2 servant).

    -> (pcm little-endian stereo PCM16, trimmed; report dict).
    """
    row, events = sound_events(src.dra, sid)
    for e in events:
        if e["vab"] != slot:
            raise SotnAudioError("sound 0x%X: an event plays VAB slot %d, not %d (%s)" % (sid, e["vab"], slot, bank))
        if e["volume"] > 127:
            raise SotnAudioError("sound 0x%X: event volume %d is above 127" % (sid, e["volume"]))
    vab, ram = src.vab(bank)
    before = len(src.pitch_mismatches)
    writes, voices, tail = P.vab_event_stream(events, vab, pitch=src.pitch)
    stream = P.pack_register_stream(writes)
    end = P.stream_end(tail)
    pcm = P.render_stream(ram, writes, end)
    trimmed, frames, peak = P.trim_render(pcm, sound="0x%X" % sid)
    if peak >= 32767:
        raise SotnAudioError("sound 0x%X clips (peak %d)" % (sid, peak))
    wav = P.wav_bytes(trimmed)
    entry = dict(id=sid, bank=bank, sound_table_row=row, events=events,
                 voices=[dict(v, event=dict(v["event"])) for v in voices],
                 register_stream_sha256=_sha(stream), register_writes=len(writes), rendered_frames=end,
                 estimated_frames=tail, frames=frames, seconds=frames / RATE, peak=peak,
                 pcm_sha256=_sha(trimmed), wav_sha256=_sha(wav),
                 pitch_formula_mismatches=src.pitch_mismatches[before:])
    return trimmed, entry


# ================================================================================================ banks

def pack_banks(name, clips, rate=RATE, channels=2):
    """XACT banks in CVHDmods' layout. clips: dicts cue, pcm (LE PCM16) or data (the same, big-endian: romsound's
    "cvhd" banks), category, volume, near (True); rate and channels: the waves' (CVHDmods': 44.1 kHz stereo). -> (xsb, xwb)."""
    if not clips:
        raise SotnAudioError("a bank needs at least one clip")
    entries, sounds, cues = [], [], []
    frame = 2 * channels
    for i, c in enumerate(clips):
        data = c["data"] if "data" in c else P.to_big_endian(c["pcm"])
        if len(data) % frame:
            raise SotnAudioError("clip %s: PCM is not whole %d-channel frames" % (c["cue"], channels))
        entries.append(xact.WaveEntry(xact.MiniFormat.pcm(channels, rate), data, len(data) // frame))
        near = c.get("near", True)   # (False: no distance block, heard everywhere)
        sounds.append(xact.Sound(0x02 if near else 0, c["category"], c["volume"], 0, 255, track=i, wavebank=0,
                                 rpc=P.DISTANCE_RPC if near else b""))
        cues.append(xact.Cue(c["cue"], i, flags=0x04, transition=0xFFFFFFFF, instance_limit=1, fade_in=0,
                             fade_out=0, instance_flags=0x10))
    n = len(clips)
    sb = xact.SoundBank(name, [name], sounds, cues, hash_heads=[0] * HASH_BUCKETS,
                        hash_next=list(range(1, n)) + [0xFFFF])
    xsb = xact.write_soundbank(sb)
    xwb = _cvhd_wavebank(xact.write_wavebank(xact.WaveBank(name, entries, flags=0, alignment=WAVE_ALIGN,
                                                           name_size=0)))
    return xsb, xwb


def _cvhd_wavebank(blob):
    """xact.write_wavebank output -> CVHDmods' layout: seek-table segment (0, 0) and the wave data not padded after
    its last wave (each wave still starts on 0x800)."""
    out = bytearray(blob)
    struct.pack_into(">II", out, 0x0C + 2 * 8, 0, 0)
    bank_off = struct.unpack_from(">I", out, 0x0C)[0]
    count = struct.unpack_from(">I", out, bank_off + 4)[0]
    meta_off = struct.unpack_from(">I", out, 0x0C + 8)[0]
    data_off = struct.unpack_from(">I", out, 0x0C + 4 * 8)[0]
    used = 0
    for i in range(count):
        _fd, _fmt, poff, plen, _ls, _ll = struct.unpack_from(">6I", out, meta_off + 0x18 * i)
        used = max(used, poff + plen)
    struct.pack_into(">I", out, 0x0C + 4 * 8 + 4, used)
    return bytes(out[:data_off + used])


# ================================================================================================ the two mods

def _with_disc(disc, fn):
    if isinstance(disc, (str, bytes, os.PathLike)):
        from . import dumps
        try:
            d = dumps.Ps1Disc(os.fsdecode(disc))
        except (OSError, ValueError) as e:
            raise SotnAudioError("the disc image can't be opened (%s)" % e) from None
        try:
            return fn(d)
        finally:
            d.close()
    return fn(disc)


def _bank(disc, name, prefix, plan, progress):
    """plan: [(sid, bank, slot, category, volume, label)] sorted by id."""
    t0 = time.perf_counter()
    src = SotnSource(disc)
    try:
        return _bank_from(src, name, prefix, plan, progress, t0)
    except SotnAudioError:
        raise
    except Exception as e:  # noqa: BLE001  (whatever a renderer, the VAB reader or the CPU raises: one error type)
        raise SotnAudioError("the %s bank could not be made (%s: %s)" % (name, type(e).__name__, e)) from e
    finally:
        src.close()


def _bank_from(src, name, prefix, plan, progress, t0):
    clips, cues = [], []
    for sid, bank, slot, category, volume, label in plan:
        t1 = time.perf_counter()
        pcm, entry = build_clip(src, sid, bank, slot)
        cue = "%s%04X" % (prefix, sid)
        entry.update(cue=cue, category=category, volume=volume, render_seconds=time.perf_counter() - t1)
        if label:
            entry["constant"] = label
        clips.append(dict(cue=cue, pcm=pcm, category=category, volume=volume))
        cues.append(entry)
        if progress:
            progress("%s: %.3f s, peak %d (%.1f s to render)" % (cue, entry["seconds"], entry["peak"],
                                                               entry["render_seconds"]))
    xsb, xwb = pack_banks(name, clips)
    files = {name + ".xsb": xsb, name + ".xwb": xwb}
    report = dict(bank=name, sample_rate=RATE, channels=2, files={k: _sha(v) for k, v in files.items()},
                  sources=src.sources(), pitch="SLUS_000.67 _spu_note2pitch 0x8002B13C run in hodlib.r3000",
                  pitch_formula_mismatches=list(src.pitch_mismatches), cues=cues,
                  seconds=time.perf_counter() - t0)
    return files, report


def shield_rod_bank(disc, ids=None, progress=None):
    """SE_SHIELDROD.xsb/.xwb: cues SE_SR_%04X (category 9, volume 68), one per id (default SHIELD_ROD_IDS), all
    from DRA.BIN's bank 0. -> (files, report)."""
    ids = sorted(set(SHIELD_ROD_IDS if ids is None else ids))
    plan = [(sid, "common", 0, EFFECT_CATEGORY, SHIELD_ROD_VOLUME, None) for sid in ids]
    return _with_disc(disc, lambda d: _bank(d, "SE_SHIELDROD", "SE_SR_", plan, progress))


def familiar_plan():
    by_id = {}
    for label, (sid, bank) in FAMILIAR_SOUNDS.items():
        category, volume = FAMILIAR_KIND.get(label, VOICE if bank != "common" else EFFECT)
        by_id[sid] = (sid, bank, 0 if bank == "common" else SERVANT_SLOT, category, volume, label)
    return [by_id[s] for s in sorted(by_id)]


def familiar_bank(disc, progress=None):
    """SE_FAMILIAR.xsb/.xwb: the 17 cues SE_FM_%04X of build_familiar_audio (voices: category 30, volume 90, from the
    SERVANT VABs; effects: category 9, volume 68 (the ghost ring 56), from bank 0). -> (files, report)."""
    plan = familiar_plan()
    return _with_disc(disc, lambda d: _bank(d, "SE_FAMILIAR", "SE_FM_", plan, progress))


# ================================================================================================ provenance

def shield_rod_id_sites(disc):
    """{sound id: [(slot, code offset), ...]} for every `ori/addiu a0, zero, imm` (imm 0x600..0x9FF) in the 13 shield
    slots of BIN/WEAPON0.BIN with a `lw` of the SDK sound pointer (0x8003C7DC) within 8 words (it is 3 words before
    in every call found)."""
    def scan(d):
        w0 = d.read_file("BIN/WEAPON0.BIN")
        out = {}
        for slot in SHIELD_SLOTS:
            code = w0[slot * WEAPON_SLOT + WEAPON_GFX:(slot + 1) * WEAPON_SLOT]
            words = struct.unpack("<%dI" % (len(code) // 4), code)
            for i, w in enumerate(words):
                op, rs, rt, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
                if op in (0x09, 0x0D) and rs == 0 and rt == 4 and 0x600 <= imm < 0xA00:
                    if any(words[j] >> 26 == 0x23 and words[j] & 0xFFFF == 0xC7DC
                           for j in range(max(0, i - 8), min(len(words), i + 8))):
                        out.setdefault(imm, []).append((slot, i * 4))
        return out
    return _with_disc(disc, scan)
