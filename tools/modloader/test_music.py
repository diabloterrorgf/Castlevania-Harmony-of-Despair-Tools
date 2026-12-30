"""Offline test of the Mod Loader's music packs (no game, no real content folder).

  .venv/Scripts/python.exe -I tools/modloader/test_music.py
Uses examples/CVHD Blue Custom Music Pack 1 V2.zip and a copy of any installed DLC header (or a blank one).
"""
import glob
import io
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402
from hodlib import chapterpack, musicpack, stfs  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "CVHD Blue Custom Music Pack 1 V2.zip")
ok = fails = 0


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def made_again(cfg, store, tmp, zdata):
    """A pack exported again after a track's loop and volume were edited (the same pack: one uuid): the loader says the
    installed copy is old and offers Update, which puts the new banks in the game at the same number; a dropped new
    version replaces the loader's copy instead of being a second entry whose music would clash."""
    parsed = musicpack.parse_files(musicpack.read_source(zdata, "x.zip"), "x.zip")
    cue = parsed["tracks"][1]["cue"]
    pack_uuid = musicpack.write_hodmusic(os.path.join(tmp, "probe.hodmusic"), {"title": "p"}, parsed["tracks"][:1],
                                         parsed["banks"], {})["uuid"]
    meta = {"title": "Edited", "uuid": pack_uuid}
    tracks = parsed["tracks"][:3]
    export = os.path.join(tmp, "exports", "Edited.hodmusic")
    musicpack.write_hodmusic(export, meta, tracks, parsed["banks"], {})
    e = ml.music_add(export, export)   # (Add…: the list points at the export itself)
    r = ml.music_install(e["id"])
    st = ml.music_state(cfg, ml.packages(cfg))
    mine = next(x for x in st if x["id"] == e["id"])
    check(mine["installed"] and mine["installed"]["changed"] is False, "just installed: not changed")
    edited = dict(parsed["banks"])
    xsb, xwb, _ = musicpack.apply_edit(*edited[cue], {"loop": True, "loop_start_s": 3.0, "loop_end_s": 20.0, "gain_db": 5})
    edited[cue] = (xsb, xwb)
    musicpack.write_hodmusic(export, meta, tracks, edited, {})   # (the Music tab's Export over its own file)
    mine = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
    check(mine["installed"]["changed"] is True, "exported again with an edit: the installed copy is shown as old")
    folder = os.path.join(ml.marketplace(cfg), "%s%02d" % (musicpack.PREFIX, r["package"]), "data", "sound")
    check(open(os.path.join(folder, cue + ".xwb"), "rb").read() != xwb, "(the game still has the old banks)")
    r2 = ml.music_install(e["id"])   # (Update)
    check(r2["package"] == r["package"] and not any("old copy" in w for w in r2["warnings"]),
          "Update: the same package number (%s)" % r2)
    check(open(os.path.join(folder, cue + ".xsb"), "rb").read() == xsb and
          open(os.path.join(folder, cue + ".xwb"), "rb").read() == xwb, "Update: the edited banks are in the game")
    mine = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == e["id"])
    check(mine["installed"]["changed"] is False, "after Update: not changed")
    check(len([p for p in ml.packages(cfg) if p["kind"] == "music"]) == 1, "one copy of the pack installed")
    ml.music_forget(e["id"], False)
    check(os.path.exists(export), "the player's own export is kept")
    # dropped on the page (the loader keeps a copy), then a new version of the same pack dropped too
    musicpack.write_hodmusic(export, meta, tracks, parsed["banks"], {})
    d1 = ml.music_add(open(export, "rb").read(), "Edited.hodmusic")
    ml.music_install(d1["id"])
    musicpack.write_hodmusic(export, meta, tracks, edited, {})
    d2 = ml.music_add(open(export, "rb").read(), "Edited.hodmusic")
    check(d2["id"] == d1["id"] and d2["path"] == d1["path"], "a new version of the same pack: the same entry")
    check(open(d1["path"], "rb").read() == open(export, "rb").read(), "the loader's copy is the new version")
    check(len(store.get("music.json") or []) == 1, "one entry in the list")
    mine = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == d1["id"])
    check(mine["installed"]["changed"] is True, "dropped new version: Update offered")
    ml.music_install(d1["id"])
    pk = [p for p in ml.packages(cfg) if p["kind"] == "music"]
    check(len(pk) == 1 and open(os.path.join(pk[0]["folder"], "data", "sound", cue + ".xwb"), "rb").read() == xwb,
          "dropped new version: Update puts its banks in")
    # a version without a track an installed level plays: "Used by" keeps naming the level, Update says what it loses
    real = ml.packages
    ml.packages = lambda c: real(c) + [{"kind": "mod", "package": 20, "name": "HoDMod_20", "folder": os.path.join(tmp, "none"),
                                        "title": "My level", "mod": {}, "stages": [{"music": [cue]}]},
                                       {"kind": "mod", "package": 21, "name": "HoDMod_21", "folder": os.path.join(tmp, "none"),
                                        "title": "Zone level", "mod": {"music_zones": [{"cue": cue}]}, "stages": []}]
    try:
        musicpack.write_hodmusic(export, meta, tracks[:1], parsed["banks"], {})
        ml.music_add(open(export, "rb").read(), "Edited.hodmusic")
        mine = next(x for x in ml.music_state(cfg, ml.packages(cfg)) if x["id"] == d1["id"])
        check(mine["used_by"] == ["My level", "Zone level"], "a waiting version without the track: still used by the level (%s)" % mine["used_by"])
        w = ml.music_install(d1["id"])["warnings"]
        check(any(cue in x and "My level" in x for x in w), "Update names the track and the level (%s)" % w)
        check(not any(cue in x for x in ml.music_install(d1["id"])["warnings"]), "said once")
    finally:
        ml.packages = real
    # another pack (another uuid) with a name like it: a second entry, as before
    other = musicpack.write_hodmusic(os.path.join(tmp, "other.hodmusic"), {"title": "Edited"}, tracks[:1], parsed["banks"], {})
    d3 = ml.music_add(open(os.path.join(tmp, "other.hodmusic"), "rb").read(), "Edited.hodmusic")
    check(other["uuid"] != pack_uuid and d3["id"] != d1["id"], "another pack is another entry")
    ml.music_forget(d3["id"], True)
    ml.music_forget(d1["id"], True)


def newer_by_add(cfg, store, tmp, zdata):
    """A newer version of an installed pack chosen with Add... under another file name (B-tools-music-pack-newer-by-add): it
    is asked about first, then takes the old one's place, at its number, with what was set for it."""
    parsed = musicpack.parse_files(musicpack.read_source(zdata, "x.zip"), "x.zip")
    tracks, folder = parsed["tracks"][:3], os.path.join(tmp, "downloads")
    first = os.path.join(folder, "Pack.hodmusic")
    u = musicpack.write_hodmusic(first, {"title": "Pack"}, tracks[:2], parsed["banks"], {})["uuid"]

    def version(name, created, tr, title="Pack"):
        """Another file of the pack, made at `created`."""
        p = os.path.join(folder, name)
        real = musicpack.time.strftime
        musicpack.time.strftime = lambda *a: created
        try:
            musicpack.write_hodmusic(p, {"title": title, "uuid": u}, tr, parsed["banks"], {})
        finally:
            musicpack.time.strftime = real
        return p
    installed = lambda: [p for p in ml.packages(cfg) if p["kind"] == "music"]
    e = ml.music_offer(first, first, False, False)["music"]
    pkg = ml.music_install(e["id"])["package"]
    newer = version("Pack (1).hodmusic", "2099-01-02 03:04:05", tracks, "Pack two")
    r = ml.music_offer(newer, newer, False, False)
    a = r.get("ask") or {}
    check(a.get("order") == "newer" and a["installed"] == pkg and a["old_title"] == "Pack" and a["title"] == "Pack two" and not a["lost"],
          "a newer version is asked about first (%s)" % r)
    check(len(store["music.json"]) == 1 and store["music.json"][0]["path"] == e["path"] and len(installed()[0]["mod"]["tracks"]) == 2,
          "and nothing is changed before the answer")
    r = ml.music_offer(newer, newer, True, False)
    check(r.get("replaced") and r["result"]["package"] == pkg and r["music"]["id"] == e["id"], "yes: at once in the game, the same number and entry (%s)" % r)
    check(len(installed()) == 1 and len(installed()[0]["mod"]["tracks"]) == 3 and len(store["music.json"]) == 1 and
          store["music.json"][0]["title"] == "Pack two", "one pack in the game and in the list, with the new tracks")
    check(os.path.isfile(first), "the player's own old file is kept")
    row = ml.music_state(cfg, ml.packages(cfg))[0]
    check(row["installed"] and not row["installed"]["changed"], "the row shows it installed, nothing left to update")
    check(ml.music_offer(newer, newer, False, False)["music"]["id"] == e["id"], "the same file again: no question")
    again = os.path.join(folder, "copy.hodmusic")
    shutil.copyfile(newer, again)
    check(ml.music_offer(again, again, False, False).get("had") and len(store["music.json"]) == 1, "the same version under another name: no second entry")
    # an older one is named as older; a track a level plays is named when the new version lacks it
    real, cue = ml.packages, tracks[2]["cue"]
    ml.packages = lambda c: real(c) + [{"kind": "mod", "package": 20, "name": "HoDMod_20", "folder": os.path.join(tmp, "none"),
                                        "title": "My level", "mod": {}, "stages": [{"music": [cue]}]}]
    try:
        old = version("old.hodmusic", "2001-01-01 00:00:00", tracks[:2])
        a = ml.music_offer(old, old, False, False)["ask"]
        check(a["order"] == "older" and [x["users"] for x in a["lost"]] == [["My level"]], "an older version is called older, with what a level loses (%s)" % a)
    finally:
        ml.packages = real
    # the install fails, or the game runs: the old one stays, in the game and in the list
    before = [dict(x) for x in store["music.json"]]
    inst, run = ml.music_install, ml._need_game_closed

    def no(*a, **k):
        raise chapterpack.PackError("no room")
    for what in ("music_install", "_need_game_closed"):
        for keep in (False, True):
            setattr(ml, what, no)
            here = sorted(os.listdir(ml.MUSIC_DIR))
            try:
                ml.music_offer(old, "old.hodmusic", True, keep)
                check(False, "%s fails: said so" % what)
            except chapterpack.PackError:
                pass
            finally:
                ml.music_install, ml._need_game_closed = inst, run
            check(store["music.json"] == before and len(installed()[0]["mod"]["tracks"]) == 3 and sorted(os.listdir(ml.MUSIC_DIR)) == here,
                  "%s fails (dropped: %s): the pack stays as it was" % (what, keep))
    # dropped on the page: the same question; the loader's own copy of the old version goes with it
    r = ml.music_offer(old, "old.hodmusic", True, True)
    kept = r["music"]["path"]
    check(r["music"]["copied"] and os.path.dirname(kept) == ml.MUSIC_DIR and len(installed()[0]["mod"]["tracks"]) == 2, "dropped: replaced too, from the loader's copy")
    ml.music_offer(newer, "newer.hodmusic", True, True)
    check(not os.path.exists(kept) and os.path.isfile(newer) and len(installed()) == 1, "the loader's old copy is gone, the player's file stays")
    # the second entry the old Add... left behind goes when its file is chosen again
    store["music.json"].append({"id": "f" * 12, "path": old, "copied": False, "title": "Pack", "added": ""})
    ml.music_offer(old, old, True, False)
    check(len(store["music.json"]) == 1 and store["music.json"][0]["id"] == e["id"], "a stuck second entry of the pack is taken along")
    # in the game, but not in the list (the list was cleared): in the list again, under the id it was installed with
    store["music.json"] = []
    r = ml.music_offer(newer, newer, True, False)
    check(r["music"]["id"] == e["id"] and len(installed()) == 1 and ml.music_state(cfg, ml.packages(cfg))[0]["installed"], "a cleared list: replaced and listed again")
    # only in the list, not in the game
    ml.music_uninstall(installed()[0]["package"])
    a = ml.music_offer(old, old, False, False)["ask"]
    r = ml.music_offer(old, old, True, False)
    check(a["installed"] is None and a["order"] == "older" and "result" not in r and not installed() and len(store["music.json"]) == 1,
          "not installed: replaced in the list only")
    ml.music_forget(e["id"], False)


def main():
    if not os.path.exists(EXAMPLE):
        print("skipped: %s is missing" % EXAMPLE)
        return
    tmp = tempfile.mkdtemp(prefix="musictest_")
    try:
        content_root = os.path.join(tmp, "content")
        mk = os.path.join(content_root, "0000000000000000", ml.TITLE_ID, "00000002")
        hd = os.path.join(content_root, "0000000000000000", ml.TITLE_ID, "Headers", "00000002")
        os.makedirs(mk)
        os.makedirs(hd)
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
        ml.game_running = lambda: False
        ml._relist = lambda cfg, warnings: None
        ml.game_data_dir = lambda cfg: None
        from hodlib import build_package
        build_package.header_template = lambda hdr_dir: header

        def fake_state():
            pk = ml.packages(cfg)
            used = {p["package"] for p in pk}
            return {"free_packages": [n for n in range(1, 100) if n not in used and n not in ml.OFFICIAL_PACKAGES]}
        ml.state = fake_state

        zdata = open(EXAMPLE, "rb").read()
        # 1. an older pack as a zip: converted
        e = ml.music_add(zdata, "CVHD Blue Custom Music Pack 1 V2.zip")
        check(e.get("converted_from") == "CVHD Blue Custom Music Pack 1 V2.zip", "zip converted")
        check(os.path.exists(e["path"]) and e["path"].endswith(musicpack.EXT), "hodmusic written")
        check(musicpack.read_manifest(e["path"])["title"] == "Blue Custom Music Pack 1", "title from the Xbox package")
        # 2. the same .hodmusic again (bytes): the same entry
        e2 = ml.music_add(open(e["path"], "rb").read(), "again.hodmusic")
        check(e2["id"] == e["id"], "same pack, same entry")
        # 3. install: a high number <= 63
        r = ml.music_install(e["id"])
        check(r["package"] == 63 or (r["package"] <= 63 and r["package"] not in [n for n in range(1, 100)
                                                                                  if n in ml.customenemies.PREFERRED_PACKAGES]),
              "installed under %s" % r["package"])
        pk = ml.packages(cfg)
        mine = [p for p in pk if p["kind"] == "music"]
        check(len(mine) == 1 and not mine[0]["stages"], "one music package, no stages")
        check(ml._what(mine[0]) == "music pack", "listed as a music pack")
        st = ml.music_state(cfg, pk)
        check(st and st[0]["installed"] and st[0]["installed"]["package"] == r["package"], "state shows it installed")
        check(len(st[0]["tracks"]) == 20, "20 tracks")
        # 4. a second copy of the same music can't go in (cue names unique in the game)
        z2 = ml.music_add(os.path.join(ROOT, "work", "musicpack_example", "BlueCustomMusicPack1v2"), "BlueCustomMusicPack1v2") \
            if os.path.exists(os.path.join(ROOT, "work", "musicpack_example", "BlueCustomMusicPack1v2")) else None
        if z2 and z2["id"] != e["id"]:
            try:
                ml.music_install(z2["id"])
                check(False, "a pack with the same music names was installed twice")
            except chapterpack.PackError as ex:
                check("unique" in str(ex), "clash refused: %s" % str(ex)[:60])
            ml.music_forget(z2["id"], True)
        # 5. an unpacked folder
        pkg = stfs.Stfs(open(os.path.join(ROOT, "work", "musicpack_example", "BlueCustomMusicPack1v2"), "rb").read()) \
            if os.path.exists(os.path.join(ROOT, "work", "musicpack_example", "BlueCustomMusicPack1v2")) else None
        if pkg:
            folder = os.path.join(tmp, "unpacked")
            for n in pkg.names():
                p = os.path.join(folder, *n.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(pkg.read(n))
            e3 = ml.music_add(folder, folder)
            check(e3["converted_from"] == "unpacked", "folder converted")
            ml.music_forget(e3["id"], True)
        # 6. a chapter zip is refused with a clear reason
        bad = io.BytesIO()
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("000info/package40.dat", b"PackageInfo\r\n")
            z.writestr("data/stage/stage40_def.dat", b"x")
        try:
            ml.music_add(bad.getvalue(), "chapter.zip")
            check(False, "a chapter zip was taken as music")
        except chapterpack.PackError as ex:
            check("not only music" in str(ex), "chapter refused: %s" % str(ex)[:60])
        # 7. mod lists leave music packs alone
        cs = ml.current_setup.__code__.co_consts
        check(any("not part of the list" in str(c) for c in cs), "current_setup notes music packs")
        # 8. take out, then forget
        check(ml.music_uninstall(r["package"]), "taken out")
        check(not [p for p in ml.packages(cfg) if p["kind"] == "music"], "no music package left")
        check(not os.path.exists(os.path.join(hd, "%s%02d.header" % (musicpack.PREFIX, r["package"]))), "header gone")
        ml.music_install(e["id"])
        ml.music_forget(e["id"], True)
        check(not store.get("music.json") and not [p for p in ml.packages(cfg) if p["kind"] == "music"], "forget takes it out")
        check(not os.path.exists(e["path"]), "forget deletes the loader's copy")
        # a pack added from another drive: Remove works and keeps the player's own file
        own = os.path.join(tmp, "elsewhere", "mine.hodmusic")
        os.makedirs(os.path.dirname(own))
        musicpack.convert_file(EXAMPLE, own)
        e4 = ml.music_add(own, own)
        real = os.path.commonpath
        os.path.commonpath = lambda paths: (_ for _ in ()).throw(ValueError("Paths don't have the same drive"))
        try:
            ml.music_forget(e4["id"], True)
        finally:
            os.path.commonpath = real
        check(not store.get("music.json") and os.path.exists(own), "another drive: removed from the list, file kept")
        # a damaged pack is remembered as its message: every look raises a new exception (no traceback piles up)
        bad = os.path.join(tmp, "bad.hodmusic")
        open(bad, "wb").write(b"not a zip at all")
        seen = []
        for _ in range(3):
            try:
                ml._music_manifest(bad)
            except musicpack.MusicPackError as ex:
                seen.append(ex)
        check(len(seen) == 3 and len({id(x) for x in seen}) == 3 and isinstance(ml._MUSIC_MAN[os.path.normcase(
            os.path.abspath(bad))][1], str), "a damaged pack's error is cached as text, raised fresh each time")
        made_again(cfg, store, tmp, zdata)
        newer_by_add(cfg, store, tmp, zdata)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("music packs: %d passed, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
