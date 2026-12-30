"""Who made a kit, and whose fault a FAIL was (user 2026-12-20: "record this from now on").

A kit says which model wrote it and which ones changed it, oldest first, one entry per change of its steps, reads, expected
values, level or scripts:
  "made_by": [{"model": "opus 5.5", "effort": "medium", "date": "2026-12-20", "what": "written"},
              {"model": "opus 5.5", "effort": "max", "date": "2026-12-21", "what": "fix: waits for the menu"}]
A subagent that wrote it counts, not the session that started it. effort "unknown" where nobody knows.
`hodsense.py run --check` warns without it; every results section carries a `Made by:` line.

After a FAIL is understood, whoever judged it adds one line to the results file:
  py -3 -I tools/hodsense/hs_made.py cause KIT.json --run RUN_FOLDER_NAME --case ID[,ID] --fault kit|tool|game|unknown
                                      --found "opus 5.5 max" [--fixed "opus 5.5 medium"] --note "one sentence"
Counts per model:  py -3 -I tools/hodsense/hs_made.py stats [RESULTS.md]
"""
import argparse
import collections
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

EFFORTS = ("low", "medium", "high", "xhigh", "max", "unknown")
FAULTS = ("kit", "tool", "game", "unknown")
NOT_SAID = "Made by: not recorded"
WHO = re.compile(r"^(?P<model>[a-z][a-z0-9 .-]*?) (?P<effort>%s)$" % "|".join(EFFORTS))
WHO_HELP = "\"MODEL EFFORT\", as \"opus 5.5 medium\""


def errors(kit):
    """What is wrong with the kit's made_by (none is no error: alone `warning` says so)."""
    if "made_by" not in kit:
        return []
    m = kit["made_by"]
    if not isinstance(m, list) or not m:
        return ["made_by: a list of entries, oldest first (hs_made.py)"]
    errs = []
    for i, e in enumerate(m):
        w = "made_by[%d]: " % i
        if not isinstance(e, dict):
            errs.append(w + "an object with model, effort, date, what")
            continue
        if not isinstance(e.get("model"), str) or not WHO.match("%s max" % e["model"]):
            errs.append(w + "model: lower case, as \"opus 5.5\"")
        if e.get("effort") not in EFFORTS:
            errs.append(w + "effort: one of " + ", ".join(EFFORTS))
        if not re.match(r"^\d{4}-\d\d-\d\d$", str(e.get("date"))):
            errs.append(w + "date: YYYY-MM-DD")
        if not isinstance(e.get("what"), str) or not e["what"].strip():
            errs.append(w + "what: \"written\", or the change in a few words")
        bad = sorted(set(e) - {"model", "effort", "date", "what"})
        if bad:
            errs.append(w + "unknown key " + ", ".join(bad))
    return errs


def warning(kit):
    return None if kit.get("made_by") else "which model wrote this kit? (\"made_by\", see hs_made.py)"


def line(kit):
    """The results section's line."""
    m = kit.get("made_by")
    if not m:
        return NOT_SAID
    say = lambda e: "%s %s (%s)" % (e["model"], e["effort"], e["date"])   # noqa: E731
    return "Made by: " + say(m[0]) + ("; last changed by: " + say(m[-1]) if len(m) > 1 else "")


def cause_line(kit, run, cases, fault, found, fixed, note):
    if fault not in FAULTS:
        raise ValueError("fault: one of " + ", ".join(FAULTS))
    for w in (found, fixed):
        if w is not None and not WHO.match(w):
            raise ValueError("%r: %s" % (w, WHO_HELP))
    one = lambda s: " ".join(str(s).split())   # noqa: E731
    return "FAIL cause: kit file %s; run %s; cases %s; fault: %s; found by: %s; fixed by: %s; %s" % (
        os.path.basename(kit), one(run), one(cases), fault, found, fixed or "nobody yet", one(note))


CAUSE = re.compile(r"^FAIL cause: kit file (?P<kit>\S+); run (?P<run>.*?); cases (?P<cases>.*?); fault: (?P<fault>\w+); "
                   r"found by: (?P<found>.*?); fixed by: (?P<fixed>.*?); ")
SECTION = re.compile(r"^## .* - hodsense run: .*\((?P<kit>[^()]+\.json)\)$")
MADE = re.compile(r"^Made by: (?P<by>.+?) \(\d{4}-\d\d-\d\d\)")


def stats(text):
    """{"runs": {who: [runs, runs with a FAIL]}, "fault": Counter, "found": Counter, "fixed": Counter}. Runs written before
    the line existed are not counted. A cause that was corrected later counts once, as last said."""
    runs, who, causes = collections.defaultdict(lambda: [0, 0]), None, {}
    failed = inside = False
    for ln in text.splitlines() + ["## "]:
        if ln.startswith("## "):
            if who:
                runs[who][0] += 1
                runs[who][1] += failed
            who, failed, inside = None, False, bool(SECTION.match(ln))
            continue
        m = MADE.match(ln)
        if inside and (m or ln == NOT_SAID):
            who = m["by"] if m else "not recorded"
        elif inside and re.match(r"^\| .* \| \*\*FAIL\*\* \| ", ln):
            failed = True
        m = CAUSE.match(ln)
        if m:
            causes[(m["kit"], m["run"], m["cases"])] = m
    out = {"runs": dict(runs)}
    for k in ("fault", "found", "fixed"):
        out[k] = collections.Counter(m[k] for m in causes.values())
    return out


def main(argv=None):
    import hs_setup
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    c = sub.add_parser("cause")
    c.add_argument("kit")
    for a in ("--run", "--case", "--found", "--note"):
        c.add_argument(a, required=True)
    c.add_argument("--fault", required=True, choices=FAULTS)
    c.add_argument("--fixed")
    c.add_argument("--results")
    s = sub.add_parser("stats")
    s.add_argument("results", nargs="?")
    a = ap.parse_args(argv)
    hs_setup.load_config()
    path = a.results or hs_setup.CFG.get("results")
    if not path:
        raise SystemExit("no results file (config \"results\", or name one)")
    if a.do == "cause":
        import hs_run
        try:
            ln = cause_line(a.kit, a.run, a.case, a.fault, a.found, a.fixed, a.note)
        except ValueError as e:
            raise SystemExit(str(e))
        hs_run.append_section(path, ["## %s - FAIL cause: %s" % (time.strftime("%Y-%m-%d %H:%M"), os.path.basename(a.kit)),
                                     "", ln])
        print(ln)
        return 0
    st = stats(open(path, encoding="utf-8").read())
    print("Runs by who wrote the kit first (runs, with a FAIL):")
    for k, (n, f) in sorted(st["runs"].items()):
        print("  %-24s %4d %4d" % (k, n, f))
    for k, t in (("fault", "Whose fault the FAILs were"), ("found", "Causes found by"), ("fixed", "Fixed by")):
        print(t + ": " + (", ".join("%s %d" % x for x in st[k].most_common()) or "none recorded yet"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
