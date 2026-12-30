"""Checks for hodlib/romsound.py (the generic rom-sound kind, docs/research/ROM_ART_RECIPES.md 7).

  py -3 tools/hodlib/test_romsound.py          synthetic checks, then golden ones from the ROM zips in the checkout's
                                               root when they are there (read only): Nathan's banks and the CotM
                                               voice banks byte for byte as today's converters, an OoE stream bank
  --quick                                      synthetic checks only
"""
import hashlib
import json
import math
import os
import struct
import sys
import zipfile
from array import array

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import cotm_enemy_audio as cea  # noqa: E402
from hodlib import cotm_nathan_audio as cna  # noqa: E402
from hodlib import resrecipes, romsound, xact  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(HERE))
COTM_ZIP = os.path.join(ROOT, "Castlevania - Circle of the Moon (USA).zip")
OOE_ZIP = os.path.join(ROOT, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
SOTN_CHD = os.path.join(ROOT, "Castlevania - Symphony of the Night (USA).chd")
CANNED = os.path.join(HERE, "rom_art")
FAILS = []


def check(cond, what):
    print("  %s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(fn, part, what):
    try:
        fn()
    except (romsound.RomSoundError, resrecipes.RecipeError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (not refused)")


def load(name):
    with open(os.path.join(CANNED, name), encoding="utf-8") as f:
        return json.load(f)


def same(a, b, what):
    ok = sorted(a) == sorted(b) and all(a[k] == b[k] for k in a)
    check(ok, what)
    if not ok:
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                print("       differs: %s (%s vs %s bytes)" % (k, len(a.get(k) or b""), len(b.get(k) or b"")))


# ------------------------------------------------------------------------------------------------ synthetic
def tone(n, rate, hz=440, amp=12000):
    return array("h", [int(amp * math.sin(2 * math.pi * hz * i / rate)) for i in range(n)])


def ima_encode(samples):
    """A plain IMA-ADPCM encoder (the inverse of romsound.adpcm's decoder) for the round trip."""
    smp, idx = samples[0], 20
    head = struct.pack("<hBx", smp, idx)
    nibbles = []
    for v in samples[1:]:
        step = romsound.IMA_STEPS[idx]
        diff = v - smp
        n = 8 if diff < 0 else 0
        diff = abs(diff)
        d = step >> 3
        if diff >= step:
            n |= 4
            diff -= step
            d += step
        if diff >= step >> 1:
            n |= 2
            diff -= step >> 1
            d += step >> 1
        if diff >= step >> 2:
            n |= 1
            d += step >> 2
        smp = max(-0x7FFF, smp - d) if n & 8 else min(0x7FFF, smp + d)
        idx = min(88, max(0, idx + romsound.IMA_INDEX[n & 7]))
        nibbles.append(n)
    if len(nibbles) % 2:
        nibbles.append(0)
    return head + bytes(nibbles[i] | nibbles[i + 1] << 4 for i in range(0, len(nibbles), 2))


def make_strm(chans, rate, kind=1, block_samples=256):
    """A minimal STRM (HEAD + DATA) with the channels' samples."""
    total = len(chans[0])
    blocks = []
    for at in range(0, total, block_samples):
        parts = []
        for c in chans:
            seg = c[at:at + block_samples]
            if kind == 1:
                b = array("h", seg)
                if array("h", [1]).tobytes()[0] != 1:
                    b.byteswap()
                raw = b.tobytes()
            elif kind == 0:
                raw = bytes((v >> 8) & 0xFF for v in seg)
            else:
                raw = ima_encode(seg)
            raw += bytes(-len(raw) % 4)
            parts.append(raw)
        blocks.append((parts, len(chans[0][at:at + block_samples])))
    blen = len(blocks[0][0][0])
    lastlen, lastsmp = len(blocks[-1][0][0]), blocks[-1][1]
    data = b"".join(b"".join(p.ljust(blen if i < len(blocks) - 1 else lastlen, b"\0") for p in parts)
                    for i, (parts, _n) in enumerate(blocks))
    doff = 0x68
    head = struct.pack("<BBBxHHIIIIIIII", kind, 0, len(chans), rate, 0, 0, total, doff, len(blocks), blen,
                       block_samples, lastlen, lastsmp)
    hdr = b"STRM" + struct.pack("<IIHH", 0, doff + len(data), 0x10, 2) + b"HEAD" + struct.pack("<I", 0x50) + head
    hdr = hdr.ljust(doff - 8, b"\0") + b"DATA" + struct.pack("<I", len(data) + 8)
    return hdr + data


def make_swar(waves):
    """A minimal SWAR: [(kind, rate, sample bytes)]."""
    body = []
    offs = []
    at = 0x3C + 4 * len(waves)
    for kind, rate, raw in waves:
        raw += bytes(-len(raw) % 4)
        offs.append(at)
        body.append(struct.pack("<BBHHHI", kind, 0, rate, 0, 0, len(raw) // 4) + raw)
        at += len(body[-1])
    data = b"".join(body)
    return b"SWAR" + struct.pack("<IIHH", 0, at, 0x10, 1) + b"DATA" + struct.pack("<I", at - 0x10) + bytes(32) + \
        struct.pack("<I", len(waves)) + b"".join(struct.pack("<I", o) for o in offs) + data


def make_sdat(strms, swars):
    """A minimal SDAT holding the named streams and wave archives (SYMB, INFO, FAT, FILE)."""
    files = [b for _n, b in strms] + [b for _n, b in swars]

    def symb_block():
        strings, tables = b"", {}
        base = 8 + 8 * 4 + 24
        for t in range(8):
            names = [n for n, _ in strms] if t == 7 else [n for n, _ in swars] if t == 3 else []
            tables[t] = names
        offs, tbl = [], bytearray()
        for t in range(8):
            offs.append(base + len(tbl))
            tbl += struct.pack("<I", len(tables[t])) + bytes(4 * len(tables[t]))
        str_at = base + len(tbl)
        for t in range(8):
            for i, n in enumerate(tables[t]):
                struct.pack_into("<I", tbl, offs[t] - base + 4 + 4 * i, str_at + len(strings))
                strings += n.encode() + b"\0"
        out = b"SYMB" + struct.pack("<I", 0) + b"".join(struct.pack("<I", o) for o in offs) + bytes(24) + bytes(tbl) + \
            strings
        return out + bytes(-len(out) % 4)

    def info_block():
        base = 8 + 8 * 4 + 24
        tbl = bytearray()
        offs = []
        ids = {7: list(range(len(strms))), 3: [len(strms) + i for i in range(len(swars))]}
        for t in range(8):
            offs.append(base + len(tbl))
            tbl += struct.pack("<I", len(ids.get(t, []))) + bytes(4 * len(ids.get(t, [])))
        for t in (3, 7):
            for i, fid in enumerate(ids[t]):
                struct.pack_into("<I", tbl, offs[t] - base + 4 + 4 * i, base + len(tbl))
                tbl += struct.pack("<HH", fid, 0) + bytes(8)
        out = b"INFO" + struct.pack("<I", 0) + b"".join(struct.pack("<I", o) for o in offs) + bytes(24) + bytes(tbl)
        return out + bytes(-len(out) % 4)
    symb, info = symb_block(), info_block()
    fat_len = 12 + 16 * len(files)
    head_len = 0x40
    symb_at, info_at = head_len, head_len + len(symb)
    fat_at = info_at + len(info)
    file_at = fat_at + fat_len
    fat = bytearray(b"FAT " + struct.pack("<II", fat_len, len(files)))
    blob = bytearray()
    for f in files:
        fat += struct.pack("<II8x", file_at + 8 + len(blob), len(f))
        blob += f + bytes(-len(f) % 4)
    hdr = b"SDAT" + struct.pack("<IIHH", 0, 0, head_len, 4) + struct.pack(
        "<8I", symb_at, len(symb), info_at, len(info), fat_at, fat_len, file_at, 8 + len(blob))
    hdr = hdr.ljust(head_len, b"\0")
    return hdr + symb + info + bytes(fat) + b"FILE" + struct.pack("<I", 8 + len(blob)) + bytes(blob)


class Files:
    def __init__(self, files):
        self.files = files

    def read_file(self, key):
        if key not in self.files:
            raise KeyError(key)
        return self.files[key]

    def sha256(self, key):
        return hashlib.sha256(self.read_file(key)).hexdigest()


def synthetic():
    print("-- synthetic")
    t16 = tone(4000, 16000)
    # decoders
    rate, ch, s = romsound.strm(make_strm([t16], 16000, kind=1), 10 ** 6)
    check((rate, ch, list(s)) == (16000, 1, list(t16)), "STRM PCM16 mono reads back")
    left, right = tone(3000, 22050, 300), tone(3000, 22050, 600)
    rate, ch, s = romsound.strm(make_strm([left, right], 22050, kind=1), 10 ** 6)
    check(ch == 2 and list(s[0::2]) == list(left) and list(s[1::2]) == list(right), "STRM PCM16 stereo interleaved")
    rate, ch, s = romsound.strm(make_strm([t16], 16000, kind=1), 1000)
    check(len(s) == 1000, "STRM: at most max_frames")
    rate, ch, s = romsound.strm(make_strm([t16], 16000, kind=0), 10 ** 6)
    check(list(s) == [(v >> 8) << 8 for v in t16], "STRM PCM8 (signed) reads back as the top bytes")
    enc = ima_encode(t16)
    dec = romsound.adpcm(enc, 0, len(enc), len(t16) - 1)   # (the header holds sample 0: the nibbles the rest)
    err = max(abs(a - b) for a, b in list(zip(dec, t16[1:]))[64:])   # (after the step size has caught up)
    check(len(dec) == len(t16) - 1, "ADPCM: the decoder gives the samples encoded")
    check(err < 1500, "ADPCM round trip within the codec's error (%d)" % err)
    sw = make_swar([(1, 16000, t16.tobytes()), (0, 8000, bytes((v >> 8) & 0xFF for v in t16[:800]))])
    rate, ch, s = romsound.swar_wave(sw, 0, 10 ** 6)
    check((rate, list(s)) == (16000, list(t16)), "SWAR wave 0 (PCM16)")
    rate, ch, s = romsound.swar_wave(sw, 1, 10 ** 6)
    check(rate == 8000 and len(s) == 800, "SWAR wave 1 (PCM8)")
    refused(lambda: romsound.swar_wave(sw, 2, 100), "no wave 2", "SWAR: a wave past the archive")
    # resampler
    up = romsound.resample(array("h", [0, 1000, 2000]), 1, 1, 2, 1)
    check(list(up) == [0, 500, 1000, 1500, 2000, 2000], "resample: linear, integer, the last sample held")
    st = romsound.resample(array("h", [100, 300, -100, -300]), 2, 8000, 8000, 1)
    check(list(st) == [200, -200], "resample: stereo to mono (L + R) // 2")
    mo = romsound.resample(array("h", [5, 7]), 1, 8000, 8000, 2)
    check(list(mo) == [5, 5, 7, 7], "resample: mono to both sides")
    # SDAT + a whole run
    sdat = make_sdat([("STRM_A", make_strm([t16], 16000)), ("STRM_B", make_strm([left, right], 22050))],
                     [("WAVE_X", sw)])
    sd = romsound.Sdat(sdat)
    check(sd.file("strm", "STRM_B")[:4] == b"STRM" and sd.file("swar", "WAVE_X")[:4] == b"SWAR",
          "SDAT: files by symbol name")
    refused(lambda: sd.file("strm", "STRM_C"), "no strm named STRM_C", "SDAT: an unknown name")
    p = {"rom": "YR9E", "sounds": {"a": {"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_A"},
                                   "b": {"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_B",
                                         "seconds": 0.1},
                                   "w": {"format": "sdat-wave", "sdat": "data/sound_data.sdat", "swar": "WAVE_X",
                                         "wave": 1}},
         "banks": [{"name": "VX_ENEMY_TEST", "to": "package:data/sound/", "twin": {"name": "VXJ_ENEMY_TEST",
                                                                                   "cues": "vxj"},
                    "peak": 20000, "cues": [{"name": "VX_T_A", "sound": "a"}, {"name": "VX_T_B", "sound": "b",
                                                                              "cut": 0.05, "gain_db": -6},
                                            {"name": "VX_T_W", "sound": "w", "category": 9}]}]}
    pp = romsound.parse(p)
    check(romsound.rom_spec(pp) == {"kind": "nds-rom", "game_code": "YR9E", "inputs": ("data/sound_data.sdat",),
                                    "fallback": False, "capability": "ooe-convert"}, "rom_spec: the SDAT file")
    check(romsound.outputs(pp)["VXJ_ENEMY_TEST.xwb"] == ("package", "data/sound/VXJ_ENEMY_TEST.xwb"), "outputs")
    out = romsound.run(pp, Files({"data/sound_data.sdat": sdat}))
    check(sorted(out) == sorted(romsound.outputs(pp)), "run: every output")
    cea.verify(out["VXJ_ENEMY_TEST.xsb"], out["VXJ_ENEMY_TEST.xwb"], ["VXJ_T_A", "VXJ_T_B", "VXJ_T_W"],
               [7, 7, 9], 110, 1, True)
    # who hears it (B-tools-mod-sounds-no-distance): the game's distance block on every cue but music's and menus', or as said
    def heard(change):
        q = json.loads(json.dumps(p))
        change(q["banks"][0])
        got = romsound.run(romsound.parse(q), Files({"data/sound_data.sdat": sdat}))
        rows = [[(s.flags & 2, s.volume, s.rpc) for s in xact.read_soundbank(got[n], check_crc=False).sounds]
                for n in ("VX_ENEMY_TEST.xsb", "VXJ_ENEMY_TEST.xsb")]
        check(rows[0] == rows[1], "heard: the twin the same")
        return ["near" if r == (2, 140, cea.DISTANCE_RPC) else "far" if r == (0, 110, b"") else r for r in rows[0]]
    check(heard(lambda b: None) == ["near"] * 3, "heard: near by default")
    check(heard(lambda b: b.update(heard="everywhere")) == ["far"] * 3, "heard: a whole bank everywhere")
    check(heard(lambda b: b["cues"][1].update(heard="everywhere")) == ["near", "far", "near"], "heard: one cue everywhere")
    check(heard(lambda b: (b.update(heard="everywhere"), b["cues"][0].update(heard="near"))) == ["near", "far", "far"],
          "heard: a cue's own word before its bank's")
    check(heard(lambda b: (b["cues"][0].update(category=17), b["cues"][1].update(category=5))) == ["far", "far", "near"],
          "heard: menu and music categories everywhere by default")
    check(heard(lambda b: (b["cues"][0].update(category=17, heard="near"))) == ["near"] * 3, "heard: said near, whatever the category")
    check(heard(lambda b: (b["cues"][0].update(loop=True), b["cues"][2].update(loop=True, heard="everywhere"))) ==
          ["near", "near", "far"], "heard: looping cues too")

    # an older mod's sha256 names the bank without the block: still the bank it was tested with
    from hodlib import hodmod
    for loops in (None, [(0, 10), None, None]):
        waves = [(b"\0\1" * 20, 20)] * 3
        now = romsound.write_bank("VX_P", waves, ["VX_P_A", "VX_P_B", "VX_P_C"], 22050, 1, [7, 7, 9], 110, loops, [True, False, True])
        was = romsound.write_bank("VX_P", waves, ["VX_P_A", "VX_P_B", "VX_P_C"], 22050, 1, [7, 7, 9], 110, loops)
        pin = hashlib.sha256(was["VX_P.xsb"]).hexdigest()
        check(romsound.without_distance(now["VX_P.xsb"]) == [was["VX_P.xsb"]] and now["VX_P.xwb"] == was["VX_P.xwb"] and
              hodmod._as_pinned("data/sound/VX_P.xsb", now["VX_P.xsb"], pin) and
              not hodmod._as_pinned("data/sound/VX_P.xsb", now["VX_P.xsb"], "0" * 64) and
              romsound.without_distance(was["VX_P.xsb"]) == [], "an old pin still names the bank%s" % (" with a loop" if loops else ""))

    def heard_cvhd(change):
        q = json.loads(json.dumps(p))
        q["banks"][0]["layout"] = "cvhd"
        change(q["banks"][0])
        got = romsound.run(romsound.parse(q), Files({"data/sound_data.sdat": sdat}))["VX_ENEMY_TEST.xsb"]
        return got, [(s.flags, s.volume, len(s.rpc)) for s in xact.read_soundbank(got).sounds]
    plain, rows = heard_cvhd(lambda b: None)
    check(rows == [(2, 110, 23)] * 3 and heard_cvhd(lambda b: b.update(heard="near"))[0] == plain,
          "heard: a cvhd bank as before by default")
    check(heard_cvhd(lambda b: b["cues"][1].update(heard="everywhere"))[1] == [(2, 110, 23), (0, 110, 0), (2, 110, 23)],
          "heard: one cue of a cvhd bank everywhere")
    for where in (lambda q: q["banks"][0], lambda q: q["banks"][0]["cues"][0]):
        q = json.loads(json.dumps(p))
        where(q)["heard"] = "far"
        refused(lambda: romsound.parse(q), "heard is near or everywhere", "heard: another word")
    check(out["VX_ENEMY_TEST.xwb"][148:] == out["VXJ_ENEMY_TEST.xwb"][148:], "the twin holds the same waves")
    dur = struct.unpack_from(">I", out["VX_ENEMY_TEST.xwb"], 148 + 24)[0] >> 4
    check(dur <= int(0.05 * 22050), "cut: cue B at most 0.05 s (%d frames)" % dur)
    # loop points (T-recomp-fork-api-sound-play): "loop": true (the whole wave) or {start, end} in frames after cut
    lp = json.loads(json.dumps(p))
    lp["banks"][0]["cues"][0]["loop"] = True
    lp["banks"][0]["cues"][2]["loop"] = {"start": 100, "end": 700}
    lpp = romsound.parse(lp)
    lout = romsound.run(lpp, Files({"data/sound_data.sdat": sdat}))
    sb, wb = xact.read_soundbank(lout["VX_ENEMY_TEST.xsb"]), xact.read_wavebank(lout["VX_ENEMY_TEST.xwb"])
    check([c.name for c in sb.cues] == ["VX_T_A", "VX_T_B", "VX_T_W"], "loop: the cue names")
    a, b, w = sb.sounds
    check(a.complex and a.clips[0].events[0].play_wave()["loop_count"] == 255 and
          a.clips[0].events[0].play_wave()["track"] == 0, "loop: cue A is a complex sound looping for ever")
    check(not b.complex and b.track == 1 and wb.entries[1].loop_length == 0, "loop: cue B stays a simple sound")
    check(w.complex and w.clips[0].events[0].play_wave()["track"] == 2 and w.category == 9, "loop: cue W loops")
    check((wb.entries[0].loop_start, wb.entries[0].loop_length) == (0, wb.entries[0].duration),
          "loop true: the whole wave is the loop region")
    check((wb.entries[2].loop_start, wb.entries[2].loop_length) == (100, 600), "loop {100, 700}: region 100 + 600")
    check(lout["VX_ENEMY_TEST.xwb"][148:] == lout["VXJ_ENEMY_TEST.xwb"][148:] and
          xact.read_soundbank(lout["VXJ_ENEMY_TEST.xsb"]).sounds[0].complex, "loop: the twin loops the same")
    for i, cname in enumerate(["VX_T_A", "VX_T_B", "VX_T_W"]):
        check(lout["VX_ENEMY_TEST.xwb"][148 + 24 * i:148 + 24 * i + 16] == out["VX_ENEMY_TEST.xwb"][148 + 24 * i:
              148 + 24 * i + 16], "loop: wave %s's other fields as without a loop" % cname)
    bad = json.loads(json.dumps(p))
    bad["banks"][0]["cues"][2]["loop"] = {"start": 700, "end": 700}
    refused(lambda: romsound.parse(bad), "start < end", "loop: an empty region")
    bad["banks"][0]["cues"][2]["loop"] = {"start": 0, "end": 10 ** 6}
    refused(lambda: romsound.run(romsound.parse(bad), Files({"data/sound_data.sdat": sdat})), "past the wave",
            "loop: an end past the wave as cut")
    bad["banks"][0]["cues"][2]["loop"] = 1
    refused(lambda: romsound.parse(bad), "loop is true", "loop: not true or a region")
    bad["banks"][0]["cues"][2]["loop"] = {"start": 0}
    refused(lambda: romsound.parse(bad), "loop", "loop: a region without end")
    cv = json.loads(json.dumps(p))
    cv["banks"][0]["layout"] = "cvhd"
    cv["banks"][0]["cues"][0]["loop"] = True
    refused(lambda: romsound.parse(cv), "loop", "loop: not in a cvhd bank")
    lp["banks"][0]["cues"][0]["loop"] = False
    lp["banks"][0]["cues"][2].pop("loop")
    check(romsound.run(romsound.parse(lp), Files({"data/sound_data.sdat": sdat})) == out,
          "loop false: the banks as without the key")
    # through resrecipes
    rp = resrecipes.parse("rom-sound", p)
    check(resrecipes.capability("rom-sound", rp) == "ooe-convert" and
          resrecipes.inputs("rom-sound", rp) == ("data/sound_data.sdat",) and
          resrecipes.package_folders("rom-sound", rp) == ("data/sound/",) and
          resrecipes.carried("rom-sound", rp) == {} and not resrecipes.fallback("rom-sound", rp),
          "resrecipes: capability, inputs, package folders, carried, fallback from the params")
    check(resrecipes.output("rom-sound", rp, "VX_ENEMY_TEST.xsb") == ("package", "data/sound/VX_ENEMY_TEST.xsb"),
          "resrecipes.output")
    same(out, resrecipes.run("rom-sound", rp, Files({"data/sound_data.sdat": sdat}), None), "resrecipes.run")
    # refusals
    def bad(change, part, what):
        q = json.loads(json.dumps(p))
        change(q)
        refused(lambda: resrecipes.parse("rom-sound", q), part, what)
    bad(lambda q: q.update(rom="XXXX"), "game code", "an unknown ROM")
    bad(lambda q: q["sounds"]["a"].update(format="m4a-song"), "format is one of", "a format of the other ROM")
    bad(lambda q: q["sounds"]["a"].update(sdat="../x.sdat"), "sdat is", "a path with ..")
    bad(lambda q: q["sounds"]["a"].update(seconds=60), "seconds", "too long a sound")
    bad(lambda q: q["banks"][0].update(to="file:data/opd/"), "to is", "banks only go to data/sound/")
    bad(lambda q: q["banks"][0]["cues"].append({"name": "VX_T_A", "sound": "a"}), "listed twice", "a cue twice")
    bad(lambda q: q["banks"][0]["cues"][0].update(sound="zz"), "not one of", "a cue of an unknown sound")
    bad(lambda q: q["banks"][0]["cues"][0].update(name="T_A"), "starts with VX_", "vxj twin needs VX_ names")
    bad(lambda q: q["banks"][0].update(volume=300), "volume", "volume byte")
    bad(lambda q: q.update(extra=1), "unknown key", "an unknown key")
    bad(lambda q: q["banks"].append(dict(q["banks"][0], twin={"name": "VXJ_OTHER"}, name="VX_OTHER")),
        "two banks", "a cue name in two banks")
    bad(lambda q: q.update(channels=2.0), "channels", "channels must be a whole number")
    bad(lambda q: q["sounds"]["a"].update(seconds=10 ** 400), "seconds", "a huge whole number is refused, not an overflow")
    bad(lambda q: q["banks"][0]["cues"][0].update(gain_db=10 ** 400), "gain_db", "a huge gain_db is refused")
    bad(lambda q: q["banks"][0].update(cues=[{"name": "VX_T_%03d" % i, "sound": "a"} for i in range(256)]),
        "seconds at most in all", "one sound in many cues: the cues' seconds are bounded (review M1)")
    big = romsound.parse(dict(p, rate=48000, channels=2, sounds={"a": dict(p["sounds"]["a"])},
                              banks=[{"name": "VX_BIG", "to": "file:data/sound/",
                                      "cues": [{"name": "VX_BIG_%d" % i, "sound": "a"} for i in range(60)]}]))
    clip = array("h", bytes(2 * 2 * 48000 * 10))   # (10 s of 48 kHz stereo, 60 cues: about 110 MB)
    refused(lambda: romsound.bank_waves(big["banks"][0], {"a": clip}, big), "at most",
            "a bank over the size limit is refused before its waves are copied")
    q = json.loads(json.dumps(p))
    q["rom"] = "AAME"
    q["sounds"] = {"a": {"format": "m4a-song", "song": 1}, "b": {"format": "m4a-song", "song": 2},
                   "w": {"format": "m4a-song", "song": 3}}
    q["rate"] = 16000
    refused(lambda: resrecipes.parse("rom-sound", q), "m4a recipe's rate", "an m4a recipe at a rate it can't decimate to")
    # the SotN disc (A7): sotn-sound sources, the cvhd layout, the disc's files as inputs
    s = {"rom": "SLUS_00067", "rate": 44100, "channels": 2, "trim": False, "fade": False,
         "sounds": {"a": {"format": "sotn-sound", "id": "0x62F"}, "f": {"format": "sotn-sound", "id": 0x885,
                                                                      "bank": "SD_FAIRY"}},
         "banks": [{"name": "SE_TEST", "to": "file:data/sound/", "layout": "cvhd", "category": 9, "volume": 68,
                    "cues": [{"name": "SE_T_A", "sound": "a"}, {"name": "SE_T_F", "sound": "f", "category": 30,
                                                                "volume": 90}]}]}
    sp = resrecipes.parse("rom-sound", s)
    check(sp["sounds"]["a"] == {"format": "sotn-sound", "id": 0x62F, "bank": "common", "seconds": 10.0},
          "sotn-sound: a hex id, bank common by default")
    check(resrecipes.rom_of("rom-sound", sp) == {"kind": "ps1-disc", "game_code": "SLUS_00067", "inputs": (
        "SLUS_000.67", "DRA.BIN", "SERVANT/SD_FAIRY.VH", "SERVANT/SD_FAIRY.VB"), "fallback": False,
        "capability": "sotn-convert"}, "rom_spec: the disc's program, DRA.BIN and the servant VAB the sounds name")
    spec = {"sources": [{"id": "sotn", "kind": "ps1-disc", "required": True,
                         "accept": [{"id": "usa", "volume_id": "SLUS_00067"}]}],
            "files": [{"from": "sotn", "get": {"path": x}} for x in resrecipes.inputs("rom-sound", sp)]}
    check(resrecipes.source_of(spec, "rom-sound", sp) == "sotn", "source_of: a ps1-disc source by its volume id")
    spec["sources"][0]["accept"][0]["volume_id"] = "SLES_00524"
    check(resrecipes.source_of(spec, "rom-sound", sp) is None, "source_of: another disc's volume id is not it")
    check(romsound.parse(load("shield_rod_bank.json"))["banks"][0]["layout"] == "cvhd" and
          "layout" not in romsound.parse(load("nathan_bank.json"))["banks"][0], "layout: cvhd kept, simple left out")

    def bad_s(change, part, what):
        q = json.loads(json.dumps(s))
        change(q)
        refused(lambda: resrecipes.parse("rom-sound", q), part, what)
    bad_s(lambda q: q["sounds"]["a"].update(id=0x5FF), "0x600 to 0xFFF", "a sound id below the table")
    bad_s(lambda q: q["sounds"]["a"].update(id="0x1000"), "0x600 to 0xFFF", "a sound id past 0xFFF")
    bad_s(lambda q: q["sounds"]["a"].update(bank="../X"), "bank is", "a bank that is not a SERVANT name")
    bad_s(lambda q: q["sounds"]["a"].update(bank="SD_FAIRYX"), "bank is", "a servant name longer than 8.3")
    bad_s(lambda q: q["sounds"]["a"].update(format="m4a-song"), "format is one of", "another ROM's format")
    bad_s(lambda q: q["banks"][0].update(layout="xyz"), "layout is", "an unknown layout")
    bad_s(lambda q: q["banks"][0].pop("layout"), "unknown key", "a cue volume needs the cvhd layout")


def mixes():
    """Several of a ROM's sounds as one ("mix")."""
    one = lambda at, **k: dict({"format": "sdat-strm", "sdat": "a.sdat", "strm": "A", "at": at}, **k)
    params = lambda of, **k: {"rom": "YR9E", "sounds": {"m": dict({"format": "mix", "of": of}, **k)}, "banks": [{"name": "B", "to": "file:data/sound/", "cues": [{"name": "C", "sound": "m"}]}]}
    p = romsound.parse(params([one([30, 0], seconds=1), one([60], sdat="b.sdat", seconds=1, gain_db=-6)]))
    check(p["sounds"]["m"]["of"][0]["at"] == [0, 30] and p["sounds"]["m"]["seconds"] == 2, "a mix: its times in order, as long as its last sound")
    check(romsound.rom_spec(p)["inputs"] == ("a.sdat", "b.sdat"), "a mix reads the files of all its sounds")
    for of, part, what in (([], "1 to 8", "a mix of nothing"), ([one([0])] * 9, "1 to 8", "too many sounds"), ([one([])], "at is", "a sound that never begins"),
                           ([one([601])], "at is", "one that begins too late"), ([one([True])], "at is", "a time that is no number"), ([one(3)], "at is", "a time without its list"),
                           ([one([0] * 60), one([0] * 41)], "100 times", "too many times"), ([{"format": "mix", "of": [one([0])], "at": [0]}], "a mix in a mix", "a mix in a mix"),
                           ([{"format": "m4a-song", "song": 1, "at": [0]}], "format is one of", "another ROM's sound"), ([one([0], seconds=21)], "seconds", "a sound that is too long"),
                           ("A", "1 to 8", "no list")):
        refused(lambda: romsound.parse(params(of)), part, what)
    refused(lambda: romsound.parse(params([one([0])], seconds=3)), "unknown key", "a mix has no length of its own")
    refused(lambda: romsound.parse(dict(params([one([0], seconds=20)] * 8), sounds={"m%d" % i: params([one([0], seconds=20)] * 8)["sounds"]["m"] for i in range(4)})), "seconds at most", "all sounds of all mixes count")
    refused(lambda: romsound.parse(dict(params([one([0])]), sounds={"m%d" % i: params([one([0] * 100, seconds=1)])["sounds"]["m"] for i in range(3)})), "200 times", "all mixes together begin too often")
    q, long, loud = {"channels": 1, "rate": 6000, "fade": False}, array("h", [1000] * 6000), array("h", [30000] * 600)
    got = romsound._mixed([{"at": [6]}, {"at": [30]}], [long, array("h", [500] * 600)], [(None, None)] * 2, q)
    check(list(got[:600]) == [0] * 600 and got[600] == got[2999] == 1000 and got[3000] == 1500 and got[3600] == 1000 and len(got) == 6636,
          "each begins at its tick (what is quiet before the first stays) and they are added")
    got = romsound._mixed([{"at": [0, 6, 12]}], [long], [("p", 2)], q)
    check((got[300], got[900], got[1190], got[1300], got[6500], len(got)) == (1000, 2000, 2000, 2000, 2000, 7236), "one more than its player plays at once ends the oldest, not the newest")
    got = romsound._mixed([{"at": [0]}, {"at": [30]}], [long, array("h", [500] * 600)], [("p", 1)] * 2, q)
    check(got[2999] == 1000 and got[3100] == 500 and len(got) == 3636, "two sounds of one player: the later one ends the earlier")
    got = romsound._mixed([{"at": [0, 0, 0]}], [long], [("p", 1)], q)
    check(set(got[:6000]) == {1000}, "of one player's sounds in one tick only the last is heard")
    got = romsound._mixed([{"at": [0]}, {"at": [0]}], [loud, loud], [(None, None)] * 2, q)
    check(set(got[:600]) == {32767}, "too loud together: turned down as a whole, not cut")


# ------------------------------------------------------------------------------------------------ golden
def golden_cotm():
    print("-- Circle of the Moon: Nathan's banks, the CotM voice banks")
    if not os.path.isfile(COTM_ZIP):
        print("skip: the Circle of the Moon (USA) zip is not here")
        return
    with zipfile.ZipFile(COTM_ZIP) as z:
        rom_bytes = z.read(next(n for n in z.namelist() if n.lower().endswith(".gba")))
    rom = Files({resrecipes.COTM_ROM: rom_bytes})
    old_nat, _r = cna.dss_sound_banks(rom_bytes)
    old_nat = {"data/sound/" + n: b for n, b in old_nat.items()}
    new_nat = romsound.run(romsound.parse(load("nathan_bank.json")), rom)
    same({k[11:]: v for k, v in old_nat.items()}, new_nat, "Nathan's banks: nathan_bank.json")
    old_vo = {}
    for key in ("cerberus", "skeleton_bomber"):
        old_vo.update(cea.voice_bank(rom_bytes, key)[0])
    new_vo = romsound.run(romsound.parse(load("cotm_voices.json")), rom)
    same(old_vo, new_vo, "the CotM voice banks: cotm_voices.json")
    for n, b in sorted(list(new_nat.items()) + list(new_vo.items())):
        print("     %-22s %8d bytes  sha256 %s" % (n, len(b), hashlib.sha256(b).hexdigest()[:16]))
    same(new_nat, resrecipes.run("cotm-nathan-bank", {}, rom, None), "cotm-nathan-bank (the thin wrapper)")
    same(new_vo, resrecipes.run("cotm-voice-banks", {}, rom, None), "cotm-voice-banks (the thin wrapper)")


def golden_ooe():
    print("-- Order of Ecclesia: a stream bank")
    if not os.path.isfile(OOE_ZIP):
        print("skip: the Order of Ecclesia (USA) zip is not here")
        return
    from hodlib import dumps
    d = dumps.open_dump(OOE_ZIP, "nds-rom")
    try:
        rom = resrecipes.RomFiles(d)
        p = romsound.parse({"rom": "YR9E", "sounds": {
            "a": {"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_SHA_A01"},
            "w": {"format": "sdat-wave", "sdat": "data/sound_data.sdat", "swar": "WAVE_VX_AN", "wave": 0}},
            "banks": [{"name": "VX_OOE_TEST", "to": "file:data/sound/",
                       "cues": [{"name": "VX_OOE_A01", "sound": "a"}, {"name": "VX_OOE_W0", "sound": "w"}]}]})
        clips = romsound.sounds(p, rom)
        for name, s in sorted(clips.items()):
            n = len(s)
            peak = max(abs(v) for v in s)
            rough = sum(abs(s[i] - s[i - 1]) for i in range(1, n)) / max(1, sum(abs(v) for v in s))
            print("     %s: %d frames (%.2f s), peak %d, roughness %.3f" % (name, n, n / 22050, peak, rough))
            check(n > 2205 and peak > 1000, "%s: a real sound (over 0.1 s, not silent)" % name)
            check(rough < 0.6, "%s: smooth like a voice, not noise (a wrong decode is about 1 or more)" % name)
        out = romsound.run(p, rom)
        cea.verify(out["VX_OOE_TEST.xsb"], out["VX_OOE_TEST.xwb"], ["VX_OOE_A01", "VX_OOE_W0"], 7, 110, 1, True)
        check(True, "an OoE bank: writes and verifies")
        from hodlib import nds_sseq
        sd = nds_sseq.Sdat(rom.read_file("data/sound_data.sdat"))
        seq = {"format": "sdat-seq", "sdat": "data/sound_data.sdat", "ssar": "SAR_SE_00", "index": next(i for i in range(4096) if sd.effect_name(0, i) == "SAR_EN_SCWNG_BON")}
        of = [seq, {"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_SHA_A01"}]
        check([most for _, most in romsound._players(rom, of)] == [3, 1], "the archive says it: three of the enemies' effects at once, one stream")
        q = romsound.parse(dict(p, trim=True, sounds={"one": of[1], "m": {"format": "mix", "of": [dict(of[1], at=[0, 5]), dict(of[1], at=[60])]}},
                                banks=[{"name": "M", "to": "file:data/sound/", "cues": [{"name": "A", "sound": "one"}, {"name": "B", "sound": "m"}]}]))
        got = romsound.sounds(q, rom)
        check(got["one"] == clips["a"] and 22050 < len(got["m"]) <= 22050 + len(clips["a"]) + 200, "a mix beside a sound of its own, which stays as it is")
    finally:
        d.close()


def golden_sotn():
    print("-- Symphony of the Night: the Shield Rod's and the Familiars' banks")
    if not os.path.isfile(SOTN_CHD):
        print("skip: the SotN (USA) disc image is not here")
        return
    from hodlib import dumps
    from hodlib import sotn_audio as sa
    d = dumps.open_dump(SOTN_CHD, "ps1-disc")
    try:
        disc = resrecipes.DiscFiles(d)
        for fn, kind, old in (("shield_rod_bank.json", "sotn-shield-rod-bank", sa.shield_rod_bank),
                              ("familiar_bank.json", "sotn-familiar-bank", sa.familiar_bank)):
            new = romsound.run(romsound.parse(load(fn)), disc)
            same(old(disc)[0], new, "%s: sotn_audio's bytes" % fn)
            same(new, resrecipes.run(kind, {}, disc, None), "%s (the thin wrapper)" % kind)
            for n, b in sorted(new.items()):
                print("     %-22s %8d bytes  sha256 %s" % (n, len(b), hashlib.sha256(b).hexdigest()[:16]))
    finally:
        d.close()


def main():
    synthetic()
    mixes()
    if "--quick" not in sys.argv:
        golden_cotm()
        golden_ooe()
        golden_sotn()
    print("\n%s" % ("FAILED: %d" % len(FAILS) if FAILS else "all ok"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
