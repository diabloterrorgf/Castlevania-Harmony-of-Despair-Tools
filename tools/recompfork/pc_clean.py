"""Looks for the game's translated program in what is handed out: no package may hold any of it (docs/research/WINDOWS_BUILD_ON_PC_PLAN.md, section 7).

  py -3 -I tools/recompfork/pc_clean.py FOLDER_OR_ZIP ... --tree TREE [--samples N]

TREE: a checkout with a finished Windows build: samples of its translated functions are looked for in every file, packed ones included. Ends
with 1 when something is found. Looked for:
  - the section the translated code is put into (rexguest), in programs, DLLs, object files and link files
  - translated functions by the name only the translator's own files define (__imp__sub_...), and translated C++ files
  - the machine code of the samples: pieces of 48 bytes without an address in them, as they stand in any file
  - headers and link files of Microsoft's development kits, by their notice and name
Our own functions that follow the game's with changes stay (the user's decision of 2026-12-23): a sample that also stands in one of our own
object files says nothing and is left out."""
import argparse
import glob
import io
import os
import random
import re
import struct
import sys
import zipfile

import numpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coff   # noqa: E402

PIECE = 48
SOURCE = re.compile(rb"DEFINE_REX_FUNC\(sub_[0-9A-F]{8}\)|// DO NOT EDIT - this file is auto-generated")
MICROSOFT = re.compile(rb"Copyright \(c\) Microsoft Corporation")
KIT_LIBRARIES = re.compile(r"(?:^|/)(?:msvcrt|msvcprt|vcruntime|libcmt|libcpmt|libvcruntime|ucrt|libucrt|kernel32|user32|uuid|oldnames)d?\.lib$", re.I)


def sections(data):
    """The names of the sections of a program, DLL or object file."""
    at = struct.unpack_from("<I", data, 0x3C)[0] + 4 if data[:2] == b"MZ" and len(data) > 0x40 else 0
    if data[:2] == b"MZ" and data[at - 4:at] != b"PE\0\0" or len(data) < at + 20:
        return []
    count, _, symbols, number, optional = struct.unpack_from("<HIIIH", data, at + 2)
    names = [data[o:o + 8].rstrip(b"\0") for o in range(at + 20 + optional, min(at + 20 + optional + 40 * count, len(data)), 40)]
    strings = symbols + 18 * number
    return [data[strings + int(n[1:]):data.find(b"\0", strings + int(n[1:]))] if re.fullmatch(rb"/\d+", n) and symbols else n for n in names]


def members(data):
    """The object files in a link file (.lib)."""
    at = 8
    while at + 60 <= len(data):
        size = int(data[at + 48:at + 58])
        yield data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)


def pieces(path, chance):
    """Pieces of machine code of an object file's translated functions that hold no address."""
    with open(path, "rb") as f:
        one = coff.Coff(f.read())
    for name, data, relocations in one.sections:
        if name != "rexguest":
            continue
        taken = sorted(o for o, _, _ in relocations)
        for at in range(0, len(data) - PIECE, 256):
            if chance.random() < 0.25 and not any(at - 8 < o < at + PIECE for o in taken[_after(taken, at - 8):][:2]):
                piece = data[at:at + PIECE]
                if len(set(piece)) > 20:   # (no filling, no long run of the same)
                    yield piece


def _after(numbers, value):
    import bisect
    return bisect.bisect_right(numbers, value)


def samples(build, wanted, chance):
    theirs = glob.glob(os.path.join(glob.escape(build), "CMakeFiles", "*", "generated", "*", "*_recomp.*.obj"))
    ours = glob.glob(os.path.join(glob.escape(build), "CMakeFiles", "*", "src", "**", "*.obj"), recursive=True)   # (the program's and the modules' add-ons)
    ours = [p for p in ours if "tests" not in p.split(os.sep)]   # (tests hold what the translator wrote, as it is)
    if not theirs or not ours:
        raise SystemExit("%s has no finished build" % build)
    found = list({p for path in chance.sample(theirs, min(len(theirs), 120)) for p in pieces(path, chance)})
    chance.shuffle(found)
    found = Look(found[:wanted * 2])
    for path in ours:
        with open(path, "rb") as f:
            found.leave_out(f.read())
    return found


class Look:
    """Looks for many pieces of the same length at once: by their first eight bytes."""

    def __init__(self, found):
        self.by = {}
        for piece in found:
            self.by.setdefault(piece[:8], []).append(piece)

    def __len__(self):
        return sum(map(len, self.by.values()))

    def among(self, data):
        starts = numpy.array(sorted(int.from_bytes(s, "little") for s in self.by), dtype="<u8")
        for shift in range(8):   # (a piece may begin anywhere: eight readings of the file in steps of eight bytes)
            count = (len(data) - shift) // 8
            if count <= 0:
                continue
            words = numpy.frombuffer(data, dtype="<u8", count=count, offset=shift)
            for at in numpy.flatnonzero(numpy.isin(words, starts)).tolist():
                at = at * 8 + shift
                for piece in self.by[data[at:at + 8]]:
                    if data[at:at + PIECE] == piece:
                        yield piece

    def leave_out(self, data):
        for piece in set(self.among(data)):
            self.by[piece[:8]].remove(piece)
            if not self.by[piece[:8]]:
                del self.by[piece[:8]]


def look(name, data, found):
    """[what is wrong with a file]"""
    wrong = []
    if data[:4] == b"PK\3\4":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return ["%s: %s" % (n, w) for n in z.namelist() if not n.endswith("/") for w in look(n, z.read(n), found)]
    parts = list(members(data)) if data[:8] == b"!<arch>\n" else [data]
    if any(b"rexguest" in sections(p) for p in parts if p[:2] in (b"MZ", b"\x64\x86")):
        wrong.append("holds the section of the translated code")
    for p in parts:
        if p[:2] == b"\x64\x86" and any(re.match(r"__imp__sub_[0-9A-F]{8}$", n) and s > 0 for n, _, s, _ in coff.Coff(p).symbols.values()):
            wrong.append("defines translated functions")
            break
    if not name.lower().endswith(".py") and SOURCE.search(data[:1 << 20]):   # (our own tests have such lines in them)
        wrong.append("is a translated file")
    if name.lower().endswith((".h", ".hpp", ".inl")) and MICROSOFT.search(data[:4096]) or KIT_LIBRARIES.search(name.replace("\\", "/")):
        wrong.append("is from Microsoft's development kit")
    hits = len(set(found.among(data)))
    if hits:
        wrong.append("holds %d pieces of the translated machine code" % hits)
    return wrong


def files(top):
    if os.path.isfile(top):
        yield top
    for d, _, names in os.walk(top):
        for n in names:
            yield os.path.join(d, n)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", nargs="+")
    p.add_argument("--tree", required=True)
    p.add_argument("--samples", type=int, default=4000)
    a = p.parse_args()
    found = samples(os.path.join(a.tree, "out", "build", "win-amd64-release"), a.samples, random.Random(1))
    if len(found) < 500:
        raise SystemExit("only %d samples: too few to say anything" % len(found))
    bad = count = 0
    for top in a.what:
        if not os.path.exists(top):
            raise SystemExit("%s isn't there" % top)
        for path in files(top):
            count += 1
            with open(path, "rb") as f:
                for wrong in look(path, f.read(), found):
                    bad += 1
                    print("%s: %s" % (path, wrong))
    print("%d files looked through with %d samples: %s" % (count, len(found), "%d with something that may not go out" % bad if bad else "none of the game's program"))
    return bool(bad) or not count


if __name__ == "__main__":
    sys.exit(main())
