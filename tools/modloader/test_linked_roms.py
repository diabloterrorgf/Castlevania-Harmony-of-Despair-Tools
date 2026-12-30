"""Chapters with enemies or tiles from the player's own ROM use the copies linked in Settings > Your games (hodlib/scratch/ownrom.py take_linked,
modloader.py chapter_rom and _need_roms). Made-up ROMs in a temporary folder with a list of its own (HOD_TEST_GAME_LIBRARY).

  .venv/Scripts/python.exe -I tools/modloader/test_linked_roms.py
"""
import hashlib
import os
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
TOP = tempfile.mkdtemp(prefix="linkedroms_")
os.environ["HOD_TEST_GAME_LIBRARY"] = os.path.join(TOP, "your_games")
os.environ["HOD_LOADER_DATA"] = os.path.join(TOP, "loader_data")
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, gamelibrary as G, romtiles  # noqa: E402
from hodlib.scratch import ownkind, ownrom as O  # noqa: E402
from hodlib.test_gamelibrary import gba, nds, put  # noqa: E402
from modloader import modloader as ML  # noqa: E402

FAILS = []
COTM, OOE = "Castlevania: Circle of the Moon (USA)", "Castlevania: Order of Ecclesia (USA)"
BODY = b"the body of a skeleton" * 9


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or detail == "" else "  -> %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def own(name, rom, at=0x400, size=64):
    """An enemy's own section that takes these bytes: of a GBA ROM known by its whole sha256, or a DS one known by a file in it."""
    ds = rom[0xAC:0xB0] != b"AAME"
    label, code, kind = (OOE, "YR9E", "nds-rom") if ds else (COTM, "AAME", "gba-rom")
    return {"name": name, "rom": {"game": code, "sources": {}, "resources": {
        "sources": [{"id": "rom", "label": label + " ROM", "kind": kind, "accept": [dict({"id": "usa", "label": label, "game_code": code},
                     **({"files": {"ftc/arm9.bin": hashlib.sha256(ARM9).hexdigest()}} if ds else {"sha256": hashlib.sha256(rom).hexdigest()}))]}],
        "files": [{"name": "raw/rom/rom.bin", "from": "rom", "get": {"offset": at, "size": size}, "sha256": hashlib.sha256(rom[at:at + size]).hexdigest()}]}}}


CIRCLE, ECCLESIA = gba("AAME", BODY), nds("YR9E", BODY)
with open(put(os.path.join(TOP, "arm9.nds"), ECCLESIA), "rb") as _f:
    from hodlib import dumps
    _d = dumps.open_dump(_f.name, "nds-rom")
    ARM9 = _d.read_file("ftc/arm9.bin")
    _d.close()


class Case:
    """Chapters on the list, each {title: [own sections]}, a list of links and a store of its own."""
    n = 0

    def __init__(self, **chapters):
        Case.n += 1
        self.top = os.path.join(TOP, "case%d" % Case.n)
        O.DATA_DIR = os.path.join(self.top, "data")
        G._SEEN.clear()
        O._REFUSED.clear()
        self.lib, self.asked, self.pick = G.of(O.DATA_DIR), [], None
        O.pack_needs = lambda p: [{"enemy": o["name"], "title": "Enemy " + o["name"][-1], "label": O.label_of(o["rom"]),
                                   "kind": o["rom"]["resources"]["sources"][0]["kind"], "own": o} for o in chapters[p]]
        ML.find_mod = lambda i: {"id": i, "path": i}

        def browse(kind, initial=""):
            self.asked.append(kind)
            return self.pick or ""
        ML.browse = browse

    def file(self, name, data):
        return put(os.path.join(self.top, "games", name), data)

    def install(self, chapter):
        """What Install, a mod list and the host's level all go through (install(), apply_plan()). -> "" or why not."""
        try:
            ML._need_roms({"needs_rom": True}, chapter, chapter)
            return ""
        except ML.chapterpack.PackError as e:
            return str(e)

    def card(self, chapter):
        G._SEEN.clear()
        return [(s["ready"], s.get("linked", ""), s.get("why", "")) for s in O.pack_status(chapter)]


BROWSE = ML.browse


def linked_is_used():
    c = Case(both=[own("DLL_AAAAA", CIRCLE), own("DLL_BBBBB", CIRCLE, 0x410, 32), own("DLL_CCCCC", ECCLESIA)], later=[own("DLL_DDDDD", CIRCLE, 0x420, 16)])
    check(c.card("both") == [(False, "", "")] * 3 and "Choose your copy" in c.install("both"), "nothing linked: it asks, as before")
    c.lib.link(c.file("circle.gba", CIRCLE))
    c.lib.link(c.file("ecclesia.nds", ECCLESIA))
    c.lib._change(lambda v: [g.update(exact=None) for f in v["files"] for g in f["games"]])      # (made-up ROMs: no release table knows them)
    check(c.card("both") == [(False, "circle.gba", ""), (False, "circle.gba", ""), (False, "ecclesia.nds", "")], "the card says which linked files", c.card("both"))
    said = []

    class Told(dict):
        def update(self, *a, **k):
            said.append(k["text"])
            dict.update(self, *a, **k)
    O.NOW = Told()
    check(c.install("both") == "" and not c.asked and all(x[0] for x in c.card("both")), "Install takes them by itself, from both games", c.install("both"))
    check(any(OOE in t and "3 of 3" in t for t in said) and not O.NOW, "and says how far it is, then nothing any more", said)
    check(O.reader(own("DLL_BBBBB", CIRCLE, 0x410, 32)).read_file("@0x410:32") == CIRCLE[0x410:0x430], "the enemy reads its part of the ROM")
    check(c.install("later") == "" and not c.asked, "a second chapter with other enemies of the game asks for nothing")


def chosen_is_linked():
    c = Case(first=[own("DLL_AAAAA", CIRCLE)], second=[own("DLL_BBBBB", CIRCLE, 0x410, 32)], two=[own("DLL_CCCCC", CIRCLE), own("DLL_DDDDD", ECCLESIA)])
    c.pick = c.file("mine.gba", CIRCLE)
    real, G._gba_exact = G._gba_exact, lambda *a: None
    try:
        check(ML.chapter_rom("first") == {"ok": True, "ready": True} and c.asked == ["rom:gba-rom"], "a copy chosen on a card")
        check(c.lib.path_for("AAME") == os.path.abspath(c.pick), "is linked in Your games")
        check(c.card("second") == [(False, "mine.gba", "")] and c.install("second") == "" and len(c.asked) == 1, "and serves the next chapter of that game")
        check(ML.chapter_rom("second") == {"ok": True, "ready": True} and len(c.asked) == 1, "one that has everything opens no dialog")
        c.pick = ""
        check(ML.chapter_rom("two").get("cancelled") and c.asked[-1] == "rom:nds-rom", "with one of two games linked it asks for the other")
        c.pick = c.file("ecclesia.nds", ECCLESIA)
        check(ML.chapter_rom("two")["ready"] and c.install("two") == "", "then Install goes on with both")
        d = Case(two=[own("DLL_CCCCC", CIRCLE), own("DLL_DDDDD", ECCLESIA)])
        d.pick = d.file("mine.gba", CIRCLE)
        check(ML.chapter_rom("two") == {"ok": True, "ready": False, "next": OOE + " ROM"}, "neither linked: after the first it names the second")
        e = Case(one=[own("DLL_AAAAA", CIRCLE)])
        e.pick = e.file("wrong.gba", gba("AAMP", BODY))
        try:
            ML.chapter_rom("one")
            check(False, "a wrong file is refused")
        except ML.chapterpack.PackError as ex:
            check(COTM in str(ex) and not e.lib.files(), "a wrong file is refused in words and not linked", str(ex))
        f = Case(one=[own("DLL_AAAAA", CIRCLE)])
        f.pick = f.file("Advance/game.exe", b"MZ")
        try:
            ML.chapter_rom("one")
            check(False, "a Steam collection chosen on a card is refused")
        except ML.chapterpack.PackError as ex:
            check("a Steam collection doesn't do for enemies" in str(ex) and not f.lib.files(), "a Steam collection chosen on a card is refused in words", str(ex))
    finally:
        G._gba_exact = real
    from hodlib import dialogs
    shown, keep = [], dialogs.open_file
    dialogs.open_file = lambda title, types, initial="": shown.append(types[0]) or ""
    try:
        for kind in ("rom:gba-rom", "rom:nds-rom", "dump:gba-rom", "rom:dxlib-game"):
            BROWSE(kind)
    finally:
        dialogs.open_file = keep
    check(shown[0] == ("GBA ROMs (or a .zip of one)", "*.gba;*.zip") and shown[1] == ("NDS ROMs (or a .zip of one)", "*.nds;*.zip"), "its dialog offers ROMs only", shown)
    check("*.exe" in shown[2][1] and "collection" in shown[2][0], "a game mod's still offers a collection too", shown[2])
    check(shown[3][1] == "*.exe", "an enemy from a PC game is asked for with that game's program", shown[3])


def linked_that_wont_do():
    c = Case(one=[own("DLL_AAAAA", CIRCLE)], ds=[own("DLL_BBBBB", ECCLESIA)])
    p = c.file("mine.gba", CIRCLE)
    c.lib.link(p)
    c.lib._change(lambda v: v["files"][0]["games"][0].update(exact=None))
    os.replace(p, p + ".moved")
    (ready, linked, why), said = c.card("one")[0], c.install("one")
    check(not ready and not linked and "mine.gba isn't where it was" in why and why in said and "Choose your copy" in said, "gone: said on the card and by Install", said)
    os.replace(p + ".moved", p)
    check(c.card("one")[0][1] == "mine.gba" and c.install("one") == "", "back again: used again")
    c = Case(one=[own("DLL_AAAAA", CIRCLE)], ds=[own("DLL_BBBBB", ECCLESIA)])
    c.lib.link(c.file("hack.gba", CIRCLE[:-1] + b"?"))
    check("changed, translated or damaged" in c.card("one")[0][2] and "hack.gba" in c.install("one"), "a changed GBA ROM: known before Install", c.card("one"))
    c.lib.link(c.file("hack.nds", nds("YR9E", b"?" + BODY[1:])))
    check(c.card("ds")[0][1] == "hack.nds", "a changed DS ROM is only known once it is read")
    said = c.install("ds")
    check("hack.nds isn't the game as it was sold" in said and c.card("ds")[0][1:] == ("", c.card("ds")[0][2]) and c.card("ds")[0][2], "then it is said, and the card has its button", said)
    c.lib.link(c.file("good.nds", ECCLESIA), how="found")
    check(c.card("ds")[0][1] == "good.nds" and c.install("ds") == "", "another linked copy that does is used instead")
    c = Case(one=[own("DLL_AAAAA", CIRCLE)])
    c.lib.link(c.file("europe.gba", gba("AAMP", BODY)))
    check("europe.gba is another edition (Europe)" in c.card("one")[0][2] and "another edition" in c.install("one"), "the wrong edition", c.card("one"))
    c = Case(one=[own("DLL_AAAAA", CIRCLE)])
    exe = c.file("Advance/game.exe", b"MZ")
    c.lib.link(exe, "gba-rom", got={"kind": "gba-rom", "label": "a collection", "games": [{"code": "AAME", "label": COTM, "exact": True}]})
    check("Steam collection doesn't do for enemies" in c.card("one")[0][2] and "Choose your copy" in c.install("one"), "a linked collection: asked for the ROM file", c.card("one"))
    c = Case(one=[own("DLL_AAAAA", CIRCLE)])
    c.lib.link(c.file("mine.gba", CIRCLE))
    c.lib._change(lambda v: v["files"][0]["games"][0].update(exact=None))
    real = O.take

    def full(*a):
        raise OSError(28, "No space left on device")
    O.take = full
    try:
        said = c.install("one")
    finally:
        O.take = real
    check("couldn't be read or stored" in said and not c.card("one")[0][1], "a full disk: said, no dead end", said)
    check(c.install("one") == "", "pressed again with room: it goes in")


def other_ways_in():
    c = Case()
    o = own("DLL_AAAAA", CIRCLE)
    try:
        ownkind.need_rom_here(o, "Skeleton")
        check(False, "a build without a ROM is refused")
    except ce.CustomEnemyError as e:
        check("Settings, Your games" in str(e), "a build in the Level Editor without one: it says where to link it", str(e))
    c.lib.link(c.file("mine.gba", CIRCLE))
    c.lib._change(lambda v: v["files"][0]["games"][0].update(exact=None))
    ownkind.need_rom_here(o, "Skeleton")
    check(O.ready(o), "with one linked it is taken (Play, Install and Export of an imported level)")
    b = own("DLL_BBBBB", CIRCLE, 0x410, 32)
    check(O.reader(b).read_file("@0x410:32") == CIRCLE[0x410:0x430], "a picture in the editor too")
    O.KEPT = os.path.join(c.top, "kept")
    try:
        d = own("DLL_CCCCC", CIRCLE)
        O.pack_needs = lambda p: [{"enemy": d["name"], "title": "Skeleton", "label": O.label_of(d["rom"]), "kind": "gba-rom", "own": d}]
        said = c.install("x")
        check("Choose your copy" in said and O.pack_status("x")[0]["linked"] == "" and not O.ready(d), "Android: only its own kept copy counts, no list is read")
    finally:
        O.KEPT = None


def tiles():
    """Levels with ROM tiles: they used the linked copy before; this keeps it so."""
    c = Case()
    romtiles.SOURCES = os.path.join(c.top, "tiles", "rom_sources.json")
    code = next(k for k, g in romtiles.GAMES.items() if g["kind"] == "gba-rom")
    check(not romtiles.have(code), "ROM tiles: nothing linked, nothing here")
    lib, p = G.of(os.path.dirname(romtiles.SOURCES)), c.file("tiles.gba", gba(code, BODY))
    lib.link(p)
    G._SEEN.clear()
    check(romtiles.have(code) and romtiles.sources()[code] == os.path.abspath(p), "a linked ROM is there for a level's tiles, with no question")
    check(next(g for g in romtiles.status() if g["game"] == code)["have"], "the card shows it")
    os.remove(p)
    G._SEEN.clear()
    try:
        romtiles.game(code)
        check(False, "a tiles ROM that is gone is refused")
    except romtiles.RomTilesError as e:
        check(not romtiles.have(code) and "isn't there any more" in str(e) and "Your games" in str(e), "gone: said, with where to link it again", str(e))


def main():
    real = O.pack_needs
    for f in (linked_is_used, chosen_is_linked, linked_that_wont_do, other_ways_in, tiles):
        print("--", f.__name__)
        f()
    O.pack_needs = real
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    code = main()
    shutil.rmtree(TOP, ignore_errors=True)
    sys.exit(code)
