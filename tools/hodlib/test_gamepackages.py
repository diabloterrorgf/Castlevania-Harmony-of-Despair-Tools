"""The player's packages -> the game's folder (gamepackages.py, modloader/phone_game.py), with made-up packages in %TEMP%.

  py -3 -I tools/hodlib/test_gamepackages.py [--real FOLDER]

--real: a folder with the player's own game, title update and DLC packages: looked at only, or with --unpack built in %TEMP% and
compared with --assets (the game's folder an OpenHoD build made on this PC)."""
import argparse
import hashlib
import json
import os
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "modloader")]
from hodlib import gamepackages as G   # noqa: E402
import phone_game   # noqa: E402

FAILS = []
B = 0x1000


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def package(files, content, title=G.TITLE, label="Test", magic=b"LIVE", pad=0):
    """A read-only package with these {path: bytes}. pad: empty blocks in front, for more than one hash table."""
    folders = sorted({"/".join(p.split("/")[:i]) for p in files for i in range(1, p.count("/") + 1)})
    names = folders + list(files)
    table_blocks = (len(names) * 0x40 + B - 1) // B
    blocks, rows = [bytes(B)] * (table_blocks + pad), []
    for path in names:
        data = files.get(path)
        parent = names.index(path.rsplit("/", 1)[0]) if "/" in path else -1
        name = path.rsplit("/", 1)[-1].encode()
        start, count = len(blocks), 0 if data is None else (len(data) + B - 1) // B
        for i in range(count):
            blocks.append(data[i * B:(i + 1) * B].ljust(B, b"\0"))
        three = lambda n: n.to_bytes(3, "little")   # noqa: E731
        rows.append(name.ljust(0x28, b"\0") + bytes([len(name) | 0x40 | (0x80 if data is None else 0)]) + three(count) + three(count)
                    + three(start if count else 0) + struct.pack(">hI", parent, len(data or b"")) + bytes(8))
    listing = b"".join(rows).ljust(table_blocks * B, b"\0")
    for i in range(table_blocks):
        blocks[i] = listing[i * B:(i + 1) * B]
    head = bytearray(B * 0xB)
    head[:4] = magic
    struct.pack_into(">II", head, 0x340, len(head) - 0x2F2, content)
    struct.pack_into(">I", head, 0x360, title)
    head[0x379:0x379 + 0x24] = bytes([0x24, 0, 1]) + struct.pack("<H", table_blocks) + bytes(3) + bytes(20) + struct.pack(
        ">II", len(blocks), 0)
    head[0x411:0x411 + 2 * len(label)] = label.encode("utf-16-be")

    def tables(items):
        out = []
        for i in range(0, len(items), 170):
            part = items[i:i + 170]
            out.append(b"".join(hashlib.sha1(b).digest() + b"\x80" + (min(i + j + 1, 0xFFFFFF)).to_bytes(3, "big")
                                for j, b in enumerate(part)).ljust(B, b"\0"))
        return out
    level0 = tables(blocks)
    level1 = tables(level0) if len(level0) > 1 else []
    level2 = tables(level1) if len(level1) > 1 else []
    head[0x381:0x395] = hashlib.sha1((level2 or level1 or level0)[0]).digest()
    out = [bytes(head)]
    for g, table in enumerate(level0):
        if g == 1:
            out.append(level1[0])
        elif g and g % 170 == 0:
            if g == 170:
                out.append(level2[0])
            out.append(level1[g // 170])
        out += [table] + blocks[g * 170:(g + 1) * 170]
    return b"".join(out)


class App:
    """A made-up app folder, asked the way GameFolder.java asks."""

    def __init__(self, tmp, name):
        self.folder, self.tmp = os.path.join(tmp, name), tmp
        os.makedirs(self.folder)

    def __call__(self, command, files):
        given = []
        for name, data in files.items():
            path = os.path.join(self.tmp, "in_" + name)
            with open(path, "wb") as f:
                f.write(data)
            given.append({"name": name, "fd": os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0)), "size": len(data)})
        try:
            return phone_game.run(self.folder, command, json.dumps({"files": given}))
        except G.PackageError as e:
            return {"failed": str(e)}

    def path(self, *parts):
        return os.path.join(self.folder, *parts)

    def read(self, *parts):
        try:
            with open(self.path(*parts), "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def names(self):
        return sorted(os.path.relpath(os.path.join(d, n), self.folder).replace(os.sep, "/") for d, _, f in os.walk(self.folder) for n in f)


def said(answer):
    return " | ".join([answer.get("text") or answer.get("failed") or ""] + answer.get("lines", []))


def made_up(tmp):
    big = bytes(range(256)) * 16 * 700   # (700 blocks: more than one hash table)
    program, patch = b"XEX2" + os.urandom(9000), b"XEXP" + os.urandom(500)
    G.PROGRAM = {G.GAME: ("default.xex", hashlib.sha256(program).hexdigest()),
                 G.UPDATE: ("default.xexp", hashlib.sha256(patch).hexdigest())}
    game = {"default.xex": program, "Data/Big.bin": big, "Data/text/a.txt": b"old", "ArcadeInfo.xml": b"game's"}
    update = {"default.xexp": patch, "data/TEXT/A.txt": b"new", "data/player_dll/x.dllp": b"p", "ArcadeInfo.xml": b"update's"}
    julius = {"000info/package11.dat": b"11", "data/player/dllJulius.dll": b"dll" * 3000}
    g, u, d = package(game, 0xD0000), package(update, 0xB0000), package(julius, 2, label="Julius pack")
    name = "6B3288174B104C3F6DAB3745EFD926FAE1633C9158"
    all3 = {"some name": g, "TU": u, name: d}

    app = App(tmp, "app")
    a = app("game_look", {})
    check(not a["ready"] and a["missing"] and "no Xbox 360 packages" in a["text"], "an empty folder: " + said(a))
    a = app("game_look", {"some name": g})
    check(not a["ready"] and a["missing"] and "Title update 2: MISSING" in said(a), "without the title update: " + said(a))
    a = app("game_look", {"TU": u, name: d})
    check(not a["ready"] and "Game: MISSING" in said(a), "without the game")
    a = app("game_look", all3)
    check(a["ready"] and "DLC: Julius" in said(a), "all there: " + said(a))
    check(app.names() == [], "looking writes nothing")

    wrong = bytearray(g)
    wrong[wrong.index(big[:B]) + 300 * B] ^= 1   # (in a file the title update doesn't replace)
    other = {"cut": g[:-B], "notes.txt": b"hello", "x.zip": b"PK\x03\x04" + bytes(B), "con": package(julius, 2, magic=b"CON ", title=0x4D5307E6,
             label="Another"), "save": package(julius, 1), "oldgame": package(dict(game, **{"default.xex": b"XEX2 other"}), 0xD0000),
             "oldtu": package(dict(update, **{"default.xexp": b"other"}), 0xB0000), "nodat": package({"a": b"1"}, 2), "tiny": b"LIVE"}
    a = app("game_look", other)
    text = said(a)
    for words in ("cut is cut short", "x.zip is a zip archive", "con belongs to another game (Another)", "save is neither the game",
                  "oldgame is another version of the game", "oldtu is another title update", "nodat is a DLC package without", "tiny is cut short"):
        check(words in text, "said: " + words)
    check("notes.txt" not in text and not a["ready"], "a file of another kind is not mentioned")

    a = app("game_build", {"some name": bytes(wrong), "TU": u})
    check("some name is damaged" in a.get("failed", ""), "damage inside is found while it unpacks: " + said(a))
    check(app.read("assets", "default.xex") is None, "nothing of a damaged game is put in place")
    stops = [0]
    real, dlc_step = G.Build.run, G.Build._dlc

    def stop_after(self):
        self.stop = lambda: stops.__setitem__(0, stops[0] + 1) or stops[0] > 2
        return real(self)
    G.Build.run = stop_after
    a = app("game_build", all3)
    G.Build.run = real
    left = app.names()
    check(a.get("stopped") and left and all(n.startswith(".build/") for n in left), "stopped: " + said(a))
    before = {n: os.stat(app.path(n)).st_mtime_ns for n in left}
    time.sleep(0.05)
    written = []
    replace = os.replace
    os.replace = lambda a, b: (written.append(os.path.relpath(b, app.folder).replace(os.sep, "/")), replace(a, b))[1]
    a = app("game_build", all3)
    os.replace = replace
    check("in place with 1 DLC package" in said(a), "goes on: " + said(a))
    check(before and not set(before) & set(written), "what was unpacked before is not written again")
    check(app.read("assets", "default.xex") == program and app.read("assets", "default.xexp") == patch
          and app.read("assets", "Data", "Big.bin") == big, "the game's files are right")
    names = app.names()
    check(app.read("assets", "Data", "text", "a.txt") == b"new" and "assets/Data/player_dll/x.dllp" in names
          and not any(n.startswith("assets/data/") for n in names), "the update's files, in the game's spelling of the folders")
    check(app.read("assets", "ArcadeInfo.xml") == b"game's", "ArcadeInfo.xml stays the game's")
    folder = ("OpenHoD", "0000000000000000", "58410A7A")
    check(app.read(*folder, "00000002", name, "data", "player", "dllJulius.dll") == b"dll" * 3000, "the DLC is installed")
    head = app.read(*folder, "Headers", "00000002", name + ".header") or b""
    check(len(head) == 332 and head[0x108:0x132] == name.encode() and "Julius pack".encode("utf-16-be") in head, "with its header")
    check(not [n for n in names if n.startswith(".")], "nothing is left over")
    a = app("game_look", all3)
    check(not a["ready"] and not a["missing"] and "in place already" in a["text"], "looked at again: " + said(a))
    os.makedirs(app.path("modloader"))
    open(app.path("modloader", "start.json"), "w").close()
    yoko = package({"000info/package14.dat": b"14", "a.dll": b"x"}, 2)
    more = {"yoko.bin": yoko, "copy of yoko": yoko, "copy of julius": d}
    a = app("game_look", more)
    check(a["ready"] and a["text"] == "New: Yoko.", "new DLC alone, some of it twice: " + said(a))
    a = app("game_build", more)
    check("1 DLC package" in said(a) and app.read("assets", "default.xex") == program, "new DLC is added: " + said(a))
    check(os.path.exists(app.path("modloader", "changed")), "the mods are prepared again before the next start")

    bad = bytearray(d)
    bad[bad.index(b"dlldll") + 10] ^= 1
    part = App(tmp, "part")
    a = part("game_build", {"some name": g, "TU": u, "bad": bytes(bad), "yoko.bin": yoko})
    check("with 1 DLC package. bad is damaged" in said(a), "a damaged DLC package doesn't hold up the rest: " + said(a))
    a = part("game_look", all3)
    check(a["text"] == "New: Julius.", "and only the DLC is still to do then: " + said(a))
    os.remove(part.path("assets", G.STATE))   # (as after a game that came in as a zip)
    a = part("game_look", {"TU": u, name: d})
    b = part("game_build", {"TU": u, name: d})
    check(a["text"] == "New: Julius." and "1 DLC package" in said(b), "DLC alone for a game that came another way: " + said(b))
    late = App(tmp, "late")
    G.Build._dlc = lambda self, *one: (_ for _ in ()).throw(G.Stopped())
    a = late("game_build", all3)
    G.Build._dlc = dlc_step
    check(a.get("stopped") and late.read("assets", "default.xex") == program, "stopped after the game is in place")
    a = late("game_look", all3)
    check(a["ready"] and a["text"] == "New: Julius.", "the game isn't unpacked again then: " + said(a))

    small = App(tmp, "small")
    usage = G.shutil.disk_usage
    G.shutil.disk_usage = lambda folder: usage(folder)._replace(free=100 << 20)
    a = small("game_look", all3)
    b = small("game_build", all3)
    G.shutil.disk_usage = usage
    check(not a["ready"] and "Not enough space" in said(a), "too little space, said before: " + said(a))
    check("isn't enough space" in b.get("failed", "") and small.names() == [], "and nothing is written then")
    large = package({"000info/package12.dat": b"12", "far.bin": big}, 2, pad=170 * 171)
    a = App(tmp, "large")("game_look", {"large": large})
    check("DLC: Maria" in said(a), "a package with three levels of hash tables")
    again = App(tmp, "large2")
    again.folder = app.folder
    a = again("game_build", {"large": large})
    check("1 DLC package" in said(a), "is unpacked: " + said(a))


def real(folder, unpack, assets):
    files = [os.path.join(d, n) for d, _, names in os.walk(folder) for n in sorted(names)]
    opened = [(p, open(p, "rb"), os.path.getsize(p)) for p in files]
    t = time.time()
    looks = [G.look(f, size, os.path.basename(p)) for p, f, size in opened]
    found = G.sort_out(looks)
    print("      looked at %d files in %.2f s\n      %s" % (len(files), time.time() - t, "\n      ".join(found["text"])))
    check(found["ready"], "the player's own packages are known")
    names = [(one["name"], G.Build._name(dict(one, name="dlc %s (1)" % one["number"]))) for one in looks if one and one["kind"] == G.DLC]
    check(names and all(a.upper() == b for a, b in names), "%d DLC packages get their official names back when their files are renamed: %s" % (
        len(names), [n for n in names if n[0].upper() != n[1]]))
    if unpack:
        with tempfile.TemporaryDirectory(prefix="gamepackages_") as app:
            t = time.time()
            print("      " + G.Build(app, [(looks[i],) + opened[i][1:] for i in found["take"]]).run() + " %.1f s" % (time.time() - t))
            if assets:
                same(os.path.join(app, "assets"), assets)
    for _, f, _ in opened:
        f.close()


def same(ours, theirs):
    def files(top):
        out = {}
        for d, dirs, names in os.walk(top):
            if d == top and "dlc" in dirs:
                dirs.remove("dlc")
            for n in (n for n in names if not n.startswith(".")):   # (each build's own note)
                with open(os.path.join(d, n), "rb") as f:
                    out[os.path.relpath(os.path.join(d, n), top)] = hashlib.sha256(f.read()).digest()
        return out
    a, b = files(ours), files(theirs)
    differ = sorted(n for n in set(a) | set(b) if a.get(n) != b.get(n))
    check(a and not differ, "%d files are the same as the PC's build made%s" % (len(a), ", but for %s" % differ[:5] if differ else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--real")
    ap.add_argument("--unpack", action="store_true")
    ap.add_argument("--assets")
    a = ap.parse_args()
    if a.real:
        real(a.real, a.unpack, a.assets)
    with tempfile.TemporaryDirectory(prefix="gamepackages_") as tmp:
        made_up(tmp)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
