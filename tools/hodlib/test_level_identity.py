"""Levels' identity (UUID_IDENTITY_DESIGN.md piece B2) outside the game: the editor page's UUID code agrees with
hodlib/identity.py (node runs the page's own functions), share packs and .hodchapter files carry the level's uuid,
an import takes the pack's uuid (or one from its content hash, the same for every importer), custom enemies get
v5(level uuid, "enemy/<id>"), and the editor server asks about a second file with one uuid (D3) until the player
answers. Works in scratch folders; nothing is installed.
  .venv/Scripts/python.exe -I tools/hodlib/test_level_identity.py"""
import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, identity, sharepack  # noqa: E402
from modloader import modlist  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


# ---------------------------------------------------------------- the page's UUID code (node)
JS = open(os.path.join(TOOLS, "editor", "static", "editor.js"), encoding="utf-8").read()


def js_function(name):
    m = re.search(r"^function %s\(.*?^}\n" % name, JS, re.S | re.M)
    if not m:
        raise SystemExit("editor.js has no function %s" % name)
    return m.group(0)


node = shutil.which("node")
if node:
    src = "\n".join(["const NS_HOD = %s;" % re.search(r"^const NS_HOD = ('[0-9a-f-]+')", JS, re.M).group(1)] +
                    [js_function(n) for n in ("uuidOf", "uuidHex", "uuidV4", "sha1", "uuidV5")])
    src += r"""
const ceUuidOf = (levelUuid, id) => uuidV5(levelUuid, 'enemy/' + id);
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const res = {
  v5: cases.v5.map(([p, n]) => uuidV5(p, n)),
  enemy: cases.enemy.map(([u, id]) => ceUuidOf(u, id)),
  of: cases.of.map((v) => uuidOf(v)),
  v4: Array.from({ length: 50 }, () => uuidV4()),
};
process.stdout.write(JSON.stringify(res));
"""
    level = identity.mint()
    names = ["hodlevel/" + "a" * 64, "enemy/abc12", "", "x" * 55, "x" * 56, "x" * 64, "y" * 119, "y" * 120,
             "hodmod/café team/日本", "official/chapter/3"]
    v5 = [[None, n] for n in names] + [[level, n] for n in names]
    enemy = [[level, i] for i in ("a", "ce01", "Zx9QwErTy123")] + [[identity.NS_HOD and str(identity.NS_HOD), "q"]]
    of = [level, level.upper(), "{%s}" % level, " %s " % level, level.replace("-", ""), "", 5, None,
          "00000000-0000-0000-0000-000000000000", level[:14] + "9" + level[15:], level[:19] + "7" + level[20:]]
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
        f.write(src)
        jsfile = f.name
    try:
        r = subprocess.run([node, jsfile], input=json.dumps({"v5": v5, "enemy": enemy, "of": of}), capture_output=True,
                           text=True, encoding="utf-8", timeout=60)
    finally:
        os.remove(jsfile)
    if r.returncode:
        ok("node runs the page's UUID functions", False, r.stderr[-400:])
    else:
        res = json.loads(r.stdout)
        want = [identity._v5(p, n.split("/") if n else [n], "t") for p, n in v5]
        ok("uuidV5 = identity's v5 (NS_HOD and a parent; empty, 55/56/64/119/120 bytes, non-ASCII names)",
           res["v5"] == want, [(a, b) for a, b in zip(res["v5"], want) if a != b][:2])
        want = [identity.migrate_level_enemy(u, i) for u, i in enemy]
        ok("a custom enemy's uuid = identity.migrate_level_enemy", res["enemy"] == want)
        want = [identity.parse(v) if identity.is_uuid(v) else "" for v in of]
        ok("uuidOf accepts what identity.parse accepts (canonical lower case)", res["of"] == want, (res["of"], want))
        ok("uuidV4 makes valid, distinct version-4 uuids",
           len(set(res["v4"])) == 50 and all(identity.is_uuid(u) and u[14] == "4" and identity.parse(u) == u for u in res["v4"]))
else:
    ok("node is here to run the page's UUID functions", False, "node not found")

# ---------------------------------------------------------------- share packs and .hodchapter
scratch = tempfile.mkdtemp(prefix="level_identity_")
saved = (sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS)


def level(name, **extra):
    w, h = 32, 16
    hit = bytes((0x03 if y >= h - 2 else 0, 1) [i] for y in range(h) for x in range(w) for i in (0, 1))
    mode = lambda: {"players": [[200, 220]], "enemies": [], "spawners": [], "gimmicks": []}
    p = {"name": name, "id": "lvl" + name[-4:], "format": 3, "width": w, "height": h, "tilesets": [],
         "hit": base64.b64encode(hit).decode(), "fg": "", "bg": "", "normal": mode(), "hard": mode(),
         "far": "stage00_00", "bgm": "BGM_1_1", "bgm_boss": "",
         "custom_enemies": [{"id": "ce01", "base": "DLL_ZOMBI", "name": "Zed"}, {"id": "ce02", "base": "DLL_ZOMBI", "name": "Zod"}]}
    p.update(extra)
    return p


def save(p):
    json.dump(p, open(os.path.join(sharepack.PROJECTS, p["name"] + ".json"), "w"))


def read(name):
    return json.load(open(os.path.join(sharepack.PROJECTS, name + ".json")))


def manifest(data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return json.loads(z.read("manifest.json"))


def chapter_of(share_bytes, uuid=None):
    """A .hodchapter as the editor exports one (manifest, package/ game files, header, editor copy)."""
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

    U = identity.mint()
    a = level("zz_ident_a", uuid=U.upper(), forked_from={"uuid": identity.mint(), "name": "Older"})
    save(a)
    pack = open(sharepack.export("zz_ident_a"), "rb").read()
    ok("a share pack's manifest repeats the level's uuid (canonical)", manifest(pack).get("uuid") == U, manifest(pack))
    res = sharepack.import_any(pack)
    b = read(res["project"])
    ok("an import keeps the level's uuid and gets an id of its own", b["uuid"] == U and b["id"] != a["id"], (b["uuid"], b["id"]))
    ok("an import keeps forked_from", b.get("forked_from", {}).get("name") == "Older")
    ok("an import gives custom enemies v5(level uuid, enemy/<id>)",
       [c.get("uuid") for c in b["custom_enemies"]] == [identity.migrate_level_enemy(U, "ce01"), identity.migrate_level_enemy(U, "ce02")])

    identity.LEGACY_NAMES = False   # (enemy uuids come from the level's: no name id, still made after D5's release)
    try:
        r0 = read(sharepack.import_any(pack)["project"])
        ok("imports still give custom enemies their uuid with legacy names off",
           r0["custom_enemies"][0].get("uuid") == identity._v5(U, ["enemy", "ce01"], "t"))
    finally:
        identity.LEGACY_NAMES = True

    # a level saved before uuids: no uuid in the manifest; every importer derives the same one from project.json
    old = level("zz_ident_old")
    save(old)
    pack_old = open(sharepack.export("zz_ident_old"), "rb").read()
    ok("a level without a uuid: its share pack names none", "uuid" not in manifest(pack_old))
    with zipfile.ZipFile(io.BytesIO(pack_old)) as z:
        want = identity.migrate_hodlevel(hashlib.sha256(z.read("project.json")).hexdigest())
    r1, r2 = read(sharepack.import_any(pack_old)["project"]), read(sharepack.import_any(pack_old)["project"])
    ok("two imports of a pack without a uuid agree (v5 hodlevel/<project sha256>)", r1["uuid"] == r2["uuid"] == want, (r1["uuid"], want))

    # a pack whose manifest has a uuid but whose project lost it (an older editor's save cannot drop it, but a hand edit can)
    buf = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pack_old)) as zin, zipfile.ZipFile(buf, "w") as zout:
        for i in zin.infolist():
            zout.writestr(i, zin.read(i) if i.filename != "manifest.json" else json.dumps(dict(manifest(pack_old), uuid=U)))
    ok("the pack manifest's uuid is the fallback", read(sharepack.import_any(buf.getvalue())["project"])["uuid"] == U)

    # a damaged uuid and forked_from in a pack: never written as they are
    bad = level("zz_ident_bad", uuid="not-a-uuid", forked_from={"name": "x"})
    save(bad)
    rb = read(sharepack.import_any(open(sharepack.export("zz_ident_bad"), "rb").read())["project"])
    ok("a damaged uuid in a pack is replaced, a damaged forked_from dropped", identity.is_uuid(rb["uuid"]) and "forked_from" not in rb)

    # a damaged level file: said so, no half-written pack, and the last good one stays (T-tools-small-gaps-1225)
    kept = open(sharepack.export("zz_ident_a"), "rb").read()
    for what, text in (("cut off", json.dumps(a)[:-40]), ("no level in it", "[1, 2]"), ("nested without end", "[" * 200000),
                       ("not text", b"\xff\xfe{"), ("tilesets of the wrong kind", json.dumps(dict(a, tilesets=[5]))),
                       ("enemies of the wrong kind", json.dumps(dict(a, custom_enemies=5)))):
        with open(os.path.join(sharepack.PROJECTS, "zz_ident_a.json"), "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        try:
            said = "exported: " + sharepack.export("zz_ident_a")
        except ValueError as e:
            said = str(e)
        ok("a level file that is damaged (%s): the export says so" % what, "zz_ident_a is damaged" in said, said)
        with open(os.path.join(sharepack.EXPORTS, "zz_ident_a.hodlevel.zip"), "rb") as f:
            ok("... and the last good pack is kept, no part left", f.read() == kept and
               not [n for n in os.listdir(sharepack.EXPORTS) if n.endswith(".part")], os.listdir(sharepack.EXPORTS))

    # .hodchapter: its editor copy's uuid; one without: the manifest's; neither: v5 hodchapter/<pack hash>
    ch = chapter_of(pack)
    ok(".hodchapter import: the editor copy's uuid", read(sharepack.import_any(ch)["project"])["uuid"] == U)
    V = identity.mint()
    ok(".hodchapter import without one in the level: the chapter manifest's",
       read(sharepack.import_any(chapter_of(pack_old, V))["project"])["uuid"] == V)
    ch_old = chapter_of(pack_old)
    want = identity.migrate_hodchapter(modlist.pack_hash(ch_old))
    ok(".hodchapter import with neither: v5(hodchapter/<pack_sha256>)", read(sharepack.import_any(ch_old)["project"])["uuid"] == want)

    # ---------------------------------------------------------------- the server: one uuid in two files (D3)
    sys.path.insert(0, os.path.join(TOOLS, "editor"))
    import server  # noqa: E402
    server.PROJECTS = sharepack.PROJECTS
    for f in os.listdir(server.PROJECTS):
        os.remove(os.path.join(server.PROJECTS, f))
    W = identity.mint()
    save(level("zz_orig", uuid=W))
    save(level("zz_copy", uuid=W, id="lvlorig"))
    ok("an Explorer copy never opened (the original's inner name): the original is not asked",
       (save(dict(level("zz_orig", uuid=W), name="zz_orig")) or True) and
       (json.dump(level("zz_orig", uuid=W), open(os.path.join(server.PROJECTS, "zz_orig - Copy.json"), "w")) or True) and
       server._uuid_shared(read("zz_orig"), "zz_orig") == ["zz_copy"] and
       server._uuid_shared(read("zz_orig - Copy"), "zz_orig - Copy") == ["zz_copy", "zz_orig"])
    os.remove(os.path.join(server.PROJECTS, "zz_orig - Copy.json"))
    save(level("zz_other", uuid=identity.mint()))
    ok("_uuid_shared names the other file with the uuid", server._uuid_shared(read("zz_copy"), "zz_copy") == ["zz_orig"])
    ok("... and asks the original too", server._uuid_shared(read("zz_orig"), "zz_orig") == ["zz_copy"])
    ok("... not a level with another uuid", server._uuid_shared(read("zz_other"), "zz_other") == [])
    ok("... not a level without a uuid", server._uuid_shared(level("zz_none"), "zz_none") == [])
    c = read("zz_copy")
    c["same_level_as"] = ["zz_orig"]
    save(c)
    ok("after 'the same level': the copy is not asked", server._uuid_shared(read("zz_copy"), "zz_copy") == [])
    ok("... nor the original (the copy names it)", server._uuid_shared(read("zz_orig"), "zz_orig") == [])
    ok("_same_level needs one uuid", not server._same_level(dict(c, uuid=identity.mint()), "zz_copy", read("zz_orig"), "zz_orig"))
    ok("_same_level by file name, any case", server._same_level(read("zz_orig"), "ZZ_Orig", dict(c, same_level_as=["zz_orig"]), "zz_copy"))
    # keyed by uuid: renaming a file keeps the answer
    c2 = dict(read("zz_copy"), same_level_as=[W])
    save(c2)
    os.rename(os.path.join(server.PROJECTS, "zz_copy.json"), os.path.join(server.PROJECTS, "zz_renamed.json"))
    ok("same_level_as by uuid survives a rename", server._same_level(dict(c2, name="zz_renamed"), "zz_renamed", read("zz_orig"), "zz_orig")
       and server._uuid_shared(read("zz_orig"), "zz_orig") == [] )
    ok("... a uuid entry of another level means nothing", not server._same_level(dict(c2, same_level_as=[identity.mint()]), "zz_renamed", read("zz_orig"), "zz_orig"))
finally:
    sharepack.PROJECTS, sharepack.ASSETS, sharepack.MUSIC, sharepack.EXPORTS = saved
    shutil.rmtree(scratch, ignore_errors=True)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, "" if good or detail == "" else "  -- %s" % (detail,)))
print("%d checks, %d failed" % (len(out), len(bad)))
sys.exit(1 if bad else 0)
