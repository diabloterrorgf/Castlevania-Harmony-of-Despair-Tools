"""Offline test: a level's music after reinstalls (hodlib/savemusic.py, the editor's Install and Play builds, the Mod
Loader's plan). No game is started; everything is written to a temp folder (the game's own data is only read).

  .venv/Scripts/python.exe -I tools/hodlib/test_savemusic.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import savemusic as sm  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402

ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def key(data, ch, s):
    return struct.unpack_from(">I", data, sm.KEYS + 12 * ch + 4 * s)[0], data[sm.FLAGS + 3 * ch + s]


def set_key(data, ch, s, cue, flag=1):
    struct.pack_into(">I", data, sm.KEYS + 12 * ch + 4 * s, sm.cue_key(cue))
    data[sm.FLAGS + 3 * ch + s] = flag


def put_stage(content, folder, pkg, chapter, bgm, boss="", extra=""):
    d = os.path.join(content, folder, "data", "stage")
    os.makedirs(d, exist_ok=True)
    sd = StageDef("stage%02d_00" % pkg, "map%02d_00" % pkg, chapter, 0, 0, 0, 0, 0, bgm, boss, extra)
    open(os.path.join(d, "stage%02d_def.dat" % pkg), "wb").write(sd.serialize())


def unit(tmp):
    # The game's key: FNV-1 (multiply, then xor), 0 for no cue (sub_825BFF28 / sub_825992C0).
    check(sm.cue_key("a") == 0x050C5D7E, "FNV-1 of 'a'")
    check(sm.cue_key("") == 0, "no cue: key 0")
    root = os.path.join(tmp, "unit")
    content = os.path.join(root, "0000000000000000", sm.TITLE_ID, "00000002")
    save_dir = os.path.join(root, "B13EBABEBABEBABE", sm.TITLE_ID, "00000001", "dchd_savedata")
    os.makedirs(content)
    os.makedirs(save_dir)
    save = os.path.join(save_dir, "savedata.dat")
    data = bytearray(sm.SAVE_SIZE)
    set_key(data, 20, 0, "BGM_1_1")          # the old default, saved by the game: goes
    set_key(data, 20, 1, "BGM_1_B1")         # boss music unchanged: stays
    set_key(data, 21, 0, "BGM_2_1")          # another track (a music-menu pick, or stuck from earlier music): goes
    set_key(data, 22, 0, "BGM_1_1")          # chapter 22 held no stage before: goes
    set_key(data, 23, 0, "BGM_1_1")          # chapter not installed now: not touched
    data[sm.FLAGS + 3 * 24] = 1              # flag only (key 0 = no music name): the stage music changed: goes
    set_key(data, 25, 0, "BGM_U_OLD")        # stuck before the fix: the level has BGM_U_KEEP already: goes
    set_key(data, 25, 2, "", 1)              # no extra music, saved as the game does: stays
    open(save, "wb").write(bytes(data))
    put_stage(content, "HoDMod_20", 20, 20, "BGM_1_1", "BGM_1_B1")
    put_stage(content, "HoDMod_21", 21, 21, "BGM_1_1")
    put_stage(content, "HoDMod_24", 24, 24, "")
    put_stage(content, "HoDMod_25", 25, 25, "BGM_U_KEEP")
    put_stage(content, "HoDMod_26.abc123.old", 26, 22, "BGM_X")   # (a swap's backup: not a stage)
    put_stage(content, "hodmod_x1y2", 27, 22, "BGM_X")            # (an install's work folder: not a stage)
    before = sm.chapter_music(content)
    check(before == {20: ("BGM_1_1", "BGM_1_B1", ""), 21: ("BGM_1_1", "", ""), 24: ("", "", ""),
                     25: ("BGM_U_KEEP", "", "")}, "chapter_music: %r" % before)
    put_stage(content, "HoDMod_20", 20, 20, "BGM_U_NEW", "BGM_1_B1")
    put_stage(content, "HoDMod_21", 21, 21, "BGM_U_OTHER")
    put_stage(content, "HoDMod_22", 22, 22, "BGM_U_NEW2")
    put_stage(content, "HoDMod_24", 24, 24, "BGM_U_NEW3")
    check(sm.save_files(content) == [save], "save found from the DLC folder")
    backups = os.path.join(tmp, "backups")
    order, sync, put = [], os.fsync, sm.saveio.replace
    os.fsync, sm.saveio.replace = lambda fd: order.append("sync") or sync(fd), lambda a, b: order.append("put") or put(a, b)
    try:
        changed = sm.refresh(content, [20, 21, 22, 23, 24, 25, 40, "x"], backups)
    finally:
        os.fsync, sm.saveio.replace = sync, put
    check(order == ["sync", "put"], "the save is on the disk before it takes its place: %s" % order)
    check(changed == [save], "one save changed")
    d2 = open(save, "rb").read()
    check(key(d2, 20, 0) == (0, 0), "old default stage music cleared")
    check(key(d2, 20, 1) == (sm.cue_key("BGM_1_B1"), 1), "unchanged boss music kept")
    check(key(d2, 21, 0) == (0, 0), "another track's key cleared")
    check(key(d2, 22, 0) == (0, 0), "pick of a chapter that held no stage cleared")
    check(key(d2, 23, 0) == (sm.cue_key("BGM_1_1"), 1), "chapter not installed untouched")
    check(key(d2, 24, 0) == (0, 0), "flag-only slot cleared")
    check(key(d2, 25, 0) == (0, 0), "save stuck on earlier music cleared")
    check(key(d2, 25, 2) == (0, 1), "no extra music as the game saves it: kept")
    check(d2[:sm.KEYS] == bytes(data[:sm.KEYS]) and d2[sm.FLAGS + 3 * 33:] == bytes(data[sm.FLAGS + 3 * 33:]),
          "nothing else in the save changed")
    check(len(os.listdir(backups)) == 1, "backup of the save written")
    check(sm.refresh(content, [20, 21, 22, 24, 25], backups) == [], "nothing more to change")
    open(os.path.join(save_dir, "..", "savedata_bad.dat"), "wb").write(b"x")
    check(sm.refresh(content, [21], saves=[os.path.join(save_dir, "..", "savedata_bad.dat")]) == [],
          "a file of another size is left alone")


def integration(tmp):
    """The editor's Install, Play's build and the Mod Loader's plan, on a throwaway level in a temp DLC folder."""
    from hodlib import build_package, chapterpack, gamepaths, library, music, sharepack
    from modloader import modloader as ml
    import server
    from hodlib import toolcaps
    toolcaps.tool_exe = lambda: None   # (this PC's own game does not matter here; the test's Mod Loader uses a fake exe)
    src = os.path.join(ROOT, "projects", "music", "BGM_U_EX_CASTLE_2F976")
    level = os.path.join(ROOT, "projects", "test_level.json")
    if not (os.path.exists(src + ".xwb") and os.path.exists(level) and library.stages()):
        print("integration part skipped: needs projects/test_level.json, the example theme in projects/music and the game's data")
        return
    root = os.path.join(tmp, "game")
    mk = os.path.join(root, "0000000000000000", ml.TITLE_ID, "00000002")
    hd = os.path.join(root, "0000000000000000", ml.TITLE_ID, "Headers", "00000002")
    save_dir = os.path.join(root, "B13EBABEBABEBABE", ml.TITLE_ID, "00000001", "dchd_savedata")
    for d in (mk, hd, save_dir):
        os.makedirs(d)
    save = os.path.join(save_dir, "savedata.dat")
    header = os.path.join(tmp, "template.header")
    open(header, "wb").write(b"\0" * chapterpack.HEADER_SIZE)
    library.CONTENT = mk
    build_package.header_template = lambda hdr_dir: header
    music.ROOT = os.path.join(tmp, "music")
    os.makedirs(music.ROOT)
    sharepack.PROJECTS = os.path.join(tmp, "projects")
    os.makedirs(sharepack.PROJECTS)
    server.CHAPTERS = os.path.join(tmp, "chapters")
    cfg = {"exe": os.path.join(tmp, "harmonyrecomp.exe"), "content_root": root}
    store = {}
    ml.DATA = os.path.join(tmp, "loader_data")
    ml._load = lambda name, default: json.loads(json.dumps(store.get(name, default)))
    ml._store = lambda name, obj: store.__setitem__(name, json.loads(json.dumps(obj)))
    ml.config = lambda: cfg
    ml._need_configured = lambda: cfg
    ml.game_running = lambda: False
    ml._relist = lambda cfg, warnings: None
    ml.game_data_dir = lambda cfg: None
    gamepaths.check_listable = lambda exe: None
    gamepaths.keep_listed = lambda exe, market, problems=None: None
    build_package.SAVE_BACKUPS = os.path.join(tmp, "save_backups")

    for cue, extra in (("BGM_U_TRACK_A", b""), ("BGM_U_TRACK_B", b"\0" * 2048)):
        for ext in (".xsb", ".xwb"):
            shutil.copyfile(src + ext, os.path.join(music.ROOT, cue + ext))
        if extra:
            with open(os.path.join(music.ROOT, cue + ".xwb"), "ab") as f:
                f.write(extra)
        meta = json.load(open(src + ".json"))
        meta.update(cue=cue, title=cue)
        json.dump(meta, open(os.path.join(music.ROOT, cue + ".json"), "w"))
    project = json.load(open(level))
    project.update(name="zz_savemusic_test", id="savemusictest01", bgm="BGM_1_1", bgm_boss="")

    def save_level():
        json.dump(project, open(os.path.join(sharepack.PROJECTS, project["name"] + ".json"), "w"))

    def stage_music():
        return {p["name"]: [(s["chapter"], s["music"]) for s in p["stages"]] for p in ml.packages(cfg)}

    def banks(name):
        d = os.path.join(mk, name, "data", "sound")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def as_game_saved(ch):   # (what the game's music menu or online play leaves: the stage's own music, flag 1)
        data = bytearray(sm.SAVE_SIZE)
        if os.path.exists(save):
            data = bytearray(open(save, "rb").read())
        cues = sm.chapter_music(mk)[ch]
        for s in range(3):
            set_key(data, ch, s, cues[s])
        open(save, "wb").write(bytes(data))

    if True:
        # 1. editor Install with shipped music, the game saves it; then imported music A
        save_level()
        r = server.install_level(project)
        ch, pkg = r["chapter"], r["package"]
        name = "HoDMod_%02d" % pkg
        as_game_saved(ch)
        check(key(open(save, "rb").read(), ch, 0)[0] == sm.cue_key("BGM_1_1"), "save holds the shipped music")
        project["bgm"] = "BGM_U_TRACK_A"
        save_level()
        r = server.install_level(project)
        check(r["chapter"] == ch and r["package"] == pkg, "Install again: same chapter and package")
        check(stage_music().get(name) == [(ch, ["BGM_U_TRACK_A", "BGM_U_TRACK_A"])], "stage def names A: %r" % stage_music())
        check(banks(name) == ["BGM_U_TRACK_A.xsb", "BGM_U_TRACK_A.xwb", "bgm%02d_def.dat" % pkg], "A's banks installed")
        check(key(open(save, "rb").read(), ch, 0) == (0, 0), "editor Install: the save's old music cleared")
        check(key(open(save, "rb").read(), ch, 1) == (0, 0), "editor Install: the save's old boss music cleared")
        # 2. Mod Loader: the pack made again with B (the editor's Export), Install with the same numbers
        as_game_saved(ch)
        project["bgm"] = "BGM_U_TRACK_B"
        save_level()
        entry = store["mods.json"][0]
        replaced = lambda: [m for m in ml.state()["mods"] if m["id"] == entry["id"]][0]["replaced"]  # noqa: E731
        check(replaced() is False, "after Install: the list's file is the installed one")
        server.export_chapter(project, server.CHAPTERS)
        check(replaced() is True, "after Export: the page is told the file was made again")
        res = ml.apply_plan([{"id": entry["id"], "package": pkg, "chapter": ch}], {entry["id"]: [pkg, ch]})
        check(any(d.startswith("updated") for d in res["done"]), "plan with the same numbers updates: %r" % res)
        check(stage_music().get(name) == [(ch, ["BGM_U_TRACK_B", "BGM_U_TRACK_B"])], "stage def names B: %r" % stage_music())
        check(banks(name) == ["BGM_U_TRACK_B.xsb", "BGM_U_TRACK_B.xwb", "bgm%02d_def.dat" % pkg], "B's banks installed")
        got = os.path.join(mk, name, "data", "sound", "BGM_U_TRACK_B.xwb")
        check(os.path.exists(got) and open(got, "rb").read() ==
              open(os.path.join(music.ROOT, "BGM_U_TRACK_B.xwb"), "rb").read(), "B's wave bank is the library's")
        check(key(open(save, "rb").read(), ch, 0) == (0, 0), "Mod Loader update: the save's old music cleared")
        check(replaced() is False, "after the update: nothing more to update")
        # 3. the same plan again: nothing to do
        res = ml.apply_plan([{"id": entry["id"], "package": pkg, "chapter": ch}], {entry["id"]: [pkg, ch]})
        check(res["done"] == [], "unchanged pack, same numbers: nothing done: %r" % res)
        # 4. another package number, the same chapter: moved, the save's old music cleared
        as_game_saved(ch)
        project["bgm"] = "BGM_U_TRACK_A"
        save_level()
        server.export_chapter(project, server.CHAPTERS)
        res = ml.apply_plan([{"id": entry["id"], "package": pkg + 1, "chapter": ch}], {entry["id"]: [pkg, ch]})
        name2 = "HoDMod_%02d" % (pkg + 1)
        check(stage_music() == {name2: [(ch, ["BGM_U_TRACK_A", "BGM_U_TRACK_A"])]}, "moved with A: %r" % stage_music())
        check(key(open(save, "rb").read(), ch, 0) == (0, 0), "move: the save's old music cleared")
        # 5. a save stuck on other music (before this fix): an Install with the same music puts it right
        data = bytearray(open(save, "rb").read())
        set_key(data, ch, 0, "BGM_2_1")
        open(save, "wb").write(bytes(data))
        server.install_level(project)
        check(stage_music() == {name2: [(ch, ["BGM_U_TRACK_A", "BGM_U_TRACK_A"])]}, "still A: %r" % stage_music())
        check(key(open(save, "rb").read(), ch, 0) == (0, 0), "stuck save cleared")
        # 6. Play's copy (build_package.build at the editor's chapter): changed music clears the save's
        play = dict(project, id=chapterpack.EDITOR_TEST_ID, package=chapterpack.EDITOR_PACKAGE,
                    chapter=chapterpack.EDITOR_CHAPTER, stage="stage%02d_99" % chapterpack.EDITOR_PACKAGE,
                    bgm="BGM_1_1", music_elsewhere=[])
        build_package.build(play)
        as_game_saved(chapterpack.EDITOR_CHAPTER)
        play["bgm"] = "BGM_1_2"
        r = build_package.build(play)
        check(key(open(save, "rb").read(), chapterpack.EDITOR_CHAPTER, 0) == (0, 0), "Play: the save's old music cleared")
        check(all("save" not in w for w in r.get("warnings") or []), "Play: no save warning")
        check(os.path.isdir(build_package.SAVE_BACKUPS) and len(os.listdir(build_package.SAVE_BACKUPS)) == 1,
              "Play: the save's backup in its folder")
        # 7. A level exported again (a browser saves "name (1)"), added to the Mod Loader: it takes the installed
        # entry's place, and Install updates the chapter where it is
        lvl = dict(project, name="zz_export_test", id="exporttest01", bgm="BGM_1_1", bgm_boss="BGM_1_B1")
        json.dump(lvl, open(os.path.join(sharepack.PROJECTS, lvl["name"] + ".json"), "w"))
        dl = os.path.join(tmp, "downloads")
        first = server.export_chapter(lvl, dl)
        e1 = ml.track(first, False)
        check(ml.older_export(e1) is None, "a first export: no older one")
        ml.install(e1["id"], 20)
        lvl["bgm"] = "BGM_1_2"
        json.dump(lvl, open(os.path.join(sharepack.PROJECTS, lvl["name"] + ".json"), "w"))
        again = server.export_chapter(lvl, os.path.join(tmp, "dl2"))
        second = os.path.join(dl, os.path.basename(first)[:-len(".hodchapter")] + " (1).hodchapter")
        shutil.move(again, second)
        e2 = ml.track(second, False)
        older = ml.older_export(e2)
        check(bool(older) and older["id"] == e1["id"] and older["chapter"] == 20,
              "the second download is offered as the installed one's newer export: %r" % older)
        other = dict(lvl, name="zz_export_other", id="exportother1")
        json.dump(other, open(os.path.join(sharepack.PROJECTS, other["name"] + ".json"), "w"))
        check(ml.older_export(ml.track(server.export_chapter(other, os.path.join(tmp, "dl3")), False)) is None,
              "another level (another id): nothing offered")
        kept = ml.replace_entry(e2["id"], e1["id"])
        ids = [e["id"] for e in store["mods.json"]]
        check(kept["id"] == e1["id"] and e2["id"] not in ids and gamepaths.same_file(kept["path"], second),
              "the installed entry now uses the new file, the duplicate entry is gone")
        check(ml.older_export(ml.track(second, False)) is None,
              "the installed entry's own file added again: nothing offered (never folds one chapter into another)")
        mine = [m for m in ml.state()["mods"] if m["id"] == e1["id"]][0]
        check(mine["replaced"] is True and mine["installed"]["chapter"] == 20, "shown as \"to update\" at chapter 20")
        check(ml._pack_replaced({"ok": True, "exists": True, "swapped": True}, {}) is True
              and ml._pack_replaced({"ok": True, "exists": True}, {}) is False,
              "an install from before pack hashes shows \"to update\" after a replace, and not otherwise")
        pkg20 = mine["installed"]["package"]
        now = {m["id"]: [m["installed"]["package"], m["installed"]["chapter"]] for m in ml.state()["mods"] if m.get("installed")}
        res = ml.apply_plan([{"id": i, "package": v[0], "chapter": v[1]} for i, v in now.items()], now)
        check(any(d.startswith("updated") for d in res["done"]), "Install updates it in place: %r" % res["done"])
        check(stage_music().get("HoDMod_%02d" % pkg20) == [(20, ["BGM_1_2", "BGM_1_B1"])],
              "chapter 20 has the new music: %r" % stage_music())
        from hodlib import library as lib
        check(ml._editor_install_copy(os.path.join(lib.ROOT, "work", "chapters", "x.hodchapter")),
              "the level editor's own Install copies are never replaced by a download")


def main():
    tmp = tempfile.mkdtemp(prefix="savemusic_test_")
    try:
        unit(tmp)
        integration(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
