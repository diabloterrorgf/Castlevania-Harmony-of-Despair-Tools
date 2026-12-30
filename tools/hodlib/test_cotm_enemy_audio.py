"""The CotM enemy voice banks (hodlib/cotm_enemy_audio.py): Dana's bank layout and cue table, byte for byte for the
same clips; the real banks' length and loudness.

Dana's tools are never run (CVHDmods rule: read, never execute). DANA below is a line-for-line transcription of
work/cvhdmods_dl/x/CVHDmods-main/mods/catacombs/tools/cerberus_audio.py: CUES, MAX_SECONDS, pcm16(), wavebank(),
soundbank() and build()'s gain and file steps (its clip() reads agbplay's renders, which we do not have: the clips fed
to it here are ours before the gain, so the layout, the cue table, the cut and the gain are compared, not agbplay's
PCM). Its numpy use is Dana's; without numpy those comparisons are skipped.

  .venv/Scripts/python.exe -I tools/hodlib/test_cotm_enemy_audio.py
Synthetic checks always; with the player's "Castlevania - Circle of the Moon (USA).zip" in the checkout's root, the
real banks (rendered by gba_m4a; length, peak and loudness printed and checked as test_cotm_nathan.py does for
Nathan's). Nothing is written; the ROM is only read.
"""
import math
import os
import random
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import cotm_enemy_audio as ea, cotm_nathan_audio as ca, hostparts, ps1audio, xact  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None

COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except ea.CotmAudioError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    BANK = 'VX_ENEMY_CERBERUS'
    BANK_JP = 'VXJ_ENEMY_CERBERUS'
    CUES = [('VX_EN_CERB_HOWL', 0x163), ('VX_EN_CERB_LEAP', 0x164), ('VX_EN_CERB_GROWL', 0x165),
            ('VX_EN_CERB_LAND', 0x167), ('VX_EN_CERB_LASER', 0x166), ('VX_EN_CERB_FLARE', 0x169),
            ('VX_EN_CERB_DEATH', 0x186)]
    MAX_SECONDS = {0x166: 3.0}
    RATE = 22050
    CATEGORY = 7
    VOLUME = 110
    PEAK = 29000

    @staticmethod
    def align(n, a=2048):                      # nathan_audio_assets.align
        return (n + a - 1) // a * a

    @staticmethod
    def cut(sid, mono):                        # the end of clip()
        if sid in DANA.MAX_SECONDS:
            mono = mono[:int(DANA.MAX_SECONDS[sid] * DANA.RATE)]
        return mono

    @staticmethod
    def pcm16(mono, gain):
        out = np.clip(np.round(mono * gain), -32768, 32767).astype('>i2')
        return out.tobytes(), len(out)

    @staticmethod
    def wavebank(name, clips):
        meta, payload = bytearray(), bytearray()
        for data, frames in clips:
            offset = DANA.align(len(payload)); payload.extend(bytes(offset - len(payload))); payload.extend(data)  # noqa: E702
            fmt = (1 << 2) | (DANA.RATE << 5) | (2 << 23) | (1 << 31)
            meta.extend(struct.pack('>6I', frames << 4, fmt, offset, len(data), 0, 0))
        bankdata = struct.pack('>II64sIIIIQ', 0, len(clips), name.encode(), 24, 0, 2048, 0, 0)
        start = DANA.align(52 + 96 + len(meta))
        header = b'DNBW' + struct.pack('>II', 46, 44) + struct.pack('>10I', 52, 96, 148, len(meta), 0, 0, 0, 0, start, len(payload))
        return header + bankdata + meta + bytes(start - 148 - len(meta)) + payload

    @staticmethod
    def soundbank(name, cue_names):
        count = len(cue_names)
        sound_offset = 202; cue_offset = sound_offset + count * 12  # noqa: E702
        hash_offset = cue_offset + count * 5; index_offset = hash_offset + 32; name_offset = index_offset + count * 6  # noqa: E702
        sound, cue, indexes, strings = bytearray(), bytearray(), bytearray(), bytearray()
        for i, label in enumerate(cue_names):
            sound.extend(struct.pack('>BHBhBHHB', 0, DANA.CATEGORY, DANA.VOLUME, 0, 255, 12, i, 0))
            cue.extend(struct.pack('>BI', 4, sound_offset + i * 12))
            indexes.extend(struct.pack('>IH', name_offset + len(strings), i + 1 if i < count - 1 else 0xffff))
            strings.extend(label.encode() + b'\0')
        header = bytearray(b'KBDS' + struct.pack('>HHH', 46, 43, 0) + bytes(8) + b'\x03')
        header.extend(struct.pack('>HHHHBHHH', count, 0, 0, 16, 1, count, 0, len(strings)))
        header.extend(struct.pack('>10I', cue_offset, 0xffffffff, name_offset, 0xffffffff, 0xffffffff, 0xffffffff, 138,
                                  hash_offset, index_offset, sound_offset))
        header.extend(name.encode().ljust(64, b'\0')); assert len(header) == 138  # noqa: E702
        return bytes(header + name.encode().ljust(64, b'\0') + sound + cue + bytes(32) + indexes + strings)

    @staticmethod
    def build(raw, banks=None, cues=None):
        """build() from the clips' float samples (clip() output, cut): {file: bytes}."""
        banks = banks or (DANA.BANK, DANA.BANK_JP)
        cues = cues or DANA.CUES
        gain = DANA.PEAK / max(float(np.abs(m).max()) for m in raw)
        clips = [DANA.pcm16(m, gain) for m in raw]
        names = [c for c, _ in cues]
        files = {}
        for bank in banks:
            files[f'{bank}.xwb'] = DANA.wavebank(bank, clips)
            files[f'{bank}.xsb'] = DANA.soundbank(bank, names)
        return files


# =========================================================================== helpers

def ours_raw(rom, enemy, renders=None):
    """Our clips before the gain (cotm_nathan_audio.render_clips, then the cut and its fade), as Dana's clip() output."""
    spec = ea.VOICE_BANKS[enemy]
    ids = [s for _, s in spec["cues"]]
    out = []
    for sid, c in zip(ids, ca.render_clips(rom, ids, 22050, 1, renders, ea.RENDER_SECONDS)):
        s = ea._from_big_endian(c["pcm"])
        n = int(spec["max_seconds"][sid] * 22050) if sid in spec["max_seconds"] else None
        if n is not None and len(s) > n:
            s = s[:n]
            ca.fade_out(s, 1, 22050)
        out.append(s)
    return out


def tone(seconds, amp, freq=440.0, rate=44100, silence=0.02):
    """44.1 kHz stereo little-endian PCM16: silence, then a sine (left) and its half (right)."""
    n0, n = int(silence * rate), int(seconds * rate)
    frames = [(0, 0)] * n0 + [(int(amp * math.sin(2 * math.pi * freq * i / rate)),
                                int(amp * 0.5 * math.sin(2 * math.pi * freq * i / rate))) for i in range(n)]
    return b"".join(struct.pack("<2h", a, b) for a, b in frames)


def synthetic_renders(enemy):
    rnd = random.Random(5)
    return {sid: tone(0.4 + 0.3 * k if sid != 0x166 else 4.0, 3000 + rnd.randrange(9000), 300 + 50 * k)
            for k, (_, sid) in enumerate(ea.VOICE_BANKS[enemy]["cues"])}


# =========================================================================== synthetic

def synthetic():
    print("-- synthetic")
    cer = ea.VOICE_BANKS["cerberus"]
    check([tuple(c) for c in cer["cues"]] == DANA.CUES and cer["banks"] == (DANA.BANK, DANA.BANK_JP) and
          cer["max_seconds"] == DANA.MAX_SECONDS and (ea.CATEGORY, ea.VOLUME, ea.PEAK, ea.RATE) ==
          (DANA.CATEGORY, DANA.VOLUME, DANA.PEAK, DANA.RATE), "Cerberus: Dana's banks, cue table, cut, category 7, "
          "volume 110, peak 29000, 22050 Hz")
    names = [c for c, _ in cer["cues"]]
    check(ea.soundbank(DANA.BANK, names) == DANA.soundbank(DANA.BANK, names),
          "soundbank: byte for byte as cerberus_audio.soundbank (%d bytes)" % len(DANA.soundbank(DANA.BANK, names)))
    bnames = [c for c, _ in ea.VOICE_BANKS["skeleton_bomber"]["cues"]]
    check(ea.soundbank("VX_ENEMY_SBOMBER", bnames) == DANA.soundbank("VX_ENEMY_SBOMBER", bnames),
          "soundbank: one cue (the bomber's) as Dana's layout")
    nat = [f"VX_NAT_S{sid:03d}" for sid in ca.SOUND_IDS]
    check(ea.soundbank("VX_NATHN", nat, [ca.category(s) for s in ca.SOUND_IDS], ca.VOLUME) ==
          ca.soundbank("VX_NATHN", "VX"), "soundbank with Nathan's names, categories and volume 90 = "
          "cotm_nathan_audio.soundbank (the same layout)")
    rnd = random.Random(3)
    clips = []
    for n in (1, 777, 3000, 2048):
        s = ca._big_endian([rnd.randrange(-30000, 30000) for _ in range(n)])
        clips.append((s, n))
    check(ca.wavebank(DANA.BANK, clips, 22050, 1) == DANA.wavebank(DANA.BANK, clips),
          "cotm_nathan_audio.wavebank at 22050 Hz mono = cerberus_audio.wavebank (4 clips, 2048-byte alignment)")
    if np is not None:
        vals = [3, -3, 5, -5, 7, 1, -1, 20000, -20000, 32767, 0]
        for gain in (0.5, 1.5, 2.0, 29000 / 20000):
            mine = ea.apply_gain(vals, gain)
            d, _ = DANA.pcm16(np.array(vals, dtype=np.float64), gain)
            check(ca._big_endian(mine) == d, "gain %.4f: rounded half to even and clipped as Dana's pcm16" % gain)
    # whole banks from given renders
    for enemy in ("cerberus", "skeleton_bomber"):
        renders = synthetic_renders(enemy)
        files, rep = ea.voice_bank(b"", enemy, renders=renders)
        spec = ea.VOICE_BANKS[enemy]
        b, bj = spec["banks"]
        wb = xact.read_wavebank(files[b + ".xwb"])
        wbj = xact.read_wavebank(files[bj + ".xwb"])
        check(sorted(files) == sorted([b + ".xsb", b + ".xwb", bj + ".xsb", bj + ".xwb"]) and
              files[b + ".xwb"][148:] == files[bj + ".xwb"][148:] and
              [e.data for e in wb.entries] == [e.data for e in wbj.entries] and
              files[b + ".xwb"][60:124].rstrip(b"\0") == b.encode() and
              files[bj + ".xwb"][60:124].rstrip(b"\0") == bj.encode(),
              "%s: two banks named %s and %s, the twin holds the same waves" % (enemy, b, bj))
        check(len(wb.entries) == len(spec["cues"]), "%s: %d waves, read back by xact.read_wavebank"
              % (enemy, len(spec["cues"])))
        sb = xact.read_soundbank(files[bj + ".xsb"], check_crc=False)
        check([c.name for c in sb.cues] == [c for c, _ in spec["cues"]] and
              all(s.category == 7 and s.volume == ea.near_volume(110) == 140 and s.flags == 2 and s.rpc == ea.DISTANCE_RPC
                  for s in sb.sounds),
              "%s: the JP twin's cue names %s, category 7, volume 110 made up to 140, the game's distance block"
              % (enemy, [c.name for c in sb.cues]))
        peaks = [max(abs(v) for v in ea._from_big_endian(e.data)) for e in wb.entries]
        check(max(peaks) == ea.PEAK, "%s: the loudest clip peaks at %d (one gain %+.2f dB)" % (enemy, ea.PEAK,
                                                                                            rep["gain_db"]))
        if np is not None:
            raw = ours_raw(b"", enemy, renders)
            dana = DANA.build([np.array(s, dtype=np.float64) for s in raw], spec["banks"], spec["cues"])
            names = [c for c, _ in spec["cues"]]
            check(all(dana[n] == files[n] for n in dana if n.endswith(".xwb")) and
                  all(dana[x + ".xsb"] == ea.soundbank(x, names) and
                      files[x + ".xsb"] == ea.soundbank(x, names, near=True) for x in (b, bj)),
                  "%s: the waves byte for byte as Dana's build() given the same clips; the sound banks Dana's but for the "
                  "distance block" % enemy)
    files, rep = ea.voice_bank(b"", "cerberus", renders=synthetic_renders("cerberus"))
    laser = next(c for c in rep["cues"] if c["id"] == 0x166)
    tail = ea._from_big_endian(xact.read_wavebank(files["VX_ENEMY_CERBERUS.xwb"]).entries[4].data)
    check(laser["cut"] and laser["frames"] == 66150 and tail[-1] == 0 and laser["fade_frames"] == 110 and
          all(not c["cut"] for c in rep["cues"] if c["id"] != 0x166),
          "the laser hum cut to 3 s (66150 frames) and faded out again; nothing else cut")
    # errors
    raises(lambda: ea.voice_bank(b"", "nobody"), "an unknown enemy refused", "no voice bank")
    raises(lambda: ea.soundbank("VX_A", ["X", "X"]), "a cue name twice refused", "twice")
    raises(lambda: ea.soundbank("VX A", ["X"]), "a bank name with a space refused", "bank name")
    raises(lambda: ea.soundbank("VX_A", ["X", "Y"], [7]), "one category for two cues refused", "one per cue")
    raises(lambda: ea.voice_bank(b"", banks=("A", "A"), cues=[("X", 1)]), "a twin with the same name refused", "twin")
    raises(lambda: ea.bank_clips(b"", [("X", 0x18A)], {0x163: 3.0}, renders={0x18A: tone(0.2, 1000)}),
           "a cut for a sound not in the bank refused", "max_seconds")
    raises(lambda: ea.bank_clips(b"", [("X", 0x18A)]), "a short ROM refused (rendering needs the ROM)", "8 MB")
    xsb = ea.soundbank("VX_A", ["X"])
    xwb = ca.wavebank("VX_A", [(b"\0\1" * 10, 10)], 22050, 1)
    raises(lambda: ea.verify(xsb, xwb, ["Y"]), "verify catches a wrong cue name", "cue name")
    raises(lambda: ea.verify(xsb, xwb, ["X"], volume=90), "verify catches a wrong volume", "cue 0")
    raises(lambda: ea.verify(xsb, xwb, ["X"], near=True), "verify catches a bank without the distance block", "cue 0")
    # the distance block (B-tools-mod-sounds-no-distance)
    mixed = ea.soundbank("VX_A", ["X", "Y", "Z"], [7, 17, 9], 90, [True, False, True])
    sb = xact.read_soundbank(mixed, check_crc=False)
    check([(c.name, sb.sounds[c.sound].flags, sb.sounds[c.sound].category, sb.sounds[c.sound].volume,
            sb.sounds[c.sound].rpc, sb.sounds[c.sound].track) for c in sb.cues] ==
          [("X", 2, 7, 114, ea.DISTANCE_RPC, 0), ("Y", 0, 17, 90, b"", 1), ("Z", 2, 9, 114, ea.DISTANCE_RPC, 2)],
          "a bank with near and everywhere cues: the block and the volume on the near ones only")
    clip3 = ca.wavebank("VX_A", [(b"\0\1" * 10, 10)] * 3, 22050, 1)
    ea.verify(mixed, clip3, ["X", "Y", "Z"], [7, 17, 9], 90, 1, [True, False, True])
    check((ea.near_volume(0), ea.near_volume(255)) == (0, 255), "near_volume: silent stays silent, 255 at most")
    check(ea.DISTANCE_RPC == ps1audio.DISTANCE_RPC == hostparts.DISTANCE_RPC, "one distance block in all the writers")
    raises(lambda: ea.soundbank("VX_A", ["X", "Y"], near=[True]), "one near for two cues refused", "one per cue")


# =========================================================================== real ROM

def load_rom():
    if not os.path.isfile(COTM_ZIP):
        return None
    with zipfile.ZipFile(COTM_ZIP) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".gba")]
        return z.read(names[0]) if names else None


def real_rom():
    print("-- the player's ROM")
    rom = load_rom()
    if rom is None:
        print("skip: the Circle of the Moon (USA) zip is not here (%s)" % COTM_ZIP)
        return
    import time
    t0 = time.perf_counter()
    files, reports = ea.voice_banks(rom)
    print("     rendered in %.1f s" % (time.perf_counter() - t0))
    for enemy, rep in reports.items():
        print("     %s: %s, gain %+.2f dB, %d bytes of waves, %.2f s of sound" %
              (enemy, " + ".join(rep["banks"]), rep["gain_db"], rep["wave_bank_bytes"], rep["seconds"]))
        for c in rep["cues"]:
            print("       0x%03X %-20s %-36s %6.3f s (render %6.3f s)%s  peak %6s dBFS  rms %6s dBFS%s" %
                  (c["id"], c["cue"], c["label"][:36], c["seconds"], c["audio_seconds"], " cut" if c["cut"] else "",
                   c["peak_dbfs"], c["rms_dbfs"], ("  warnings: %s" % c["warnings"]) if c["warnings"] else ""))
        spec = ea.VOICE_BANKS[enemy]
        b, bj = spec["banks"]
        names = [c for c, _ in spec["cues"]]
        for bank in (b, bj):
            ea.verify(files[bank + ".xsb"], files[bank + ".xwb"], names, near=True)
        wb = xact.read_wavebank(files[b + ".xwb"])
        peaks = [max(abs(v) for v in ea._from_big_endian(e.data)) for e in wb.entries]
        check(len(wb.entries) == len(names) and max(peaks) == ea.PEAK and
              max(c["peak_dbfs"] for c in rep["cues"]) == round(20 * math.log10(ea.PEAK / 32768), 2),
              "%s: %d waves; the loudest peaks at %d (%.2f dBFS), one gain for all" %
              (enemy, len(names), ea.PEAK, 20 * math.log10(ea.PEAK / 32768)))
        check(all(c["ended"] for c in rep["cues"]) and
              all(c["seconds"] <= c["audio_seconds"] + 0.001 and c["seconds"] > 0.2 for c in rep["cues"]),
              "%s: every sound ends within %d s; each clip 0.2 s or longer and no longer than its render"
              % (enemy, ea.RENDER_SECONDS))
        check(all(c["rms_dbfs"] is not None and c["rms_dbfs"] < c["peak_dbfs"] for c in rep["cues"]),
              "%s: every clip has sound (rms below peak)" % enemy)
        if np is not None:
            raw = ours_raw(rom, enemy)
            dana = DANA.build([np.array(s, dtype=np.float64) for s in raw], spec["banks"], spec["cues"])
            cues = [c for c, _ in spec["cues"]]   # (the sound banks: Dana's but for the distance block, synthetic() above)
            check(all(files[n] == (dana[n] if n.endswith(".xwb") else ea.soundbank(n[:-4], cues, near=True)) for n in dana),
                  "%s: the waves byte for byte as Dana's build() given our clips (cut, gain); the sound banks with the distance block" % enemy)
    cer = {c["id"]: c for c in reports["cerberus"]["cues"]}
    check(cer[0x166]["cut"] and cer[0x166]["frames"] == 66150, "the laser hum is cut to 3.000 s")
    check(reports["cerberus"]["wave_bank_bytes"] < 1500000,
          "Cerberus's bank is about Dana's 1.2 MB (%d bytes)" % reports["cerberus"]["wave_bank_bytes"])
    check(sorted(files) == sorted(["VX_ENEMY_CERBERUS.xsb", "VX_ENEMY_CERBERUS.xwb", "VXJ_ENEMY_CERBERUS.xsb",
                                   "VXJ_ENEMY_CERBERUS.xwb", "VX_ENEMY_SBOMBER.xsb", "VX_ENEMY_SBOMBER.xwb",
                                   "VXJ_ENEMY_SBOMBER.xsb", "VXJ_ENEMY_SBOMBER.xwb"]), "8 files: two banks each")
    again, _ = ea.voice_banks(rom)
    check(again == files, "a second run gives the same bytes")
    for n in sorted(files):
        print("       %-24s %8d bytes  %s" % (n, len(files[n]), reports["cerberus" if "CERB" in n else
                                                                       "skeleton_bomber"]["files"][n]))


def main():
    synthetic()
    real_rom()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
