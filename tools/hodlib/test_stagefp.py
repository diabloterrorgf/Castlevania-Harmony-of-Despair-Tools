"""Tests for stagefp.py (OpenHoD's kinds\\stage_fp.txt, T-recomp-fork-stage-version-check): same files give the same
fingerprint, one byte changed gives another, the order of mods doesn't matter, and the text matches the fork's parser
(src/online/game/chsync.cpp ParseFingerprints)."""
import os
import re
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import stagefp  # noqa: E402

U1 = "11111111-2222-4333-8444-555555555555"
U2 = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"


def make(root, name, files):
    folder = os.path.join(root, name)
    for rel, data in files.items():
        p = os.path.join(folder, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    return folder


def chapter_def():
    from hodlib.stage import StageDef
    return StageDef("stage31_00", "map31_00", 31, 7, 0, 0, 0, 0, "BGM_1_1", "").serialize()


def installs(root, check):
    """The Mod Loader's own install of one .hodchapter under other package and chapter numbers (B-tools-stagefp-install-names)."""
    from hodlib import chapterpack, levelscript
    from hodlib.arc import write_arc
    from hodlib.stage import Enemy, Gimmick, SetFile, StageDef

    def pack(name, wall=5, x=10, pixel=b"\1", script=b"-- a", soul=None, **settings):
        built = os.path.join(root, "built_" + name)
        sf = SetFile(enemies=[Enemy(x, 20, "zombi")], gimmicks=[Gimmick(5, 5, "eraseWall", struct.pack(">II", 31, 0) + bytes([wall] * 8))])
        if soul:   # (a chest with a game mod's soul: (its UUID, the number it had where the level was exported))
            sf.gimmicks.append(Gimmick(9, 9, "treasureBox", struct.pack(">6I", 1, 0, 0, 0, 6 << 16 | soul[1], 100)))
            settings["item_slots"] = {soul[0]: {"kind": "soul", "index": soul[1], "name": "a soul"}}
        song = struct.pack(">I", chapterpack.text_bank(31) | 0x123) + b"BGM_X".ljust(32, b"\0")
        make(root, "built_" + name, {
            "000info/package31.dat": b"PackageInfo\r\n", "data/text/textres31_en.txrc": b"text", "data/sound/bgm31_def.dat": song,
            "data/stage/stage31_def.dat": StageDef("stage31_99", "map31_99", 31, chapterpack.text_bank(31) | 7, 0, 0, 0, 0, "BGM_1_1", "").serialize(),
            "data/stage/map31_99.dds": b"dds", "data/stage/stage31_99_hit.hit2": b"hit", "data/stage/stage31_99_set.dat": sf.serialize(),
            "data/gimmick/ewall/ewall31_00.dds": b"wall", "data/arc/x.arc": write_arc([("data/stage/stage31_99_far.dds", pixel * 500)])})
        hdr, lua, out = os.path.join(built, "h.header"), os.path.join(root, name + ".lua"), os.path.join(root, name + chapterpack.EXT)
        for p, data in ((hdr, bytes(chapterpack.HEADER_SIZE)), (lua, script)):
            with open(p, "wb") as f:
                f.write(data)
        chapterpack.export_package(built, hdr, out, dict({"title": name, "package": 31, "stage": "stage31_99", "map": "map31_99",
                                                          "uuid": U1, "script": dict(levelscript.MANIFEST)}, **settings),
                                   extra_files={levelscript.FILE: lua})
        return out

    def fp(p, pkg, chapter):
        d = os.path.join(root, "pc%d_%d" % (pkg, chapter))
        got = chapterpack.install(p, d, os.path.join(d, "headers"), pkg, chapter)["folder"]
        return stagefp.folder_fingerprint(got)
    same = pack("same")
    want = fp(same, 21, 12)
    check(want is not None and {fp(same, 31, 12), fp(same, 45, 40), fp(same, 21, 13)} == {want},
          "one chapter under any package and chapter number: one fingerprint")
    for name, p in (("a wall of another kind", pack("wall", wall=6)), ("an enemy elsewhere", pack("enemy", x=11)),
                    ("another picture in an arc", pack("arc", pixel=b"\2")), ("a time limit", pack("limit", time_limit=600)),
                    ("another script", pack("script", script=b"-- b"))):
        got = {fp(p, 21, 12), fp(p, 45, 40)}
        check(len(got) == 1 and want not in got, "%s: another fingerprint, under any number" % name)
    # a mod's item counts by its UUID, whatever number it had on the author's PC (a start gives it this start's: itemwords)
    a116, a117, b116 = (fp(pack("soul%d" % k, soul=s), 21, 12) for k, s in enumerate(((U1, 116), (U1, 117), (U2, 116))))
    check(a116 == a117 and a116 != b116 and None not in (a116, b116), "a mod's item: by its UUID, not its number")
    d = os.path.join(root, "pc21_12", "HoDMod_21")
    before = stagefp.folder_fingerprint(d)
    with open(os.path.join(d, "data", "stage", "map21_00.dds"), "wb") as f:
        f.write(b"ddx")
    check(stagefp.folder_fingerprint(d) != before, "a file changed after the first look is seen")


def main():
    root = tempfile.mkdtemp(prefix="stagefp_")
    fails = []

    def check(cond, what):
        if not cond:
            fails.append(what)
    try:
        files = {"data/stage/stage31_99_def.dat": b"\x01" * 64, "data/stage/map31.bin": bytes(range(256)),
                 "mod.json": b"{}"}
        a = make(root, "a", files)
        b = make(root, "b", files)
        fa, fb = stagefp.folder_fingerprint(a), stagefp.folder_fingerprint(b)
        check(fa is not None and fa == fb, "same files, same fingerprint")
        # one byte changed
        changed = dict(files)
        changed["data/stage/map31.bin"] = bytes(range(255)) + b"\x00"
        check(stagefp.folder_fingerprint(make(root, "c", changed)) != fa, "one byte changed, another fingerprint")
        # a file renamed, or one more file
        ren = {"data/stage/stage31_99_def.dat": files["data/stage/stage31_99_def.dat"],
               "data/stage/map32.bin": files["data/stage/map31.bin"]}
        check(stagefp.folder_fingerprint(make(root, "d", ren)) != fa, "a renamed file counts")
        more = dict(files)
        more["data/stage/extra.bin"] = b""
        check(stagefp.folder_fingerprint(make(root, "e", more)) != fa, "an added empty file counts")
        # outside data\ does not count
        meta = dict(files)
        meta["mod.json"] = b'{"title": "other"}'
        check(stagefp.folder_fingerprint(make(root, "f", meta)) == fa, "mod.json is not a stage file")
        # case of the path does not count (the game's files are found by any case)
        up = {k.upper() if k.startswith("data/stage/map") else k: v for k, v in files.items()}
        up = {("data/" + k[5:] if k.startswith("DATA/") else k): v for k, v in up.items()}
        check(stagefp.folder_fingerprint(make(root, "g", up)) == fa, "path case does not count")
        check(stagefp.folder_fingerprint(make(root, "h", {"mod.json": b"{}"})) is None, "no data folder: none")

        pk = [{"kind": "mod", "folder": a, "mod": {"uuid": U1}},
              {"kind": "mod", "folder": make(root, "i", changed), "mod": {"uuid": U2.upper()}},
              {"kind": "editor", "folder": b, "mod": {"uuid": U2}},
              {"kind": "music", "folder": b, "mod": {"uuid": "cccccccc-bbbb-4ccc-8ddd-eeeeeeeeeeee"}},
              {"kind": "mod", "folder": b, "mod": {}}]
        fps = stagefp.from_packages(pk)
        check(sorted(fps) == [U1, U2] and fps[U1] == fa, "chapters by uuid, only mod packages: %r" % fps)
        check(stagefp.fork_text(stagefp.from_packages(list(reversed(pk)))) == stagefp.fork_text(fps),
              "the order of mods doesn't matter")
        dup = pk + [{"kind": "mod", "folder": b, "mod": {"uuid": U1}}]
        check(U1 not in stagefp.from_packages(dup), "a uuid two packages give has no fingerprint")

        text = stagefp.fork_text(fps)
        lines = text.split("\n")
        check(lines[0] == "stagefp 1" and text.endswith("\n") and "\r" not in text, "header and LF")
        check(all(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12} [0-9a-f]{16}", ln)
                  for ln in lines[1:-1]) and len(lines) == 4, "lines as the fork's parser reads them: %r" % text)
        check(stagefp.fork_text({}) == "", "no chapters: no file")
        installs(root, check)
        # damaged levels: no fingerprint or one of the bytes as they are, and never an error (a start asks for all of them)
        bad = {"data/stage/stage31_def.dat": chapter_def(), "data/stage/stage31_00_set.dat": b"", "romtiles.json": b"{",
               "data/enemy/custom_enemies.json": b'{"enemies": [3], "installed": {"package": 31, "enemies": [{"game_name": "x", "runs": "y", "enemy": "z"}]}}',
               "data/enemy/EnemyParam31.dat": b"ENE", "data/arc/x.arc": b"arc", "data/text/textres31_en.txrc": b"t"}
        for leave in [()] + [(k,) for k in bad] + [("romtiles.json", k) for k in bad]:
            d = make(root, "bad_" + "_".join(str(sorted(bad).index(k)) for k in leave), {k: v for k, v in bad.items() if k not in leave})
            try:
                stagefp.from_packages([{"kind": "mod", "folder": d, "mod": {"uuid": U1}}])
            except Exception as e:  # noqa: BLE001
                check(False, "a damaged level stops the start (%s left out): %s: %s" % (leave, type(e).__name__, e))
        from hodlib import kinds
        check(stagefp.FORK_FILE in kinds.ENGINE_FILES, "kinds.write_files writes it (and removes a stale one)")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for f in fails:
        print("FAIL", f)
    print("test_stagefp: %s" % ("%d failure(s)" % len(fails) if fails else "all passed"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
