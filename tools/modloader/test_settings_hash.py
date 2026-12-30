"""A level's settings in the content hashes (hodlib/levelsettings.py, docs/research/LEVEL_SETTINGS_HASH.md): what only the
manifest / mod.json says, so a level exported again with one changed needs another pack hash, installed hash and set code; a
level with none keeps the ones it always had, and no uuid changes. Mod lists between these tools and 0.10.1's, which hash
without them (the old side: its own modlist.py from git, when the commit is here). Real packs and installs in a temp
folder, no game.
  .venv/Scripts/python.exe -I tools/modloader/test_settings_hash.py [hashes | lists]   (both parts without; they can run at once)"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import forkids, bossrules, chapterpack, identity, levelscript, levelsettings, musiczones, sharepack  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import modlist, modloader as ml, roomsetup  # noqa: E402

fails = []
PARTS = sys.argv[1:] or ["hashes", "lists"]


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (detail,)))
    cond or fails.append(what)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def old_pack(path):
    """pack_hash as it was before the settings counted: the package's files and its header."""
    with zipfile.ZipFile(path) as z:
        return modlist.entries_hash([(n, hashlib.sha256(z.read(n)).hexdigest()) for n in z.namelist()
                                     if n.startswith("package/") or n == "package.header"])


def old_game(folder):
    return modlist.entries_hash([(rel, modlist.file_sha256(full)) for rel, full in modlist.folder_files(folder)])


U = "6f9619ff-8b86-4d01-b42d-00cf4fc964ff"
BOSS = {"kind": "boss", "x": 600, "y": 200, "name": "ya_skl"}
GRAB = {"x": 600, "y": 200, "name": "ya_skl", "grab": "yes"}
PATH = {"paths": [{"id": 1, "points": [[1, 2], [30, 2]], "layer": "normal"}],
        "links": [{"x": 5, "y": 6, "name": "ya_skl", "path": 1, "layer": "normal"}]}
# every setting the tools write, with two values that play differently
TWO_OF = {
    "time_limit": (600, 900),
    "boss_rules": ([BOSS], [dict(BOSS, intro=False)]),
    "enemy_grab": ([GRAB], [dict(GRAB, grab="no")]),
    "music_zones": ([{"x": 1, "y": 2, "w": 3, "h": 4, "cue": "BGM_1_1"}], [{"x": 1, "y": 2, "w": 9, "h": 4, "cue": "BGM_1_1"}]),
    "boss_rooms": ([{"room": 3, "end": "clear"}], [{"room": 3, "end": "clear", "bar": False}]),
    "enemy_paths": (PATH, dict(PATH, paths=[dict(PATH["paths"][0], points=[[1, 2], [40, 2]])])),
    "collision_shapes": ([{"room": 1, "code": 16, "mod": U, "shape": "a"}], [{"room": 1, "code": 16, "mod": U, "shape": "b"}]),
    "collision_cells": ({"w": 4, "h": 4, "cells": [[1, 1, U, "a"]]}, {"w": 4, "h": 4, "cells": [[1, 2, U, "a"]]}),
    "needs_object_heap_mib": (32, 64)}
RICH = {k: v[0] for k, v in TWO_OF.items() if not k.startswith("collision")}

top = tempfile.mkdtemp(prefix="hod_settingshash_")
root = os.path.join(top, "a", "b", "c")   # (the loader looks for start scripts some folders above the game: never in the full %TEMP%)
os.makedirs(root)
try:
    built = os.path.join(root, "built")
    sd = StageDef("stage31_99", "map31_99", 31, chapterpack.text_bank(31), 0, 0, 0, 0, "BGM_1_1", "")
    put(os.path.join(built, "000info", "package31.dat"), b"PackageInfo\r\n")
    for n, b in (("stage31_def.dat", sd.serialize()), ("map31_99.dds", b"dds"), ("stage31_99_hit.hit2", b"hit"),
                 ("stage31_99_set.dat", b"set")):
        put(os.path.join(built, "data", "stage", n), b)
    hdr = os.path.join(root, "h.header")
    put(hdr, b"\0" * chapterpack.HEADER_SIZE)
    MAN = {"title": "zz", "package": 31, "stage": "stage31_99", "map": "map31_99", "needs_hodmods": ["collision-shapes"],
           "titles": {"en": "zz"}, "music_packs": [{"id": "a", "title": "b", "cues": ["c"]}], "author": "me", "editor_id": "e1"}

    def pack(name, settings=None, script=None, **more):
        out = os.path.join(root, name + chapterpack.EXT)
        extra = None
        if script:
            put(os.path.join(root, "script.lua"), script)
            extra, more = {levelscript.FILE: os.path.join(root, "script.lua")}, dict(more, script=dict(levelscript.MANIFEST))
        chapterpack.export_package(built, hdr, out, dict(MAN, **dict(settings or {}, **more)), extra_files=extra)
        return out

    bare, rich = pack("bare"), pack("rich", RICH)
    H0 = modlist.pack_hash(bare)

    # installed for real, twice at the same numbers (two PCs) and at others
    def install(path, pc, pkg, chapter):
        mk = os.path.join(root, pc, "content")
        hd = os.path.join(root, pc, "headers")
        inst = chapterpack.install(path, mk, hd, pkg, chapter, extra={"pack_sha256": modlist.pack_hash(path)})
        f = inst["folder"]
        with open(os.path.join(f, "mod.json"), encoding="utf-8") as fh:
            mod = json.load(fh)
        return {"folder": f, "package": pkg, "title": "zz", "mod": mod, "kind": "mod", "name": os.path.basename(f)}, \
            os.path.join(hd, os.path.basename(f) + ".header")

    def hashes():
        ok("no setting: the pack hash from before", H0 == old_pack(bare))
        ok("the empty ones count as none", modlist.pack_hash(pack("empty", {k: type(v[0])() for k, v in TWO_OF.items()})) == H0)
        ok("what doesn't change play doesn't count", modlist.pack_hash(pack("named", title="other", titles={"en": "x"}, author="you",
           created="2001-01-01", editor_id="e2", uuid=U, music_packs=[], needs_mods=[], preferred_chapter=7)) == H0)
        seen = {H0}
        for key, values in TWO_OF.items():
            hs = [modlist.pack_hash(pack("k%d_%s" % (n, key), {key: v})) for n, v in enumerate(values)]
            ok("%s: none, one value and another are three hashes" % key, len({H0, *hs}) == 3 and not seen & set(hs), hs)
            seen.update(hs)
            ok("... the plain hash stays", all(modlist.pack_hash(os.path.join(root, "k%d_%s%s" % (n, key, chapterpack.EXT)), settings=False)
                                                == H0 for n in (0, 1)))
        ok("a key nobody named counts too, false as well", len({H0, *(modlist.pack_hash(pack("new%d" % i, {"new_key": v}))
           for i, v in enumerate((True, False, 3)))}) == 4)
        fights = [modlist.pack_hash(pack("fight%d" % i, {"skeletons_go_on": v})) for i, v in enumerate((True, False, "junk"))]
        ok("skeletons_go_on: true counts, anything else is none", fights[0] != H0 and fights[1:] == [H0, H0], fights)
        u = "e3aba805-1edb-410a-894d-fca76d81b2ad"
        nexts = [modlist.pack_hash(pack("next%d" % i, {"next_chapter": v})) for i, v in enumerate(({"uuid": u, "name": "a"}, {"uuid": u}, 35))]
        ok("next_chapter: the uuid counts, its name and a number don't", nexts[0] == nexts[1] != H0 and nexts[2] == H0, nexts)
        scripts = [pack("script%d" % i, script=b"-- %d" % i) for i in (1, 2)]
        ok("the level's script counts in the pack hash", len({H0, *map(modlist.pack_hash, scripts)}) == 3 and
           {modlist.pack_hash(p, settings=False) for p in scripts} == {H0})
        ok("bytes hash as the path", modlist.pack_hash(open(rich, "rb").read()) == modlist.pack_hash(rich))
        ok("the same pack exported at another time", modlist.pack_hash(pack("later", RICH, created="2001-01-01", title="other")) ==
           modlist.pack_hash(rich))
        for p in (bare, rich, scripts[0]):
            want = identity.migrate_hodchapter(old_pack(p))
            ok("the level uuid of a pack without one never changes (%s)" % os.path.basename(p),
               sharepack._chapter_uuid(open(p, "rb").read())[0] == want == ml._pack_uuid({}, p))
        with zipfile.ZipFile(os.path.join(root, "m.hodmusic"), "w") as z:
            z.writestr("manifest.json", json.dumps({"format": "hodmusic", "tracks": [1]}))
            z.writestr("package/x", b"x")
        ok("a music pack's manifest has no settings", modlist.pack_hash(os.path.join(root, "m.hodmusic")) ==
           modlist.pack_hash(os.path.join(root, "m.hodmusic"), settings=False))

        # a manifest that can't be read, or whose rows are junk: the hash from before, nothing raised
        def raw(name, manifest):
            out = os.path.join(root, name + ".zip")
            with zipfile.ZipFile(bare) as z, zipfile.ZipFile(out, "w") as w:
                for n in z.namelist():
                    if n != "manifest.json":
                        w.writestr(n, z.read(n))
                    elif manifest is not None:
                        w.writestr(n, manifest)
            return out
        junk = [None, b"", b"{broken", b"\xff\xfe", b"[]", b"7", b"[" * 200000] + [json.dumps(dict(MAN, **m)).encode() for m in (
            {"boss_rules": 5}, {"boss_rules": [5, None, {}]}, {"time_limit": "x"}, {"time_limit": [1]}, {"music_zones": {"x": 1}},
            {"boss_rooms": [[]]}, {"enemy_paths": [1]}, {"collision_shapes": {"a": 1}}, {"collision_cells": [1]},
            {"needs_object_heap_mib": "64"}, {"needs_object_heap_mib": True}, {"boss_rules": [dict(BOSS, x=-1)]},
            {"boss_rules": [dict(BOSS, kind=[])]}, {"enemy_grab": [5, None, {}, dict(GRAB, grab=[])]}, {"enemy_paths": {"paths": [{"id": []}], "links": [{"name": []}]}})]
        bad = []
        for i, m in enumerate(junk):
            try:
                if modlist.pack_hash(raw("junk%d" % i, m)) != H0:
                    bad.append((i, m and m[:60]))
            except Exception as e:  # noqa: BLE001
                bad.append((i, repr(e)))
        ok("a damaged manifest or row counts for nothing and raises nothing", not bad, bad)

        def code(p, chapter):
            return modlist.set_code([{"package": p["package"], "chapter": chapter, "game_sha256": modlist.game_hash(p["folder"])}], [])

        def replaced(path, inst):
            return ml._pack_replaced({"path": path, "ok": True, "exists": True}, inst["mod"], inst["folder"])

        def by_0101(inst, path):
            """The install as 0.10.1 leaves it: its mod.json names the plain pack hash."""
            mod = dict(inst["mod"], pack_sha256=old_pack(path))
            put(os.path.join(inst["folder"], "mod.json"), json.dumps(mod).encode())
            return dict(inst, mod=mod)

        a_bare, _ = install(bare, "a", 17, 13)
        g_bare, c_bare = modlist.game_hash(a_bare["folder"]), code(a_bare, 13)
        ok("installed, no setting: the installed hash from before (nothing an install writes down counts)",
           g_bare == old_game(a_bare["folder"]), levelsettings.package_settings(a_bare["folder"]))
        ok("the installed pack is not replaced by itself", not replaced(bare, a_bare) and not replaced(bare, by_0101(a_bare, bare)))
        for key, values in TWO_OF.items():
            p0, p1 = (os.path.join(root, "k%d_%s%s" % (n, key, chapterpack.EXT)) for n in (0, 1))
            i0, _ = install(p0, "s", 17, 13)
            g0, r0 = modlist.game_hash(i0["folder"]), (replaced(p0, i0), replaced(p1, i0), replaced(bare, i0))
            old = by_0101(i0, p0)
            ro = (replaced(p0, old), replaced(p1, old), replaced(bare, old))
            same = levelsettings.package_settings(i0["folder"])
            ok("%s: the install has what the pack has" % key, set(same) == {key} and modlist.same_settings(p0, i0["folder"]), same)
            i1, _ = install(p1, "s", 17, 13)
            ok("... the same game files, another installed hash and set code", len({g_bare, g0, modlist.game_hash(i1["folder"])}) == 3 and
               old_game(i1["folder"]) == g_bare and code(i1, 13) != c_bare)
            ok("... to update with another value or without, not by itself", r0 == (False, True, True), r0)
            ok("... an install by 0.10.1: the same, so nothing asks for an update only for the new hash", ro == (False, True, True), ro)
        i1, h1 = install(scripts[0], "s", 17, 13)
        ok("a script: to update when it changes or goes", [replaced(p, i1) for p in (scripts[0], scripts[1], bare)] == [False, True, True] and
           [replaced(p, by_0101(i1, scripts[0])) for p in (scripts[0], scripts[1], bare)] == [False, True, True])
        out = os.path.join(root, "rescript" + chapterpack.EXT)
        ml._repack(i1, h1, out)
        i2, _ = install(out, "s2", 17, 13)
        ok("... in a pack made from the install too", modlist.pack_hash(out) == modlist.repack_hash(i1["folder"], h1) and
           modlist.game_hash(i2["folder"]) == modlist.game_hash(i1["folder"]) and not replaced(out, i2) and not replaced(out, by_0101(i2, out)))
        # (the install's settings name the next chapter by its uuid alone: the pack made from it has to say it as a level does)
        i3, h3 = install(pack("leads", {"next_chapter": {"uuid": U, "name": "After it"}}), "s3", 17, 13)
        out = os.path.join(root, "releads" + chapterpack.EXT)
        ml._repack(i3, h3, out)
        ok("a level that leads into another: in a pack made from the install too, with the name", modlist.pack_hash(out) ==
           modlist.repack_hash(i3["folder"], h3) and chapterpack.read_manifest(out).get("next_chapter") == {"uuid": U, "name": "After it"})

        full = {k: v[0] for k, v in TWO_OF.items()}
        everything = pack("everything", full)
        a, hdr_a = install(everything, "a", 17, 13)   # (the update: the same folder, so its mod.json is read again)
        b, _ = install(everything, "b", 17, 13)
        c, hdr_c = install(everything, "c", 9, 20)   # (another package and chapter: files renamed, the stage definition rewritten)
        g = modlist.game_hash(a["folder"])
        ok("the same on another PC", modlist.game_hash(b["folder"]) == g and code(b, 13) == code(a, 13))
        with zipfile.ZipFile(everything) as z:
            ok("what is added is the same in the pack and in every install, whatever its numbers", modlist._pack_extra(z) ==
               modlist._folder_settings(a["folder"]) == modlist._folder_settings(c["folder"]) and len(modlist._pack_extra(z)) == 1)
        for what, p, h in (("at its numbers", a, hdr_a), ("in another slot", c, hdr_c)):
            out = os.path.join(root, "re%d%s" % (p["package"], chapterpack.EXT))
            ml._repack(p, h, out)
            back = chapterpack.read_manifest(out)
            ok("a pack made from the install %s has the hash the list names, and every setting" % what,
               modlist.pack_hash(out) == modlist.repack_hash(p["folder"], h) and all(back.get(k) for k in TWO_OF) and
               back["uuid"] == p["mod"]["uuid"])
            d, _ = install(out, "d%d" % p["package"], p["package"], p["mod"]["installed_chapter"])
            ok("... and installs as the same setup", modlist.game_hash(d["folder"]) == modlist.game_hash(p["folder"]) and not replaced(out, d))
        levelsettings.open = lambda *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use"))
        os.utime(os.path.join(b["folder"], "mod.json"))   # (not in the cache)
        first = modlist.game_hash(b["folder"])
        del levelsettings.open
        ok("a mod.json that can't be opened at the moment: none then, and not kept",
           first == g_bare and modlist.game_hash(b["folder"]) == g)
        put(os.path.join(b["folder"], "mod.json"), b"{broken")
        ok("a damaged mod.json: none, nothing raised", modlist.game_hash(b["folder"]) == g_bare)
        os.remove(os.path.join(b["folder"], "mod.json"))
        ok("... a missing one too", modlist.game_hash(b["folder"]) == g_bare)

        # the files the tools write themselves into an install (hodlib/ownfiles.py)
        def ids(p, doc):
            put(os.path.join(p["folder"], "openhod_ids.json"), json.dumps(doc).encode())
        s, hdr_s = install(pack("started", uuid=U), "st", 17, 13)
        g0, r0, c0 = modlist.game_hash(s["folder"]), modlist.repack_hash(s["folder"], hdr_s), code(s, 13)
        ok("OpenHoD's start writes its file", forkids.sync_folders([s["folder"]]) == [] and
           os.path.isfile(os.path.join(s["folder"], "openhod_ids.json")))
        ok("... and the installed hash, the pack hash and the set code stay", (modlist.game_hash(s["folder"]),
           modlist.repack_hash(s["folder"], hdr_s), code(s, 13)) == (g0, r0, c0))
        out = os.path.join(root, "started2" + chapterpack.EXT)
        ml._repack(s, hdr_s, out)
        with zipfile.ZipFile(out) as z:
            ok("... a pack made from the install doesn't hold it", "package/openhod_ids.json" not in z.namelist() and
               modlist.pack_hash(out) == r0)
        for left in ("openhod_ids.json.tmp", "data/stage/stage17_def.dat.1a2b3c.hodtmp", "data/enemy/x.dat.1a2b3c4d.tmp", "hodtitles.json"):
            put(os.path.join(s["folder"], *left.split("/")), b"{}")
            ok("... %s doesn't count" % left, modlist.game_hash(s["folder"]) == g0)
            os.remove(os.path.join(s["folder"], *left.split("/")))
        put(os.path.join(s["folder"], "readme.tmp"), b"x")
        ok("... any other file does", modlist.game_hash(s["folder"]) != g0)
        os.remove(os.path.join(s["folder"], "readme.tmp"))
        mine = {"version": 1, "enemies": [{"record": "DLL_aaaab", "uuid": U, "name": "x"}]}
        seen = set()
        for doc in (mine, {"version": 1, "enemies": [dict(mine["enemies"][0], uuid="7" + U[1:])]}):
            ids(s, doc)
            forkids.sync_folders([s["folder"]])
            seen.add(modlist.game_hash(s["folder"]))
        ok("an author's own file counts, and other UUIDs in it are another hash", len(seen | {g0}) == 3)
        out = os.path.join(root, "authors" + chapterpack.EXT)
        ml._repack(s, hdr_s, out)
        with zipfile.ZipFile(out) as z:
            ok("... and goes into a pack as it is", json.loads(z.read("package/openhod_ids.json")) == doc and
               modlist.pack_hash(out) == modlist.repack_hash(s["folder"], hdr_s))
        ids(s, dict(mine, written_by="HoD Tools"))
        ok("a file with the tools' mark doesn't count: the next start writes it again", modlist.game_hash(s["folder"]) == g0 and
           forkids.write_folder(s["folder"])[0] == "written")
        put(os.path.join(s["folder"], "mod.json"), b"{}")
        ok("... but in a package no start writes it for, it does", modlist.game_hash(s["folder"]) != g0)

        # an install from the level editor (before it installed through the Mod Loader): its settings are its built level's
        def editor(**project):
            f = os.path.join(root, "e", "content", "HoDEditor_17")
            shutil.rmtree(f, ignore_errors=True)
            shutil.copytree(a_bare["folder"], f, ignore=shutil.ignore_patterns("mod.json"))
            put(os.path.join(f, "editor_project.json"), json.dumps(project).encode())
            return {"folder": f, "package": 17, "title": "zz", "mod": None, "kind": "editor", "name": "HoDEditor_17"}
        e = editor(name="x", width=4, height=4, time_limit_minutes=10)
        ok("an editor install without settings: as before", modlist.game_hash(e["folder"]) == g_bare)
        e = editor(normal={"enemies": [{"x": 600, "y": 200, "name": "ya_skl", "boss": True, "grab": "yes"}]}, custom_time_limit=True, time_limit_minutes=10,
                   music_zones=RICH["music_zones"], boss_rooms=[{"room": 9, "end": "clear"}], boss_rooms_game=RICH["boss_rooms"],
                   collision_shapes_game=full["collision_shapes"], collision_shapes=[], collision_cells=full["collision_cells"],
                   object_memory_mib=32)
        d, _ = install(pack("nopath", {k: v for k, v in full.items() if k != "enemy_paths"}), "np", 17, 13)
        ok("an editor install: as the pack's install", modlist.game_hash(e["folder"]) == modlist.game_hash(d["folder"]),
           (levelsettings.package_settings(e["folder"]), levelsettings.package_settings(d["folder"])))
        out = os.path.join(root, "ree" + chapterpack.EXT)
        ml._repack(e, hdr_a, out)
        d, _ = install(out, "de", 17, 13)
        ok("... a pack made from it has the hash the list names, and installs as the same setup", modlist.pack_hash(out) ==
           modlist.repack_hash(e["folder"], hdr_a) and modlist.game_hash(d["folder"]) == modlist.game_hash(e["folder"]))

    # ---------------------------------------------------------------- mod lists between tools
    def lists():
        g_bare = modlist.game_hash(install(bare, "a", 17, 13)[0]["folder"])
        a, _ = install(rich, "a2", 17, 13)
        ml.gamepaths.check_listable = lambda e: None

        def pc(name, *packs):
            """Another player's PC: its own loader data and game, with these packs in its list, installed from 17/13 on."""
            d = os.path.join(root, "pc_" + name)
            ml.DATA, ml.IMPORTS = os.path.join(d, "data"), os.path.join(d, "data", "imports")
            if not os.path.isdir(d):
                for sub in ("", "Headers/"):
                    os.makedirs(os.path.join(d, "game", "user", "0000000000000000", "58410A7A", sub + "00000002"))
                put(os.path.join(d, "game", "harmonyrecomp.exe"), b"MZ" + b"\0" * 64)
                put(os.path.join(d, "game", "openhod.json"), b"{}")   # (the Mod Loader works with OpenHoD only)
                put(os.path.join(ml.DATA, "config.json"), json.dumps({"exe": os.path.join(d, "game", "harmonyrecomp.exe"),
                                                                      "content_root": os.path.join(d, "game", "user")}).encode())
                for p in packs:
                    ml.track(p, False)
                apply([{"id": m["id"], "package": 17 + i, "chapter": 13 + i} for i, m in enumerate(ml.state()["mods"])])

        def apply(want):
            ml.apply_plan(want, {m["id"]: [m["installed"]["package"], m["installed"]["chapter"]]
                                 for m in ml.state()["mods"] if m.get("installed")})

        def setup():
            return modlist.set_code(*ml.current_setup(ml.config())[:2])

        def export(name, files=True):
            return ml.export_list(os.path.join(root, name), files)["path"]

        def written(path):
            with open(path, "rb") as f:
                head = f.read(2)
            if head != b"PK":
                return json.load(open(path, encoding="utf-8"))
            with zipfile.ZipFile(path) as z:
                return json.loads(z.read(modlist.LIST_NAME))

        def as_old(path, out):
            """The list 0.10.1 writes for the same setup: plain hashes, version 1, no marker."""
            v, cfg = written(path), ml.config()
            full = {p["package"]: p["folder"] for p in ml.packages(cfg)}
            for k in ("settings_in_hashes", "contents_in_hashes", "content_code", "levels_in_hashes", "level_code"):
                v.pop(k)
            v["format_version"] = 1
            with zipfile.ZipFile(path) as z:
                files = {}
                for c in v["chapters"]:
                    c.pop("content_sha256", None)
                    c.pop("level_sha256")
                    data = z.read(c["file"])
                    c["game_sha256"], c["pack_sha256"] = old_game(full[c["package"]]), modlist.pack_hash(data, settings=False)
                    c["file"] = "files/%s.hodchapter" % c["pack_sha256"]
                    files[c["file"]] = os.path.join(root, c["pack_sha256"])
                    put(files[c["file"]], data)
            v["set_code"] = modlist.set_code(v["chapters"], v["game_mods"], "packed")
            return modlist.write(os.path.join(root, out), v, files)

        def matched(path):
            """The list imported as the page does: the files added, the plan put in -> (first check, the check after)."""
            r = ml.check_list(path, add=True)
            apply(r["plan"]["mods"])
            return r, ml.check_list(path)

        put(os.path.join(built, "data", "stage", "stage31_99_hit.hit2"), b"another")
        other = pack("another", title="Another")
        put(os.path.join(built, "data", "stage", "stage31_99_hit.hit2"), b"hit")
        pc("off", rich, other)
        l_off, lone_off = export("off.hodlist"), export("off_alone.hodlist", False)
        o_off = as_old(l_off, "old_off.hodlist")
        pc("on", bare, other)
        l_on = export("on.hodlist")
        o_on = as_old(l_on, "old_on.hodlist")
        W = [written(p) for p in (l_off, lone_off, l_on)]
        ok("version 2 only with settings; every list says how it hashes", [w["format_version"] for w in W] == [2, 2, 1] and
           all(w["settings_in_hashes"] is True for w in W))
        ok("a list with no setting has the old hashes and set code", W[2]["set_code"] == written(o_on)["set_code"] and
           [c["game_sha256"] for c in W[2]["chapters"]] == [c["game_sha256"] for c in written(o_on)["chapters"]])

        pc("new_new")
        r, r2 = matched(l_off)
        ok("new to new, settings: the files go in, the same set code", len(r["added"]) == 2 and r2["same"] and not r2["older_note"] and
           r2["current_code"] == W[0]["level_code"], r2)
        r = ml.check_list(l_on)
        ok("... the list without them is another version here", not r["same"] and
           [c["status"] for c in r["chapters"]] == ["in-file", "installed"] and not r["older_note"], r["chapters"])
        r, r2 = matched(l_on)
        ok("... and puts that version in", r2["same"] and r2["current_code"] == W[2]["level_code"], r2)
        pc("on")
        ok("none here, the list has some: a difference", not ml.check_list(lone_off)["same"] and
           ml.check_list(lone_off)["chapters"][0]["status"] != "installed")

        pc("old_new")
        r, r2 = matched(o_off)
        ok("old to new, settings in the file: nothing is called damaged, every chapter goes in", len(r["added"]) == 2 and r2["complete"])
        ok("... it matches as far as that list can tell, and the difference is said", r2["same"] and "own settings" in r2["older_note"] and
           r2["older_note"] in r2["notes"] and r2["current_code"] != r2["list"]["set_code"], r2["notes"])
        ok("... a second import adds nothing", ml.check_list(o_off, add=True)["added"] == [])
        r = ml.check_list(o_on)
        ok("... a list by older tools whose file has no settings: another version here", not r["same"] and
           r["chapters"][0]["status"] == "in-file", r["chapters"])
        lone = written(o_on)
        for c in lone["chapters"]:
            c.pop("file")
        r = ml.check_list(modlist.write(os.path.join(root, "old_alone.hodlist"), lone))
        ok("an old list without its files can't tell: the same, and the note says so", r["same"] and r["older_note"])
        pc("old_new_other", pack("rich3", dict(RICH, time_limit=900)), other)   # (the same files, another time limit)
        r = ml.check_list(o_off)
        ok("old to new, the list's file has other settings than the level here: told, not the same", not r["same"] and
           [c["status"] for c in r["chapters"]] == ["in-file", "installed"], r["chapters"])
        r, r2 = matched(o_off)
        ok("... its file goes in, in its place", len(r["added"]) == 1 and r2["complete"] and r2["same"] and
           ml.check_list(o_off, add=True)["added"] == [] and modlist.folder_settings(next(
               p["folder"] for p in ml.packages(ml.config()) if p["package"] == 17)) == modlist.settings_of(modlist.pack_extra(rich)), r2)
        pc("old_new_on")
        r, r2 = matched(o_on)
        ok("old to new, no setting: as ever, the same set code", r2["same"] and not r2["older_note"] and
           r2["current_code"] == r2["list"]["set_code"])
        pc("both", pack("rich2", RICH, uuid=U), bare)   # (both versions in the list: the one the old tools play goes in)
        r = ml.check_list(o_on)
        ids = {m["id"]: m["path"] for m in ml.state()["mods"]}
        apply([{"id": i, "package": 40 + k, "chapter": 20 + k} for k, i in enumerate(ids)])
        r = ml.check_list(o_on)
        ok("an old list with both versions here: the one without settings", not r["older_note"] and
           os.path.samefile(ids[r["plan"]["mods"][0]["id"]], bare), r["plan"]["mods"])
        with zipfile.ZipFile(o_on) as z, zipfile.ZipFile(os.path.join(root, "hurt.hodlist"), "w") as w:
            n0 = written(o_on)["chapters"][1]["file"]
            for n in z.namelist():
                w.writestr(n, z.read(n) if n != n0 else open(rich, "rb").read())
        pc("hurt")
        try:
            ml.check_list(os.path.join(root, "hurt.hodlist"), add=True)
            ok("a file that really is another is still damaged", False)
        except chapterpack.PackError as e:
            ok("a file that really is another is still damaged", "damaged" in str(e), e)

        # the old side: 0.10.1's own reader and hashes
        rel = subprocess.run(["git", "show", "6d3d5a45:tools/modloader/modlist.py"], cwd=HERE, capture_output=True)
        if rel.returncode:
            print("skip  the old side (0.10.1's commit is not in this checkout)")
        else:
            import types
            from hodlib import customenemies
            customenemies.PRIVATE_PROFILES = ("hodfork",)   # (what that version reads here)
            old = types.ModuleType("modlist_0101")
            exec(compile(rel.stdout.decode("utf-8"), "modlist_0101", "exec"), old.__dict__)
            for p in (l_off, lone_off):
                try:
                    old.read(p)
                    ok("new to old, settings: told to update", False)
                except old.ListError as e:
                    ok("new to old, settings: told to update", "newer Mod Loader" in str(e) and "update the tools" in str(e), e)
            v, members = old.read(l_on)
            ok("new to old, no setting: read, its set code right, its files as listed", v["code_ok"] and len(members) == 2 and all(
                old.pack_hash(zipfile.ZipFile(l_on).read(c["file"])) == c["pack_sha256"] for c in v["chapters"]))
            ok("0.10.1's hashes are the plain ones", old.pack_hash(rich) == modlist.pack_hash(rich, settings=False) == H0 and
               old.game_hash(a["folder"]) == modlist.game_hash(a["folder"], settings=False) == g_bare)
        for bad_v in (5, 0, 2.5, "2", None, [2]):
            try:
                modlist.validate(dict(W[2], format_version=bad_v))
                ok("version %r is refused" % (bad_v,), False)
            except modlist.ListError as e:
                ok("version %r is refused" % (bad_v,), ("newer" in str(e)) == (bad_v == 5), e)

        # the room: what each player's summary says of the other's
        def summary(name):
            pc(name)
            return roomsetup.setup_summary(*ml.current_setup(ml.config())[:2])
        s_off, s_on = summary("off"), summary("on")
        sent = [roomsetup.read_summary(json.dumps(s)) for s in (s_off, s_on)]
        said = [roomsetup.setup_diff(s_off, sent[1]), roomsetup.setup_diff(s_on, sent[0])]
        ok("a room: only the settings differ, said on both sides", all(len(d) == 1 and "other settings" in d[0] and
           "chapter 13" in d[0] for d in said), said)
        ok("... an older Mod Loader's summary has no word of it: the new side still says so", "p" not in s_on and
           roomsetup.setup_diff(s_off, {k: v for k, v in s_on.items() if k != "ch"}) == said[0])
        ok("... what an older one sees of ours: different levels", "different levels" in roomsetup.setup_diff(
           s_on, {k: v for k, v in sent[0].items() if k != "p"})[0])
        ok("... the same setup: nothing", roomsetup.setup_diff(s_off, sent[0]) == [])
        ok("... each says which levels they are, and an older one drops it", len(s_off["id"]) == 2 and sent[0]["id"] == s_off["id"])
        copy = dict(s_off, id=[[s_off["id"][0][0], "0" * 12]] + s_off["id"][1:])
        ok("... the same files as another copy of the level: said", [len(roomsetup.identity_lines(s_off, x)) for x in (
            copy, s_off, sent[0], {k: v for k, v in copy.items() if k != "id"}, s_on)] == [1, 0, 0, 0, 0],
           roomsetup.identity_lines(s_off, copy))
        ok("... a malformed id is dropped", "id" not in roomsetup.read_summary(json.dumps(dict(s_off, id=[[1], "x"]))))
        pc("off")
        v = written(lone_off)
        v["chapters"][0]["uuid"] = "7" + U[1:]
        said = [any(roomsetup.OTHER_COPY in n for n in ml.check_list(p)["notes"]) for p in (
            modlist.write(os.path.join(root, "copy.hodlist"), v), lone_off)]
        ok("a list that names another copy of a level with the same files: a note, else none", said == [True, False], said)
        ok("... a malformed p is dropped", "p" not in roomsetup.read_summary(json.dumps(dict(s_off, p=[[1], "x"]))))

    for part in PARTS:
        {"hashes": hashes, "lists": lists}[part]()
finally:
    shutil.rmtree(top, ignore_errors=True)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
