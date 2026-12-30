"""Chapter music picks for chapters 33-99 (hodlib/chaptermusic.py, DLC_99_AND_HODPATCH.md section 11.7): the file format,
cue-name validation, prune, the junction refusal, the bad-file set-aside and the empty cases. Temp folders under %TEMP%.
  .venv/Scripts/python.exe -I tools/hodlib/test_chaptermusic.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import chaptermusic as cm  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def raises(f, *a):
    try:
        f(*a)
    except cm.ChapterMusicError:
        return True
    return False


def files(root):
    d = os.path.join(root, "hodmods", "_chapters")
    return sorted(os.listdir(d)) if os.path.isdir(d) else []


def raw(root):
    with open(cm.path(root), "rb") as f:
        return f.read().decode("ascii")


tmp = tempfile.mkdtemp(prefix="hodcm-")
try:
    def fresh(name):
        d = os.path.join(tmp, name)
        os.makedirs(d)
        return d

    # ---- path, validation
    r = fresh("a")
    check(cm.path(r) == os.path.join(r, "hodmods", "_chapters", "music.json"), "path under hodmods/_chapters")
    good = ["", "BGM_3_1", "BGM_U_MY-SONG.2", "A" * 31]
    bad = ["A" * 32, "a b", 'a"b', "a\\b", "a\nb", "é", "a/b", None, 5]
    check(all(cm.valid_cue(x) for x in good), "valid cue names: %s" % good[1:])
    check(not any(cm.valid_cue(x) for x in bad), "invalid cue names refused (long, space, quote, backslash, control, non-ASCII)")

    # ---- empty cases
    check(cm.load(r) == {} and cm.read(r) == ({}, ""), "a missing file loads as {}")
    check(cm.save(r, {}) is False and not os.path.exists(os.path.join(r, "hodmods")), "no picks and no file: nothing written, no folders")
    check(cm.save(r, {33: {"stage": "", "boss": "", "extra": ""}, 5: {"stage": "BGM_1"}}) is False and files(r) == [],
          "only empty slots and chapters under 33: nothing written")

    # ---- format, order, filtering
    check(cm.save(r, {50: {"boss": "BGM_B"}, 33: {"stage": "BGM_3_1"}, 100: {"stage": "X"}, 32: {"stage": "Y"}}) is True, "save writes")
    want = '{"format":1,"chapters":{"33":{"stage":"BGM_3_1","boss":"","extra":""},"50":{"stage":"","boss":"BGM_B","extra":""},"100":{"stage":"X","boss":"","extra":""}}}'
    check(raw(r) == want, "compact, chapters sorted, all three slot keys, 33 and up only: %s" % raw(r))
    check(json.loads(raw(r))["format"] == 1 and "\\" not in raw(r), "valid JSON, no backslash")
    check(files(r) == ["music.json"], "no temp file left: %s" % files(r))
    check(cm.load(r) == {33: {"stage": "BGM_3_1", "boss": "", "extra": ""}, 50: {"stage": "", "boss": "BGM_B", "extra": ""},
                         100: {"stage": "X", "boss": "", "extra": ""}},
          "load reads it back (int chapters)")
    check(raises(cm.save, r, {40: {"stage": "bad name"}}) and cm.load(r)[33]["stage"] == "BGM_3_1", "a bad cue name in save is refused, file kept")

    # ---- set_pick
    check(cm.set_pick(r, 33, {"boss": "BGM_X"}) == {"stage": "BGM_3_1", "boss": "BGM_X", "extra": ""}, "set_pick keeps the other slots")
    check(cm.set_pick(r, 60, {"extra": "BGM_E"})["extra"] == "BGM_E" and 60 in cm.load(r), "set_pick adds a chapter")
    check(raises(cm.set_pick, r, 32, {"stage": "A"}) and raises(cm.set_pick, r, cm.LAST + 1, {"stage": "A"}), "set_pick: 33 and up only")
    check(raises(cm.set_pick, r, 33, {"stage": "a b"}) and raises(cm.set_pick, r, 33, {"other": "A"}), "set_pick: bad cue and bad slot refused")
    cm.set_pick(r, 60, {"extra": ""})
    check(60 not in cm.load(r), "an all-empty chapter is dropped")

    # ---- prune
    check(cm.prune(r, [33, 70]) == [50, 100], "prune returns the chapters dropped")
    check(list(cm.load(r)) == [33], "prune keeps installed chapters only")
    check(cm.prune(r, [33]) == [], "prune with nothing to drop")
    cm.prune(r, [])
    check(raw(r) == '{"format":1,"chapters":{}}', "prune of the last pick leaves an empty chapters")
    check(cm.save(r, {}) is True and raw(r) == '{"format":1,"chapters":{}}', "no picks but a file: an empty chapters")
    r2 = fresh("b")
    check(cm.prune(r2, [33]) == [] and files(r2) == [], "prune with no file writes nothing")

    # ---- unreadable file: reported, set aside on the next save, never overwritten
    r3 = fresh("c")
    os.makedirs(os.path.join(r3, "hodmods", "_chapters"))
    with open(cm.path(r3), "w") as f:
        f.write("{not json")
    got, why = cm.read(r3)
    check(got == {} and why and cm.load(r3) == {}, "an unreadable file: {} and a reason (%s)" % why)
    check(cm.prune(r3, [33]) == [] and open(cm.path(r3)).read() == "{not json", "prune leaves an unreadable file alone")
    check(cm.save(r3, {33: {"stage": "BGM_1"}}) is True, "save after an unreadable file")
    names = files(r3)
    bads = [n for n in names if n.startswith("music.json.bad-")]
    check(len(bads) == 1 and "music.json" in names, "set aside as music.json.bad-<time>: %s" % names)
    check(bads and open(os.path.join(r3, "hodmods", "_chapters", bads[0])).read() == "{not json", "the bad file's bytes kept")
    check(cm.load(r3) == {33: {"stage": "BGM_1", "boss": "", "extra": ""}}, "the new file reads")
    r4 = fresh("d")
    os.makedirs(os.path.join(r4, "hodmods", "_chapters"))
    with open(cm.path(r4), "w") as f:
        json.dump({"format": 2, "chapters": {}}, f)
    check(cm.read(r4)[1] != "", "another format number counts as unreadable")
    cm.save(r4, {})
    check(any(n.startswith("music.json.bad-") for n in files(r4)) and "music.json" not in files(r4),
          "no picks and an unreadable file: set aside, nothing new written")

    # ---- load drops what the proxy would not accept
    r5 = fresh("e")
    os.makedirs(os.path.join(r5, "hodmods", "_chapters"))
    with open(cm.path(r5), "w") as f:
        json.dump({"format": 1, "chapters": {"33": {"stage": "ok", "boss": "bad name", "extra": 5}, "x": {"stage": "A"},
                                              "32": {"stage": "A"}, "34": "no"}}, f)
    check(cm.load(r5) == {33: {"stage": "ok", "boss": "", "extra": ""}}, "load keeps valid chapters and cue names only")

    # ---- junction / symlink refusal
    def make_link(link, target):
        try:
            os.symlink(target, link, target_is_directory=True)
            return True
        except (OSError, NotImplementedError):
            pass
        if os.name == "nt":
            p = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True)
            return p.returncode == 0 and os.path.isdir(link)
        return False
    elsewhere = fresh("elsewhere")
    r6 = fresh("f")
    if make_link(os.path.join(r6, "hodmods"), elsewhere):
        check(raises(cm.save, r6, {33: {"stage": "BGM_1"}}) and os.listdir(elsewhere) == [], "hodmods as a link: refused, nothing written through it")
        os.rmdir(os.path.join(r6, "hodmods"))
    else:
        print("skip hodmods link (links can't be made here)")
    r7 = fresh("g")
    os.makedirs(os.path.join(r7, "hodmods"))
    elsewhere2 = fresh("elsewhere2")
    if make_link(os.path.join(r7, "hodmods", "_chapters"), elsewhere2):
        check(raises(cm.save, r7, {33: {"stage": "BGM_1"}}) and os.listdir(elsewhere2) == [], "_chapters as a link: refused, nothing written through it")
        os.rmdir(os.path.join(r7, "hodmods", "_chapters"))
    else:
        print("skip _chapters link (links can't be made here)")
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("failures:", len(fails))
sys.exit(1 if fails else 0)
