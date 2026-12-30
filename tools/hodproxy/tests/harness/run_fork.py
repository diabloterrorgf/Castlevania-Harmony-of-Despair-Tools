#!/usr/bin/env python3
"""Runs what build_fork.cmd built: the loader, events, game, api1, values, manymods and enemyscript suites in the OpenHoD form and the proxy's form.

A suite passes when its failing checks are exactly the ones golden/fork_known.txt lists for that form (each with its
reason), and the api1 suite's transcript is byte for byte golden/api1_calls_<form>.txt: the engine's answers to an
api 1 mod before script values (docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md, "Proof that api 1 is unchanged").

  python -I run_fork.py [suite ...]      exit 1 on any difference
  python -I run_fork.py --golden         writes the transcripts (only for a change to the test's own script)
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "fork"
SUITES = ["loader", "events", "game", "api1", "values", "manymods", "enemyscript"]
FORK_ONLY = {"values", "enemyscript"}


def known():
    """{(form, suite): {the failing check's name}}"""
    out = {}
    for line in (HERE / "golden" / "fork_known.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            form, suite, name = line.split("\t")[:3]
            out.setdefault((form, suite), set()).add(name)
    return out


def main(argv):
    golden = "--golden" in argv
    names = [a for a in argv if not a.startswith("--")] or SUITES
    want, bad = known(), 0
    for s in names:
        for form in ["fork"] if s in FORK_ONLY else ["fork", "proxy"]:
            if not (OUT / f"{form}_{s}.exe").is_file():   # (it didn't build: cmd /c doesn't always pass that on)
                print(f"FAIL {form} {s}: not built (build_fork.cmd's output says why)")
                bad += 1
                continue
            text = OUT / f"api1_{form}.txt"
            if s == "api1":
                text.unlink(missing_ok=True)
            args = [str(OUT / f"{form}_{s}.exe")] + ([f"out\\fork\\api1_{form}.txt"] if s == "api1" else [])
            try:
                r = subprocess.run(args, cwd=HERE, capture_output=True, timeout=600)
            except subprocess.TimeoutExpired:
                print(f"FAIL {form} {s}: no end after 10 minutes")
                bad += 1
                continue
            lines = r.stdout.decode("utf-8", "replace").splitlines()
            fails = {ln[5:].rsplit(" (line ", 1)[0] for ln in lines if ln.startswith("FAIL ")}
            last = lines[-1] if lines else "(no output)"
            exp = want.get((form, s), set())
            errs = [f"new failure: {f}" for f in sorted(fails - exp)] + [f"no longer fails: {f}" for f in sorted(exp - fails)]
            if " ok, " not in last:   # (a crash ends before the summary)
                errs.append(f"ended early, code {r.returncode}: {last}")
            if s == "api1" and text.is_file():
                gold = HERE / "golden" / f"api1_calls_{form}.txt"
                now = text.read_bytes()
                if golden:
                    gold.write_bytes(now)
                old = gold.read_bytes() if gold.is_file() else b""
                if now != old:
                    a, b = old.decode("utf-8", "replace").splitlines(), now.decode("utf-8", "replace").splitlines()
                    diff = [f"line {i + 1}: was {x!r}, is {y!r}" for i, (x, y) in enumerate(zip(a, b)) if x != y]
                    errs.append(f"the api 1 transcript changed ({len(a)} -> {len(b)} lines): " + "; ".join(diff[:5]))
            elif s == "api1":
                errs.append("no transcript")
            print(f"{'FAIL' if errs else 'ok  '} {form} {s}: {last}")
            for e in errs:
                print(f"     {e}")
            bad += bool(errs)
    print("run_fork: " + (f"{bad} FAILED" if bad else "all as expected"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
