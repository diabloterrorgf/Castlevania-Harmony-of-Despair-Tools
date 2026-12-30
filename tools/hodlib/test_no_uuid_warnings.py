"""Things that still load without a uuid (the legacy path) show a warning where the player sees it (user 2026-12-06,
"Warn for now"; a .hodmod without one is refused, hodmod.py, and so are item references by id in it): .hodmusic packs
(the Mod Loader's Music packs list and the Music tab's exports), a chapter without a uuid or with needs by id only, a
level without one / with "mod:<id>/<enemy>" enemies / needs by id (the editor's open), and share packs and
.hodchapter files without one (the editor's import). Things with UUIDs get no warning. Works in scratch folders.
  .venv/Scripts/python.exe -I tools/hodlib/test_no_uuid_warnings.py
Uses examples/CVHD Blue Custom Music Pack 1 V2.zip for the music packs (skipped without it)."""
import base64
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, identity, levelrefs, music, musicpack, sharepack  # noqa: E402

EXAMPLE = os.path.join(ROOT, "examples", "CVHD Blue Custom Music Pack 1 V2.zip")
out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def warns(notes, *words):
    """Every note is the standard warning, and one of them names all the words."""
    std = all("no uuid" in n and "a later release may stop loading" in n and "re-save" in n and
              "identity.py --migrate" in n for n in notes)
    return bool(notes) and std and any(all(w in n for w in words) for n in notes)


# ---------------------------------------------------------------- the text
one, many = identity.no_uuid_note('The music pack "Blue"'), identity.no_uuid_note("The game mods x, y", many=True)
ok("the warning: what, no uuid, a later release may stop loading it, re-save or identity.py --migrate",
   one == 'The music pack "Blue" has no uuid: a later release may stop loading it. To fix it, re-save, or run '
          '`identity.py --migrate`', one)
ok("... for several: have / them", "have no uuid" in many and "loading them" in many and "fix them" in many, many)

# ---------------------------------------------------------------- item references by id (a game mod)
# (no warning: every .hodmod has a uuid now, and a mod with one that names an item by id is refused, hodmod.py. The
# Mod Loader's own v1 item_slots.json keys are migrated and written back as UUIDs by itself: nothing for a player to fix)
sys.path.insert(0, os.path.join(TOOLS, "modloader"))
scratch = tempfile.mkdtemp(prefix="no_uuid_")
try:
    import test_itemslots as TI  # noqa: E402  (its synthetic game tree and test mods)
    st, gd, root = TI.stack_of(os.path.join(scratch, "game"))
    try:
        TI.mod("glyphs", [TI.glyph("refectio")], chest=TI.chest_overlay(st.get, [[9, {"item": "refectio"}, 30]], [[9, 8, 30]]))
        ok("a game mod naming its item by id is refused (no legacy path left to warn about)", False)
    except Exception as e:  # noqa: BLE001
        ok("a game mod naming its item by id is refused (no legacy path left to warn about)", "by uuid" in str(e), str(e))
except Exception as e:  # noqa: BLE001
    ok("test_itemslots' synthetic game tree", False, repr(e))

# ---------------------------------------------------------------- chapters (the Mod Loader's chapter rows)
man = {"title": "Old hall", "uuid": "", "needs_hodmods": ["collision-shapes"], "legacy_needs": True}
notes = chapterpack.no_uuid_notes(man)
ok("a chapter without a uuid: warned", warns(notes, 'chapter "Old hall"', "has no uuid"), notes)
ok("... and its needs by id only", warns(notes, "needs (collision-shapes)", "have no uuid") and len(notes) == 2, notes)
ok("a chapter with a uuid and needs by uuid: none", chapterpack.no_uuid_notes(
    {"title": "New", "uuid": identity.mint(), "needs_hodmods": ["collision-shapes"]}) == [])
src = open(os.path.join(TOOLS, "hodlib", "chapterpack.py"), encoding="utf-8").read()
ok("the legacy mark is never written into an installed chapter's mod.json", 'if k not in ("legacy_needs",' in src)

# ---------------------------------------------------------------- levels (the editor's open)
lvl = {"name": "zz_old", "custom_enemies": [{"id": "ce01", "base": "mod:cotm-enemies/DLL_SKELE"},
                                            {"id": "ce02", "base": "DLL_ZOMBI"}],
       "needs_hodmods": ["collision-shapes", "time-limit"]}
notes = levelrefs.no_uuid_notes(lvl)
ok("a level without a uuid: warned", warns(notes, 'level "zz_old"', "has no uuid"), notes)
ok("... its game mod enemy named by mod id", warns(notes, "mod:cotm-enemies/DLL_SKELE") and
   not any("DLL_ZOMBI" in n for n in notes), notes)
ok("... the game mods it needs by id", warns(notes, "collision-shapes, time-limit", "have no uuid") and len(notes) == 3, notes)
M, E = identity.mint(), identity.mint()
new = {"name": "zz_new", "uuid": identity.mint(), "needs_mods": [{"uuid": M, "name": "x"}],
       "custom_enemies": [{"id": "ce01", "base": "mod:cotm-enemies/DLL_SKELE", "mod": {"uuid": M, "name": "CotM"},
                           "enemy": {"uuid": E, "name": "Skeleton"}}]}
MODS = {identity.mint(): {"id": "collision-shapes", "title": "Enhanced Level Editor Features", "features": []}}
notes = levelrefs.no_uuid_notes(dict(lvl, needs_hodmods=["collision-shapes", "zz-nobody"]), MODS)
ok("... only the needs a save turns into UUIDs (an id no mod here has stays in the file: Play says it)",
   warns(notes, "(collision-shapes)") and not any("zz-nobody" in n for n in notes), notes)
ok("... none when no needed mod is here", len(levelrefs.no_uuid_notes(dict(lvl, needs_hodmods=["zz-nobody"]), MODS)) == 2)
ok("a level saved with UUIDs: no warning", levelrefs.no_uuid_notes(new) == [], levelrefs.no_uuid_notes(new))
ok("a damaged level: no crash", levelrefs.no_uuid_notes(None) == [] and
   levelrefs.no_uuid_notes({"uuid": identity.mint(), "custom_enemies": [5], "needs_hodmods": "x"}) == [])

# (the server hands them to the page as _no_uuid; the page shows them on open and in Check level until a save)
js = open(os.path.join(TOOLS, "editor", "static", "editor.js"), encoding="utf-8").read()
srv = open(os.path.join(TOOLS, "editor", "server.py"), encoding="utf-8").read()
ok("the editor server adds the level's warnings (before its references are upgraded)",
   srv.index("levelrefs.no_uuid_notes(data)") < srv.index("levelrefs.upgrade_needs(data)") and 'data["_no_uuid"]' in srv)
ok("the editor page shows them and drops the key", "json._no_uuid" in js and "delete json._no_uuid" in js and "noUuid: true" in js)

# ---------------------------------------------------------------- share packs and .hodchapter (the editor's import)
saved = (sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS)


def level(name, **extra):
    w, h = 32, 16
    hit = bytes((0x03 if y >= h - 2 else 0, 1)[i] for y in range(h) for x in range(w) for i in (0, 1))
    mode = lambda: {"players": [[200, 220]], "enemies": [], "spawners": [], "gimmicks": []}  # noqa: E731
    p = {"name": name, "id": "lvl" + name[-4:], "format": 3, "width": w, "height": h, "tilesets": [],
         "hit": base64.b64encode(hit).decode(), "fg": "", "bg": "", "normal": mode(), "hard": mode(),
         "far": "stage00_00", "bgm": "BGM_1_1", "bgm_boss": "", "custom_enemies": []}
    p.update(extra)
    return p


def chapter_of(share_bytes, uuid=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(dict({"format": 1, "title": "T", "package": 31, "stage": "stage31_00",
                                                     "map": "map31_00", "music": []}, **({"uuid": uuid} if uuid else {}))))
        z.writestr("package/000info/package31.dat", b"\0" * 16)
        z.writestr("package.header", b"\0" * chapterpack.HEADER_SIZE)
        z.writestr(sharepack.CHAPTER_EDITOR_PART, share_bytes)
    return buf.getvalue()


try:
    sharepack.PROJECTS = os.path.join(scratch, "projects")
    sharepack.ASSETS = os.path.join(sharepack.PROJECTS, "assets")
    sharepack.MUSIC = os.path.join(sharepack.PROJECTS, "music")
    sharepack.EXPORTS = os.path.join(scratch, "exports")
    os.makedirs(sharepack.PROJECTS)
    for name, extra in (("zz_nu_old", {}), ("zz_nu_new", {"uuid": identity.mint()})):
        json.dump(level(name, **extra), open(os.path.join(sharepack.PROJECTS, name + ".json"), "w"))
    old_pack = open(sharepack.export("zz_nu_old"), "rb").read()
    new_pack = open(sharepack.export("zz_nu_new"), "rb").read()
    r = sharepack.import_any(old_pack)
    ok("a share pack without a uuid: imported, and warned", warns(r.get("no_uuid") or [], "share pack", "zz_nu_old"), r)
    ok("... the import still gets its migration uuid", identity.is_uuid(
        json.load(open(os.path.join(sharepack.PROJECTS, r["project"] + ".json")))["uuid"]))
    ok("a share pack with one: no warning", sharepack.import_any(new_pack).get("no_uuid") == [])
    r = sharepack.import_any(chapter_of(old_pack))
    ok("a .hodchapter without a uuid (nor its level): warned", warns(r.get("no_uuid") or [], ".hodchapter"), r)
    ok("a .hodchapter with one in its manifest: no warning",
       sharepack.import_any(chapter_of(old_pack, identity.mint())).get("no_uuid") == [])
    ok("a .hodchapter whose level has one: no warning", sharepack.import_any(chapter_of(new_pack)).get("no_uuid") == [])
    ok("the editor page shows an import's warnings", "r.result.no_uuid" in js)
finally:
    sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS = saved

# ---------------------------------------------------------------- music packs (Mod Loader list, Music tab exports)
if os.path.exists(EXAMPLE):
    old = (music.ROOT, musicpack.DRAFTS, musicpack.EXPORTS)
    try:
        music.ROOT = os.path.join(scratch, "music")
        musicpack.DRAFTS = os.path.join(scratch, "drafts")
        musicpack.EXPORTS = os.path.join(musicpack.DRAFTS, "exports")
        d = musicpack.convert(open(EXAMPLE, "rb").read(), "CVHD Blue Custom Music Pack 1 V2.zip")
        path, _man = musicpack.export(d["id"])
        with zipfile.ZipFile(path) as z:
            body = {n: z.read(n) for n in z.namelist()}
        m = json.loads(body["manifest.json"])
        del m["uuid"]
        body["manifest.json"] = json.dumps(m).encode()
        old_path = os.path.join(musicpack.EXPORTS, "Old pack.hodmusic")
        with zipfile.ZipFile(old_path, "w") as z:
            for n, b in body.items():
                z.writestr(n, b)
        ok("a .hodmusic without a uuid reads (legacy) and says so", musicpack.read_manifest(old_path).get("no_uuid") is True)
        ok("... one with a uuid does not", musicpack.read_manifest(path).get("no_uuid") is False)
        ok("lacks_uuid: the manifest alone", musicpack.lacks_uuid(old_path) and not musicpack.lacks_uuid(path) and
           not musicpack.lacks_uuid(os.path.join(scratch, "nothing.hodmusic")))
        sys.path.insert(0, os.path.join(TOOLS, "editor"))
        import musicmaker  # noqa: E402
        ex = {x["file"]: x for x in musicmaker.state()["exports"]}
        ok("the Music tab's exports: the old one warned", warns([ex["Old pack.hodmusic"].get("no_uuid") or ""],
                                                                 'music pack "Old pack.hodmusic"'), ex)
        ok("... the new one not", all("no_uuid" not in x for f, x in ex.items() if f != "Old pack.hodmusic"), ex)
        from modloader import modloader  # noqa: E402
        load = modloader._load
        modloader._load = lambda name, default=None: ([{"id": "a", "path": old_path}, {"id": "b", "path": path}]
                                                      if name == "music.json" else load(name, default))
        try:
            rows = {x["id"]: x for x in modloader.music_state({}, [])}
        finally:
            modloader._load = load
        ok("the Mod Loader's Music packs list: the old pack warned", warns(rows["a"].get("no_uuid") or [], "music pack"), rows["a"])
        ok("... the new one not", not rows["b"].get("no_uuid"), rows["b"])
    finally:
        music.ROOT, musicpack.DRAFTS, musicpack.EXPORTS = old
else:
    print("music packs skipped: %s is missing" % EXAMPLE)

# ---------------------------------------------------------------- the pages draw them
lj = open(os.path.join(TOOLS, "modloader", "static", "loader.js"), encoding="utf-8").read()
ok("the Mod Loader page draws no_uuid on chapters and music packs",
   lj.count("noUuidLines(") >= 3 and "function noUuidLines" in lj)
mj = open(os.path.join(TOOLS, "editor", "static", "music.js"), encoding="utf-8").read()
ok("the Music tab draws an export's warning", "x.no_uuid" in mj)

shutil.rmtree(scratch, ignore_errors=True)
bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print(("ok   " if good else "FAIL ") + what + ("" if good else "  -> %r" % (detail,)))
print("%d checks, %d failed" % (len(out), len(bad)))
sys.exit(1 if bad else 0)
