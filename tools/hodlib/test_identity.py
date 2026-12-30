"""Offline test of the identity core (hodlib/identity.py, docs/research/UUID_IDENTITY_DESIGN.md §1, §2, §4, §5, §9):
the text form, minting, the v5 migration rules (with fixed known values: they must never change), references,
duplicate detection, the catalog file (known, frozen, owners, damaged files) and the --migrate CLI.

  .venv/Scripts/python.exe -I tools/hodlib/test_identity.py
"""
import io
import json
import os
import shutil
import sys
import tempfile
import uuid
import zipfile
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import identity as idn  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, needle=None):
    try:
        fn()
    except idn.IdentityError as e:
        check(needle is None or needle in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: %r instead of IdentityError" % (what, e))
        return
    check(False, what + ": no error")


# ------------------------------------------------------------------ text form
def test_text():
    check(str(idn.NS_HOD) == "e3aba805-1edb-410a-894d-fca76d81b2ad", "NS_HOD is the fixed namespace")
    u = "0a497a48-a9f0-5d6b-bd66-84a9fcc2984e"
    check(idn.parse(u.upper()) == u, "upper case is read, canonical lower case back")
    check(idn.parse("{%s}" % u) == u, "braces are read")
    check(idn.parse(" %s " % u) == u, "surrounding spaces are read")
    check(idn.parse(uuid.UUID(u)) == u, "a uuid.UUID is read")
    for bad, why in ((u.replace("-", ""), "compact form"), ("urn:uuid:" + u, "urn form"), (u[:-1], "35 chars"),
                     (u[:-1] + "g", "not hex"), ("00000000-0000-0000-0000-000000000000", "nil"),
                     ("ffffffff-ffff-ffff-ffff-ffffffffffff", "max"),
                     ("0a497a48-a9f0-5d6b-0d66-84a9fcc2984e", "NCS variant"), (None, "None"), (12, "a number"),
                     ("0a497a48a-9f0-5d6b-bd66-84a9fcc2984e", "hyphens in the wrong places")):
        raises(lambda b=bad: idn.parse(b, "x"), "refused: " + why, "x is not a UUID")
        check(not idn.is_uuid(bad), "is_uuid false: " + why)
    check(idn.compact(u) == u.replace("-", ""), "compact is 32 hex")
    check(idn.from_compact(idn.compact(u).upper()) == u, "compact read back")
    raises(lambda: idn.from_compact(u), "from_compact refuses the 36-char form")
    check(idn.short(u.upper()) == "0a497a48", "short is the first 8 hex")


def test_mint():
    a = {idn.mint() for _ in range(200)}
    check(len(a) == 200, "200 minted UUIDs differ")
    check(all(uuid.UUID(x).version == 4 and idn.parse(x) == x for x in a), "minted ones are canonical v4")
    new, ff = idn.fork("0A497A48-A9F0-5D6B-BD66-84A9FCC2984E", "Refectio")
    check(idn.is_uuid(new) and new != ff["uuid"], "fork mints a new UUID")
    check(ff == {"uuid": "0a497a48-a9f0-5d6b-bd66-84a9fcc2984e", "name": "Refectio"}, "forked_from is uuid + name")


# ------------------------------------------------------------------ v5 migration
GLYPHS = "c76e3f11-fa2b-52d7-bcc1-5b6d16470f5a"       # v5(NS_HOD, "hodmod/glyphs/dana")
REFECTIO = "0a497a48-a9f0-5d6b-bd66-84a9fcc2984e"     # v5(GLYPHS, "item/glyph/refectio")


def test_migrate():
    check(idn.migrate_hodmod("glyphs", "Dana") == GLYPHS, "known value: hodmod/glyphs/dana")
    check(idn.migrate_item(GLYPHS, "glyph", "refectio") == REFECTIO, "known value: item/glyph/refectio")
    check(idn.migrate_hodmod("shield-rod", None) == "346426a8-db24-5de3-99b0-eb844c3bbe57",
          "known value: no author is an empty last part")
    check(idn.migrate_hodmod("shield-rod", "") == idn.migrate_hodmod("shield-rod", None) ==
          idn.migrate_hodmod("shield-rod", "  \t "), "absent, empty and blank author agree")
    check(idn.official("item", 5) == "f6bcd570-64e1-5bcc-b760-dc06bb084cc2", "known value: official/item/5")
    # the author rule
    check(idn.migrate_hodmod("glyphs", "  DANA ") == idn.migrate_hodmod("glyphs", "dana"), "author: trimmed, lower")
    check(idn.migrate_hodmod("m", "Hod  Map\tEditor") == idn.migrate_hodmod("m", "hod map editor"),
          "author: white space runs are one space")
    check(idn.migrate_hodmod("m", "Café") == idn.migrate_hodmod("m", "café"), "author: NFC")
    check(idn.migrate_hodmod("m", "a b") != idn.migrate_hodmod("m", "ab"), "author: spaces aren't removed")
    check(idn.migrate_hodmod("m", "A/B") == str(uuid.uuid5(idn.NS_HOD, "hodmod/m/a/b")), "author may have a /")
    check(idn.migrate_hodmod("glyphs", "Dana") != idn.migrate_hodmod("glyphs", "Someone"),
          "two authors' mods with one id get two UUIDs")
    raises(lambda: idn.migrate_hodmod("glyphs", 7), "author not text")
    raises(lambda: idn.migrate_hodmod("glyphs", json.loads('"\ud800"')), "a lone surrogate is an IdentityError")
    # other parts are exact
    check(idn.migrate_hodmod("Glyphs", "dana") != GLYPHS, "the id is used exactly as written")
    check(idn.migrate_item(GLYPHS, "glyph", "Refectio") != REFECTIO, "the item id is used exactly as written")
    raises(lambda: idn.migrate_hodmod("", "dana"), "empty mod id", "empty")
    raises(lambda: idn.migrate_hodmod("a/b", "dana"), "mod id with /", "/")
    raises(lambda: idn.migrate_hodmod(None, "dana"), "mod id not text")
    raises(lambda: idn.migrate_item(GLYPHS, "Glyph", "x"), "kind not a lower-case word")
    raises(lambda: idn.migrate_item(GLYPHS, None, "x"), "kind missing")
    raises(lambda: idn.migrate_item("not-a-uuid", "glyph", "x"), "parent not a UUID")
    # children
    check(idn.migrate_item(GLYPHS.upper(), "glyph", "refectio") == REFECTIO, "parent in any case")
    check(idn.migrate_child(GLYPHS, "item/glyph", "refectio") == REFECTIO, "migrate_child = migrate_item")
    check(idn.migrate_entry(GLYPHS, "martial-art", "x") == str(uuid.uuid5(uuid.UUID(GLYPHS), "martial-art/x")),
          "entry: <kind>/<id>")
    check(idn.migrate_character(GLYPHS, "Nathan") == str(uuid.uuid5(uuid.UUID(GLYPHS), "character/Nathan")),
          "character/<name>")
    check(idn.migrate_package(GLYPHS, "p1") == str(uuid.uuid5(uuid.UUID(GLYPHS), "package/p1")), "package/<id>")
    check(idn.migrate_mod_enemy(GLYPHS, "bat") == idn.migrate_level_enemy(GLYPHS, "bat") ==
          str(uuid.uuid5(uuid.UUID(GLYPHS), "enemy/bat")), "enemy/<name> (mod enemy and level enemy)")
    check(idn.migrate_item(GLYPHS, "glyph", "x") != idn.migrate_item(REFECTIO, "glyph", "x"),
          "the parent is part of the identity")
    check(idn.migrate_item(GLYPHS, "glyph", "x") != idn.migrate_item(GLYPHS, "soul", "x"),
          "the kind is part of the identity")
    # files by hash
    sha = "ab" * 32
    check(idn.migrate_hodchapter(sha.upper()) == str(uuid.uuid5(idn.NS_HOD, "hodchapter/" + sha)),
          "hodchapter/<sha256>, lower-cased")
    check(idn.migrate_hodlevel(sha) == str(uuid.uuid5(idn.NS_HOD, "hodlevel/" + sha)), "hodlevel/<sha256>")
    check(idn.migrate_hodenemy(sha) == str(uuid.uuid5(idn.NS_HOD, "hodenemy/" + sha)), "hodenemy/<sha256>")
    raises(lambda: idn.migrate_hodchapter("ab" * 31), "a short sha256")
    check(idn.migrate_hodmusic("0123456789ab") == str(uuid.uuid5(idn.NS_HOD, "hodmusic/0123456789ab")),
          "hodmusic/<id>")
    raises(lambda: idn.official("item", -1), "official: negative number")
    raises(lambda: idn.official("item", True), "official: bool isn't a number")
    check(idn.official("item", 5) != idn.official("enemy_record", 5), "official: the kind is part of it")
    check(all(uuid.UUID(x).version == 5 for x in (GLYPHS, REFECTIO, idn.official("chapter", 1))), "all are v5")


# ------------------------------------------------------------------ references and duplicates
def test_refs():
    check(idn.ref(REFECTIO.upper(), "Refectio") == {"uuid": REFECTIO, "name": "Refectio"}, "ref canonical")
    check(idn.ref(REFECTIO, None) == {"uuid": REFECTIO, "name": ""}, "ref without a name")
    check(idn.read_ref({"uuid": REFECTIO.upper(), "name": "R"}) == (REFECTIO, "R"), "read_ref")
    check(idn.read_ref({"uuid": REFECTIO}) == (REFECTIO, ""), "read_ref without a name")
    raises(lambda: idn.read_ref({"name": "Refectio"}, "needs[0]"), "read_ref: a name alone is no reference",
           "needs[0] names a uuid")
    raises(lambda: idn.read_ref({"uuid": "refectio"}, "needs[0]"), "read_ref: bad uuid")


def test_duplicates():
    a, b = idn.mint(), idn.mint()
    d = idn.duplicates([(a, "x"), (b, "y"), (a.upper(), "z")])
    check(d == {a: ["x", "z"]}, "duplicates finds one UUID twice, any case")
    check(idn.duplicates([(a, "x"), (b, "y")]) == {}, "no duplicates")
    raises(lambda: idn.check_unique([(a, "item refectio"), (a, "item arma")], "glyphs"),
           "check_unique names both", "item refectio and item arma")
    idn.check_unique([(a, "x"), (b, "y")], "fine")
    raises(lambda: idn.duplicates([("nope", "x")]), "duplicates: a bad uuid is an error", "uuid of x")
    name_c = idn.name_clashes([("glyphs", a, "Glyphs (Dana)"), ("glyphs", a, "Glyphs v2 (Dana)"),
                                   ("glyphs", b, "Glyphs (Someone)"), ("other", b, "Other")])
    check(name_c == [("glyphs", ["Glyphs (Dana)", "Glyphs (Someone)"])], "name_clashes: one id, two UUIDs: %r" % name_c)
    check(idn.name_clashes([("glyphs", a, "v1"), ("glyphs", a.upper(), "v2")]) == [],
          "name_clashes: one id, one UUID is versions of one mod")


# ------------------------------------------------------------------ catalog
def test_catalog(tmp):
    path = os.path.join(tmp, "loader_data", "identity.json")
    c = idn.Catalog.load(path)
    check(c.known == {} and c.frozen == {} and c.problem is None, "no file: an empty catalog")
    check(c.see(GLYPHS.upper(), "mod", "Glyphs", migrated=True, version=3, when="2026-11-01") == "new", "see: new")
    check(c.see(REFECTIO, "glyph", "Refectio", owner=GLYPHS, migrated=True, when="2026-11-01") == "new",
          "see: an item owned by its mod")
    check(c.see(REFECTIO, "glyph", "Refectio") == "same", "see: same")
    check(c.see(REFECTIO, "glyph", "Refectio Plus", when="2026-12-01") == "changed", "see: renamed")
    e = c.get(REFECTIO)
    check(e["name"] == "Refectio Plus" and e["first_seen"] == "2026-11-01" and e["owner"] == GLYPHS and
          e["migrated"] is True, "a rename keeps first_seen, owner and migrated: %r" % e)
    c.see(GLYPHS, "mod", "Glyphs", version=4, migrated=False)
    check(c.get(GLYPHS)["last_version"] == 4 and c.get(GLYPHS)["migrated"] is False,
          "a new version stored with its UUID")
    raises(lambda: c.see(REFECTIO, "soul", "Refectio"), "one UUID as two kinds is refused", "copied onto")
    raises(lambda: c.see(GLYPHS, "mod", "x", owner=GLYPHS), "a thing can't own itself")
    raises(lambda: c.see("nope", "mod", "x"), "see: bad uuid")
    raises(lambda: c.see(idn.mint(), "", "x"), "see: no kind")
    arma = idn.migrate_item(GLYPHS, "glyph", "arma-custos")
    c.see(arma, "glyph", "Arma Custos", owner=GLYPHS)
    pkg = idn.migrate_package(GLYPHS, "p")
    c.see(pkg, "package", "P", owner=GLYPHS)
    soul = idn.mint()
    c.see(soul, "soul", "S", owner=pkg)
    check(c.owner(REFECTIO.upper()) == GLYPHS, "owner lookup (any case)")
    check(c.owner(GLYPHS) is None and c.owner(idn.mint()) is None and c.owner("junk") is None, "no owner")
    check(c.owned(None) == [] and c.owned("junk") == [], "owned(None / not a UUID) is nothing, not every mod")
    check(c.owned(GLYPHS) == sorted([REFECTIO, arma, pkg]), "owned")
    check(c.owned(GLYPHS, "glyph") == sorted([REFECTIO, arma]), "owned of one kind")
    check(c.root_owner(soul) == GLYPHS and c.root_owner(GLYPHS) == GLYPHS, "root owner through a package")
    gone = idn.mint()
    check(c.message_name(REFECTIO, "Refectio (old)") == "Refectio (old)", "message: the reference's name first")
    check(c.message_name(REFECTIO, "  ") == "Refectio Plus", "message: then the catalog's latest name")
    check(c.message_name(gone) == gone[:8], "message: then the short UUID")
    check(REFECTIO.upper() in c and gone not in c, "contains")
    # cycles never hang
    x, y = idn.mint(), idn.mint()
    c.see(x, "a", owner=y)
    c.see(y, "a", owner=x)
    check(c.root_owner(x) in (x, y), "an owner cycle ends")
    # frozen
    sha = "cd" * 32
    calls = []

    def compute():
        calls.append(1)
        return idn.migrate_hodmod("glyphs", "dana")
    check(c.migrated(sha.upper(), "", compute) == GLYPHS and len(calls) == 1, "migrated computes once")
    check(c.migrated(sha, "", lambda: idn.mint()) == GLYPHS, "then the frozen one wins over a new rule")
    check(c.freeze(sha, "item/glyph/refectio", REFECTIO) == REFECTIO, "freeze a child")
    check(c.freeze(sha, "item/glyph/refectio", arma) == REFECTIO, "freeze never replaces")
    check(c.frozen_uuid(sha, "item/glyph/x") is None, "frozen: none there")
    raises(lambda: c.freeze("xx", "", GLYPHS), "freeze: bad sha")
    # save and load back, keeping sections owned elsewhere and keys of a newer tool
    c.other["numbers"] = {"chapter": {GLYPHS: 21}}
    c.known[REFECTIO]["future_key"] = [1, 2]
    c.save(path)
    check(not [f for f in os.listdir(os.path.dirname(path)) if f.endswith(".tmp")], "no temp file left")
    d = idn.Catalog.load(path)
    check(d.problem is None and d.dropped == 0, "loads back clean")
    check(d.known == c.known and d.frozen == c.frozen, "known and frozen round trip")
    check(d.other == {"numbers": {"chapter": {GLYPHS: 21}}}, "numbers kept as they are")
    check(d.get(REFECTIO)["future_key"] == [1, 2], "an entry's unknown key is kept")
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    check(json.loads(raw)["version"] == 1 and "\r\n" not in raw, "version 1, LF")
    check(list(json.loads(raw)["known"]) == sorted(json.loads(raw)["known"]), "known sorted by UUID")


def test_legacy(tmp):
    """§12 D5: name ids are migration input for one release; LEGACY_NAMES switches them off in one place."""
    check(idn.LEGACY_NAMES is True and idn.legacy_allowed(), "legacy name ids are read in this release")
    c = idn.Catalog()
    cs = idn.mint()
    check(c.see(cs, "mod", "Collision shapes", legacy_id="collision-shapes") == "new", "see with a legacy id")
    check(c.see(cs, "mod", "Enhanced Level Editor Features") == "changed", "renamed: the legacy id stays")
    check(c.resolve_legacy("mod", "collision-shapes") == cs, "a level's needs_hodmods id resolves to the mod's UUID")
    check(c.resolve_legacy("mod", "Enhanced Level Editor Features") is None, "a display name is never an id")
    check(c.resolve_legacy("glyph", "collision-shapes") is None, "another kind doesn't match")
    item = idn.mint()
    c.see(item, "glyph", "Refectio", owner=cs, legacy_id="glyphs/refectio")
    check(c.resolve_legacy("glyph", "glyphs/refectio") == item, "an item's <mod id>/<item id> resolves")
    other = idn.mint()
    c.see(other, "mod", "Someone's collision shapes", legacy_id="collision-shapes")
    raises(lambda: c.resolve_legacy("mod", "collision-shapes"), "two things with one legacy id: names both",
           "Someone's collision shapes")
    check(c.resolve_legacy("mod", "collision-shapes", among=[cs.upper(), item]) == cs,
          "narrowed to the installed ones, one match")
    path = os.path.join(tmp, "legacy.json")
    c.save(path)
    check(idn.Catalog.load(path).get(cs)["legacy_id"] == "collision-shapes", "the legacy id is saved")
    idn.LEGACY_NAMES = False
    try:
        check(not idn.legacy_allowed(), "switched off")
        raises(lambda: idn.migrate_hodmod("glyphs", "dana"), "off: a mod without a uuid is refused",
               "made for an older version")
        raises(lambda: idn.migrate_item(GLYPHS, "glyph", "refectio"), "off: an item without a uuid is refused")
        raises(lambda: idn.migrate_hodmusic("0123456789ab"), "off: a music pack without a uuid is refused")
        raises(lambda: c.resolve_legacy("glyph", "glyphs/refectio"), "off: legacy lookups are refused")
        raises(lambda: idn.hodmod_uuids({"id": "glyphs"}), "off: --migrate of a mod without a uuid")
        check(idn.hodmod_uuids({"id": "glyphs", "uuid": GLYPHS}) == [("mod glyphs", GLYPHS, "stored")],
              "off: a mod with its uuid reads as before")
        check(idn.migrate_hodchapter("ab" * 32) and idn.official("item", 1), "off: hash and official keys still work")
        fz = idn.Catalog()
        fz.freeze("ab" * 32, "", GLYPHS)
        check(fz.migrated("ab" * 32, "", lambda: idn.migrate_hodmod("x", "")) == GLYPHS,
              "off: a frozen UUID is still used (nothing recomputed)")
    finally:
        idn.LEGACY_NAMES = True


def test_two_writers(tmp):
    """Two tools (the Mod Loader, the editor) load the catalog, then both save: nothing either wrote is lost."""
    path = os.path.join(tmp, "two", "identity.json")
    a, b, m = idn.mint(), idn.mint(), idn.mint()
    first = idn.Catalog.load(path)
    first.see(m, "mod", "M")
    first.other["numbers"] = {"chapter": {m: 21}}
    first.save()
    loader, editor = idn.Catalog.load(path), idn.Catalog.load(path)
    loader.see(a, "mod", "A")
    loader.freeze("aa" * 32, "", a)
    loader.other["numbers"] = {"chapter": {m: 21, a: 22}}
    loader.save()
    editor.see(b, "level", "B")
    editor.see(m, "mod", "M renamed")
    editor.save()                      # (it never changed numbers: disk's are kept)
    d = idn.Catalog.load(path)
    check(a in d and b in d and d.name(m) == "M renamed", "both tools' entries are there, the later rename wins")
    check(d.frozen_uuid("aa" * 32) == a, "the other tool's frozen UUID is kept")
    check(d.other["numbers"] == {"chapter": {m: 21, a: 22}}, "numbers this tool didn't change come from disk")
    check(editor.known == d.known, "the saving catalog holds the merged entries too")
    loader.other["numbers"] = {"chapter": {m: 23}}
    loader.save()                      # (this one changed numbers after its last save: its own win)
    check(idn.Catalog.load(path).other["numbers"] == {"chapter": {m: 23}}, "numbers this tool changed are its own")
    with open(path + ".lock", "w") as f:
        f.write("left by a tool that crashed")
    editor.see(idn.mint(), "mod", "C")
    editor.save()
    check(len(idn.Catalog.load(path).known) == 4, "a lock file nobody holds doesn't block (the OS lock is gone)")
    held = idn._FileLock(path + ".lock", wait=0.2)
    with held:
        raises(lambda: idn._FileLock(path + ".lock", wait=0.2).__enter__(), "a held lock: an error after waiting",
               "held by another program")
    with idn._FileLock(path + ".lock", wait=0.2):
        check(True, "the lock is free again after its holder let go")
    # frozen on disk first wins over a later saver's different value
    sha = "bb" * 32
    late = idn.Catalog.load(path)
    early = idn.Catalog.load(path)
    early.freeze(sha, "", a)
    early.save()
    late.freeze(sha, "", b)
    late.save()
    check(idn.Catalog.load(path).frozen_uuid(sha) == a and late.frozen_uuid(sha) == a,
          "a UUID frozen on disk first wins over another tool's later one")
    # update: load, change and save under one lock (two tools changing "numbers")

    def add(n):
        def fn(c):
            c.other.setdefault("numbers", {}).setdefault("chapter", {})[n] = len(c.other["numbers"]["chapter"])
        return fn
    idn.Catalog.update(path, add(a))
    idn.Catalog.update(path, add(b))
    nums = idn.Catalog.load(path).other["numbers"]["chapter"]
    check(a in nums and b in nums and m in nums, "update keeps every tool's numbers: %r" % nums)


STRESS = r"""
import sys
sys.path.insert(0, sys.argv[1])
from hodlib import identity as idn
path, who = sys.argv[2], sys.argv[3]
for i in range(15):
    c = idn.Catalog.load(path)
    c.see(str(idn.uuid.uuid5(idn.NS_HOD, "stress/%s/%d" % (who, i))), "mod", "%s %d" % (who, i))
    c.save()
    idn.Catalog.update(path, lambda c: c.other.setdefault("numbers", {}).__setitem__("%s-%d" % (who, i), i))
"""


def test_processes(tmp):
    """Four processes save and update one catalog at once: nothing is lost, nothing raises."""
    import subprocess
    path = os.path.join(tmp, "proc", "identity.json")
    os.makedirs(os.path.dirname(path))
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    procs = [subprocess.Popen([sys.executable, "-I", "-c", STRESS, tools, path, "p%d" % k],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) for k in range(4)]
    errs = [p.communicate(timeout=120)[1].decode("utf-8", "replace") for p in procs]
    check(all(p.returncode == 0 for p in procs), "four processes ran without an error%s" % (
        "" if all(p.returncode == 0 for p in procs) else ": " + " | ".join(e[-300:] for e in errs if e)))
    c = idn.Catalog.load(path)
    check(len(c.known) == 60, "every process's 15 entries are there: %d" % len(c.known))
    check(len(c.other.get("numbers", {})) == 60, "every update is there: %d" % len(c.other.get("numbers", {})))


def test_catalog_files(tmp):
    path = os.path.join(tmp, "identity.json")
    a = idn.mint()

    def write(v):
        with open(path, "w", encoding="utf-8") as f:
            f.write(v if isinstance(v, str) else json.dumps(v))
    write("{not json")
    c = idn.Catalog.load(path)
    check(c.known == {} and "damaged" in c.problem, "damaged file: empty catalog, problem set")
    c.see(a, "mod", "M")
    c.save()
    kept = [f for f in os.listdir(tmp) if f.startswith("identity.json.damaged-")]
    check(len(kept) == 1, "the damaged file is kept beside it")
    with open(os.path.join(tmp, kept[0]), encoding="utf-8") as f:
        check(f.read() == "{not json", "kept as it was")
    check(idn.Catalog.load(path).get(a)["name"] == "M", "and the new catalog is written")
    newer = {"version": 2, "known": {a: {"kind": "mod"}}, "numbers": {"chapter": {a: 21}}}
    write(newer)
    c = idn.Catalog.load(path)
    check("newer" in c.problem and c.newer and c.known == {}, "a newer tool's file: problem set, nothing read")
    c.see(idn.mint(), "mod", "X")
    raises(lambda: c.save(), "a newer tool's file is never overwritten", "newer version")
    with open(path, encoding="utf-8") as f:
        check(json.load(f) == newer, "and stays as it was")
    other = os.path.join(tmp, "elsewhere.json")
    c.save(other)
    check(os.path.exists(other) and not c.newer, "saving elsewhere is allowed")
    write({"version": True, "known": {}})
    check(idn.Catalog.load(path).problem == "is not an identity catalog", "version true is not version 1")
    raises(lambda: idn.Catalog.load(tmp), "a file that can't be read is an error, never an empty catalog",
           "can't be read")
    swap = os.path.join(tmp, "swap.json")      # (B-identity-catalog-read-race: refused while another tool swaps the file)
    with open(swap, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "known": {a: {"kind": "mod", "name": "M"}}}, f)
    left = [3]
    def refusing(p, *args, **kw):
        if p == swap and left[0]:
            left[0] -= 1
            raise PermissionError(13, "Permission denied", p)
        return open(p, *args, **kw)
    idn.open = refusing
    try:
        check(idn.Catalog.load(swap).get(a) is not None and left[0] == 0, "a read refused for a moment is tried again")
        left[0] = 1000
        raises(lambda: idn.Catalog.load(swap), "a read refused for good is still an error", "can't be read")
    finally:
        del idn.open
    raises(lambda: idn.Catalog().save(), "save without a path")
    with open(path, "w", encoding="utf-8-sig") as f:   # (as Notepad or PowerShell 5.1 write it)
        json.dump({"version": 1, "known": {a: {"kind": "mod", "name": "BOM"}}}, f)
    c = idn.Catalog.load(path)
    check(c.problem is None and c.name(a) == "BOM", "a file with a UTF-8 BOM is read")
    write([1, 2])
    check("not an identity catalog" in idn.Catalog.load(path).problem, "not an object")
    write({"version": 1,
           "known": {a.upper(): {"kind": "mod", "name": "M", "owner": None, "migrated": True,
                                 "first_seen": "2026-11-01", "last_version": 2},
                     a: {"kind": "mod", "name": "dup"},
                     "junk": {"kind": "mod"},
                     idn.mint(): {"name": "no kind"},
                     idn.mint(): {"kind": "glyph", "owner": "bad"},
                     idn.mint(): "not an object"},
           "frozen": {("ef" * 32).upper(): {"": a, "x": "bad", "y": a.upper()}, "short": {"": a}}})
    c = idn.Catalog.load(path)
    check(list(c.known) == [a] and c.known[a]["name"] == "M" and c.known[a]["migrated"] is True,
          "a hand-edited file: the good entry, canonical key")
    check(c.frozen == {"ef" * 32: {"": a, "y": a}}, "frozen: good entries, canonical: %r" % c.frozen)
    check(c.dropped == 7, "the bad entries are counted: %d" % c.dropped)
    check(c.problem is None, "a few bad entries are not a damaged file")
    before = [f for f in os.listdir(tmp) if ".damaged-" in f]
    with open(path, encoding="utf-8") as f:
        hand = f.read()
    c.save()
    kept = [f for f in os.listdir(tmp) if ".damaged-" in f and f not in before]
    check(len(kept) == 1, "entries left out at load: the old file is copied aside at save")
    with open(os.path.join(tmp, kept[0]), encoding="utf-8") as f:
        check(f.read() == hand, "the copy is the file as it was")
    c.save()
    check(len([f for f in os.listdir(tmp) if ".damaged-" in f]) == len(before) + 1, "only once")


# ------------------------------------------------------------------ --migrate
def _cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = idn.main(args)
    return code, out.getvalue(), err.getvalue()


def test_cli(tmp):
    man = {"format": "hodmod", "id": "glyphs", "author": "Dana", "title": "Glyphs",
           "item_slots": [{"id": "refectio", "kind": "glyph"}, {"id": "arma-custos", "kind": "glyph"}],
           "packages": [{"id": "p1"}]}
    mod = os.path.join(tmp, "glyphs.hodmod")
    with zipfile.ZipFile(mod, "w") as z:
        z.writestr("hodmod.json", json.dumps(man))
    code, out, _e = _cli(["--migrate", mod])
    lines = out.splitlines()
    check(code == 0 and lines[0].startswith(GLYPHS + "  migrated") and "mod glyphs" in lines[0], "CLI: the mod")
    check(lines[1].startswith(REFECTIO) and "item glyph/refectio" in lines[1], "CLI: its item")
    check(idn.migrate_package(GLYPHS, "p1") in lines[3], "CLI: its package")
    check("write the migrated ones" in out, "CLI: says to write them in")
    rows = idn.hodmod_uuids(dict(man, uuid=REFECTIO.upper()))
    check(rows[0] == ("mod glyphs", REFECTIO, "stored") and
          rows[1][1] == idn.migrate_item(REFECTIO, "glyph", "refectio"),
          "a stored mod uuid is used, children migrate under it")
    mine = idn.mint()
    m2 = dict(man, item_slots=[{"id": "refectio", "kind": "glyph", "uuid": mine}])
    check(idn.hodmod_uuids(m2)[1] == ("item glyph/refectio", mine, "stored"), "a stored item uuid is used")
    raises(lambda: idn.hodmod_uuids(dict(man, uuid="nope")), "a stored uuid that isn't one",
           "the mod's uuid is not a UUID")
    raises(lambda: idn.hodmod_uuids(dict(man, item_slots=[{"id": "a", "kind": "glyph", "uuid": mine},
                                                          {"id": "b", "kind": "glyph", "uuid": mine}])),
           "two entries with one uuid are refused", "have one uuid")
    raises(lambda: idn.hodmod_uuids({"title": "x"}), "no id")
    raises(lambda: idn.hodmod_uuids(dict(man, item_slots=[{"id": "a"}])), "an item without a kind")
    js = os.path.join(tmp, "hodmod.json")
    with open(js, "w", encoding="utf-8") as f:
        json.dump(man, f)
    check(_cli(["--migrate", js])[1] == out, "CLI: a plain hodmod.json")
    mus = os.path.join(tmp, "pack.hodmusic")
    with zipfile.ZipFile(mus, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": "hodmusic", "id": "0123456789ab"}))
    code, out, _e = _cli(["--migrate", mus])
    check(code == 0 and out.startswith(idn.migrate_hodmusic("0123456789ab")), "CLI: a music pack")
    bad = os.path.join(tmp, "bad.hodmod")
    with open(bad, "wb") as f:
        f.write(b"not a zip")
    code, _o, err = _cli(["--migrate", bad])
    check(code == 1 and err.startswith("error:"), "CLI: a damaged file is an error message")
    check(_cli(["--migrate", os.path.join(tmp, "none.hodmod")])[0] == 1, "CLI: a missing file")
    code, out, _e = _cli(["--mint"])
    check(code == 0 and uuid.UUID(out.strip()).version == 4, "CLI: --mint")
    check(_cli([])[0] == 2, "CLI: usage")


def main():
    tmp = tempfile.mkdtemp(prefix="test_identity_")
    try:
        test_text()
        test_mint()
        test_migrate()
        test_refs()
        test_duplicates()
        test_catalog(tmp)
        test_legacy(tmp)
        test_two_writers(tmp)
        test_processes(tmp)
        os.makedirs(os.path.join(tmp, "f"))
        test_catalog_files(os.path.join(tmp, "f"))
        test_cli(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
