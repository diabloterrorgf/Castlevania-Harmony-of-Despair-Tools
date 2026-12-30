"""Programs carry OpenHoD's icon, every size of it, and it is the first one (the one Explorer and SDL take).

  .venv/Scripts/python.exe -I tools/recompfork/icon/test_icon.py [PROGRAM.exe ...]      (needs pefile)

Always looks at openhod.ico itself: its sizes, and that each picture is whole. The Android app's icon: test_android_release.py.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def pictures(data):
    """An .ico file -> {pixels: bytes}"""
    zero, kind, count = struct.unpack_from("<HHH", data)
    assert (zero, kind) == (0, 1), "not an icon"
    out = {}
    for i in range(count):
        w, h, _, _, planes, bits, size, at = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        picture = data[at:at + size]
        assert w == h and (planes, bits) == (1, 32) and len(picture) == size, "a wrong entry"
        n = w or 256
        side = struct.unpack_from(">I", picture, 16)[0] if picture[:4] == b"\x89PNG" else struct.unpack_from("<i", picture, 4)[0]
        assert side == n and n not in out, "the %d pixels one is another size" % n
        out[n] = picture
    return out


def carried(program):
    """The first icon of a program -> {pixels: bytes}"""
    import pefile
    with pefile.PE(program, fast_load=True) as pe:
        pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        held = getattr(pe, "DIRECTORY_ENTRY_RESOURCE", None)
        kinds = {k.id: k.directory.entries for k in held.entries} if held else {}

        def read(entry):
            place = entry.directory.entries[0].data.struct
            return pe.get_data(place.OffsetToData, place.Size)
        if 14 not in kinds:   # RT_GROUP_ICON
            return {}
        single, group = {e.id: e for e in kinds[3]}, read(kinds[14][0])
        rows = [struct.unpack_from("<BBBBHHIH", group, 6 + 14 * i) for i in range(struct.unpack_from("<H", group, 4)[0])]
        return {r[0] or 256: read(single[r[7]]) for r in rows}


def main():
    with open(os.path.join(HERE, "openhod.ico"), "rb") as f:
        ours = pictures(f.read())
    bad = [] if sorted(ours) == SIZES else ["openhod.ico has the sizes %s" % sorted(ours)]
    for program in sys.argv[1:]:
        found = carried(program)
        wrong = [n for n in SIZES if found.get(n) != ours.get(n)]
        if wrong or len(found) != len(SIZES):
            bad.append("%s: %s" % (program, "no icon" if not found else "another icon at %s pixels" % (wrong or sorted(found))))
        else:
            print("ok    %s: all %d sizes" % (program, len(found)))
    print("\n".join("FAIL  " + b for b in bad) or "all passed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
