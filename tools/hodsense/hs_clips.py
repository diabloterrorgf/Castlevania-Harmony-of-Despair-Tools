"""hodsense part: review clips - just the pieces of a case's video a person has to watch or hear, cut at the times a
read saw the event, one captioned MP4 per question plus a REVIEW.md answer list.

  py -3 -I tools/hodsense/hs_clips.py RUN_DIR      render RUN_DIR/review again from its clips.json (no game needed)

A kit case that records ("record": true) may name clips:
  "clips": [{"as": "m", "when": "anim_starts(m, 7)", "pre": 1.0, "post": 1.5, "max": 3, "cap": 30,
             "question": "mimic_chomp", "ask": "Mimic chomp sound 205: once or twice?", "label": "COPY Mimic"}]
- "as": the read whose times "when" gives (a `read dlc` with "seconds": its result carries "t0", the system clock at
  its t 0, and `series` rows {t, x, y, flip, flips, anims, mem}, at most about 400 of them; a `read shots` has "t0"
  and "births", e.g. "when": "s['births']");
- "when": a python expression over the case's vars and the helpers below, giving seconds from that read's start: a
  list of numbers (each a piece from t - pre to t + post) or of [start, end] pairs (start - pre to end + post);
- "pre" / "post" (s, default 1.0 / 1.5), "cap" (longest piece, s, default 30), "max" (most pieces, default 3; a trigger
  inside the piece before it is skipped, so pieces never overlap);
- "question": the file name (review/<question>.mp4); entries with the same question are joined in kit order, 0.5 s of
  black between pieces; "ask": what to watch or listen for (the first entry's of a question is used), burned into
  each piece under "label" (e.g. "COPY ..." / "CONTROL ...");
- "window": which game window's recording (multi-instance tag "i1", ...; default the case's first).
An entry whose trigger never came writes "not seen in this run" into REVIEW.md instead of a piece.

Helpers in "when" (each takes the read's result; times are its `series` t, rounded to 3 places):
  starts(read, pred)                   t of each row where pred(row) turns true (not a row already true at the start)
  spans(read, pred)                    [start, end] of each run of rows where pred(row) holds
  anim_starts(read, anim, part=0)      when part `part`'s animation turns to anim (a number or a list of numbers)
  field_starts(read, name, value)      when the step's "fields" word `name` turns to value (a number or a list)
  between(read, pred_a, pred_b)        [t a, the first t b after it] for each start of a (no b seen: a + cap)

How times line up: the recording's summary has "t0_unix" (hsrec.exe: the system clock at video tick 0) and the read
has "t0" (time.time() at its t 0, the same clock), so video s = read t0 + t - t0_unix. A recording made by an older
helper without t0_unix falls back to the moment the recorder started (pieces then sit late; REVIEW.md says so).
Pieces are cut and joined with the tools' ffmpeg after the run (the game is gone by then), scaled to 1280x720 at 30 fps,
H.264 + AAC; the case recordings stay where they are. The pieces found are kept in review/clips.json, so a rendering
that failed can be redone with this script.
"""
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FFMPEG = os.path.join(ROOT, "tools", "ffmpeg", "ffmpeg.exe")
FONT = "C\\:/Windows/Fonts/arial.ttf"
NOWIN = 0x08000000
W, H, FPS, GAP = 1280, 720, 30, 0.5
CLIP_KEYS = {"as", "when", "pre", "post", "cap", "max", "question", "ask", "label", "window"}
DEFAULTS = {"pre": 1.0, "post": 1.5, "cap": 30.0, "max": 3}


# ------------------------------------------------------------------------------------------------------ helpers
def _rows(read):
    if not isinstance(read, dict):
        return []
    return [r for r in (read.get("series") or []) if isinstance(r, dict) and "t" in r]


def _is(v, want):
    return v in want if isinstance(want, (list, tuple, set)) else v == want


def starts(read, pred):
    out, last = [], None
    for r in _rows(read):
        try:
            on = bool(pred(r))
        except (KeyError, IndexError, TypeError):
            on = False
        if on and last is False:
            out.append(round(r["t"], 3))
        last = on
    return out


def spans(read, pred):
    out, cur, prev_t = [], None, None
    for r in _rows(read):
        try:
            on = bool(pred(r))
        except (KeyError, IndexError, TypeError):
            on = False
        if on and cur is None:
            cur = r["t"]
        elif not on and cur is not None:
            out.append([round(cur, 3), round(prev_t, 3)])
            cur = None
        prev_t = r["t"]
    if cur is not None:
        out.append([round(cur, 3), round(prev_t, 3)])
    return out


def anim_starts(read, anim, part=0):
    return starts(read, lambda r: len(r.get("anims") or []) > part and _is(r["anims"][part], anim))


def field_starts(read, name, value):
    return starts(read, lambda r: _is((r.get("mem") or {}).get(name), value))


def between(read, pred_a, pred_b):
    rows = _rows(read)
    out = []
    for ta in starts(read, pred_a):
        tb = None
        for r in rows:
            if r["t"] > ta:
                try:
                    if pred_b(r):
                        tb = round(r["t"], 3)
                        break
                except (KeyError, IndexError, TypeError):
                    pass
        out.append([ta, tb if tb is not None else round(ta + DEFAULTS["cap"], 3)])
    return out


HELPERS = {"starts": starts, "spans": spans, "anim_starts": anim_starts, "field_starts": field_starts,
           "between": between}


# --------------------------------------------------------------------------------------------------- validating
def validate(clips, where, step_as):
    """Errors in a case's "clips" list (step_as: the "as" names of the case's steps)."""
    errs = []
    if not isinstance(clips, list):
        return ["%s: clips is a list" % where]
    for i, c in enumerate(clips):
        w = "%s: clips[%d]" % (where, i)
        if not isinstance(c, dict):
            errs.append("%s: an object" % w)
            continue
        for k in c:
            if k not in CLIP_KEYS:
                errs.append("%s: unknown key %r" % (w, k))
        for k in ("as", "when", "question", "label"):
            if not isinstance(c.get(k), str) or not c[k].strip():
                errs.append("%s: needs %r (text)" % (w, k))
        if isinstance(c.get("as"), str) and c["as"] not in step_as:
            errs.append("%s: as %r is no step's \"as\" in this case" % (w, c["as"]))
        if isinstance(c.get("question"), str) and not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", c["question"]):
            errs.append("%s: question is a file name (letters, digits, _ -)" % w)
        if isinstance(c.get("when"), str):
            try:
                compile(c["when"], "<clips when>", "eval")
            except SyntaxError as x:
                errs.append("%s: when %r: %s" % (w, c["when"], x))
        for k in ("pre", "post", "cap"):
            if k in c and not (isinstance(c[k], (int, float)) and not isinstance(c[k], bool) and 0 <= c[k] <= 120):
                errs.append("%s: %s is seconds (0-120)" % (w, k))
        if "max" in c and not (isinstance(c["max"], int) and not isinstance(c["max"], bool) and 1 <= c["max"] <= 20):
            errs.append("%s: max is 1-20 pieces" % w)
        if "cap" in c and isinstance(c["cap"], (int, float)) and c["cap"] < 0.5:
            errs.append("%s: cap is at least 0.5 s" % w)
    return errs


# ----------------------------------------------------------------------------------------------- finding pieces
def video_t0(rec):
    """(system-clock s at video 0, exact?) of a stopped Recorder."""
    st = getattr(rec, "stats", None) or {}
    if st.get("t0_unix"):
        return float(st["t0_unix"]), True
    return float(getattr(rec, "t_start", 0) or 0), False


def plan(entry, times, read_t0, vt0, vlen):
    """Video [start, end] pieces of one entry from its trigger times (s from the read's start)."""
    pre = float(entry.get("pre", DEFAULTS["pre"]))
    post = float(entry.get("post", DEFAULTS["post"]))
    cap = float(entry.get("cap", DEFAULTS["cap"]))
    most = int(entry.get("max", DEFAULTS["max"]))
    out = []
    for t in sorted(times, key=lambda t: float(t[0]) if isinstance(t, (list, tuple)) else float(t)):
        if isinstance(t, (list, tuple)) and len(t) == 2:
            a, b = float(t[0]), float(t[1])
        else:
            a = b = float(t)
        trig = read_t0 + a - vt0
        s = max(0.0, trig - pre)
        e = min(read_t0 + b - vt0 + post, s + cap)
        if vlen is not None:
            e = min(e, vlen)
        if trig < 0 or (vlen is not None and trig > vlen) or e - s < 0.2 or (out and trig < out[-1]["end"]):
            continue                      # (the event outside the video, or inside the piece before it)
        if out:
            s = max(s, out[-1]["end"])    # (a piece's lead-in never repeats the end of the one before)
        out.append({"start": round(s, 3), "end": round(e, 3), "trigger": round(trig, 3)})
        if len(out) >= most:
            break
    return out


def collect(case, env, recs, run_dir, log=print):
    """After a case: each "clips" entry's pieces (or why there are none) appended to RUN_DIR/review/clips.json.
    env: the case's expression globals (vars + helpers), or a function giving them; recs: [(tag, stopped Recorder)].
    Never raises."""
    found = []
    try:
        entries = case.get("clips") or []
        if not entries:
            return found
        g = dict(env() if callable(env) else env)
        g.update(HELPERS)
        g["__builtins__"] = {}
        bytag = {tag: rec for tag, rec in recs or []}
        for c in entries:
            base = {"case": case.get("id"), "question": c["question"], "ask": c.get("ask") or "",
                    "label": c["label"]}
            try:
                rec = bytag.get(c.get("window")) if c.get("window") else (recs[0][1] if recs else None)
                st = getattr(rec, "stats", None) or {}
                if rec is None or not st.get("ok") or not st.get("out"):
                    raise LookupError("no recording of this case%s" % (
                        " (window %s)" % c["window"] if c.get("window") else ""))
                read = g.get(c["as"])
                if not isinstance(read, dict) or not read.get("t0"):
                    raise LookupError("read %r has no times (not read, or no \"seconds\")" % c["as"])
                times = eval(c["when"], g)
                if times is None:
                    times = []
                elif isinstance(times, (int, float)):
                    times = [times]
                vt0, exact = video_t0(rec)
                pieces = plan(c, list(times), float(read["t0"]), vt0, st.get("seconds"))
                if not pieces:
                    raise LookupError("not seen in this run (%d trigger(s), none inside the video)" % len(times)
                                      if times else "not seen in this run")
                for p in pieces:
                    p.update(base, video=st["out"], exact=exact)
                    found.append(p)
            except Exception as e:  # noqa: BLE001  (a clip never fails a case: REVIEW.md says why)
                why = str(e) if isinstance(e, LookupError) else "%s: %s" % (type(e).__name__, e)
                found.append(dict(base, missing=why))
        d = os.path.join(run_dir, "review")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, "clips.json")
        old = []
        if os.path.isfile(p):
            with open(p, encoding="utf-8") as f:
                old = json.load(f)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(old + found, f, indent=1)
        n = sum(1 for x in found if "missing" not in x)
        log("clips %s: %d piece(s), %d entry(ies) not seen" % (case.get("id"), n, len(found) - n))
    except Exception as e:  # noqa: BLE001
        log("clips %s: not collected: %s: %s" % (case.get("id"), type(e).__name__, e))
    return found


# ---------------------------------------------------------------------------------------------------- rendering
def _probe_audio(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-nostdin", "-i", path], capture_output=True, text=True,
                       errors="replace", creationflags=NOWIN)
    return "Audio:" in r.stderr


def _caption(text):
    return text.replace("\r", " ").strip()


def render_question(q, pieces, ask, d, log=print):
    """One question's pieces into d/<q>.mp4 (one ffmpeg run). Returns the path."""
    out = os.path.join(d, q + ".mp4")
    args, chains, labels, k = [FFMPEG, "-hide_banner", "-nostdin", "-loglevel", "error", "-y"], [], [], 0
    audio = {}
    for i, p in enumerate(pieces):
        if i:
            args += ["-f", "lavfi", "-t", "%g" % GAP, "-i", "color=c=black:s=%dx%d:r=%d" % (W, H, FPS),
                     "-f", "lavfi", "-t", "%g" % GAP, "-i", "anullsrc=r=48000:cl=stereo"]
            chains.append("[%d:v]format=yuv420p,setsar=1[v%d];[%d:a]aformat=sample_fmts=fltp:channel_layouts=stereo"
                          "[a%d]" % (k, k, k + 1, k))
            labels.append("[v%d][a%d]" % (k, k))
            k += 2
        cap = "cap_%s_%d.txt" % (q, i)
        with open(os.path.join(d, cap), "w", encoding="utf-8", newline="\n") as f:   # (a CR draws as a line)
            f.write(_caption("%s  (%d/%d)" % (p["label"], i + 1, len(pieces))) + "\n" + _caption(ask))
        dur = p["end"] - p["start"]
        if p["video"] not in audio:
            audio[p["video"]] = _probe_audio(p["video"])
        args += ["-ss", "%.3f" % p["start"], "-t", "%.3f" % dur, "-i", p["video"]]
        vi = k
        k += 1
        if audio[p["video"]]:
            ai = "%d:a" % vi
        else:
            args += ["-f", "lavfi", "-t", "%.3f" % dur, "-i", "anullsrc=r=48000:cl=stereo"]
            ai = "%d:a" % k
            k += 1
        chains.append(
            "[%d:v]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=%d,"
            "drawtext=fontfile='%s':textfile='%s':fontsize=26:fontcolor=white:line_spacing=6:box=1:"
            "boxcolor=black@0.65:boxborderw=10:x=16:y=16:expansion=none,format=yuv420p,trim=duration=%.3f,setpts=PTS-STARTPTS[v%d];"
            "[%s]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration=%.3f,"
            "asetpts=PTS-STARTPTS[a%d]" % (vi, W, H, W, H, FPS, FONT, cap, dur, vi, ai, dur, vi))
        labels.append("[v%d][a%d]" % (vi, vi))
    graph = ";".join(chains) + ";" + "".join(labels) + "concat=n=%d:v=1:a=1[v][a]" % len(labels)
    gf = os.path.join(d, "graph_%s.txt" % q)
    with open(gf, "w", encoding="utf-8") as f:
        f.write(graph)
    args += ["-/filter_complex", os.path.basename(gf), "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", os.path.basename(out)]
    try:
        r = subprocess.run(args, cwd=d, capture_output=True, text=True, errors="replace", creationflags=NOWIN,
                           timeout=600)
    except subprocess.TimeoutExpired:
        raise RuntimeError("ffmpeg did not finish in 10 minutes")
    if r.returncode or not os.path.isfile(out):
        raise RuntimeError("ffmpeg exit %d: %s" % (r.returncode, r.stderr.strip()[-600:]))
    for i in range(len(pieces)):
        try:
            os.remove(os.path.join(d, "cap_%s_%d.txt" % (q, i)))
        except OSError:
            pass
    try:
        os.remove(gf)
    except OSError:
        pass
    return out


def render(run_dir, log=print, kit_title=""):
    """RUN_DIR/review/clips.json -> one MP4 per question + REVIEW.md. Returns [mp4 paths]. Never raises."""
    d = os.path.join(run_dir, "review")
    p = os.path.join(d, "clips.json")
    made = []
    try:
        if not os.path.isfile(p):
            return made
        with open(p, encoding="utf-8") as f:
            items = json.load(f)
        order, by = [], {}
        for it in items:
            if it["question"] not in by:
                order.append(it["question"])
                by[it["question"]] = []
            by[it["question"]].append(it)
        md = ["# Review clips: %s" % (kit_title or os.path.basename(os.path.normpath(run_dir))), "",
              "Made %s from %s. One MP4 per question: the game window and only the game's own sound, each piece "
              "captioned; 0.5 s of black between pieces. Write the answer on each Answer line." % (
                  time.strftime("%Y-%m-%d %H:%M"), os.path.basename(os.path.normpath(run_dir))), ""]
        for n, q in enumerate(order, 1):
            its = by[q]
            ask = next((x["ask"] for x in its if x.get("ask")), "")
            pieces = [x for x in its if "missing" not in x]
            md.append("## %d. %s" % (n, ask or q))
            if pieces:
                try:
                    out = render_question(q, pieces, ask, d, log)
                    made.append(out)
                    md.append("File: `%s` (%d piece(s), %.1f s)" % (os.path.basename(out), len(pieces), sum(
                        x["end"] - x["start"] for x in pieces) + GAP * (len(pieces) - 1)))
                except Exception as e:  # noqa: BLE001
                    md.append("File: not made (%s: %s)" % (type(e).__name__, str(e)[:300]))
                    log("clips %s: not rendered: %s" % (q, e))
            else:
                md.append("File: none (nothing to watch: see below)")
            k = 0
            for x in its:
                if "missing" in x:
                    md.append("- %s (case %s): %s" % (x["label"], x["case"], x["missing"]))
                else:
                    k += 1
                    md.append("- piece %d: %s (case %s), %s %.1f-%.1f s (event at %.1f s)%s" % (
                        k, x["label"], x["case"], os.path.basename(x["video"]), x["start"], x["end"], x["trigger"],
                        "" if x.get("exact", True) else ", times approximate (old recorder: the event may sit a second or more earlier)"))
            md += ["", "Answer: ", ""]
        with open(os.path.join(d, "REVIEW.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(md))
        log("review: %d clip file(s) -> %s" % (len(made), os.path.join(d, "REVIEW.md")))
    except Exception as e:  # noqa: BLE001
        log("review: not rendered: %s: %s" % (type(e).__name__, e))
    return made


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__.split("\n\n")[0] + "\n\nusage: hs_clips.py RUN_DIR")
        return 2
    made = render(os.path.abspath(argv[0]))
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
