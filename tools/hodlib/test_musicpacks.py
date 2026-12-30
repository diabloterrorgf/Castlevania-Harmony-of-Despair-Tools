"""Selftest of music packs and XMA tracks (no game needed).

  .venv/Scripts/python.exe -I tools/hodlib/test_musicpacks.py
Uses examples/CVHD Blue Custom Music Pack 1 V2.zip (an older pack with 20 XMA tracks). Writes only to a temp folder.
"""
import glob
import io
import os
import shutil
import struct
import sys
import tempfile
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, gamefiles, library, music, musicpack, stfs, titlepack, txrc, xact, xmatracks  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "CVHD Blue Custom Music Pack 1 V2.zip")
ok = fails = 0


def check(cond, what):
    global ok, fails
    ok, fails = (ok + 1, fails) if cond else (ok, fails + 1)
    if not cond:
        print("FAIL:", what)


def raises(fn, text, what):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        check(text in str(e), "%s (said: %s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def _raw_bank_fields(xsb, xwb):
    """What the game reads of a one-track music bank, from the bytes themselves (not through xact's reader): the wave
    entry's loop start/length (samples), the sound's and clip's volume bytes, the PlayWave loop count, the audio."""
    seg_meta = struct.unpack_from(">I", xwb, 0x0C + 8)[0]
    data_off, data_len = struct.unpack_from(">II", xwb, 0x0C + 32)
    _fd, _fmt, poff, plen, lstart, llen = struct.unpack_from(">6I", xwb, seg_meta)
    snd = struct.unpack_from(">I", xsb, 0x46)[0]           # (header: offset of the sounds)
    flags, vol = xsb[snd], xsb[snd + 3]
    assert flags == 1, "a complex sound with no RPC/DSP block (as the game's music)"
    clip = snd + 10                                         # (9-byte sound head + u8 clip count)
    clip_vol, events = xsb[clip], struct.unpack_from(">I", xsb, clip + 1)[0]
    loop_count = xsb[events + 1 + 6 + 5]                    # (count, u32 info + u16 random, PlayWave byte 5)
    return {"loop_start": lstart, "loop_length": llen, "vol": vol, "clip_vol": clip_vol, "loop_count": loop_count,
            "audio": xwb[data_off + poff:data_off + poff + plen]}


def edited_export_bytes(d, first_export, s, tmp, hdr):
    """A track's loop and volume edited after import, end to end: saved with the draft, built into the exported
    pack's banks, installed as those very bytes (what the game loads); the draft's own banks stay as imported."""
    dd = musicpack.load_draft(d["id"])
    cues = [t["cue"] for t in dd["tracks"]]
    a, b = cues[1], cues[2]
    before_a, before_b = musicpack.track_banks(dd, a), musicpack.track_banks(dd, b)
    orig = _raw_bank_fields(*before_a)
    rate = xact.read_wavebank(before_a[1]).entries[0].fmt.rate
    dd["tracks"][1]["edit"] = {"loop": True, "loop_start_s": 2.0, "loop_end_s": 30.0, "gain_db": 4}
    dd["tracks"][2]["edit"] = {"loop": False}
    musicpack.save_draft(d["id"], dd)
    kept = musicpack.load_draft(d["id"])["tracks"]
    check(kept[1].get("edit", {}).get("gain_db") == 4 and kept[2].get("edit", {}).get("loop") is False,
          "the edits are saved with the draft")
    path, man = musicpack.export(d["id"])
    check(path == first_export, "exported again over its own file (the Mod Loader's entry for it sees the new one)")
    check(man["tracks"][1]["loop"] and not man["tracks"][2]["loop"], "the manifest says what the edited banks do")
    _m, _files, parsed = musicpack.read_hodmusic(path)
    xsb, xwb = parsed["banks"][a]
    got = _raw_bank_fields(xsb, xwb)
    want_ls = int(round(2.0 * rate)) // 128 * 128
    want_len = (int(round(30.0 * rate)) - want_ls) // 128 * 128
    check(got["loop_start"] == want_ls and got["loop_length"] == want_len,
          "exported wave bank: loop %d+%d (wanted %d+%d)" % (got["loop_start"], got["loop_length"], want_ls, want_len))
    check(got["loop_start"] != orig["loop_start"] or got["loop_length"] != orig["loop_length"], "the loop really moved")
    check(got["loop_count"] == 255, "exported sound bank: loops forever")
    gain = musicpack.cue_db(got["vol"]) + musicpack.cue_db(got["clip_vol"]) - \
        musicpack.cue_db(orig["vol"]) - musicpack.cue_db(orig["clip_vol"])
    check(abs(gain - 4) < 0.5, "exported sound bank: +4 dB in its volume bytes (%d/%d -> %d/%d, %+.2f dB)"
          % (orig["vol"], orig["clip_vol"], got["vol"], got["clip_vol"], gain))
    check(got["audio"] == orig["audio"], "the audio itself is the same bytes")
    try:
        xact.read_soundbank(xsb)   # (check_crc: the edited bank carries a valid checksum)
        check(True, "")
    except ValueError as e:
        check(False, "edited sound bank checksum: %s" % e)
    off = _raw_bank_fields(*parsed["banks"][b])
    check(off["loop_count"] == 0 and off["loop_start"] == 0 and off["loop_length"] == 0, "loops off: plays once (%s)"
          % {k: v for k, v in off.items() if k != "audio"})
    untouched = cues[0]
    check(parsed["banks"][untouched][1] == s.read("data/sound/%s.xwb" % untouched), "a track not edited stays byte for byte")
    dd2 = musicpack.load_draft(d["id"])
    check(musicpack.track_banks(dd2, a) == before_a and musicpack.track_banks(dd2, b) == before_b,
          "the draft's own banks are not changed by the edit")
    # installed: the content folder holds the edited bytes the game reads
    content, headers = os.path.join(tmp, "c_edit"), os.path.join(tmp, "h_edit")
    inst = musicpack.install(path, content, headers, 40, hdr)
    snd_dir = os.path.join(inst["folder"], "data", "sound")
    check(open(os.path.join(snd_dir, a + ".xsb"), "rb").read() == xsb and
          open(os.path.join(snd_dir, a + ".xwb"), "rb").read() == xwb, "installed banks are the edited ones")
    check(musicpack.uninstall(content, headers, 40), "edited pack taken out")
    # as imported again: no edit, the export holds the original banks
    for t in dd2["tracks"]:
        t.pop("edit", None)
    musicpack.save_draft(d["id"], dd2)
    _m, _f, parsed = musicpack.read_hodmusic(musicpack.export(d["id"])[0])
    check(parsed["banks"][a] == before_a, "edit taken away: the export has the banks as imported")


def main():
    if not os.path.exists(EXAMPLE):
        print("skipped: %s is missing" % EXAMPLE)
        return
    tmp = tempfile.mkdtemp(prefix="musicpacks_")
    old_root, old_drafts, old_exports = music.ROOT, musicpack.DRAFTS, musicpack.EXPORTS
    try:
        music.ROOT = os.path.join(tmp, "music")
        musicpack.DRAFTS = os.path.join(tmp, "drafts")
        musicpack.EXPORTS = os.path.join(musicpack.DRAFTS, "exports")
        xmatracks.ENCODER_FILE = os.path.join(music.ROOT, "encoder.json")
        zdata = open(EXAMPLE, "rb").read()
        live = next(zipfile.ZipFile(io.BytesIO(zdata)).read(n) for n in zipfile.ZipFile(io.BytesIO(zdata)).namelist()
                    if n.endswith("BlueCustomMusicPack1v2"))
        # STFS
        s = stfs.Stfs(live)
        check(s.display_name == "Blue Custom Music Pack 1", "display name")
        check(len(s.names()) == 48 and s.read("data/sound/BGM_MP46_01.xwb")[:4] == xact.WB_MAGIC, "files read")
        raises(lambda: stfs.Stfs(b"LIVE" + b"\0" * 100), "not an Xbox", "short file refused")
        raises(lambda: stfs.Stfs(live[:0xB000]), "past the end", "cut-off package refused")
        # sources
        info = {}
        files = musicpack.read_source(zdata, "x.zip", info)
        check(info.get("display_name") == "Blue Custom Music Pack 1" and len(files) == 48, "zip holding a package")
        check(len(musicpack.read_source(live)) == 48, "package itself")
        folder = os.path.join(tmp, "unpacked", "inner")
        for n, b in files.items():
            p = os.path.join(folder, *n.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b)
        check(len(musicpack.read_source(os.path.join(tmp, "unpacked"))) == 48, "folder (one level down)")
        zf = io.BytesIO()
        with zipfile.ZipFile(zf, "w") as z:
            for n, b in files.items():
                z.writestr("Pack v2/" + n, b)
        check(len(musicpack.read_source(zf.getvalue())) == 48, "zip of a folder")
        raises(lambda: musicpack.read_source(b"hello", "x.bin"), "not a music pack", "junk refused")
        # parse
        parsed = musicpack.parse_files(files)
        check(parsed["package"] == 46 and len(parsed["tracks"]) == 20, "20 tracks, package 46")
        t0 = parsed["tracks"][0]
        check(t0["title"] == "O Banquet of Madness" and t0["codec"] == "XMA" and t0["rate"] == 48000, "track info")
        bad = dict(files)
        bad["data/stage/stage46_def.dat"] = b"x"
        raises(lambda: musicpack.parse_files(bad), "not only music", "a chapter is not a music pack")
        bad = dict(files)
        del bad["data/sound/BGM_MP46_03.xwb"]
        raises(lambda: musicpack.parse_files(bad), "BGM_MP46_03", "missing bank named")
        bad = dict(files)
        bad["data/sound/bgm46_def.dat"] = bad["data/sound/bgm46_def.dat"][:-3]
        raises(lambda: musicpack.parse_files(bad), "damaged", "cut def refused")
        # write / read / install
        out = os.path.join(tmp, "blue.hodmusic")
        man = musicpack.write_hodmusic(out, {"title": "Blue"}, parsed["tracks"], parsed["banks"], parsed["pictures"])
        m2, f2, _ = musicpack.read_hodmusic(out)
        check(m2["title"] == "Blue" and m2["cues"][0] == "BGM_MP46_01" and len(f2) == 48, "hodmusic round trip")
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            body = {n: z.read(n) for n in names}
        body["manifest.json"] = body["manifest.json"].replace(b"BGM_MP46_01", b"BGM_MP46_XX", 1)
        forged = io.BytesIO()
        with zipfile.ZipFile(forged, "w") as z:
            for n, b in body.items():
                z.writestr(n, b)
        raises(lambda: musicpack.read_hodmusic(forged.getvalue()), "damaged pack", "manifest that lies refused (a track it hides, or a list that differs)")
        content, headers = os.path.join(tmp, "c"), os.path.join(tmp, "h")
        hdr = os.path.join(tmp, "t.header")
        open(hdr, "wb").write(b"\0" * chapterpack.HEADER_SIZE)
        inst = musicpack.install(out, content, headers, 46, hdr)
        same = sum(1 for n in s.names() if not n.endswith(".txrc")
                   and open(os.path.join(inst["folder"], *n.split("/")), "rb").read() == s.read(n))
        check(same == 42, "installed files match the original (%d of 42)" % same)
        en = txrc.read(open(os.path.join(inst["folder"], "data", "text", "textres46_en.txrc"), "rb").read())[1][0][12]
        check(en == txrc.read(s.read("data/text/textres46_en.txrc"))[1][0][12], "titles the same")
        hdrb = open(os.path.join(headers, "HoDMusic_46.header"), "rb").read()
        check(hdrb[8:8 + 34].decode("utf-16-be").startswith("HoD Music: Blue") and hdrb[0x108:0x108 + 11] == b"HoDMusic_46",
              "header names it")
        inst = musicpack.install(out, content, headers, 12, hdr)
        d = open(os.path.join(inst["folder"], "data", "sound", "bgm12_def.dat"), "rb").read()
        check(struct.unpack_from(">I", d, 36)[0] == chapterpack.text_bank(12) | 0x0C << 16 | 1, "text ids renumbered")
        check([t["cue"] for t in musicpack.installed_tracks(content)][:1] == ["BGM_MP46_01"], "tracks for levels")
        raises(lambda: musicpack.install(out, content, headers, 100, hdr), "1-99", "package 100 refused")
        # above 63 (a game with "wide-text-banks"): the Mod Loader's title sync puts the ids right, and back
        inst = musicpack.install(out, content, headers, 77, hdr)
        bgm = os.path.join(inst["folder"], "data", "sound", "bgm77_def.dat")
        first = open(bgm, "rb").read()
        titlepack.sync(content, headers, [], None, wide=True)
        d = open(bgm, "rb").read()
        check(struct.unpack_from(">I", d, 36)[0] == 0x350C0001 == chapterpack.wide_bank(77) | 0x0C << 16 | 1,
              "package 77: its tracks name its own text on a game with wide text banks")
        check(titlepack.as_installed(inst["folder"], "data/sound/bgm77_def.dat") == first, "package 77: the pack's own bytes are kept")
        check(musicpack.uninstall(content, headers, 77), "package 77 goes")
        check(musicpack.uninstall(content, headers, 46) and musicpack.uninstall(content, headers, 12), "uninstall")
        # drafts
        d = musicpack.convert(zdata, "CVHD Blue Custom Music Pack 1 V2.zip")
        check(d["title"] == "Blue Custom Music Pack 1" and len(d["tracks"]) == 20, "draft from a zip")
        if xmatracks.ffmpeg_path():
            check(all(t["preview"] for t in d["tracks"]), "XMA previews made")
            check(os.path.exists(os.path.join(musicpack.DRAFTS, d["id"], "preview", "BGM_MP46_01.mp3")), "preview file")
        path, man = musicpack.export(d["id"])
        check(len(man["tracks"]) == 20 and os.path.exists(path), "export")
        raises(lambda: musicpack.convert(zdata, "again.zip", into=d["id"]), "already in the draft", "same tracks twice refused")
        edited_export_bytes(d, path, s, tmp, hdr)
        # XMA tracks into the library
        xwb = files["data/sound/BGM_MP46_09.xwb"]
        t = xmatracks.import_xma(xwb, "song.xwb", "My XMA song")
        check(t and t["codec"] == "XMA" and t["cue"].startswith("BGM_U_MY_XMA_SONG_"), "XMA bank imported (%s)" % t)
        wb = xact.read_wavebank(open(os.path.join(music.ROOT, t["cue"] + ".xwb"), "rb").read())
        check(wb.name == t["cue"] and wb.entries[0].data == xact.read_wavebank(xwb).entries[0].data, "renamed, sound kept")
        sb = xact.read_soundbank(open(os.path.join(music.ROOT, t["cue"] + ".xsb"), "rb").read())
        check([c.name for c in sb.cues] == [t["cue"]] and sb.wavebank_names == [t["cue"]], "sound bank names the cue")
        raises(lambda: xmatracks.import_xma(xwb, "song.xwb", "My XMA song"), "", "same title twice: FileExistsError")
        d2 = musicpack.new_draft("Mixed")
        d2 = musicpack.add_library_track(d2["id"], t["cue"])
        check(d2["tracks"][0]["codec"] == "XMA", "library XMA track in a pack")
        raises(lambda: xmatracks.import_xma(files["data/sound/BGM_MP46_09.xsb"], "x.xsb"), "sound bank", ".xsb refused")
        # RIFF XMA2 (xma2encode's output) <-> entry
        e = xact.read_wavebank(xwb).entries[0]
        e2 = xmatracks.entry_from_riff(xmatracks.entry_to_riff(e))
        check(e2.data == e.data and e2.seek == e.seek and e2.loop_start == e.loop_start and e2.duration == e.duration,
              "XMA2 RIFF round trip")
        t2 = xmatracks.import_xma(xmatracks.entry_to_riff(e), "song.xma", "From an xma file")
        check(t2["codec"] == "XMA", "XMA2 file imported")
        raises(lambda: xmatracks.entry_from_riff(xmatracks.entry_to_riff(e).replace(b"seek", b"junk")), "seek table",
               "no seek table refused")
        # round 1 of reviews: music packs are ours (listed for the older PC build's prune, never official DLC)
        from hodlib import gamepaths
        check(gamepaths.OUR_PACKAGE_RE.match("HoDMusic_63") and not gamepaths.is_official("HoDMusic_63"),
              "HoDMusic_NN is one of ours")
        # a self-looping or oversized STFS chain is refused, fast
        import time as _t
        b = bytearray(live)
        e0 = next(e for e in s.files if e["path"] == "data/sound/BGM_MP46_01.xwb")
        ft = s._addr(s.ft_block) + e0["index"] * 0x40
        b[ft + 0x29:ft + 0x2C] = (0xFFFFFF).to_bytes(3, "little")   # block count: 16.7 million
        t0 = _t.time()
        s2 = stfs.Stfs(bytes(b))
        check(len(s2.read("data/sound/BGM_MP46_01.xwb")) == e0["size"] and _t.time() - t0 < 5, "huge block count capped")
        h = s._hash_entry(e0["start"])
        b = bytearray(live)
        b[h + 0x15:h + 0x18] = e0["start"].to_bytes(3, "big")   # next block = itself
        raises(lambda: stfs.Stfs(bytes(b)).read("data/sound/BGM_MP46_01.xwb"), "loops", "looping chain refused")
        # junk next to a pack is left out; a chapter zip is named as such
        zf = io.BytesIO()
        with zipfile.ZipFile(zf, "w") as z:
            for n, b2 in files.items():
                z.writestr(n, b2)
            z.writestr("readme.txt", b"hi")
            z.writestr("__MACOSX/._x", b"x")
            z.writestr("data/Thumbs.db", b"x")
        check(len(musicpack.read_source(zf.getvalue())) == 48, "readme and leftovers ignored")
        zf = io.BytesIO()
        with zipfile.ZipFile(zf, "w") as z:
            z.writestr("manifest.json", '{"format": 1}')
        raises(lambda: musicpack.read_source(zf.getvalue()), "chapter or game mod", "a .hodchapter is named")
        # XMA: shipped names refused
        raises(lambda: xmatracks.import_xma(xwb, "x.xwb", "x", cue="BGM_1_1"), "shipped", "shipped cue refused")
        # sound memory: OpenHoD's grows by itself; the stock game needs the game mod, which the warning names
        library.PATHS["exe"] = gamefiles.EXE
        check(music.heap_note(30_000_000) == "" and music.heap_note(300_000_000) != "",
              "OpenHoD holds 30 MB as it is, not 300 MB")
        gamefiles.use_stock()
        check(music.heap_needed(5_000_000) == 16 and music.heap_needed(6_000_000) == 32 and music.heap_needed(10 ** 9) is None,
              "heap sizes")
        check("Bigger sound and object memory" in music.heap_note(30_000_000) and "48 MiB" in music.heap_note(30_000_000),
              "heap note names the mod and size")
        big = dict(parsed["tracks"][0], bytes=30_000_000)
        check(musicpack.needs_heap([big]) == 48, "pack needs 48 MiB")
        dd = musicpack.new_draft("Big")
        meta = musicpack._clean_draft({"tracks": [dict(big, source="library")]}, dd["id"])
        check(meta["tracks"][0]["needs_heap"] == 48, "track row knows its heap")
        check(any("Bigger sound and object memory" in w for w in musicpack.draft_warnings(meta)), "draft warns about the mod")
        check(musicpack.read_manifest(out)["needs_sound_heap_mib"] == 16, "stock-sized pack needs nothing")
        # round 2: a track larger than the stock game holds goes into a pack (it needs the sound-heap mod)
        bigxwb = xwb + b"\0" * (70_000_000 - len(xwb))
        bigbanks = {"BGM_BIG_01": (files["data/sound/BGM_MP46_09.xsb"], bigxwb)}
        bout = os.path.join(tmp, "big.hodmusic")
        bm = musicpack.write_hodmusic(bout, {"title": "Big"}, [dict(parsed["tracks"][8], cue="BGM_BIG_01")], bigbanks, {})
        check(bm["needs_sound_heap_mib"] == music.heap_needed(70_000_000) and musicpack.read_manifest(bout)["cues"] == ["BGM_BIG_01"],
              "a 70 MB track exports and reads back")
        os.remove(bout)
        # an export that fails its check leaves no file
        dbad = musicpack.new_draft("Broken")
        old_read = musicpack.read_hodmusic
        musicpack.read_hodmusic = lambda p: (_ for _ in ()).throw(musicpack.MusicPackError("forced"))
        try:
            musicpack.add_library_track(dbad["id"], t["cue"])
            raises(lambda: musicpack.export(dbad["id"]), "forced", "failed export raises")
            check(not [f for f in os.listdir(musicpack.EXPORTS) if f.startswith("Broken")], "failed export leaves no file")
        finally:
            musicpack.read_hodmusic = old_read
        # round 3: a small hostile zip can't make the tools read gigabytes; a compressed bank in a .hodmusic is refused
        bomb = io.BytesIO()
        with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b2 in files.items():
                z.writestr("p/" + n, b2)
            for k in range(3):
                z.writestr("p/x/junk%d.bin" % k, b"\0" * (64 << 20))   # (not a pack file: never read)
        t0 = _t.time()
        check(len(musicpack.parse_files(musicpack.read_source(bomb.getvalue()))["tracks"]) == 20,
              "unknown files outside data/ are left out, never read")
        bz = io.BytesIO()
        with zipfile.ZipFile(bz, "w", zipfile.ZIP_DEFLATED) as z:
            for n, b2 in files.items():
                z.writestr(n, b2)
            z.writestr("data/arc/stage46_00.arc", bytes(64 << 20))   # (a chapter's file: named, never read)
        raises(lambda: musicpack.parse_files(musicpack.read_source(bz.getvalue())), "not only music", "a chapter file named")
        check(_t.time() - t0 < 10, "bomb refused quickly (the junk is never inflated)")
        cz = io.BytesIO()
        with zipfile.ZipFile(out) as zin, zipfile.ZipFile(cz, "w", zipfile.ZIP_DEFLATED) as zo:
            for n in zin.namelist():
                zo.writestr(n, zin.read(n))
        raises(lambda: musicpack.read_hodmusic(cz.getvalue()), "compressed", "a deflated bank in a .hodmusic refused")
        # share packs: a PCM track's preview is made on import (no .wav copy in the pack)
        check(music.make_preview(t["cue"]) and os.path.exists(os.path.join(music.ROOT, t["cue"] + ".mp3")) or
              not xmatracks.ffmpeg_path(), "preview made from the bank")
        # round 5: share packs read through a bounded zip (an entry that inflates past its declared size stops early)
        import struct as _st, tracemalloc
        from hodlib import sharepack, ziputil
        sb = io.BytesIO()
        with zipfile.ZipFile(sb, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", "{}")
            z.writestr("project.json", "{}")
            z.writestr("music/BGM_U_X.xwb", bytes(64 << 20))
        raw = bytearray(sb.getvalue())
        zz = zipfile.ZipFile(io.BytesIO(bytes(raw)))
        lh = zz.getinfo("music/BGM_U_X.xwb").header_offset
        _st.pack_into("<I", raw, lh + 22, 100)
        k = raw.find(b"music/BGM_U_X.xwb", raw.find(b"PK\x01\x02"))
        _st.pack_into("<I", raw, k - 46 + 24, 100)
        bz = ziputil.BoundedZip(io.BytesIO(bytes(raw)))
        tracemalloc.start()
        try:
            bz.read("music/BGM_U_X.xwb")
            check(False, "a lying share-pack entry was read")
        except ziputil.ZipLimitError:
            pass
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        check(peak < 8 << 20, "share-pack read stays small (%.1f MB)" % (peak / 1e6))
        check(issubclass(ziputil.ZipLimitError, ValueError), "share-pack import reports it as a damaged pack")
        # round 6: an entry named many times is inflated once; a budget stops a pack reading more in all
        rz = io.BytesIO()
        with zipfile.ZipFile(rz, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("tilesets/t/tiles.png", bytes(4 << 20))
            z.writestr("other.bin", bytes(4 << 20))
        bz2 = ziputil.BoundedZip(io.BytesIO(rz.getvalue()), budget=6 << 20)
        first = bz2.read("tilesets/t/tiles.png")
        check(all(bz2.read("tilesets/t/tiles.png") is first for _ in range(50)), "one entry read 50 times is inflated once")
        raises(lambda: bz2.read("other.bin"), "too large", "the budget stops reads past it (before inflating)")
        # round 7: a wave bank whose entries claim the same data many times is refused, not copied over and over
        good = bytearray(files["data/sound/BGM_MP46_09.xwb"])
        segs = [_st.unpack_from(">II", good, 0x0C + 8 * i) for i in range(5)]
        o = segs[0][0]
        _st.pack_into(">I", good, o + 4, 4000)   # (entry count: 4000 entries all over one 600 KB wave)
        raises(lambda: xact.read_wavebank(bytes(good)), "damaged wave bank", "faked entry count refused")
        check(xact.read_wavebank(files["data/sound/BGM_MP46_09.xwb"]).entries[0].fmt.tag == xact.TAG_XMA, "real bank still reads")
        # round 8: entry names with no size, and text banks whose counts point everywhere, are refused
        named = bytearray(files["data/sound/BGM_MP46_09.xwb"])
        _st.pack_into(">I", named, o, _st.unpack_from(">I", named, o)[0] | xact.WBF_ENTRYNAMES)
        _st.pack_into(">I", named, o + 0x4C, 0)   # (name_size 0: "read to the next NUL" for every entry)
        raises(lambda: xact.read_wavebank(bytes(named)), "damaged wave bank", "entry names with no size refused")
        evil = bytearray(0x40)
        evil[0:4] = b"TXRC"
        _st.pack_into(">5I", evil, 8, 0xFFFFFFFF, 0x20, 0x24, 0x28, 0x30)
        _st.pack_into(">HH", evil, 0x20, 1, 0)
        _st.pack_into(">HH", evil, 0x24, 0xFFFF, 0)
        raises(lambda: txrc.read(bytes(evil)), "damaged TXRC", "a text bank claiming 4 billion files is refused")
        raises(lambda: txrc.read_group(bytes(evil), 0, 0, 200), "damaged TXRC", "its strings past the file are refused")
        real = files[[k for k in files if k.endswith("_en.txrc")][0]]
        check(txrc.read_group(real, 0, 12, 200) == txrc.read(real)[1][0][12], "the title reader gives the same titles")
        # round 9: a cue written as a number is kept as text; a PCM entry with no channels is refused, not divided by
        check(musicpack._clean_track({"cue": 123})["cue"] == "123", "a numeric cue comes back as text")
        e0 = xact.WaveEntry(xact.MiniFormat.from_u32(0), b"\0" * 64, 0, 0, 0, 0, 0)
        check(e0.fmt.tag == xact.TAG_PCM and e0.fmt.channels == 0, "(a PCM entry with no channels)")
        raises(lambda: e0.pcm_samples(), "no channels", "no channels is a damaged entry")
        # round 11: a zip listing very many entries is refused from its end record; a broken title is still written
        many = io.BytesIO()
        with zipfile.ZipFile(many, "w") as mz:
            mz.writestr("manifest.json", "{}")
            for k in range(1100):
                mz.writestr("package/%s%d" % ("x" * 300, k), b"")   # (a file list larger than 1024 entries can need)
        raises(lambda: musicpack.read_hodmusic(many.getvalue()), "file list", "a huge file list refused before zipfile reads it")
        surr = os.path.join(tmp, "surrogate.hodmusic")
        pf = musicpack.parse_files(files)
        musicpack.write_hodmusic(surr, {"title": "a\ud800b", "author": "\udfff"}, pf["tracks"], pf["banks"], {})
        check(musicpack.read_manifest(surr)["title"] == "a?b", "a lone surrogate in a title is written as ?")
        dup = dict(files)
        dup["data/sound/bgm_mp46_09.XWB"] = files["data/sound/BGM_MP46_09.xwb"]
        raises(lambda: musicpack.parse_files(dup), "different case", "the same file twice in different case refused")
        # round 14: damaged deflate data (zlib.error) is a damaged pack, never an unexpected error
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as zz:
            zz.writestr("pack/000info/package07.dat", b"PackageInfo\r\n" * 50)
            zz.writestr("pack/data/sound/bgm07_def.dat", b"\0" * 36 * 5)
        raw = bytearray(zb.getvalue())
        info = zipfile.ZipFile(io.BytesIO(bytes(raw))).getinfo("pack/data/sound/bgm07_def.dat")
        start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
        raw[start:start + 4] = b"\xff\xff\xff\xff"   # (an invalid deflate block)
        raises(lambda: musicpack.read_source(bytes(raw), "x.zip"), "can't be read", "damaged deflate data is a damaged zip")
        # round 15: whatever zipfile raises on a damaged file list (here: a zip version it doesn't know) is a damaged pack
        vb = bytearray(zb.getvalue())
        cd = vb.rfind(b"PK\x01\x02")
        vb[cd + 6:cd + 8] = (181).to_bytes(2, "little")   # ("version needed to extract": 18.1)
        raises(lambda: musicpack.read_source(bytes(vb), "x.zip"), "can't be read", "an unknown zip version is a damaged zip")
        raises(lambda: musicpack.read_hodmusic(bytes(vb)), "hodmusic", "and not a .hodmusic either")
        # round 16: a few bytes of MIDI holding a 45-minute note are refused before anything is rendered or allocated
        import import_music
        trk = b"\x00\x90\x3c\x64" + b"\x81\x9e\x94\x00" + b"\x80\x3c\x00" + b"\x00\xff\x2f\x00"   # (note on, 2,592,000 ticks, off)
        long_mid = b"MThd" + _st.pack(">IHHH", 6, 0, 1, 480) + b"MTrk" + _st.pack(">I", len(trk)) + trk
        raises(lambda: import_music.midi_seconds(long_mid), "30 minutes", "a 45-minute MIDI is refused up front")
        raises(lambda: import_music.synth_midi(long_mid), "30 minutes", "and the built-in synth refuses it too")
        # round 17: thousands of held notes, and a damaged header, are refused before rendering
        many = b"".join(b"\x00\x90" + bytes([36 + i % 60, 64]) for i in range(1000)) + b"\x83\xc2\x00\x80\x24\x00"
        many += b"".join(b"\x00\x80" + bytes([36 + i % 60, 0]) for i in range(1, 1000)) + b"\x00\xff\x2f\x00"
        many_mid = b"MThd" + _st.pack(">IHHH", 6, 0, 1, 480) + b"MTrk" + _st.pack(">I", len(many)) + many
        raises(lambda: import_music.checked_notes(many_mid), "far more notes", "1000 notes held 60 s are refused up front")
        div0 = b"MThd" + _st.pack(">IHHH", 6, 0, 1, 0) + long_mid[14:]
        raises(lambda: import_music.checked_notes(div0), "damaged MIDI", "a MIDI with timing 0 is a damaged file")
        # a track edited after import: its loop (XMA on the 128-sample grid) and in-game volume, applied to its banks
        xsb, xwb = files["data/sound/BGM_MP46_09.xsb"], files["data/sound/BGM_MP46_09.xwb"]
        info = musicpack.bank_info(xsb, xwb)
        check(info["codec"] == "XMA" and info["grid"] == 128 and info["loop"], "a converted XMA track's loop is read (%s)" % info)
        x2, w2, notes = musicpack.apply_edit(xsb, xwb, {"loop": True, "loop_start_s": 1.001, "loop_end_s": 9.999, "gain_db": 6})
        i2 = musicpack.bank_info(x2, w2)
        r2 = i2["rate"]
        check(round(i2["loop_start_s"] * r2) % 128 == 0 and round((i2["loop_end_s"] - i2["loop_start_s"]) * r2) % 128 == 0,
              "XMA loop points land on the 128-sample grid (%s)" % i2)
        check(abs(i2["loop_start_s"] - 1.001) < 0.003 and abs(i2["loop_end_s"] - 9.999) < 0.006, "close to what was asked")
        check(abs(i2["cue_db"] - info["cue_db"] - 6) < 0.5 and not notes, "+6 dB goes into the in-game volume (%s)" % i2["cue_db"])
        check(xact.read_wavebank(w2).entries[0].data == xact.read_wavebank(xwb).entries[0].data, "the audio itself is untouched")
        x3, w3, _ = musicpack.apply_edit(xsb, xwb, {"loop": False})
        check(not musicpack.bank_info(x3, w3)["loop"], "loop off: the track plays once")
        x4, w4, _ = musicpack.apply_edit(xsb, xwb, {"gain_db": 40})
        check(musicpack.bank_info(x4, w4)["cue_db"] <= 12.1, "the gain stops at what the game's volume allows")
        raises(lambda: musicpack.apply_edit(xsb, xwb, {"loop": True, "loop_start_s": 5, "loop_end_s": 9999}), "outside",
               "a loop past the track's end is refused")
        check(musicpack._clean_edit({"loop": True, "loop_start_s": float("nan"), "gain_db": "x"}) ==
              {"loop": True, "loop_start_s": None, "loop_end_s": None, "gain_db": 0.0}, "a damaged edit is cleaned")
        check(abs(musicpack.cue_db(180)) < 0.05 and abs(musicpack.cue_db(255) - 6.0) < 0.05, "XACT volume bytes: 180 = 0 dB, 255 = +6 dB")
        # loop editor: a loop end set on the browser's preview, a few ms past the import's own decode, is the end;
        # a gain that is no number is refused
        tune = os.path.join(tmp, "tune.wav")
        import numpy as _np
        import_music.write_wav(tune, (_np.sin(_np.arange(44100 * 3) / 20.0)[:, None].repeat(2, 1) * 8000).astype("<i2"), 44100)
        cue = "BGM_U_LOOPEND_TEST_0"
        try:
            t = music.import_upload(open(tune, "rb").read(), "tune.wav", "loop end test", cue=cue, preset="standard",
                                    loop=True, loop_start=1.0, loop_end=3.02, overwrite=True)
            check(abs(t["loop_end_s"] - t["seconds"]) < 0.001 and abs(t["loop_start_s"] - 1.0) < 0.01,
                  "a loop end 20 ms past the end is the end (%s..%s of %s)" % (t["loop_start_s"], t["loop_end_s"], t["seconds"]))
            raises(lambda: music.import_upload(open(tune, "rb").read(), "tune.wav", "loop end test", cue=cue,
                                               loop=True, loop_end=3.5, overwrite=True), "outside", "a loop end far past the end is refused")
            raises(lambda: music.import_upload(open(tune, "rb").read(), "tune.wav", "loop end test", cue=cue,
                                               volume_db=float("nan"), overwrite=True), "gain", "a gain that is no number is refused")
        finally:
            music.remove(cue)
        # no encoder set up (neither XACT nor xma2encode): a clear refusal
        if not xmatracks.any_encoder()["found"]:   # (XACT counts too)
            raises(lambda: xmatracks.encode(b"x", "a.mp3"), "Xbox 360 SDK", "no encoder: says where to get one")
        raises(lambda: xmatracks.set_encoder(os.path.join(tmp, "notepad.exe")), "xma2encode.exe", "wrong encoder refused")
    finally:
        music.ROOT, musicpack.DRAFTS, musicpack.EXPORTS = old_root, old_drafts, old_exports
        shutil.rmtree(tmp, ignore_errors=True)
    print("music packs: %d passed, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
