"""Offline test: missing previews built once ffmpeg exists (library XMA tracks and carried tracks of drafts), the
no-preview warning's wording and count, the save backups kept to the newest few, and tracks imported, replaced and
removed (names, packs that use them, share packs, Play, WAV kinds, failed writes). No ffmpeg or game needed (the
decoding is replaced).

  .venv/Scripts/python.exe -I tools/hodlib/test_music_leftovers.py
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import build_package, chapterpack, library, music, musicpack, saveio, savemusic, sharepack, xact, xmatracks  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def says(fn, text, what):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        check(text in str(e), "%s (said: %s: %s)" % (what, type(e).__name__, e))
        return
    check(False, what + " (nothing raised)")


def wav(seconds, step=10.0, kind="16", rate=22050):
    """A mono WAV of a sine; kind: 16, 24, 32, float, ext (16-bit extensible)."""
    import numpy as np
    s = np.sin(np.arange(int(seconds * rate)) / step) * 12000
    i32 = (s * 65536).astype("<i4")
    data = {"24": i32.view("u1").reshape(-1, 4)[:, 1:].tobytes(), "32": i32.tobytes(),
            "float": (s / 32768).astype("<f4").tobytes()}.get(kind, (i32 >> 16).astype("<i2").tobytes())
    bits = {"24": 24, "32": 32, "float": 32}.get(kind, 16)
    fmt = struct.pack("<HHIIHH", {"float": 3, "ext": 0xFFFE}.get(kind, 1), 1, rate, rate * bits // 8, bits // 8, bits)
    if kind == "ext":
        fmt += struct.pack("<HHIH", 22, 16, 4, 1) + bytes.fromhex("000000001000800000aa00389b71")
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def track_names():
    """Two songs never share a name because their titles start alike or are in another script."""
    a = music.import_upload(wav(1), "a.wav", "Castlevania Symphony 01 Dracula")
    b = music.import_upload(wav(1, 20), "b.wav", "Castlevania Symphony 02 Lost Painting")
    jp = [music.import_upload(wav(1), "c.wav", t)["cue"] for t in ("\u60aa\u9b54\u57ce", "\u6708\u4e0b", "\u0422\u0435\u043c\u0430")]
    cues = [a["cue"], b["cue"]] + jp
    check(len(set(cues)) == 5 and all(music.CUE_RE.match(c) and len(c) <= 31 for c in cues), "five names (%s)" % cues)
    says(lambda: music.import_upload(wav(1), "a.wav", "Castlevania Symphony 01 Dracula"), a["cue"], "the same title again: asks")
    music.remove(a["cue"])
    music.remove(b["cue"])
    check(music.import_cue("Castlevania Symphony 02 Lost Painting") == b["cue"], "the name comes from the title alone")
    check(music.import_cue("Boss 1") == music.cue_for("Boss 1"), "a short title keeps its plain name")
    # a track from before (the short name): its title still means that track, another title doesn't
    old = music.cue_for("Castlevania Symphony 03 Old")
    music.import_upload(wav(1), "o.wav", "Castlevania Symphony 03 Old", cue=old)
    check(music.import_cue("castlevania symphony 03 old") == old, "an older track keeps its name")
    check(music.import_cue("Castlevania Symphony 04 New") != old, "another title does not take it")
    music.import_upload(wav(1), "m.wav", "My song")
    check(music.import_cue("My-song!") != music.cue_for("My song"), "titles that differ only in signs are two tracks")
    for t in music.list_tracks():
        if t["cue"].startswith("BGM_U_"):
            music.remove(t["cue"])


def replaced_and_removed():
    """A pack whose library track is imported again or removed."""
    a = music.import_upload(wav(20), "a.wav", "Song", preset="max")
    cue, d = a["cue"], musicpack.new_draft("P")
    d = musicpack.add_library_track(d["id"], cue)
    edit = {"loop": True, "loop_start_s": 2, "loop_end_s": 5, "gain_db": 6}
    row = lambda: musicpack.load_draft(d["id"])["tracks"][0]  # noqa: E731
    musicpack.save_draft(d["id"], dict(d, tracks=[{"cue": cue, "title": "Mine", "source": "library", "edit": edit}]))
    check(row().get("edit", {}).get("gain_db") == 6, "an edit is kept")
    music.import_upload(wav(20), "a.wav", "Song", preset="max", overwrite=True)
    page = musicpack.load_draft(d["id"])
    check(row().get("edit", {}).get("gain_db") == 6, "the same audio again: the edit stays")
    music.import_upload(wav(8, 30), "b.wav", "Song", loop_start=1.0, loop_end=7.0, overwrite=True)
    now = musicpack.load_draft(d["id"])
    t = now["tracks"][0]
    check((t["seconds"], t["rate"], t["title"]) == (7.0, 22050, "Mine") and "edit" not in t, "other audio: a fresh row, no edit (%s)" % t)
    check(any('"Mine" was imported again' in w for w in now["warnings"]), "and it is said")
    saved = musicpack.save_draft(d["id"], page)   # (a page opened before the replacing saves what it has)
    check("edit" not in saved["tracks"][0], "a page's old copy does not bring the edit back")
    p, _ = musicpack.export(d["id"])
    man, _f, parsed = musicpack.read_hodmusic(p)
    check(abs(musicpack.bank_info(*parsed["banks"][cue])["loop_start_s"] - 1.0) < 0.01, "the new loop is exported")
    now["tracks"][0]["edit"] = dict(edit, loop_end_s=6)
    check(musicpack.save_draft(d["id"], now)["tracks"][0].get("edit", {}).get("loop_end_s") == 6, "a new edit is kept")
    # a page that still has the old sound: its edit is dropped once and said until its Edit is saved again
    stale = musicpack.load_draft(d["id"])
    music.import_upload(wav(9, 50), "c.wav", "Song", overwrite=True)
    said = lambda x: any("was imported again" in w for w in x["warnings"])  # noqa: E731
    r = musicpack.save_draft(d["id"], stale)
    new = music.track(cue)["audio"]
    check("edit" not in r["tracks"][0] and said(r) and r["tracks"][0]["audio"] == new, "the save says it dropped the edit, and which sound it is now")
    other = music.import_upload(wav(1, 60), "o.wav", "Other")["cue"]
    r = musicpack.add_library_track(d["id"], other)
    check(said(r) and said(musicpack.load_draft(d["id"])), "another track added: still said")
    row1 = {"cue": cue, "title": "Mine", "source": "library", "audio": new}
    r = musicpack.save_draft(d["id"], dict(r, tracks=[row1]))
    check(said(r), "a page that has not heard of it: still said")
    r = musicpack.save_draft(d["id"], dict(r, tracks=[dict(row1, edit=dict(edit, loop_end_s=6))]))
    check(r["tracks"][0].get("edit", {}).get("loop_end_s") == 6 and not said(r), "an edit for the new sound is kept, nothing more to say")
    stale["tracks"][0]["edit"] = dict(edit)
    musicpack.save_draft(d["id"], stale)
    r = musicpack.save_draft(d["id"], dict(r, tracks=[dict(row1, edit_dropped=False)]))
    check(not said(r) and not said(musicpack.load_draft(d["id"])), "left as imported: nothing more to say")
    music.import_upload(wav(8, 30), "b.wav", "Song", loop_start=1.0, loop_end=7.0, overwrite=True)
    musicpack.save_draft(d["id"], dict(r, tracks=[{"cue": cue, "title": "Mine", "source": "library", "edit": dict(edit, loop_end_s=6)}]))
    # removed from the library: only the export needs it
    music.remove(cue)
    gone = musicpack.load_draft(d["id"])
    check(gone["tracks"][0].get("missing") and any("no longer in your music library" in w for w in gone["warnings"]), "shown as missing")
    s = musicpack.save_draft(d["id"], dict(gone, title="Renamed"))
    check(s["title"] == "Renamed" and s["tracks"][0]["cue"] == cue and s["tracks"][0]["seconds"] == 7.0, "the pack can be saved")
    says(lambda: musicpack.export(d["id"]), "no longer in your music library", "its export is refused")
    says(lambda: musicpack.save_draft(d["id"], dict(gone, tracks=[{"cue": "BGM_U_NEVER", "source": "library"}])), "not in your music library",
         "a track that never was in it is refused")
    music.import_upload(wav(8, 30), "b.wav", "Song", loop_start=1.0, loop_end=7.0)
    back = row()
    check(not back.get("missing") and back.get("edit"), "imported again: there again, with its edit")


def failed_writes():
    """A disk that fills up while a track is replaced leaves the old one whole; a cut-off bank never gets out."""
    a = music.import_upload(wav(3), "a.wav", "Disk")
    cue = a["cue"]
    files = lambda: {f: open(os.path.join(music.ROOT, f), "rb").read() for f in sorted(os.listdir(music.ROOT)) if cue in f}  # noqa: E731
    before = files()
    im = xmatracks._import_music()
    real = im.write_wav, json.dump, os.replace

    def full(*_a, **_k):
        raise OSError(28, "No space left on device")
    for where in ("wav", "json", "move"):
        if where == "wav":
            im.write_wav = full
        elif where == "json":
            music.json.dump = full
        else:
            os.replace = lambda x, y: full() if y.endswith(cue + ".json") and "old" not in os.path.dirname(x)[-4:] else real[2](x, y)
        try:
            says(lambda: music.import_upload(wav(4, 30), "b.wav", "Disk", overwrite=True), "No space", "a full disk is said")
        finally:
            im.write_wav, json.dump, os.replace = real
        check(files() == before and not [f for f in os.listdir(music.ROOT) if f.startswith("new_")],
              "the old track is whole after a failed %s, nothing left over" % where)
    # its preview is still being sent (a paused player): Windows lets nobody move or delete it, the track goes in all the same
    w = os.path.join(music.ROOT, cue + ".wav")
    with open(w, "rb") as playing:
        playing.read(100)
        real_time = chapterpack.time.sleep
        chapterpack.time.sleep = lambda _s: None
        try:
            t = music.import_upload(wav(5, 40), "c.wav", "Disk", overwrite=True)
            check(t["seconds"] == 5.0 and music.track(cue)["seconds"] == 5.0 and os.path.getsize(w) == 44 + 5 * 22050 * 4,
                  "replaced while it plays, with the new preview")
            json.dump = full
            now = files()
            says(lambda: music.import_upload(wav(2, 40), "c.wav", "Disk", overwrite=True), "No space", "a full disk while it plays")
            json.dump = real[1]
            check(files() == now, "and nothing changed")
            e = xact.WaveEntry(xact.MiniFormat(xact.TAG_XMA, 2, 48000, 4, 1), b"\1" * 4096, 48000, 0, 48000, seek=[48000])
            check(xmatracks.save_track(cue, "Disk", e, "x.xwb", "test", overwrite=True)["codec"] == "XMA" and
                  not musicpack._library_preview(cue), "an XMA track without a preview: the old sound is not played for it")
        finally:
            chapterpack.time.sleep, json.dump = real_time, real[1]
    music.import_upload(wav(3), "a.wav", "Disk", overwrite=True)
    d = musicpack.add_library_track(musicpack.new_draft("Cut")["id"], cue)
    p = os.path.join(music.ROOT, cue + ".xwb")
    open(p, "wb").write(before[cue + ".xwb"][:9000])
    says(lambda: musicpack.export(d["id"]), "is damaged in your music library", "a cut-off bank is not exported")
    says(lambda: music.package_tracks([cue]), "is damaged", "nor built into a level")
    # an XMA track replaces a PCM one the same way
    e = xact.WaveEntry(xact.MiniFormat(xact.TAG_XMA, 2, 48000, 4, 1), b"\1" * 4096, 48000, 0, 48000, seek=[48000])
    t = xmatracks.save_track(cue, "Disk", e, "x.xwb", "test", overwrite=True)
    check(t["codec"] == "XMA" and not os.path.exists(os.path.join(music.ROOT, cue + ".wav")) and music.package_tracks([cue]),
          "an XMA track in its place, the old preview gone")


def wav_kinds():
    """WAV files read without ffmpeg."""
    import numpy as np
    im = xmatracks._import_music()
    p = os.path.join(music.ROOT, "in.wav")

    def read(b):
        with open(p, "wb") as f:
            f.write(b)
        return im.read_wav(p)
    want, _r = read(wav(1))
    for kind in ("24", "32", "float", "ext"):
        got, rate = read(wav(1, kind=kind))
        check(rate == 22050 and got.shape == want.shape and int(np.abs(got.astype(int) - want).max()) <= 1, "a %s WAV is read" % kind)
    whole = wav(1)
    check(len(read(whole[:-1])[0]) == len(want) - 1, "a WAV cut in a sample: its whole samples")
    zero = whole[:22] + b"\0\0" + whole[24:]
    for what, b in (("no audio part", whole[:36]), ("a cut-off format", whole[:30]), ("no format", b"RIFF\4\0\0\0WAVE"), ("no channels", zero)):
        says(lambda b=b: read(b), "that WAV file is damaged", what)
    says(lambda: read(whole[:44]), "holds no audio", "an empty WAV")
    says(lambda: read(whole[:20] + b"\x11\0" + whole[22:]), "needs ffmpeg", "a compressed WAV names ffmpeg")
    os.remove(p)


def zone_tracks(tmp):
    """The tracks of a level's music zones go with it: in its share pack, and out of Play's copy when installed."""
    s, z = (music.import_upload(wav(1, k), "a.wav", t)["cue"] for t, k in (("Stage", 10), ("Zone", 20)))
    keep = sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS, library.CONTENT
    try:
        sharepack.PROJECTS = os.path.join(tmp, "projects")
        sharepack.ASSETS, sharepack.MUSIC = os.path.join(sharepack.PROJECTS, "assets"), music.ROOT
        sharepack.EXPORTS, library.CONTENT = os.path.join(tmp, "out"), os.path.join(tmp, "content")
        os.makedirs(sharepack.ASSETS)
        zones = [{"x": 0, "y": 0, "w": 99, "h": 99, "cue": z}, {"x": 99, "y": 0, "w": 99, "h": 99, "cue": "BGM_1_B1"}]
        level = {"name": "L", "id": "a" * 32, "bgm": s, "bgm_boss": "", "width": 10, "height": 10, "tilesets": [], "music_zones": zones}
        json.dump(level, open(os.path.join(sharepack.PROJECTS, "L.json"), "w"))
        data = open(sharepack.export("L"), "rb").read()
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        check("music/%s.xwb" % z in names and not any("BGM_1_B1" in n for n in names), "the zone's track is in the share pack")

        def cues(blob):
            r = sharepack.import_pack(blob)
            j = json.load(open(os.path.join(sharepack.PROJECTS, r["project"] + ".json")))
            return j["bgm"], [q["cue"] for q in j["music_zones"]], r["skipped"]
        keep_banks = {f: open(os.path.join(music.ROOT, f), "rb").read() for f in os.listdir(music.ROOT) if z in f}
        for c in (s, z):
            music.remove(c)
        check(cues(data) == (s, [z, "BGM_1_B1"], []) and music.track(z) and music.package_tracks([s, z]), "imported with both tracks")
        check(music.track(z)["audio"] and music.track(z)["audio"] == music.audio_id(keep_banks[z + ".xwb"]), "a shared track keeps which sound it is")
        b = io.BytesIO()   # (a pack from before: without the zone's track)
        with zipfile.ZipFile(b, "w") as out, zipfile.ZipFile(io.BytesIO(data)) as src:
            for n in src.namelist():
                if z not in n:
                    out.writestr(n, src.read(n))
        check(cues(b.getvalue()) == (s, [z, "BGM_1_B1"], []), "an older pack, the track here already: it stays")
        b2 = io.BytesIO()   # (and one whose stage plays the zone's track too)
        with zipfile.ZipFile(b2, "w") as out, zipfile.ZipFile(io.BytesIO(b.getvalue())) as src:
            for n in src.namelist():
                blob = src.read(n)
                out.writestr(n, json.dumps(dict(json.loads(blob), bgm=z)) if n == "project.json" else blob)
        check(cues(b2.getvalue())[:2] == ("BGM_1_1", [z, "BGM_1_B1"]), "its zone keeps the track that is here")
        music.import_upload(wav(1, 33), "a.wav", "Zone", overwrite=True)
        bgm, got, skipped = cues(data)
        check(bgm == s and got == ["BGM_1_B1"] and any(z in x and "different track" in x for x in skipped), "another track of that name: said (%s)" % skipped)
        music.remove(z)
        bgm, got, skipped = cues(b.getvalue())
        check(bgm == s and got == ["BGM_1_B1"] and any(z in x and "incomplete" in x for x in skipped), "an older pack, no such track: said (%s)" % skipped)
        for f, blob in keep_banks.items():
            open(os.path.join(music.ROOT, f), "wb").write(blob)
        # Play: an installed level has both tracks already
        inst = os.path.join(library.CONTENT, "HoDMod_40")
        os.makedirs(os.path.join(inst, "000info"))
        os.makedirs(os.path.join(inst, "data", "sound"))
        open(os.path.join(inst, "000info", "package40.dat"), "wb").write(b"PackageInfo\r\n")
        for c in (s, z):
            for ext in (".xsb", ".xwb"):
                shutil.copyfile(os.path.join(music.ROOT, c + ext), os.path.join(inst, "data", "sound", c + ext))
        check(build_package.music_elsewhere(level) == [s, z], "Play leaves out the stage's and the zone's track")
        check(build_package.music_elsewhere(level, skip_folder="HoDMod_40") == [], "Play's own copy does not count")
        music.import_upload(wav(1, 44), "a.wav", "Zone", overwrite=True)
        says(lambda: build_package.music_elsewhere(level), "another version", "an older version of a zone's track is refused")
        src = open(os.path.join(os.path.dirname(HERE), "editor", "server.py"), encoding="utf-8").read()
        check("elsewhere = build_package.music_elsewhere(project, skip_folder=test_folder)" in src, "Play asks it")
    finally:
        sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS, library.CONTENT = keep


def header_write(tmp):
    """A header that can't be written leaves the installed pack's own as it was."""
    cue = music.import_upload(wav(1), "a.wav", "Head")["cue"]
    d = musicpack.add_library_track(musicpack.new_draft("Head")["id"], cue)
    p, _ = musicpack.export(d["id"])
    c, h, tpl = (os.path.join(tmp, x) for x in ("hc", "hh", "tpl"))
    open(tpl, "wb").write(b"\0" * chapterpack.HEADER_SIZE)
    musicpack.install(p, c, h, 60, tpl)
    was = open(os.path.join(h, "HoDMusic_60.header"), "rb").read()

    class Full:
        def __init__(self, f):
            self.f = f

        def write(self, _b):
            raise OSError(28, "No space left on device")

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            self.f.close()
    saveio.open = lambda q, m="r", *a, **k: Full(open(q, m, *a, **k)) if ".header" in str(q) and "w" in m else open(q, m, *a, **k)
    try:
        says(lambda: musicpack.install(p, c, h, 60, tpl), "No space", "a full disk is said")
    finally:
        del saveio.open
    check(open(os.path.join(h, "HoDMusic_60.header"), "rb").read() == was and os.listdir(h) == ["HoDMusic_60.header"] and
          os.listdir(c) == ["HoDMusic_60"], "the installed pack and its header are as they were")


def menu_music():
    """A level that names the menus' music (BGM_001 to BGM_012) plays BGM_1_1 instead of nothing."""
    old = {"bgm": "BGM_003", "bgm_boss": "BGM_012", "music_zones": [{"cue": "BGM_001", "x": 1}, {"cue": "BGM_2_1", "x": 2}]}
    new, notes = music.without_menu_music(old)
    check(new["bgm"] == "BGM_1_1" and new["bgm_boss"] == "" and [z["cue"] for z in new["music_zones"]] == ["BGM_2_1"] and len(notes) == 3,
          "menu music: the stage gets BGM_1_1, the boss the stage's, the zone goes, each said: %s" % notes)
    check(old["bgm"] == "BGM_003" and len(old["music_zones"]) == 2, "menu music: the project given isn't changed")
    for p in ({"bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1", "music_zones": []}, {"bgm": None}, {"bgm": "BGM_U_MINE_1", "bgm_boss": ""}):
        check(music.without_menu_music(p) == (p, []), "menu music: %s stays as it is" % p)
    check(not music.TABLE_CUES & music.MENU_CUES and len(music.TABLE_CUES) == 17 and len(music.MENU_CUES) == 12, "menu music: the game's 29 banks, each once")


def main():
    tmp = tempfile.mkdtemp(prefix="leftover_")
    keep_dirs = music.UPLOADS, musicpack.EXPORTS
    keep = (music.ROOT, musicpack.DRAFTS, musicpack._preview, music.make_preview, xmatracks.ffmpeg_path)
    try:
        music.ROOT = os.path.join(tmp, "music")
        musicpack.DRAFTS = os.path.join(tmp, "packs")
        os.makedirs(music.ROOT)
        info = {"cue": "BGM_U_TEST_A", "title": "A", "file": "a.xwb", "preset": "xma", "codec": "XMA", "rate": 48000,
                "channels": 2, "seconds": 10, "loop": True, "bytes": 1000, "fits": True, "source": "x",
                "preview": "", "warning": "no preview (ffmpeg is missing or could not decode it): the track still plays"}
        json.dump(info, open(os.path.join(music.ROOT, "BGM_U_TEST_A.json"), "w"))
        info2 = dict(info, cue="BGM_U_TEST_B", title="B", codec="PCM", preview="wav", warning="")
        json.dump(info2, open(os.path.join(music.ROOT, "BGM_U_TEST_B.json"), "w"))
        pid = "0123456789ab"
        os.makedirs(os.path.join(musicpack.DRAFTS, pid, "sound"))
        trk = lambda cue, prev: {"cue": cue, "title": cue, "seconds": 5, "rate": 48000, "channels": 2, "codec": "XMA",  # noqa: E731
                                 "loop": False, "bytes": 100, "source": "carried", "preview": prev}
        json.dump({"id": pid, "title": "P", "tracks": [trk("BGM_U_CARRY_1", False), trk("BGM_U_CARRY_2", True),
                                                       trk("BGM_U_CARRY_3", False)]},
                  open(os.path.join(musicpack.DRAFTS, pid, "pack.json"), "w"))
        for c in ("BGM_U_CARRY_1", "BGM_U_CARRY_3"):
            open(os.path.join(musicpack.DRAFTS, pid, "sound", c + ".xwb"), "wb").write(b"x")

        xmatracks.ffmpeg_path = lambda: None
        check(musicpack.build_missing_previews() == 0, "no ffmpeg: nothing is built")

        # (converting a new pack leaves the draft lock free: another pack's save goes through, and a title saved to the
        # half-made pack stays)
        import threading
        parse, prev = musicpack.parse_files, musicpack._preview
        musicpack.parse_files = lambda files, source="": {"tracks": [trk("BGM_U_CONV_1", False)],
                                                          "banks": {"BGM_U_CONV_1": (b"s", b"w")}, "pictures": {}}
        seen = {}

        def during(did, cue, xwb):
            def save():
                mine = musicpack.load_draft(did)
                musicpack.save_draft(did, dict(mine, title="Renamed"))
                musicpack.new_draft("Other")
                seen["saved"] = True
            t = threading.Thread(target=save, daemon=True)
            t.start()
            t.join(5)
            seen["free"] = not t.is_alive()
            return False
        musicpack._preview = during
        try:
            d = musicpack.convert_files({}, "old.zip")
        finally:
            musicpack.parse_files, musicpack._preview = parse, prev
        check(seen.get("free") and seen.get("saved"), "a save does not wait for a new pack's conversion: %r" % seen)
        check(d["title"] == "Renamed" and [t["cue"] for t in d["tracks"]] == ["BGM_U_CONV_1"],
              "the converted pack keeps the title saved meanwhile and has its track: %r" % d)
        musicpack.delete_draft(d["id"])
        for x in musicpack.list_drafts():
            if x["title"] == "Other":
                musicpack.delete_draft(x["id"])
        w = musicpack.load_draft(pid)["warnings"]
        check(len(w) == 1 and "2 tracks" not in w[0] and "BGM_U_CARRY_1, BGM_U_CARRY_3 have no preview" in w[0]
              and "ffmpeg is missing" in w[0] and "Get ffmpeg" in w[0], "the warning says why and names both: %r" % w)
        d = musicpack.load_draft(pid)
        for i in range(5):   # (more than three: the count is told)
            d["tracks"].append(dict(trk("BGM_U_MORE_%d" % i, False)))
        w = musicpack.draft_warnings(d)
        check(any("and 4 more" in x for x in w), "more than three: 'and N more': %r" % w)

        built = []
        xmatracks.ffmpeg_path = lambda: "ffmpeg.exe"

        def fake_make(cue):
            built.append(cue)
            open(os.path.join(music.ROOT, cue + ".mp3"), "wb").write(b"mp3")
            return True
        music.make_preview = fake_make
        musicpack._preview = lambda p, cue, xwb: built.append(cue) or cue != "BGM_U_CARRY_3"   # (the third fails)
        n = musicpack.build_missing_previews()
        check(sorted(built) == ["BGM_U_CARRY_1", "BGM_U_CARRY_3", "BGM_U_TEST_A"], "built only what was missing: %r" % built)
        check(n == 2, "counts what worked: %r" % n)
        j = json.load(open(os.path.join(music.ROOT, "BGM_U_TEST_A.json")))
        check(j["preview"] == "mp3" and j["warning"] == "", "the library track's file says it has a preview now: %r" % j)
        t = {x["cue"]: x for x in musicpack.load_draft(pid)["tracks"]}
        check(t["BGM_U_CARRY_1"]["preview"] and not t["BGM_U_CARRY_3"]["preview"], "the draft's tracks follow what was built")
        built.clear()
        musicpack.build_missing_previews()
        check(built == ["BGM_U_CARRY_3"], "only the one that failed is tried again: %r" % built)

        # save backups: the newest few of its own stay; Clear Save Data's (savedata_*.dat without _music) all do
        bd = os.path.join(tmp, "bk")
        os.makedirs(bd)
        for i in range(30):
            for end in ("_music.dat", ".dat"):
                p = os.path.join(bd, "savedata_%02d%s" % (i, end))
                open(p, "wb").write(b"s")
                os.utime(p, (1000 + i, 1000 + i))
        open(os.path.join(bd, "notes.txt"), "w").write("mine")
        savemusic._trim_backups(bd)
        left = sorted(f for f in os.listdir(bd) if f.endswith("_music.dat"))
        check(len(left) == savemusic.BACKUPS_KEPT and left[0] == "savedata_%02d_music.dat" % (30 - savemusic.BACKUPS_KEPT),
              "the newest %d backups stay: %r" % (savemusic.BACKUPS_KEPT, left[:2]))
        check(sum(f.endswith(".dat") and not f.endswith("_music.dat") for f in os.listdir(bd)) == 30,
              "every backup of Clear Save Data stays")
        check(os.path.exists(os.path.join(bd, "notes.txt")), "other files are left alone")
        savemusic._trim_backups(os.path.join(tmp, "nowhere"))
        check(True, "a missing folder is no error")

        musicpack._preview, music.make_preview = keep[2:4]
        for fn, arg in ((menu_music, 0), (track_names, 0), (replaced_and_removed, 0), (failed_writes, 0), (wav_kinds, 0), (zone_tracks, 1), (header_write, 1)):
            t2 = os.path.join(tmp, fn.__name__)
            music.ROOT, music.UPLOADS = os.path.join(t2, "music"), os.path.join(t2, "up")
            musicpack.DRAFTS, musicpack.EXPORTS = os.path.join(t2, "packs"), os.path.join(t2, "packs", "exports")
            os.makedirs(music.ROOT)
            try:
                fn(*([t2] if arg else []))
            except Exception as e:  # noqa: BLE001  (the other checks still run)
                import traceback
                check(False, "%s: %s\n%s" % (fn.__name__, e, traceback.format_exc()[-900:]))
    finally:
        music.ROOT, musicpack.DRAFTS, musicpack._preview, music.make_preview, xmatracks.ffmpeg_path = keep
        music.UPLOADS, musicpack.EXPORTS = keep_dirs
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
