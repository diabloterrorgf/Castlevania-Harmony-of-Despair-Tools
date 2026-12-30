"""Pack Dana's five mods for the package: tools/modloader/dana/<mod>/ -> tools/modloader/mods/<mod>.hodmod, and their entries in
shipped.json (hodlib/shippedmods.py).

  python tools/pack_dana_mods.py            pack those whose files changed
  python tools/pack_dana_mods.py --check    change nothing; exit 1 when one isn't what its folder says

HoD Tools 1.0.0 ships Dana's CVHDmods this one time, in mod format 2 (the user, 2026-12-27; hodlib/danamods.py). They hold no
compiled code and no file of another game: art and sound are recipes for the player's own ROM, disc or disk."""
import argparse
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
from hodlib import danamods, hodmod, modpack, shippedmods   # noqa: E402

SRC = os.path.join(TOOLS, "modloader", "dana")
OUT = os.path.join(TOOLS, "modloader", "mods")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    bad = []
    for mid in danamods.MODS:
        want = danamods.folder_files(os.path.join(SRC, mid))
        path = os.path.join(OUT, mid + hodmod.EXT)
        same = os.path.isfile(path) and danamods.packed_files(path) == want
        rec = (shippedmods.load(OUT) or {}).get(mid)
        if same and rec == shippedmods.entry(hodmod.Patch(path).m):
            print(mid, "as its folder")
            continue
        if a.check:
            bad.append(mid)
            print(mid, "is NOT what its folder says")
            continue
        data = modpack.pack(os.path.join(SRC, mid))[1]
        p, why = hodmod.Patch(data), danamods.problems(mid, data)
        if why:
            raise SystemExit("%s: %s" % (mid, "; ".join(why)))
        with open(path, "wb") as f:
            f.write(data)
        shippedmods.note(OUT, p.m)
        print(mid, "version", p.m["version"], len(data), "bytes")
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
