"""Offline test of hs_clips.py (review clips): py -3 -I tools/hodsense/test_hs_clips.py

A generated 12 s MP4 stands in for a case recording: its brightness steps once a second (second s has grey 20 * s)
and its sound is a 440 Hz tone; fake `read dlc` results carry series rows whose part-0 animation changes at known
times. Checks the trigger helpers, the time mapping (read t0 + t - video t0_unix), the piece rules (pre/post, cap, max,
no overlap, cut at the video's ends), the missing-trigger line, the kit validation, and that each rendered piece
starts on the right second of the source and keeps its sound."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_clips as hc  # noqa: E402

F = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        F.append(w)


def series(t0, changes, secs=12.0, step=0.05):
    """A fake read: anim of part 0 over time; changes = [(t, anim)]."""
    rows, t, cur = [], 0.0, changes[0][1]
    while t <= secs + 1e-9:
        for ct, a in changes:
            if abs(ct - t) < step / 2:
                cur = a
        rows.append({"t": round(t, 3), "x": 0, "y": 0, "flip": 0, "flips": [0], "anims": [cur], "mem": {"st": cur}})
        t += step
    return {"t0": t0, "samples": len(rows), "series": rows}


# ---- helpers
r = series(1000.0, [(0.0, 1), (2.0, 7), (2.5, 1), (5.0, 7), (5.2, 1), (9.0, 0), (10.0, 3)])
check(hc.anim_starts(r, 7) == [2.0, 5.0], "anim_starts finds each start of anim 7 %s" % hc.anim_starts(r, 7))
check(hc.anim_starts(r, 1) == [2.5, 5.2], "a row already true at the read's start is no start")
check(hc.anim_starts(r, [0, 3]) == [9.0], "a list of anims: either one (a 0 -> 3 change is no new start)")
check(hc.field_starts(r, "st", 0) == [9.0], "field_starts reads a fields word")
check(hc.spans(r, lambda x: x["anims"][0] == 7) == [[2.0, 2.45], [5.0, 5.15]], "spans %s" %
      hc.spans(r, lambda x: x["anims"][0] == 7))
check(hc.between(r, lambda x: x["anims"][0] == 7, lambda x: x["anims"][0] == 0) == [[2.0, 9.0], [5.0, 9.0]],
      "between: each start of a to the first b after it")
check(hc.starts(None, lambda x: True) == [] and hc.starts({"series": [{"t": 0}, {"t": 1}]}, lambda x: x["nope"]) == [],
      "no read / an unreadable row: no times, no error")

# ---- piece rules (video t0 0.5 s after the read's t0: video s = t - 0.5 + ...)
P = hc.plan({"pre": 1.0, "post": 1.5}, [2.0, 2.4, 5.0, 8.0], 1000.0, 999.0, 12.0)
check([(p["start"], p["end"]) for p in P] == [(2.0, 4.5), (5.0, 7.5), (8.0, 10.5)],
      "pre/post around each trigger, a trigger inside the piece before is skipped, max 3 %s" % P)
P = hc.plan({"pre": 0.5, "post": 0.5, "cap": 2.0}, [[1.0, 9.0]], 1000.0, 1000.0, 12.0)
check([(p["start"], p["end"]) for p in P] == [(0.5, 2.5)], "a [start, end] pair, cut to cap")
P = hc.plan({}, [0.2, 11.8, 30.0], 1000.0, 1000.0, 12.0)
check([(p["start"], p["end"]) for p in P] == [(0.0, 1.7), (10.8, 12.0)], "cut at the video's start and end; a "
      "trigger after the video gives nothing %s" % P)

# ---- validation
ok = [{"as": "m", "when": "anim_starts(m, 7)", "question": "mimic_chomp", "label": "COPY", "pre": 1, "max": 2}]
check(hc.validate(ok, "L/C", {"m"}) == [], "a good clips list validates")
bad = [{"as": "z", "when": "anim_starts(", "question": "a b", "label": "", "pre": -1, "max": 0, "zz": 1}]
e = hc.validate(bad, "L/C", {"m"})
check(len(e) == 7, "a bad entry: unknown key, empty label, as not a step, question name, when syntax, pre, max (%d)" % len(e))
import hs_run  # noqa: E402
kit = {"kit": "k", "title": "t", "launches": [{"id": "L", "cases": [{"id": "C", "record": True, "steps": [
    {"read": "dlc", "name": "mimi00", "seconds": 15, "as": "m"}], "clips": ok}]}]}
check(hs_run.validate(kit) == [], "hs_run takes a case's clips key %s" % hs_run.validate(kit))
kit["launches"][0]["cases"][0]["clips"] = bad
check(any("clips[0]" in x for x in hs_run.validate(kit)), "hs_run reports a bad clips entry")

# ---- the reads the clips use: `near` picks a copy or its control, u16 fields (a base-game sprite's animation)
import hs_clone  # noqa: E402


class _Mem:
    def raw(self, a, n):
        return bytes([0x01, 0x2C]) if a == 0x100 else None

    def u32(self, a):
        return 0


sn = types.SimpleNamespace(mem=_Mem(), entities=lambda: [
    {"kind": "E", "tag": "E1", "name": "mimi00", "x": 300.0}, {"kind": "E", "tag": "E2", "name": "mimi00", "x": 900.0},
    {"kind": "P", "tag": "P1", "name": "soma", "x": 880.0}])
check(hs_clone.find(sn, {"name": "mimi"})["tag"] == "E1" and hs_clone.find(sn, {"name": "mimi", "near": 850})["tag"] == "E2",
      "near: the named enemy nearest that x (players never)")
check(hs_clone._word(_Mem(), "u16", 0x100) == 300 and hs_clone._word(_Mem(), "u16", 0x200) is None, "u16 fields, big-endian")


class _PMem:   # (a demon's part pointer at obj+0xF3A8 = 0x40001000; that object's +20 = 1)
    def u32(self, a):
        return 0x40001000 if a == 0x40000000 + 0xF3A8 else 0

    def u8(self, a):
        return 1 if a == 0x40001000 + 20 else 0

    s32 = f32 = u32


check(hs_clone._ptr_word(_PMem(), 0x40000000, "*0xF3A8+20", "u8") == 1
      and hs_clone._ptr_word(_PMem(), 0x40000010, "*0xF3A8+20", "u8") is None, "*P+K fields: through the pointer, None when null")

class _PMem2(_PMem):   # (and +0xCC of the part -> vector 0x40002000, whose [1] -> joint 0x40003000; its +31 = 7)
    def u32(self, a):
        return {0x40000000 + 0xF3A8: 0x40001000, 0x40001000 + 0xCC: 0x40002000, 0x40002004: 0x40003000}.get(a, 0)

    def u8(self, a):
        return 7 if a == 0x40003000 + 31 else 0


bad = []
for f in ("*5", "*0xF3A8+", "*0xF3A8+0xCC+31"):
    try:
        hs_clone._ptr_word(_PMem2(), 0x40000000, f, "u8")
        bad.append(f)
    except ValueError:
        pass
check(hs_clone._ptr_word(_PMem2(), 0x40000000, "*0xF3A8+*0xCC+*4+31", "u8") == 7
      and hs_clone._ptr_word(_PMem2(), 0x40000000, "*0xF3A8+*0xCC+*0+31", "u8") is None and not bad,
      "*P+*Q+*R+K fields: each pointer followed, None at a null one, malformed refused %s" % bad)

# ---- end to end: a generated recording, collect after the case, render
if not os.path.isfile(hc.FFMPEG):   # (a fresh checkout has none: the rules above are checked, the rendering is not)
    print("SKIP the rendering: needs " + hc.FFMPEG)
    print("FAILED: %d" % len(F) if F else "all ok")
    sys.exit(1 if F else 0)
tmp = os.path.join(tempfile.gettempdir(), "hodsense_clips_test")
shutil.rmtree(tmp, ignore_errors=True)
os.makedirs(tmp)
vid = os.path.join(tmp, "L_C.mp4")
subprocess.run([hc.FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "nullsrc=s=640x360:r=30:d=12,geq=lum='20*floor(T)':cb=128:cr=128",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=12",
                "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", vid],
               check=True, creationflags=hc.NOWIN)
rec = types.SimpleNamespace(stats={"ok": True, "out": vid, "seconds": 12.0, "t0_unix": 999.0}, t_start=998.0)
ctrl = series(1003.0, [(0.0, 1), (4.0, 7), (4.3, 1)], secs=6)     # (a second read 3 s later: its event at video 7 s)
env = {"m": r, "c": ctrl, "nothing": series(1000.0, [(0.0, 1)])}
case = {"id": "C", "clips": [
    {"as": "m", "when": "anim_starts(m, 7)", "pre": 1.0, "post": 1.5, "question": "chomp",
     "ask": "Chomp sound: once or twice?", "label": "COPY Mimic"},
    {"as": "c", "when": "anim_starts(c, 7)", "pre": 1.0, "post": 1.0, "max": 1, "question": "chomp",
     "label": "CONTROL Mimic"},
    {"as": "nothing", "when": "anim_starts(nothing, 7)", "question": "chomp", "label": "COPY never"},
    {"as": "gone", "when": "[1]", "question": "other", "ask": "Something else?", "label": "COPY gone"}]}
logs = []
got = hc.collect(case, env, [("", rec)], tmp, logs.append)
pcs = [g for g in got if "missing" not in g]
check([(p["start"], p["end"]) for p in pcs] == [(2.0, 4.5), (5.0, 7.5), (7.0, 9.0)],
      "collect: video times from read t0 + t - t0_unix %s" % [(p["start"], p["end"]) for p in pcs])
miss = [g for g in got if "missing" in g]
check(len(miss) == 2 and "not seen in this run" in miss[0]["missing"] and "no times" in miss[1]["missing"],
      "a trigger that never came and a read never made: written down, no error %s" % miss)
got2 = hc.collect(case, env, [], tmp, logs.append)
check(all("no recording" in g["missing"] for g in got2), "no recording: each entry says so")
with open(os.path.join(tmp, "review", "clips.json"), encoding="utf-8") as f:
    check(len(json.load(f)) == 9, "clips.json keeps both cases' entries")
# render from a clips.json with only the first case's entries (the second collect: missing lines only)
with open(os.path.join(tmp, "review", "clips.json"), "w", encoding="utf-8") as f:
    json.dump(got, f)
made = hc.render(tmp, logs.append, "test kit")
out = os.path.join(tmp, "review", "chomp.mp4")
check(made == [out] and os.path.isfile(out), "one MP4 for the question with pieces, none for the one without %s" % logs[-1:])
md = open(os.path.join(tmp, "review", "REVIEW.md"), encoding="utf-8").read()
check("Chomp sound: once or twice?" in md and "Something else?" in md and md.count("Answer:") == 2 and
      "COPY never (case C): not seen in this run" in md, "REVIEW.md: each question, its pieces, missing lines, answers")
if os.path.isfile(out):
    import hs_record
    pi = hs_record.probe(out)
    want = (2.5 + 2.5 + 2.0) + 2 * hc.GAP
    check(pi["h264"] and pi["aac"] and abs(pi["duration_s"] - want) < 0.15,
          "the clip: H.264 + AAC, %.2f s (pieces + gaps %.2f s)" % (pi["duration_s"], want))
    # the grey level of a bottom-right pixel at each piece's start (video s 2, 5, 7 -> grey 40, 100, 140), and at a gap
    def grey_at(t):
        r = subprocess.run([hc.FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", "%.3f" % t, "-i", out,
                            "-frames:v", "1", "-vf", "crop=8:8:iw-40:ih-40,scale=1:1", "-pix_fmt", "gray",
                            "-f", "rawvideo", "-"], capture_output=True, creationflags=hc.NOWIN)
        return r.stdout[0] if r.stdout else -1
    g = [grey_at(t) for t in (0.2, 2.5 + 0.5 + 0.2, 2.5 + 0.5 + 2.5 + 0.5 + 0.2, 2.5 + 0.25)]
    full = [round((v - 16) * 255 / 219) for v in (40, 100, 140)]     # (video-range luma read back as full-range grey)
    check(all(abs(a - b) < 10 for a, b in zip(g, full)) and g[3] < 20,
          "each piece starts on the right second of the recording, black between (%s)" % g)
    import array

    def peak(t):
        a = subprocess.run([hc.FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", "%.3f" % t, "-t", "0.3",
                            "-i", out, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True,
                           creationflags=hc.NOWIN).stdout
        s = array.array("h", a[:len(a) // 2 * 2])
        return max(abs(x) for x in s) if len(s) > 1000 else -1
    pk = [peak(1.0), peak(2.6), peak(4.0)]
    check(pk[0] > 1500 and pk[2] > 1500 and 0 <= pk[1] < 100, "the pieces keep the recording's sound, silence between %s" % pk)
print("FAILED: %d" % len(F) if F else "all ok")
sys.exit(1 if F else 0)
