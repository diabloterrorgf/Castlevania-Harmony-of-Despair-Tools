"""The game's 13 DLC packages, known by what is in them and never by a file's or folder's name (B-online-renamed-dlc-refused).

A player may have renamed a package file before it was installed, and its folder has that name for good. OpenHoD builds that list
the feature "dlc-by-content" read a folder by its content (src/hod/ids/officialdlc.h there: the same table and the same choice
between two folders with one DLC), so such a folder works as it is. Other programs may not, so the Mod Loader offers to give it
its own name (wrong_names, rename), with a way back (rename the other way round). Nothing here renames by itself.

  of_file(path)                 the row of an official DLC's package file, or None
  of_folder(folder)             the row of an installed official DLC, or None
  folders(content_dir)          {number: [folder names]}, the one that counts first
  own_file_name(path)           what a package file is to be called: an official one by its own name
"""
import collections
import os
import struct

from . import pkgnum

Dlc = collections.namedtuple("Dlc", "number title root name mark")
FEATURE = "dlc-by-content"
# root: the package file's top hash (20 bytes at 0x381), which stands for its whole content. name: the package file's own name,
# and so its folder's. mark: a file only this DLC has, in lower case (an unpacked package has no hash any more).
DLC = tuple(Dlc(*r) for r in (
    (1, "Pyramid Map Pack", "427aceafe18e303bce17861b4d3871094c505948", "36DA9EF296B35F21C2470D71D9A21F5F8DFC6DDE58",
     "data/arc/stage00_04_bg.arc"),
    (2, "One Who is Many", "d8a3ff0e4deaf4e5ce3a051bdbe7dbc883427398", "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658",
     "dll/enemy/dll_region.dll"),
    (3, "Lord of Flies", "c2bd493d0cb2b6a00d912d21b1079ff56bdf0336", "8DB70085912C5829AC27A086CB48D8B39E2744FA58",
     "dll/enemy/dll_psbeel.dll"),
    (4, "Origins", "3df76e6b7f7a85e3406a319b6e00d6ae74bd5ca6", "B7ED140B15B0633AF9A9CDC03BA3FCDCAE40188D58",
     "dll/enemy/dll_fcbigbat.dll"),
    (7, "Legend of Fuma", "dd7c6494e03d00387bc0a7b086e211f3915cb908", "E939382FFF0128B6E9FBA68C8F1BDB186EA8ABA758",
     "dll/enemy/dll_fudokugan.dll"),
    (11, "Julius Belmont", "5062861a510f5d5b0bdf855b44f8e0c7259a2ce9", "6B3288174B104C3F6DAB3745EFD926FAE1633C9158",
     "data/player/dlljulius.dll"),
    (12, "Maria Renard", "bd2cdbfeb4ea389e180981629651b3a9ba8d02ac", "7BCC4D1584357909C3590FD2CF556CB5C461841758",
     "data/player/dllmaria.dll"),
    (13, "Richter Belmont", "a4dd3376c535471655a9dfbd24f44ae5fb116a49", "790C6B622EF79C9F915DE7B07A9689061C04592858",
     "data/player/dllrichter.dll"),
    (14, "Yoko Belnades", "be4c5df18ccbc6b76e11423377f102af43078165", "8DCC2DA228A8A90B6779B50577552677467E899A58",
     "data/player/dllyoko.dll"),
    (15, "Simon Belmont", "b7c8d1097470476a73263bb7e17d66c09d819a8b", "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58",
     "data/player/dllsimon.dll"),
    (16, "Getsu Fuma", "9df73fe41c63edf9b8f9a0fc6484542d0939ec79", "4409D8560E8F59DEDB448006A29C59A848CD5EE358",
     "data/player/dllfuma.dll"),
    (28, "Music Pack 1", "5c9727f0ee8d266d608678d20475264e159fabb1", "F8DC444EBF6B95EF7B512EBEF08166CF19BE00C058",
     "data/sound/bgm_dlc01_05.xwb"),
    (29, "Music Pack 2", "0bec2129925475302d262a7bd0f111d40a2eb8bd", "EFF0D697C13160626B286CDB8845F984F0E3A8C558",
     "data/sound/bgm_dlc3_01.xwb")))
BY_NUMBER = {d.number: d for d in DLC}
BY_ROOT = {d.root: d for d in DLC}
_TOOLS = ("hodmod_", "hodgamemod_", "hodeditor", "hodmusic_", "hodtitles_")   # (gamepaths.CUSTOM_PREFIXES, in lower case)
_LEFT = (".installing", ".old", ".tmp")   # (the first: the SDK's unpacking that was stopped)
_TITLE, _MARKET = 0x58410A7A, 2
HEADER_NAME = 0x108   # (where a .header file has the package's name: 42 bytes, then two of padding)
NAME_MAX = 42
BESIDE = (".header", ".package.toml")   # (what the runtime keeps in Headers/ for a package, by its folder's name)


def of_file(path):
    """The row of an official DLC's package file, whatever it is called, or None (another file, a package nobody knows)."""
    try:
        with open(path, "rb") as f:
            h = f.read(0x400)
    except OSError:
        return None
    if len(h) < 0x400 or h[:4] not in (b"LIVE", b"PIRS", b"CON ") or \
            struct.unpack_from(">I", h, 0x344)[0] != _MARKET or struct.unpack_from(">I", h, 0x360)[0] != _TITLE:
        return None
    return BY_ROOT.get(h[0x381:0x395].hex())


def own_file_name(path):
    d = of_file(path)
    return d.name if d else os.path.basename(path)


def _has(folder, rel):
    for part in rel.split("/"):
        try:
            hit = next((n for n in os.listdir(folder) if n.lower() == part), None)
        except OSError:
            return False
        if hit is None:
            return False
        folder = os.path.join(folder, hit)
    return os.path.isfile(folder)


def of_folder(folder):
    """The row of the official DLC in a content folder: its number, a file only that DLC has, no mod.json, and not one of the
    tools' own folders. None: something else, an incomplete one, a leftover, or a name the runtime can't open (it cuts it)."""
    name = os.path.basename(folder)
    if name.lower().startswith(_TOOLS) or name.lower().endswith(_LEFT) or len(name.encode("utf-8", "surrogatepass")) > NAME_MAX:
        return None
    d = BY_NUMBER.get(pkgnum.of_folder(folder))
    if d is None or os.path.exists(os.path.join(folder, "mod.json")) or not _has(folder, d.mark):
        return None
    return d


def best(number, names):
    """The names of folders with the same DLC, the one the game uses first: under its own name, then by name."""
    own = BY_NUMBER[number].name.lower()
    return sorted(names, key=lambda n: (n.lower() != own, n.encode("utf-8", "surrogatepass")))


def folders(content_dir):
    """{number: [folder names]} of the installed official DLC, the folder that counts first."""
    out = {}
    try:
        names = os.listdir(content_dir)
    except OSError:
        return out
    for n in names:
        d = of_folder(os.path.join(content_dir, n))
        if d:
            out.setdefault(d.number, []).append(n)
    return {k: best(k, v) for k, v in sorted(out.items())}


def spares(content_dir):
    """The folders (names) that say they are a DLC another folder is: a second copy, which the game leaves off, or a leftover."""
    got = folders(content_dir)
    out = {n for v in got.values() for n in v[1:]}
    for n in os.listdir(content_dir) if got else []:
        first = got.get(pkgnum.of_folder(os.path.join(content_dir, n)))
        if first and n != first[0] and not n.lower().startswith(_TOOLS):
            out.add(n)
    return out


def wrong_names(content_dir):
    """[{number, title, folder, name}] of the installed DLC that could get their own name: {folder} -> {name}."""
    out = []
    for number, names in folders(content_dir).items():
        d = BY_NUMBER[number]
        if names[0].lower() == d.name.lower():
            continue
        if not os.path.lexists(os.path.join(content_dir, d.name)):   # (something else lies there: stays)
            out.append({"number": number, "title": d.title, "folder": names[0], "name": d.name})
    return out


def _plain(name):
    return isinstance(name, str) and name not in ("", ".", "..") and not any(c in name for c in "/\\:\0")


def rename(content_dir, headers_dir, old, new):
    """Give the installed DLC in folder `old` the folder name `new`, with the runtime's files about it. The game must be closed.
    A step that fails is undone. ValueError: it can't be done; OSError: a file or folder is in use."""
    if not _plain(old) or not _plain(new):
        raise ValueError("%s is not a folder name" % (old if not _plain(old) else new))
    src, dst = os.path.join(content_dir, old), os.path.join(content_dir, new)
    if of_folder(src) is None:
        raise ValueError("%s is not an installed DLC any more" % old)
    if os.path.lexists(dst):
        raise ValueError("%s is there already" % new)
    made = []
    try:
        for tail in BESIDE:   # (first the copies under the new name, then the folder, the old ones last: whenever this
            a, b = os.path.join(headers_dir, old + tail), os.path.join(headers_dir, new + tail)   # stops, the folder has its files)
            if not os.path.isfile(a):
                continue
            with open(a, "rb") as f:
                data = bytearray(f.read())
            if tail == ".header":
                if len(data) < HEADER_NAME + NAME_MAX:
                    continue   # (damaged: the runtime makes do without it)
                data[HEADER_NAME:HEADER_NAME + NAME_MAX] = new.encode("utf-8")[:NAME_MAX].ljust(NAME_MAX, b"\0")
            with open(b + ".part", "wb") as f:
                f.write(data)
            made.append(b + ".part")
            os.replace(b + ".part", b)
            made[-1] = b
        os.rename(src, dst)
    except BaseException:
        for p in made:
            try:
                os.remove(p)
            except OSError:
                pass
        raise
    for tail in BESIDE:
        if os.path.join(headers_dir, new + tail) in made:
            try:
                os.remove(os.path.join(headers_dir, old + tail))
            except OSError:   # (in use: a file about a folder that is gone harms nothing)
                pass
