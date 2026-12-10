"""Offline test: missing previews built once ffmpeg exists (library XMA tracks and carried tracks of drafts), the
no-preview warning's wording and count, and the save backups kept to the newest few. No ffmpeg or game needed (the
decoding is replaced).

  .venv/Scripts/python.exe -I tools/hodlib/test_music_leftovers.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import music, musicpack, savemusic, xmatracks  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def main():
    tmp = tempfile.mkdtemp(prefix="leftover_")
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

        # save backups: the newest few stay
        bd = os.path.join(tmp, "bk")
        os.makedirs(bd)
        for i in range(30):
            p = os.path.join(bd, "savedata_%02d.dat" % i)
            open(p, "wb").write(b"s")
            os.utime(p, (1000 + i, 1000 + i))
        open(os.path.join(bd, "notes.txt"), "w").write("mine")
        savemusic._trim_backups(bd)
        left = sorted(f for f in os.listdir(bd) if f.endswith(".dat"))
        check(len(left) == savemusic.BACKUPS_KEPT and left[0] == "savedata_%02d.dat" % (30 - savemusic.BACKUPS_KEPT),
              "the newest %d backups stay: %r" % (savemusic.BACKUPS_KEPT, left[:2]))
        check(os.path.exists(os.path.join(bd, "notes.txt")), "other files are left alone")
        savemusic._trim_backups(os.path.join(tmp, "nowhere"))
        check(True, "a missing folder is no error")
    finally:
        music.ROOT, musicpack.DRAFTS, musicpack._preview, music.make_preview, xmatracks.ffmpeg_path = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
