"""Runs one test program and lets it pass only when its output ends with its result (run_parts.py puts this before every
%OUT%\\*.exe of a part): a program that leaves early with exit code 0, or whose output is lost, is no pass.

  end_line.py PROGRAM ARGS...     exit code: the program's; 97 when that is 0 but the last line is no result
"""
import os
import re
import subprocess
import sys
import tempfile

GOOD = re.compile(r"\b(ok|pass|passed|all good|current|no (failures?|errors?)|0 (failed|failures?|errors?|bad))\b"
                  r"|\b\d+ checks?\W*$|^\s*(ALL )?PASS|\bskipp(ed|ing)\b", re.I)
BAD = re.compile(r"\bnot ok\b|\bfailed: [1-9]|\b[1-9]\d* (failed|failures?|errors?)\b|\bFAIL(ED|URE)?\b(?!: 0)")


def is_result(line):
    return bool(GOOD.search(line)) and not BAD.search(line)


def last_line(data):
    lines = [l for l in data.decode("utf-8", "replace").splitlines() if l.strip()]
    return lines[-1].strip() if lines else ""


def main(argv):
    with tempfile.TemporaryFile() as f:
        try:
            rc = subprocess.run(argv, stdout=f, stderr=subprocess.STDOUT).returncode
        except OSError as e:
            print("end_line: %s: %s" % (argv[0], e), flush=True)
            return 98
        f.seek(0)
        data = f.read()
    sys.stdout.buffer.write(data)
    sys.stdout.flush()
    if rc:
        print("%s: exit code %d (0x%X)" % (os.path.basename(argv[0]), rc, rc & 0xFFFFFFFF), flush=True)
        return rc if 0 < rc < 256 else 1
    if not is_result(last_line(data)):
        print("%s: exit code 0, but its output does not end with a result (last line: %r)" % (
            os.path.basename(argv[0]), last_line(data)[:200]), flush=True)
        return 97
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
