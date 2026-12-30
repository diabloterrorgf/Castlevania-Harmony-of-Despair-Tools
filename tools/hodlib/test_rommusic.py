"""Checks for soundtrack packs from ROMs (hodlib/rommusic.py, hodlib/nds_sseq.py, the gba_m4a loop marks, the
recipe packs of hodlib/musicpack.py and the Mod Loader's side; docs/research/ROM_ART_RECIPES.md 21).

  .venv/Scripts/python.exe -I tools/hodlib/test_rommusic.py                   synthetic checks, then the ROM zips in
                                                                              the checkout's root when they are there
  .venv/Scripts/python.exe -I tools/hodlib/test_rommusic.py --write-examples  (re)write examples/soundtracks/*.hodmusic
                                                                              from those ROMs
"""
import json
import os
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import musicpack, nds_sseq, rommusic, romsound  # noqa: E402

ROMS = os.environ.get("HOD_ROMS") or ROOT   # (where the ROM zips are: the checkout's root)
AOS_ZIP = os.path.join(ROMS, "Castlevania - Aria of Sorrow (USA).zip")
DOS_ZIP = os.path.join(ROMS, "Castlevania - Dawn of Sorrow (USA).zip")
EXAMPLES = os.path.join(ROOT, "examples", "soundtracks")
ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def refused(fn, part, what):
    try:
        fn()
    except (rommusic.RomMusicError, musicpack.MusicPackError, nds_sseq.SseqError) as e:
        check(part in str(e), "%s: refused with %r (got %r)" % (what, part, str(e)))
        return
    check(False, "%s: not refused" % what)


# ------------------------------------------------------------------------------------------------ a synthetic SDAT
def _block(tag, body):
    return tag + struct.pack("<I", 8 + len(body)) + body


def sseq(cmds):
    data = bytes(cmds)
    return b"SSEQ" + struct.pack("<HHIHH", 0xFEFF, 0x100, 0x1C + len(data), 0x10, 1) + \
        b"DATA" + struct.pack("<II", 0xC + len(data), 0x1C) + data


def sbnk():
    region = struct.pack("<HHBBBBBB", 0, 0, 60, 127, 127, 127, 120, 64)   # (wave 0 of slot 0, base key 60)
    body = bytes(32) + struct.pack("<I", 1) + struct.pack("<BHB", 1, 0x40, 0) + region
    return b"SBNK" + struct.pack("<HHIHH", 0xFEFF, 0x100, 0x10 + 8 + len(body), 0x10, 1) + _block(b"DATA", body)


def swar(n=64):
    smp = struct.pack("<%dh" % n, *[12000 if (i // 8) % 2 else -12000 for i in range(n)])
    swav = struct.pack("<BBHHHI", 1, 1, 32000, 523, 0, len(smp) // 4) + smp
    body = bytes(32) + struct.pack("<I", 1) + struct.pack("<I", 0x40) + swav
    return b"SWAR" + struct.pack("<HHIHH", 0xFEFF, 0x100, 0x10 + 8 + len(body), 0x10, 1) + _block(b"DATA", body)


def sdat(files_seq):
    """An SDAT with the sequences given (each on bank 0: one PCM16 square instrument), no symbols."""
    files = list(files_seq) + [sbnk(), swar()]
    nseq = len(files_seq)
    recs = {0: [struct.pack("<HHHBBBBH", i, 0, 0, 100, 64, 64, 0, 0) for i in range(nseq)],
            2: [struct.pack("<HH4H", nseq, 0, 0, 0xFFFF, 0xFFFF, 0xFFFF)],
            3: [struct.pack("<HH", nseq + 1, 0)]}
    info = bytearray(b"INFO" + bytes(4) + bytes(32) + bytes(24))
    for t in range(8):
        entries = recs.get(t, [])
        at = len(info)
        struct.pack_into("<I", info, 8 + 4 * t, at)
        info += struct.pack("<I", len(entries)) + bytes(4 * len(entries))
        for k, e in enumerate(entries):
            struct.pack_into("<I", info, at + 4 + 4 * k, len(info))
            info += e
    struct.pack_into("<I", info, 4, len(info))
    head = 0x40
    info_off = head
    fat_off = info_off + len(info)
    fat = bytearray(b"FAT " + bytes(4) + struct.pack("<I", len(files)) + bytes(16 * len(files)))
    struct.pack_into("<I", fat, 4, len(fat))
    pos = fat_off + len(fat)
    blob = b""
    for i, f in enumerate(files):
        struct.pack_into("<II", fat, 12 + 16 * i, pos + len(blob), len(f))
        blob += f + bytes((-len(f)) % 4)
    out = bytearray(b"SDAT" + struct.pack("<HHIHH", 0xFEFF, 0x100, 0, 0x40, 3))
    out += struct.pack("<6I", 0, 0, info_off, len(info), fat_off, len(fat))
    out += bytes(head - len(out))
    out += info + fat + blob
    struct.pack_into("<I", out, 8, len(out))
    return bytes(out)


def looping_song():
    """intro: one note (48 ticks); loop L: two notes, jump L. Tempo 120: 96 ticks a second."""
    c = [0xFE, 0x01, 0x00, 0xE1, 120, 0, 0xC1, 127, 0x81, 0x00, 0x3C, 100, 48]
    loop_at = len(c)
    c += [0x40, 100, 48, 0x43, 100, 48, 0x94] + list(struct.pack("<I", loop_at)[:3])
    return c


def ending_song():
    return [0xE1, 120, 0, 0x3C, 100, 48, 0xFF]


class FakeRom:
    """rommusic.Rom's face over a synthetic SDAT."""
    code, kind, name = "ACVE", "nds-rom", "Castlevania: Dawn of Sorrow (USA)"

    def __init__(self, data):
        self.sd = nds_sseq.Sdat(data)
        self.dump = type("D", (), {"files": {"sound_data.sdat": 0}})()

    def sdat(self, path):
        if path != "sound_data.sdat":
            raise rommusic.RomMusicError("no %s" % path)
        return self.sd

    def read_file(self, path):
        raise rommusic.RomMusicError("no files")

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def synthetic():
    print("-- synthetic: SSEQ renderer, loops, recipes")
    data = sdat([sseq(looping_song()), sseq(ending_song())])
    sd = nds_sseq.Sdat(data)
    check(len(sd.sequences()) == 2 and sd.names("seq") == [None, None], "two sequences, no symbols")
    pcm, rep = nds_sseq.render(sd, 0, rate=32000, max_seconds=10, loop_tail=200)
    check(rep["notes"] >= 3 and float(abs(pcm).max()) > 1000, "the song plays (notes %d)" % rep["notes"])
    us = rep["update_samples"]
    marks = rep["loop_marks"]
    check(marks and marks[0][1] == 0, "a loop mark on track 0")
    if marks:
        jump_s, first_s = marks[0][0] * us / 32000, marks[0][2] * us / 32000
        check(abs(first_s - 0.5) < 0.02 and abs(jump_s - 1.5) < 0.02,
              "loop from 0.5 s (after the 48-tick intro) to 1.5 s: got %.3f..%.3f" % (first_s, jump_s))
    pcm2, rep2 = nds_sseq.render(sd, 1, rate=32000, max_seconds=10)
    check(rep2["ended"] and rep2["seconds"] < 2, "an ending song ends (%.2f s)" % rep2["seconds"])
    check(rommusic.find_loop([(100, 0, 40), (101, 1, 41), (200, 0, 140)]) == (41, 101), "find_loop: the later first jump")
    check(rommusic.find_loop([(100, 0, None)]) is None, "find_loop: no target, no loop")

    rom = FakeRom(data)
    rec = {"rom": "ACVE", "rate": 32000, "channels": 2, "tracks": [
        {"cue": "BGM_T_LOOP", "title": "Loop", "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": 0}},
        {"cue": "BGM_T_END", "title": "End", "titles": {"ja": "おわり"}, "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": 1},
         "volume_db": -3},
        {"cue": "BGM_T_MAN", "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": 0},
         "loop": {"start": 0.25, "end": 2.0}, "rate": 22050, "channels": 1}]}
    p = rommusic.parse(rec)
    check(rommusic.parse(rommusic.plain(p)) == p, "plain() parses back to the same recipe")
    r = rommusic.render_track(rom, p["tracks"][0], p)
    check(r["loop_length"] and abs(r["loop_start"] / 32000 - 0.5) < 0.02 and abs(r["loop_length"] / 32000 - 1.0) < 0.02,
          "auto loop 0.5..1.5 s (%d + %d)" % (r["loop_start"], r["loop_length"]))
    check(len(r["pcm"]) == r["loop_start"] + r["loop_length"], "cut at the loop end")
    pk = int(abs(r["pcm"].astype("int32")).max())
    check(abs(pk - rommusic.PEAK) <= 1, "peak at -1 dBFS (%d)" % pk)
    r2 = rommusic.render_track(rom, p["tracks"][1], p)
    check(r2["loop_length"] == 0, "an ending song plays once")
    r3 = rommusic.render_track(rom, p["tracks"][2], p)
    check(r3["rate"] == 22050 and r3["channels"] == 1 and r3["loop_start"] == int(0.25 * 22050) and
          r3["loop_start"] + r3["loop_length"] == int(2.0 * 22050), "a loop of its own, mono 22 kHz")
    a = rommusic.render(p, rom)
    b = rommusic.render(p, rom)
    check(all(a[c]["xwb"] == b[c]["xwb"] and a[c]["xsb"] == b[c]["xsb"] for c in a), "rendering is deterministic")

    # refusals
    def bad(change, part, what):
        q = json.loads(json.dumps(rec))
        change(q)
        refused(lambda: rommusic.parse(q), part, what)
    bad(lambda q: q.update(rom="XXXX"), "not a game", "an unknown game")
    bad(lambda q: q["tracks"][0].update(cue="NOT_BGM"), "cue is BGM_", "a cue that is no music name")
    bad(lambda q: q["tracks"][1].update(cue="BGM_T_LOOP"), "twice", "a cue twice")
    bad(lambda q: q["tracks"][0]["source"].update(format="m4a-song"), "is not in", "a GBA source on a DS game")
    bad(lambda q: q["tracks"][0]["source"].update(sdat="../x.sdat"), "sdat is", "a path out of the ROM")
    bad(lambda q: q["tracks"][0].update(loop={"start": 3, "end": 3.2}), "half a second", "a loop too short")
    bad(lambda q: q["tracks"][0].update(rate=12345), "rate is one of", "an odd rate")
    bad(lambda q: q["tracks"][0].update(extra=1), "unknown key", "an unknown key")
    bad(lambda q: q.update(tracks=[]), "tracks: 1 to", "no tracks")
    q = json.loads(json.dumps(rec))
    q["tracks"][1]["loop"] = {"start": 0.5, "end": 9.0}
    refused(lambda: rommusic.render_track(rom, rommusic.parse(q)["tracks"][1]), "after the song",
            "a loop past an ending song's end")
    q = json.loads(json.dumps(rec))
    q["tracks"][0]["loop"], q["tracks"][0]["seconds"] = "auto", 1.0
    refused(lambda: rommusic.render_track(rom, rommusic.parse(q)["tracks"][0]), "neither loops nor ends",
            "a song with no loop found in its seconds")
    bad_seq = sdat([sseq([0xE1, 120, 0, 0x99, 0xFF])])
    refused(lambda: nds_sseq.render(nds_sseq.Sdat(bad_seq), 0, max_seconds=2), "unknown command", "a bad command")
    endless = sdat([sseq([0x94, 0, 0, 0])])
    refused(lambda: nds_sseq.render(nds_sseq.Sdat(endless), 0, max_seconds=2), "without waiting", "a jump to itself")
    refused(lambda: nds_sseq.Sdat(b"SDAX" + bytes(80)), "not an SDAT", "not an SDAT")
    # a Steam collection's game.exe: its game asked for (or its first one the tools take music from)
    from hodlib import dumps
    game = lambda c: type("G", (), {"game_code": c, "close": lambda self: None})()  # noqa: E731
    coll = type("C", (), {"collection": True, "label": "the Dominus Collection", "close": lambda self: None,
                          "candidates": lambda self, codes: (game(c) for c in ("ACBE", "ACVE") if c in codes)})()
    real = dumps.open_dump
    dumps.open_dump = lambda path, kind: coll if kind == "nds-rom" else real("", kind)
    try:
        check(rommusic.open_rom("game.exe", "ACVE").code == "ACVE", "a collection: the game asked for")
        check(rommusic.open_rom("game.exe").code == "ACBE", "a collection: its first game with music")
        refused(lambda: rommusic.open_rom("game.exe", "YR9E" if "YR9E" in romsound.ROMS else "XXXX"), "",
                "a collection without the game")
    finally:
        dumps.open_dump = real
    return rom, p


def packs(rom, p):
    print("-- recipe packs: write, read, render, refuse")
    tmp = tempfile.mkdtemp(prefix="rommusic_")
    banks, infos = musicpack.render_recipe(p, rom)
    path = os.path.join(tmp, "sound.hodmusic")
    man = musicpack.write_recipe_pack(path, {"title": "Synthetic", "author": "test"}, p, infos)
    with zipfile.ZipFile(path) as z:
        check(z.namelist() == ["manifest.json"], "a soundtrack pack is its manifest only")
    got = musicpack.read_manifest(path)
    check(got["soundtrack"] and got["rom"]["code"] == "ACVE" and got["cues"] == ["BGM_T_LOOP", "BGM_T_END", "BGM_T_MAN"],
          "read back: soundtrack, game, cues")
    check(got["tracks"][1]["titles"].get("ja") == "おわり" and got["needs_sound_heap_mib"] == 16, "titles, sound memory")
    check(all(t["sha256"] == infos[t["cue"]]["sha256"] for t in got["tracks"]), "sha256 of each track kept")
    info = musicpack.bank_info(*banks["BGM_T_END"])
    check(abs(info["cue_db"] - (musicpack.cue_db(90) + musicpack.cue_db(180) - 3)) < 0.6, "volume_db in the cue (%.2f)"
          % info["cue_db"])
    check(man["format_version"] == musicpack.RECIPE_VERSION, "format version 2")
    refused(lambda: musicpack.install(path, tmp, tmp, 5, "x"), "makes its music", "installing an unmade soundtrack pack")
    # a damaged one: a file added, the recipe and the tracks out of step
    for what, change, part in (
            ("a file in it", lambda z, m: z.writestr("package/data/sound/X.xwb", b"x"), "holds files"),
            ("tracks out of step", lambda z, m: m["tracks"].reverse(), "differ"),
            ("a bad recipe", lambda z, m: m["recipe"].update(rom="NOPE"), "damaged soundtrack pack")):
        m = json.loads(zipfile.ZipFile(path).read("manifest.json"))
        bad = os.path.join(tmp, "bad.hodmusic")
        with zipfile.ZipFile(bad, "w") as z:
            change(z, m)
            z.writestr("manifest.json", json.dumps(m))
        refused(lambda: musicpack.read_manifest(bad), part, "damaged: " + what)
    m = json.loads(zipfile.ZipFile(path).read("manifest.json"))
    m["format_version"] = 3
    with zipfile.ZipFile(os.path.join(tmp, "new.hodmusic"), "w") as z:
        z.writestr("manifest.json", json.dumps(m))
    refused(lambda: musicpack.read_manifest(os.path.join(tmp, "new.hodmusic")), "newer tools", "a newer format")

    # made from the player's copy: an ordinary pack, the same audio
    real_open = rommusic.open_rom
    rommusic.open_rom = lambda path, code=None: rom
    try:
        out = os.path.join(tmp, "made.hodmusic")
        steps = []
        made, notes = musicpack.render_recipe_pack(path, "anything", out, lambda d, t, n: steps.append(d))
        check(not notes and steps[-1] == 3, "made with no differences, progress told")
        m2, files, parsed = musicpack.read_hodmusic(out)
        check(m2["format_version"] == 1 and m2["uuid"] == man["uuid"] and [t["cue"] for t in m2["tracks"]] == got["cues"],
              "an ordinary pack with the same identity and tracks")
        check(all(parsed["banks"][c][1] == banks[c][1] for c in got["cues"]), "its wave banks are the author's")
        # another release: the player's audio differs -> a note, still made
        m = json.loads(zipfile.ZipFile(path).read("manifest.json"))
        m["tracks"][0]["sha256"] = "0" * 64
        other = os.path.join(tmp, "other.hodmusic")
        with zipfile.ZipFile(other, "w") as z:
            z.writestr("manifest.json", json.dumps(m))
        _m, notes = musicpack.render_recipe_pack(other, "anything", out)
        check(notes and "another release" in notes[0], "a different track is noted: %s" % notes)
    finally:
        rommusic.open_rom = real_open
    return tmp, path


def drafts(rom):
    print("-- the Music tab's drafts: ROM tracks, edits, export")
    real_open = rommusic.open_rom
    old_drafts, old_exports, old_roms = musicpack.DRAFTS, musicpack.EXPORTS, musicpack.ROMS_FILE
    tmp = tempfile.mkdtemp(prefix="rommusic_drafts_")
    musicpack.DRAFTS, musicpack.EXPORTS = tmp, os.path.join(tmp, "exports")
    musicpack.ROMS_FILE = os.path.join(tmp, "roms.json")
    rommusic.open_rom = lambda path, code=None: rom
    rp = os.path.join(tmp, "dos.nds")
    open(rp, "wb").write(b"x")
    try:
        d = musicpack.new_draft("Synthetic soundtrack")
        d = musicpack.add_rom_track(d["id"], rp, {"format": "sseq", "sdat": "sound_data.sdat", "seq": 0}, "Loop one",
                                    rate=32000, channels=2)
        d = musicpack.add_rom_track(d["id"], rp, {"format": "sseq", "sdat": "sound_data.sdat", "seq": 0}, "Loop one",
                                    rate=22050, channels=1)
        check(len(d["tracks"]) == 2 and d["tracks"][0]["cue"] != d["tracks"][1]["cue"], "two tracks, two cues")
        check(d["rom"]["code"] == "ACVE" and all(t["source"] == "rom" and t["preview"] for t in d["tracks"]),
              "draft: the game, rom tracks with previews")
        check(musicpack.rom_paths() == {"ACVE": os.path.abspath(rp)}, "the copy of the game remembered")
        refused(lambda: musicpack.add_library_track(d["id"], "BGM_ANY"), "", "a library track in a soundtrack pack")
        d["tracks"][0]["title"] = "Renamed"
        d["tracks"][0]["edit"] = {"loop": True, "loop_start_s": 0.25, "loop_end_s": 1.25, "gain_db": 2}
        d["tracks"][1]["edit"] = {"loop": False, "gain_db": 0}
        d = musicpack.save_draft(d["id"], d)
        rec = musicpack.soundtrack_recipe(d)
        t0, t1 = rec["tracks"]
        check(t0["title"] == "Renamed" and t0["loop"] == {"start": 0.25, "end": 1.25} and t0["volume_db"] == 2,
              "an edited loop and volume become the recipe's")
        check(t1["loop"] == "none" and t1["rate"] == 22050 and t1["channels"] == 1, "a loop turned off: plays once")
        # (the page sends no start for a loop from the track's beginning: never the imported loop's start)
        whole = dict(d, tracks=[dict(d["tracks"][0], edit={"loop": True, "loop_start_s": None, "loop_end_s": 1.25, "gain_db": 0})])
        info = musicpack.bank_info(*musicpack.track_banks(d, d["tracks"][0]["cue"]))
        check(info["loop_start_s"] > 0 and musicpack.soundtrack_recipe(whole)["tracks"][0]["loop"] == {"start": 0.0, "end": 1.25},
              "a loop moved to the track's beginning starts there (imported: %s)" % info["loop_start_s"])
        path, man = musicpack.export(d["id"])
        check(os.path.getsize(path) < 4000 and man["format_version"] == 2, "exported: a small soundtrack pack")
        # a draft's own tracks don't mix with a game's
        d2 = musicpack.new_draft("Mine")
        raw = os.path.join(tmp, d2["id"], "pack.json")
        m = json.load(open(raw, encoding="utf-8"))
        m["tracks"] = [{"cue": "BGM_X_MINE", "title": "Mine", "source": "carried", "bytes": 10, "codec": "PCM"}]
        json.dump(m, open(raw, "w", encoding="utf-8"))
        refused(lambda: musicpack.add_rom_track(d2["id"], rp, {"format": "sseq", "sdat": "sound_data.sdat", "seq": 0}),
                "only that game", "a game's track in a pack of own tracks")
        # all of a soundtrack's tracks taken out: the game goes too
        d["tracks"] = []
        d = musicpack.save_draft(d["id"], d)
        check("rom" not in d, "no tracks: no game")
    finally:
        rommusic.open_rom = real_open
        musicpack.DRAFTS, musicpack.EXPORTS, musicpack.ROMS_FILE = old_drafts, old_exports, old_roms


def loader(rom, pack_path):
    print("-- the Mod Loader: add, make, install, forget")
    from modloader import modloader as ml
    from hodlib import build_package, chapterpack
    tmp = tempfile.mkdtemp(prefix="rommusic_loader_")
    content_root = os.path.join(tmp, "content")
    os.makedirs(os.path.join(content_root, "0000000000000000", ml.TITLE_ID, "00000002"))
    os.makedirs(os.path.join(content_root, "0000000000000000", ml.TITLE_ID, "Headers", "00000002"))
    header = os.path.join(tmp, "template.header")
    open(header, "wb").write(b"\0" * chapterpack.HEADER_SIZE)
    cfg = {"exe": os.path.join(tmp, "harmonyrecomp.exe"), "content_root": content_root}
    store = {}
    ml.DATA = os.path.join(tmp, "loader_data")
    ml.MUSIC_DIR = os.path.join(ml.DATA, "music")
    ml._load = lambda name, default: store.get(name, default)
    ml._store = lambda name, obj: store.__setitem__(name, obj)
    ml.config = lambda: cfg
    ml._need_configured = lambda: cfg
    ml._need_game_closed = lambda: None
    ml.game_running = lambda: False
    ml._relist = lambda cfg, warnings: None
    ml.game_data_dir = lambda cfg: None
    build_package.header_template = lambda hdr_dir: header
    ml.state = lambda: {"free_packages": [n for n in range(1, 64) if n not in {p["package"] for p in ml.packages(cfg)}
                                          and n not in ml.OFFICIAL_PACKAGES]}
    real_open = rommusic.open_rom
    rommusic.open_rom = lambda path, code=None: rom
    rp = os.path.join(tmp, "dos.nds")
    open(rp, "wb").write(b"x")

    def wait(eid):
        for _ in range(600):
            with ml._MUSIC_JOBS_LOCK:
                j = dict(ml._MUSIC_JOBS.get(eid) or {})
            if j.get("state") != "running":
                return j
            time.sleep(0.05)
        return j
    try:
        e = ml.music_add(open(pack_path, "rb").read(), "sound.hodmusic")
        st = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
        check(st["ok"] and st["soundtrack"] and not st["soundtrack"]["made"] and st["soundtrack"]["rom"]["kind"] == "nds-rom",
              "added: a soundtrack pack, not made yet")
        try:
            ml.music_install(e["id"])
            check(False, "an unmade soundtrack pack was installed")
        except chapterpack.PackError as ex:
            check("first" in str(ex), "install waits for the music: %s" % ex)
        ml.music_render(e["id"], rp)
        j = wait(e["id"])
        check(j.get("state") == "done", "made in the background: %s" % j)
        st = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
        check(st["soundtrack"]["made"] and st["soundtrack"]["rom_path"] == os.path.abspath(rp) and
              len(st["tracks"]) == 3, "made, the copy remembered, three tracks")
        r = ml.music_install(e["id"])
        folder = os.path.join(ml.marketplace(cfg), "%s%02d" % (musicpack.PREFIX, r["package"]))
        check(os.path.isfile(os.path.join(folder, "data", "sound", "BGM_T_LOOP.xwb")), "installed: the made banks")
        st = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
        check(st["installed"] and st["installed"]["changed"] is False, "installed, not changed")
        # a new version of the pack (same uuid): made again straight away from the remembered copy
        m = json.loads(zipfile.ZipFile(pack_path).read("manifest.json"))
        m["title"] = "Synthetic v2"
        v2 = os.path.join(tmp, "v2.hodmusic")
        with zipfile.ZipFile(v2, "w") as z:
            z.writestr("manifest.json", json.dumps(m))
        e2 = ml.music_add(open(v2, "rb").read(), "v2.hodmusic")
        check(e2["id"] == e["id"], "the new version replaces the loader's copy")
        j = wait(e["id"])
        st = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
        check(j.get("state") == "done" and st["soundtrack"]["made"] and st["title"] == "Synthetic v2",
              "made again by itself (%s, made %s, %r)" % (j, st["soundtrack"]["made"], st["title"]))
        made = store["music.json"][0]["rendered"]
        ml.music_forget(e["id"], True)
        check(not os.path.exists(made) and not store["music.json"], "forget: the made copy goes too")
    finally:
        rommusic.open_rom = real_open


# ------------------------------------------------------------------------------------------------ real ROMs
EXAMPLE_RECIPES = {
    "Aria of Sorrow (GBA) - soundtrack.hodmusic": {
        "zip": AOS_ZIP, "title": "Aria of Sorrow (GBA): four songs",
        "summary": "Four songs of Castlevania: Aria of Sorrow (USA), made from your own copy of the game (the GBA ROM or "
                   "a .zip of it, or the Castlevania Advance Collection's game.exe). Example soundtrack pack.",
        "recipe": {"rom": "A2CE", "rate": 22050, "channels": 1, "tracks": [
            {"cue": "BGM_EX_AOS_SONG_01", "title": "Aria of Sorrow: song 1", "source": {"format": "m4a-song", "song": 1}},
            {"cue": "BGM_EX_AOS_SONG_02", "title": "Aria of Sorrow: song 2", "source": {"format": "m4a-song", "song": 2}},
            {"cue": "BGM_EX_AOS_SONG_03", "title": "Aria of Sorrow: song 3", "source": {"format": "m4a-song", "song": 3}},
            {"cue": "BGM_EX_AOS_SONG_05", "title": "Aria of Sorrow: song 5", "source": {"format": "m4a-song", "song": 5}}]}},
    "Dawn of Sorrow (DS) - soundtrack.hodmusic": {
        "zip": DOS_ZIP, "title": "Dawn of Sorrow (DS): four sequences",
        "summary": "Four sequences of Castlevania: Dawn of Sorrow (USA), made from your own copy of the game (the DS ROM "
                   "or a .zip of it, or the Dominus Collection's game.exe). Example soundtrack pack.",
        "recipe": {"rom": "ACVE", "rate": 22050, "channels": 1, "tracks": [
            {"cue": "BGM_EX_DOS_ARR1", "title": "Dawn of Sorrow: BGM ARR1",
             "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": "SDL_BGM_ARR1_"}},
            {"cue": "BGM_EX_DOS_ST01", "title": "Dawn of Sorrow: BGM ST01",
             "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": "SDL_BGM_ST01_"}},
            {"cue": "BGM_EX_DOS_ST02", "title": "Dawn of Sorrow: BGM ST02",
             "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": "SDL_BGM_ST02_"}},
            {"cue": "BGM_EX_DOS_BOSS1", "title": "Dawn of Sorrow: BGM BOSS1",
             "source": {"format": "sseq", "sdat": "sound_data.sdat", "seq": "SDL_BGM_BOSS1_"}}]}},
}


def golden(write=False):
    print("-- ROMs: loops found, the example packs")
    if not os.path.isfile(AOS_ZIP):
        print("skip: the Aria of Sorrow (USA) zip is not here")
    else:
        with rommusic.open_rom(AOS_ZIP) as rom:
            check(rom.code == "A2CE" and len(rommusic.music_list(rom)) >= 30, "AoS: opened, its songs listed")
            p = rommusic.parse({"rom": "A2CE", "tracks": [{"cue": "BGM_T_AOS1", "source": {"format": "m4a-song", "song": 1}}]})
            r = rommusic.render_track(rom, p["tracks"][0], p)
            check(abs(r["loop_start"] / 22050 - 36.549) < 0.01 and abs((r["loop_start"] + r["loop_length"]) / 22050 - 97.393) < 0.01,
                  "AoS song 1 loops 36.55..97.39 s (%.3f..%.3f)" % (r["loop_start"] / 22050,
                                                                    (r["loop_start"] + r["loop_length"]) / 22050))
        refused(lambda: rommusic.open_rom(AOS_ZIP, "ACVE"), "choose your", "a GBA ROM given for a DS game")
    if not os.path.isfile(DOS_ZIP):
        print("skip: the Dawn of Sorrow (USA) zip is not here")
    else:
        with rommusic.open_rom(DOS_ZIP) as rom:
            items = rommusic.music_list(rom)
            check(rom.code == "ACVE" and sum(1 for x in items if x["source"]["format"] == "sseq") == 30,
                  "DoS: opened, its 30 sequences listed (10 tiny ones left out)")
    por = os.path.join(os.path.dirname(DOS_ZIP), "Castlevania - Portrait of Ruin (USA).zip")
    if os.path.isfile(por):   # (a DS stream with its own loop)
        with rommusic.open_rom(por) as rom:
            p = rommusic.parse({"rom": "ACBE", "tracks": [{"cue": "BGM_T_STRM", "source": {
                "format": "sdat-strm", "sdat": "snddat/sound_data.sdat", "strm": "SE_SDS_TRIC_TENJYOU_AME"}}]})
            r = rommusic.render_track(rom, p["tracks"][0], p)
            check(r["loop_length"] and abs(r["loop_start"] / 22050 - 0.124) < 0.01, "PoR: a looping stream keeps its loop")
    for name, ex in EXAMPLE_RECIPES.items():
        if not os.path.isfile(ex["zip"]):
            continue
        p = rommusic.parse(ex["recipe"])
        out = os.path.join(EXAMPLES, name)
        with rommusic.open_rom(ex["zip"]) as rom:
            banks, infos = musicpack.render_recipe(p, rom)
        check(all(i["loop"] for i in infos.values()), "%s: every track loops" % name)
        check(max(i["bytes"] for i in infos.values()) <= musicpack.TRACK_BUDGET, "%s: fits the stock sound memory" % name)
        if write:
            musicpack.write_recipe_pack(out, {"id": "e%011x" % (abs(hash(name)) % (1 << 44)), "title": ex["title"],
                                              "author": "HoD Editor examples", "summary": ex["summary"]}, p, infos)
            print("wrote", out)
        if os.path.isfile(out):
            man = musicpack.read_manifest(out)
            check(all(t["sha256"] == infos[t["cue"]]["sha256"] for t in man["tracks"]),
                  "%s: this PC makes the example's tracks exactly" % name)
    # the Steam collections' game.exe (read in memory, never written): the same tracks as the ROMs
    steam = os.environ.get("M2_STEAM", "X:/STEAM/steamapps/common")
    for name, coll, first in (("Aria of Sorrow (GBA) - soundtrack.hodmusic", "Castlevania Advance Collection", "AAME"),
                              ("Dawn of Sorrow (DS) - soundtrack.hodmusic", "Castlevania Dominus Collection", "ACVE")):
        exe = os.path.join(steam, coll, "game.exe")
        if not (os.path.isfile(exe) and os.path.isfile(os.path.join(EXAMPLES, name))):
            print("skip: %s is not here" % exe)
            continue
        with rommusic.open_rom(exe) as rom:
            check(rom.code == first, "%s: opened as its first game with music (%s)" % (coll, rom.code))
        out = os.path.join(tempfile.mkdtemp(), "made.hodmusic")
        man, notes = musicpack.render_recipe_pack(os.path.join(EXAMPLES, name), exe, out, lambda a, b, c: None)
        check(len(man["tracks"]) == 4 and not notes, "%s: the example made from the %s, every sha256 the ROM's (%s)"
              % (name, coll, notes or "same"))


def main():
    write = "--write-examples" in sys.argv
    if write:
        golden(True)
    else:
        rom, p = synthetic()
        _tmp, path = packs(rom, p)
        drafts(rom)
        loader(rom, path)
        golden()
    print("%d passed, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
