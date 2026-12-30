"""Package numbers in file and folder names, for any number (T-recomp-fork-nolimit-chapters step 6;
docs/research/OPENHOD_NOLIMIT_CHAPTERS.md section 6).

The game writes a package's number into its files' names with "%02d" (package07.dat, stage07_def.dat, package100.dat), so a
number has one spelling: two digits below 100, no leading zero from 100 on. OpenHoD reads names the same way
(src/hod/ids/pkgname.h). Everything here that takes a name apart uses this module: with "\\d\\d" or name[7:9] package 100 would
be read as package 10, and its files as another package's.

Which numbers may be used is another question: the game asks toolcaps.top_package / top_chapter for that.
"""
import os
import re

# One number as a part of a pattern (no group of its own): "stage(%s)_def" % NUM.
NUM = r"(?:[0-9]{2}|[1-9][0-9]{2,8})"
_NUM_RE = re.compile(NUM + r"\Z")
_FILE_RE = re.compile(r"package(%s)\.dat\Z" % NUM, re.I)


def parse(digits):
    """The number that is written this way, or None (not a number, or another spelling: 7, 007, 0100)."""
    return int(digits) if isinstance(digits, str) and _NUM_RE.match(digits) else None


def text(n):
    """How the number is written in names."""
    return "%02d" % n


def of_file(name):
    """The number of a package from its 000info file's name (package07.dat; any case), or None: 1 and up."""
    m = _FILE_RE.match(name)
    return int(m.group(1)) or None if m else None


def of_folder(folder):
    """The number of the package in a content folder (its 000info\\packageNN.dat; the first by name when there are several,
    as before), or None."""
    try:
        names = sorted(os.listdir(os.path.join(folder, "000info")))
    except OSError:
        return None
    return next((n for n in map(of_file, names) if n), None)


def after(prefix, name):
    """The number of a folder or file name that is `prefix` and a number and nothing else (HoDMod_07), or None."""
    return parse(name[len(prefix):]) if name.startswith(prefix) else None
