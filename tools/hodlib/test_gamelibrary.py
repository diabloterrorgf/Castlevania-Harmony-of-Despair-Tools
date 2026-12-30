"""Test of Your games (hodlib/gamelibrary.py): recognising a file, the list, the four lists before it, searching a folder, and the places
that use it. Made-up files in a temporary folder; the player's own games are only read, and skipped where they are not there.

  .venv/Scripts/python.exe -I tools/hodlib/test_gamelibrary.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import zipfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import artbrowse, gamelibrary as G, musicpack, romtiles  # noqa: E402
from hodlib.scratch import ownrom  # noqa: E402

FAILS = []
OWN = os.path.dirname(TOOLS)   # (the player's own files, as run_all_tests.py brings them into a worktree)


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok or detail == "" else "  -> %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def refused(fn, word, what):
    try:
        got = fn()
    except G.LibraryError as e:
        check(word in str(e), what, str(e))
    else:
        check(False, what, got)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def gba(code, fill=b""):
    b = bytearray(0x400)
    b[0xA0:0xAC], b[0xAC:0xB0], b[0xB2] = b"MADE UP GAME", code.encode(), 0x96
    return bytes(b) + fill


def nds(code, fill=b""):
    b = bytearray(0x400)
    b[0:12], b[12:16] = b"MADE UP GAME", code.encode()
    struct.pack_into("<IIII", b, 0x40, 0x200, 9, 0x300, 0)
    struct.pack_into("<IHH", b, 0x200, 8, 0, 1)
    return bytes(b) + fill


def disc(volume, boot):
    def rec(name, lba, size, is_dir):
        n = 33 + len(name) + (1 - len(name) % 2)
        r = bytearray(n)
        r[0], r[25], r[32] = n, 2 if is_dir else 0, len(name)
        struct.pack_into("<I", r, 2, lba)
        struct.pack_into("<I", r, 10, size)
        r[33:33 + len(name)] = name
        return bytes(r)
    b = bytearray(2048 * 20)
    pvd = bytearray(2048)
    pvd[0:7] = b"\x01CD001\x01"
    pvd[40:72] = volume.encode().ljust(32)
    root = rec(b"\0", 17, 2048, True)
    pvd[156:156 + len(root)] = root
    b[16 * 2048:17 * 2048] = pvd
    d = rec(b"\0", 17, 2048, True) + rec(b"\1", 17, 2048, True) + rec(boot.encode() + b";1", 18, 10, False)
    b[17 * 2048:17 * 2048 + len(d)] = d
    return bytes(b)


def zipped(path, **members):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, d in members.items():
            z.writestr(n.replace("__", "."), d)
    return path


def tables():
    check(not [c for c in G._table() if not G.family_of(c)], "every game a reader's table names has a row in Your games")
    exe, inti = G._pc_codes()
    pc = {c for c, g in G._table().items() if g["kind"] in G.dumps.FOLDER_KINDS}
    check(pc == {c for d in exe.values() for c in d.values()} | set(inti.values()), "every PC game is told by its program (R1)")
    check("Level tiles" in G.uses_of("ACVE") and "Level tiles" not in G.uses_of("ACVJ") and "Characters" in G.uses_of("ACVJ"), "what a file is used for goes by its version")
    check(G.uses_of("AAMP") == ["Art and sounds"] and not G.uses_of("AAMJ"), "a European Circle of the Moon does for art, a Japanese one for nothing")


def recognise(top):
    def code(p, **kw):
        r = G.identify(p, **kw)
        return r["kind"], [(g["code"], g["exact"]) for g in r["games"]]
    d = os.path.join(top, "files")
    check(code(put(d + "/a.gba", gba("AAME"))) == ("gba-rom", [("AAME", False)]), "a GBA ROM: its game, and that it is not the original file")
    check(code(put(d + "/b.nds", nds("ACVE"))) == ("nds-rom", [("ACVE", None)]), "a DS ROM")
    check(code(zipped(d + "/c.zip", b__nds=nds("YR9K"), readme__txt=b"x")) == ("nds-rom", [("YR9K", None)]), "a DS ROM in a zip")
    check(code(put(d + "/d.iso", disc("DRACULA_X", "SLPM_860.23"))) == ("ps1-disc", [("SLPM_86023", None)]), "a disc by its boot file, whatever its name")
    check(code(put(d + "/e.iso", disc("SLUS_00067", "SLUS_000.67"))) == ("ps1-disc", [("SLUS_00067", None)]), "the USA disc")
    check(code(put(d + "/f.gba", gba("ZZZE"))) == ("gba-rom", []), "a game no table knows is still a file a reader opens (R2)")
    z = zipped(d + "/g.zip", disc__iso=disc("SLUS_00067", "SLUS_000.67"))
    check([g["code"] for g in G._zipped_disc(z)["games"]] == ["SLUS_00067"], "a disc in a zip: told from its first sectors")
    refused(lambda: G.identify(put(d + "/h.7z", b"7z\xbc\xaf\x27\x1c")), "unpack it first", "a .7z: said plainly")
    refused(lambda: G.identify(put(d + "/i.gba", b"\0" * 4096)), "GBA", "a damaged file: the reader's own reason")
    refused(lambda: G.identify(put(d + "/setup.exe", b"MZ" + b"\0" * 99)), "PC game", "any other program")
    refused(lambda: G.identify(d + "/none.gba"), "no file", "a file that isn't there")
    os.makedirs(d + "/rks/data")
    check(code(put(d + "/rks/rks.exe", b"MZ")) == ("dxlib-game", [("RKS-STEAM", None)]), "a PC game by its program (R1)")


def the_list(top):
    d, L = os.path.join(top, "list"), G.of(os.path.join(top, "data"))
    a, b = put(d + "/one.nds", nds("ACVE")), put(d + "/two.nds", nds("ACVE", b"x"))
    L.link(a)
    L.link(b)
    check(L.path_for("ACVE") == os.path.abspath(b), "the file chosen last is the one used")
    L.link(a)
    check(L.path_for("ACVE") == os.path.abspath(a) and len(L.files()) == 2, "chosen again: that one, and no second entry")
    g1, g2 = put(d + "/orig.gba", gba("A2CE")), put(d + "/hack.gba", gba("A2CE", b"h"))
    L.link(g1)
    L.link(g2)
    L._change(lambda v: v["files"][-2]["games"][0].update(exact=True))
    check(L.path_for("A2CE") == os.path.abspath(g2), "a changed copy the player chose last is used, also with the original linked")
    L.link(put(d + "/three.nds", nds("ACVE", b"yy")), how="found")
    check(L.path_for("ACVE") == os.path.abspath(a), "a found file never replaces a chosen one")
    os.replace(a, d + "/gone.nds")
    os.remove(b)
    check(L.path_for("ACVE") == os.path.abspath(d + "/three.nds"), "a moved file: another copy is used")
    os.remove(d + "/three.nds")
    row = next(g for x in L.view()["groups"] for g in x["games"] if g["id"] == "dos")
    check(L.path_for("ACVE") == "" and L.gone_for("ACVE") and row["state"] == "moved" and all(f["missing"] for f in row["files"]), "all gone: said, with where they were", row)
    put(a, nds("YR9J"))   # (another game under the old name)
    check(L.path_for("ACVE") == "", "a changed file is looked at again before it is used")
    L.link(put(d + "/pack.gba", gba("BXKE")))
    check(L.path_for("BXKE-ACH") == L.path_for("BXKE-A2C") != "", "a Double Pack is both its games")
    h = L.link(put(d + "/held.nds", nds("YR9J")))
    put(d + "/held.nds", nds("YR9J", b"new"))
    real, asked = G.identify, []

    def held(*a, **k):
        asked.append(1)
        raise ValueError("held by another program")
    G.identify = held
    try:
        got = [next(e for e in L.files() if e["id"] == h["id"])["games"] for _ in range(3)]
        check(len(asked) == 1 and all(g and g[0]["code"] == "YR9J" for g in got), "a file that can't be opened just now keeps what it was, and is tried once", (len(asked), got))
        put(d + "/pack.gba", gba("BXKE", b"new"))
        L.files(look=False)
        for t in [t for t in threading.enumerate() if t.daemon and t is not threading.current_thread()]:
            t.join(5)
        check(len(asked) == 2, "a page's state looks at nothing itself: that goes on in the background", len(asked))
    finally:
        G.identify = real
    G._FAILED.clear()
    check(next(e for e in L.files() if e["id"] == h["id"])["size"] == os.path.getsize(d + "/held.nds"), "the next run of the tools looks again")
    x = L.link(put(d + "/jp.gba", gba("AAMJ")))
    row = next(g for y in L.view()["groups"] for g in y["games"] if g["id"] == "cotm")
    check(row["state"] == "version" and row["reads"] == ["USA", "Europe"], "a version nothing uses: said, with those that work", row)
    row = next(g for y in L.view([("My mod", ["AAMJ"])])["groups"] for g in y["games"] if g["id"] == "cotm")
    check(row["state"] == "linked" and row["mods"] == ["My mod"], "a mod that takes it makes it one that is used", row)
    L.unlink(x["id"])
    check(x["id"] not in [e["id"] for e in L.files()] and os.path.isfile(d + "/jp.gba"), "Remove forgets the link, never the file")
    refused(lambda: L.unlink("nope"), "not in the list", "an unknown link")
    check(L.link_quietly(d + "/none.gba") is None, "a file that can't be linked never fails the place that took it")
    src = {"kind": "ps1-disc", "accept": [{"id": "j", "volume_id": "DRACULA_X", "files": {"SLPM_860.23": "0" * 64}}]}
    L.link(put(d + "/j.iso", disc("DRACULA_X", "SLPM_860.23")))
    check(L.match(src) == [os.path.abspath(d + "/j.iso")], "a mod's source finds the linked disc by its boot file")
    check(L.match(dict(src, accept=[{"id": "u", "volume_id": "SLUS_00067", "files": {}}])) == [], "but not another version of it")
    check(L.notice_due(), "the notice is due")
    L.notice_shown()
    check(not G.of(L.folder).notice_due(), "shown once: kept")
    many = [put(d + "/m%d.nds" % i, nds("YR9E", b"%d" % i)) for i in range(12)]
    ts = [threading.Thread(target=lambda p=p: G.of(L.folder).link(p)) for p in many]
    [t.start() for t in ts]
    [t.join() for t in ts]
    check(set(map(os.path.abspath, many)) <= {e["path"] for e in L.files()}, "many at once: none is lost")
    with open(L.path, "w") as f:
        f.write("{ broken")
    put(os.path.join(L.folder, "rom_sources.json"), json.dumps({"ACVE": many[0]}).encode())
    v = L.view()
    check(v["damaged"] and os.path.isfile(os.path.join(L.folder, v["damaged"])) and not L.files() and not L.notice_due(),
          "a damaged list is kept beside, said, and nothing removed comes back", v["damaged"])


def before(top):
    data, d = os.path.join(top, "old"), os.path.join(top, "oldfiles")
    dos, odd = put(d + "/dos.nds", nds("ACVE")), put(d + "/odd.gba", gba("ZZZE"))
    put(data + "/rom_sources.json", json.dumps({"ACVE": dos, "A2CE": d + "/moved.gba"}).encode())
    put(data + "/music_roms.json", json.dumps({"YR9E": put(d + "/ooe.nds", nds("YR9E"))}).encode())
    put(data + "/roms.json", b"not json")
    put(data + "/art_browser.json", json.dumps({"format": "hod-art-browser", "sources": [
        {"id": "x", "kind": "gba-rom", "path": odd, "label": "an odd one"}, {"id": "y", "kind": "nds-rom", "path": dos, "label": "DoS"}]}).encode())
    L = G.of(data)
    check({os.path.basename(e["path"]) for e in L.files()} == {"dos.nds", "odd.gba", "ooe.nds", "moved.gba"} and len(L.files()) == 4, "the four lists kept before are read in once, each file once")
    check(all(e["games"] is not None for e in L._read()["files"] if e["path"].endswith(("dos.nds", "ooe.nds"))), "what they were is known: no look needed")
    check(L.gone_for("A2CE").endswith("moved.gba"), "a file that had gone already is said to be gone")
    check(L.notice_due(), "who had a list before sees the notice, too")
    check(os.path.isfile(data + "/rom_sources.json"), "the old lists stay as they are")
    check([o["file"] for o in L.view()["other"]] == ["odd.gba"], "a game no table knows is kept, under Other files (R2)")
    artbrowse.configure(data)
    ids = {s["id"]: s for s in artbrowse.list_sources()}
    check(artbrowse._source_id("gba-rom", odd) in ids if hasattr(artbrowse, "_source_id") else G.file_id("gba-rom", odd) in ids, "Art & Sounds still has it, by the same id")


def short_name(top):
    """The compiled program names the tools' own folder with Windows' short names: the Music Maker's old list is still read."""
    data = os.path.join(top, "a long folder name", "loader_data")
    os.makedirs(data)
    if os.name != "nt":
        return print("(Windows only: skipped)")
    import ctypes
    buf = ctypes.create_unicode_buffer(1024)
    ctypes.windll.kernel32.GetShortPathNameW(data, buf, 1024)
    if "~" not in os.path.relpath(buf.value, os.path.dirname(os.path.dirname(buf.value))):
        return print("(this drive keeps no short names: skipped)")
    keep, env = (romtiles.SOURCES, musicpack.ROMS_FILE, G.DATA), {k: os.environ.pop(k, None) for k in (G.TESTS, "HOD_LOADER_DATA")}
    try:
        os.environ["HOD_LOADER_DATA"], G.DATA = data, None
        romtiles.SOURCES, musicpack.ROMS_FILE = os.path.join(top, "sn", "none.json"), os.path.join(top, "sn", "roms.json")
        rom = put(os.path.join(top, "sn", "dos.nds"), nds("ACVE"))
        put(musicpack.ROMS_FILE, json.dumps({"ACVE": rom}).encode())
        check([e["path"] for e in G.of(buf.value).files()] == [os.path.abspath(rom)], "the tools' folder by its short name: the Music Maker's games are taken over")
    finally:
        romtiles.SOURCES, musicpack.ROMS_FILE, G.DATA = keep
        for k, v in env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def collection(top):
    """A Steam collection beside ROM files: it never hides one, and is not promised for what needs the ROM."""
    d, data = os.path.join(top, "steam"), os.path.join(top, "steamdata")
    L = G.of(data)
    exe = put(d + "/game.exe", b"MZ")
    codes = ["AAME", "ACHE", "A2CE"]
    rom = put(d + "/cotm.gba", gba("AAME"))
    L.link(rom, how="found")
    steam = {"kind": "gba-rom", "label": "Castlevania Advance Collection", "games": [G._game(c, True) for c in codes]}
    row = lambda: next(g for y in L.view()["groups"] for g in y["games"] if g["id"] == "cotm")  # noqa: E731
    L.link(exe, got=steam)
    check(L.path_for("AAME") == os.path.abspath(rom) and L.path_for("A2CE") == os.path.abspath(exe), "a ROM file goes before a collection chosen later")
    check(not row()["lacks"] and "Enemies" in next(f for f in row()["files"] if f["file"] == "cotm.gba")["uses"], "with the ROM nothing is missing", row())
    src = lambda **k: {"kind": "gba-rom", "accept": [dict({"id": "u", "game_code": "AAME", "files": {}}, **k)]}  # noqa: E731
    check(L.match(src(sha256="0" * 64)) == [os.path.abspath(rom)], "a mod that names the whole ROM is never offered the collection", L.match(src(sha256="0" * 64)))
    check(L.match(src()) == [os.path.abspath(rom), os.path.abspath(exe)], "another mod: the ROM first, then the collection", L.match(src()))
    held, G._held = G._held, lambda path, kind: {"5" * 64}
    try:
        check(L.match(src(sha256="5" * 64))[-1:] == [os.path.abspath(exe)], "a mod that names the collection's own ROM is offered it")
        check(L.match(src(sha256="0" * 64)) == [os.path.abspath(rom)], "one that names another ROM is not")
    finally:
        G._held = held
    from editor import enemymaker, musicmaker
    keep = musicpack.ROMS_FILE, ownrom.DATA_DIR
    musicpack.ROMS_FILE, ownrom.DATA_DIR = data + "/roms.json", data
    try:
        cotm = lambda: next(t["linked"] for t in enemymaker.own_rom_games()["tables"] if t["table"] == "cotm")  # noqa: E731
        check(cotm() == "cotm.gba", "Enemy Maker: the ROM, not the collection", cotm())
        check([r["code"] for r in musicmaker._known_roms()] == ["AAME"] and "A2CE" in musicpack.rom_paths(), "Music Maker: only files with one game; music packs, which say the game, still have the collection",
              musicmaker._known_roms())
        two = L.link(put(d + "/two.gba", gba("BXKE")))
        check(len([c for c in musicpack.rom_paths() if c.startswith("BXKE")]) == 2 and [r["code"] for r in musicmaker._known_roms()] == ["AAME"], "Music Maker: no Double Pack, which opens as neither game",
              musicmaker._known_roms())
        L.unlink(two["id"])
        L.unlink(G.file_id("gba-rom", rom))
        check(cotm() == "" and L.match(src(sha256="0" * 64)) == [] and L.match(src()) == [os.path.abspath(exe)], "the collection alone: not for enemies, nor for a mod that names the ROM")
        check(not musicmaker._known_roms(), "Music Maker: no entry that would open another game")
    finally:
        musicpack.ROMS_FILE, ownrom.DATA_DIR = keep
    r = row()
    check(r["state"] == "linked" and not {"Enemies", "Level tiles", "Characters"} & set(r["files"][0]["uses"]) and
          any(x["use"] == "Enemies" and x["rom"] for x in r["lacks"]), "Your games: the collection alone is said not to do for enemies", r)


def searching(top):
    d, L = os.path.join(top, "roms"), G.of(os.path.join(top, "sdata"))
    put(d + "/GBA/Aria of Sorrow.gba", gba("A2CE"))
    put(d + "/DS/a.nds", nds("ACVE"))
    put(d + "/DS/b.nds", nds("ACVE", b"2"))
    put(d + "/PS1/x.iso", disc("DRACULA_X", "SLPM_860.23"))
    put(d + "/PS1/other.iso", disc("SOMETHING", "SLUS_999.99"))
    put(d + "/PS1/Castlevania for another machine.iso", disc("DRACULA_X", "0.BIN"))
    put(d + "/Castlevania packed.7z", b"7z\xbc\xaf\x27\x1c")
    put(d + "/holiday.7z", b"7z\xbc\xaf\x27\x1c")
    put(d + "/Castlevania broken.gba", b"\0" * 999)
    put(d + "/Castlevania - Harmony of Despair.7z", b"7z\xbc\xaf\x27\x1c")
    zipped(d + "/photos.zip", a__jpg=b"x")
    zipped(d + "/deep/er/ooe.zip", r__nds=nds("YR9E"))
    put(d + "/program.exe", b"MZ")
    s = G.Search(L, d)
    s.run()
    v = s.view()
    names = lambda k: sorted(x["file"] for x in v[k])  # noqa: E731
    check(v["state"] == "done" and names("found") == ["Aria of Sorrow.gba", "a.nds", "ooe.zip"], "found in every folder, zips too", v)
    check(L.files() == [], "a search links nothing by itself")
    refused(lambda: s.link([d + "/holiday.7z"]), "not among", "only what it found can be linked")
    s.link([x["path"] for x in v["found"] if x["file"] != "ooe.zip"])
    check(sorted(os.path.basename(e["path"]) for e in L.files()) == ["Aria of Sorrow.gba", "a.nds"], "linked is what the player left ticked")
    s2 = G.Search(L, d, {"SLPM_86023"})
    s2.run()
    v2 = s2.view()
    check([x["file"] for x in v2["found"]] == ["ooe.zip", "x.iso"] and len(v2["had"]) == 2, "again: what is linked is told apart, and a version a mod takes is offered", v2)
    check(names("same") == ["b.nds"], "a second copy is named and left out", v["same"])
    check(names("wrong") == ["Castlevania for another machine.iso", "x.iso"] and any("Japan" in x["text"] for x in v["wrong"]),
          "a wrong version is named, and a game by its name that nothing uses; no other file", v["wrong"])
    check(names("unread") == ["Castlevania broken.gba", "Castlevania packed.7z"], "what looks like one and can't be read is named, nothing else", v["unread"])
    check(L.view()["folders"][0]["path"] == os.path.abspath(d), "the folder is remembered")
    keep = G.MAX_ENTRIES
    G.MAX_ENTRIES = 5
    s = G.Search(L, d)
    s.run()
    G.MAX_ENTRIES = keep
    check(s.view()["state"] == "done" and s.view()["cut"], "a huge folder: it stops and says so")
    s = G.Search(L, d)
    s.stop()
    s.run()
    check(s.view()["state"] == "stopped", "Stop")
    refused(lambda: G.Search(L, d + "/none"), "no folder", "a folder that isn't there")


def places(top):
    """What asks for a file uses the list, and a file chosen there is in it."""
    data = os.path.join(top, "places")
    d = os.path.join(top, "pfiles")
    dos, aos = put(d + "/dos.nds", nds("ACVE")), put(d + "/aos.gba", gba("A2CE"))
    keep = romtiles.SOURCES, musicpack.ROMS_FILE, ownrom.DATA_DIR
    romtiles.SOURCES, musicpack.ROMS_FILE, ownrom.DATA_DIR = data + "/rom_sources.json", data + "/roms.json", data
    try:
        L = G.of(data)
        check(romtiles.add_source(dos) == "ACVE" and L.path_for("ACVE") == os.path.abspath(dos), "ROM tiles: a ROM picked there is linked")
        check(musicpack.rom_paths() == {"ACVE": os.path.abspath(dos)}, "Music Maker: it has it, too", musicpack.rom_paths())
        L.link(aos)
        check(romtiles.have("A2CE") and "A2CE" in musicpack.rom_paths(), "a linked ROM is there for ROM tiles and music")
        musicpack.remember_rom("YR9E", put(d + "/ooe.nds", nds("YR9E")))
        check(L.path_for("YR9E"), "Music Maker: a game opened there is linked")
        artbrowse.configure(data)
        check(len(artbrowse.list_sources()) == 3, "Art & Sounds lists them all")
        e = artbrowse.add_source("gba-rom", put(d + "/odd.gba", gba("ZZZE")))
        check(e["id"] in [x["id"] for x in L.files()], "Art & Sounds: a file added there is linked")
        artbrowse.remove_source(e["id"])
        check(e["id"] not in [x["id"] for x in L.files()], "and removed there, it is out of the list")
        os.remove(dos)
        check(not romtiles.have("ACVE") and romtiles.sources()["ACVE"] == os.path.abspath(dos), "ROM tiles: a moved ROM is known to be gone")
        try:
            romtiles.game("ACVE")
        except romtiles.RomTilesError as ex:
            check("isn't there any more" in str(ex), "and it says where it was", str(ex))
        from charhost import charbuild
        check(charbuild.linked_roms() == {"Order of Ecclesia": os.path.abspath(d + "/ooe.nds")}, "Build a character: the linked DS ROMs", charbuild.linked_roms())
        from editor import enemymaker
        games = {t["table"]: t for t in enemymaker.own_rom_games()["tables"]}
        check(games["ooe"]["linked"] == "ooe.nds" and games["cotm"]["linked"] == "", "Enemy Maker: which tables have a linked copy")
        asked = []
        from hodlib import dialogs
        old, dialogs.open_file = dialogs.open_file, lambda *a, **k: asked.append(1) or ""
        try:
            check(enemymaker.own_rom_take({"table": "ooe"}) == {"cancelled": True} and asked, "Enemy Maker: its button always opens the dialog, linked or not (R3)")
            try:
                enemymaker.own_rom_take({"table": "cotm", "linked": True})
                check(False, "Enemy Maker: no linked copy")
            except ValueError as ex:
                check("no linked copy" in str(ex) and len(asked) == 1, "Enemy Maker: no linked copy is said, without a dialog")
        finally:
            dialogs.open_file = old
    finally:
        romtiles.SOURCES, musicpack.ROMS_FILE, ownrom.DATA_DIR = keep


def no_deadlock(top):
    """Art & Sounds in use while a look goes on in the background, for a kind told by the known recipes (a PC-98 disk)."""
    data = os.path.join(top, "locks")
    artbrowse.configure(data)
    L = G.of(data)
    e = L.link(put(os.path.join(top, "lf", "a.nds"), nds("ACVE")))
    put(e["path"], nds("ACVE", b"changed"))
    inside, go, real = threading.Event(), threading.Event(), G.identify

    def slow(*a, **k):
        inside.set()
        go.wait(10)
        artbrowse.known_recipes()
        return real(*a, **k)
    G.identify = slow
    done = []
    try:
        ts = [threading.Thread(target=lambda: (L.files(), done.append("look")), daemon=True)]
        ts[0].start()
        inside.wait(10)

        def browse():
            with artbrowse._LOCK:
                go.set()
                artbrowse._source(e["id"])
            artbrowse.list_sources()
            done.append("page")
        ts.append(threading.Thread(target=browse, daemon=True))
        ts[1].start()
        [t.join(15) for t in ts]
    finally:
        G.identify = real
    check(sorted(done) == ["look", "page"], "Art & Sounds and a look in the background never wait for each other for ever", done)


def tests_list(top):
    """The tests that run the real servers never touch the player's list."""
    keep = {k: os.environ.pop(k, None) for k in (G.TESTS, "HOD_LOADER_DATA")}
    try:
        real, mine = os.path.join(top, "player"), os.path.join(top, "tests")
        os.environ["HOD_LOADER_DATA"] = real
        put(os.path.join(real, "rom_sources.json"), json.dumps({"ACVE": put(os.path.join(top, "tl.nds"), nds("ACVE"))}).encode())
        os.environ[G.TESTS] = mine
        check(G.of().folder == G.of(real).folder == os.path.abspath(mine) and G.of(top).folder == os.path.abspath(top), "a test's list is its own, however the player's is named")
        G.of(real).notice_shown()
        check(not G.of().files() and os.listdir(real) == ["rom_sources.json"], "nothing is written to or taken from the player's", os.listdir(real))
        del os.environ[G.TESTS]
        check(G.of().folder == os.path.abspath(real), "without a test it is the player's")
    finally:
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v


def own_files(top):
    mine = [n for n in os.listdir(OWN) if n.lower().startswith(("castlevania", "akumajou", "rusty")) and "harmony of despair" not in n.lower()]
    if not mine:
        return print("(none of the player's own games here: skipped)")
    L, keep = G.of(os.path.join(top, "own")), G.MAX_DEPTH
    G.MAX_DEPTH = 0
    try:
        s = G.Search(L, OWN)
        s.run()
    finally:
        G.MAX_DEPTH = keep
    v = s.view()
    s.link([x["path"] for x in v["found"]])
    check(v["state"] == "done" and len(v["found"]) >= 5, "the player's own files: %d found, %d wrong versions, %d can't be read" % (len(v["found"]), len(v["wrong"]), len(v["unread"])), v)
    if L.path_for("AAME"):   # (the Enemy Maker takes a table's files from the linked ROM, without a dialog)
        from editor import enemymaker
        old, ownrom.DATA_DIR = ownrom.DATA_DIR, L.folder
        try:
            before = next(t for t in enemymaker.own_rom_games()["tables"] if t["table"] == "cotm")
            got = enemymaker.own_rom_take({"table": "cotm", "linked": True})
            check(before["linked"] and not before["ready"] and got["ready"], "Enemy Maker: a table's files are taken from the linked ROM by itself")
        finally:
            ownrom.DATA_DIR = old
    bad = [e["path"] for e in L.files() for g in e["games"] if g["exact"] is False]
    check(not bad, "none of them is taken for a changed copy", bad)


def main():
    top = tempfile.mkdtemp(prefix="gamelib_")
    try:
        tables()
        for t in (recognise, the_list, before, short_name, collection, searching, places, no_deadlock, tests_list, own_files):
            print("-- " + t.__name__)
            try:
                t(top)
            except Exception:  # noqa: BLE001
                import traceback
                check(False, t.__name__ + " ends", traceback.format_exc()[-900:])
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
