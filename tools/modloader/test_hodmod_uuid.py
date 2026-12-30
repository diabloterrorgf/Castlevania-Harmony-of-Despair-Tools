"""UUIDs in .hodmod files (piece B1 of docs/research/UUID_IDENTITY_DESIGN.md, §3, §5, §9.1, §12 D1 and D5), outside
the game: the mod's, its items' and its packages' uuid (stored; a .hodmod without one is refused), depends and conflicts_with by UUID (requires / conflicts ids only as legacy), item
references by UUID (the mod's own items and another mod's), the Mod Loader's refusal of a second mod with an
installed mod's id and another UUID (D1), the catalog it keeps, and the built-in mods' stored UUIDs. Nothing is
installed and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_hodmod_uuid.py"""
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import danamods, hodmod, identity, itemslots  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402
from modloader import test_itemslots as ti  # noqa: E402
import make_hodmods  # noqa: E402

FAILS = []
EXE = gamefiles.EXE
U1, U2, U3, U4 = (identity.mint() for _ in range(4))


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: %r instead of PatchError" % (what, e))
        return
    check(False, what + ": no error")


DEFAULT = object()


def man(mid="alpha", **kw):
    """A manifest; "uuid" is a fixed one per id and author (A1's v5 value, stored here) unless given (None: none)."""
    if kw.get("uuid", DEFAULT) is DEFAULT:
        kw["uuid"] = identity.migrate_hodmod(mid, kw.get("author", "Ann"))
    m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": mid.title(), "author": "Ann",
         "needs": ["memory-patch"],
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                       "rva": "0x30F8"}, "expect": "00", "write": "01"}]}]}
    m.update(kw)
    return {k: v for k, v in m.items() if v is not None}


def patch(m, frozen=None):
    return hodmod.Patch(hodmod.build_patch(m, {}), frozen) if frozen is None else \
        hodmod.Patch(_zip(m), frozen)


def _zip(m):
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hodmod.json", json.dumps(m))
    return buf.getvalue()


def items_mod(mid="glyphs", uuid=DEFAULT, item_uuid=DEFAULT, **kw):
    """A mod with one glyph; its uuids a fixed one each unless given (None: none)."""
    it = ti.glyph("refectio")
    if uuid is DEFAULT:
        uuid = identity.migrate_hodmod(mid, "Ann")
    if item_uuid is DEFAULT:
        item_uuid = identity.migrate_item(uuid, "glyph", "refectio") if uuid else None
    if item_uuid:
        it["uuid"] = item_uuid
    kw.setdefault("needs", ["item-slots"])
    return man(mid, groups=None, item_slots=[it], uuid=uuid, **kw)


# ---------------------------------------------------------------- the mod's own uuids
def test_uuids():
    print("-- uuid: stored, migrated, frozen; items and packages")
    raises(lambda: patch(man(uuid=None)), "a mod without uuid is refused", "has no uuid")
    raises(lambda: patch(items_mod(uuid=None)), "a mod without uuid (and items without) is refused", "has no uuid")
    p = patch(man(uuid="{%s}" % U1.upper()))
    check(p.uuid == U1 and p.m["uuid_from"] == "stored", "a stored uuid, braces and upper case: canonical")
    raises(lambda: patch(man(uuid="nope")), "a uuid that isn't one", "uuid is not a UUID")
    p = patch(items_mod(uuid=U1, item_uuid=U2))
    check(p.m["item_slots"][0]["uuid"] == U2, "a stored item uuid")
    raises(lambda: patch(items_mod(uuid=U1, item_uuid=None)), "a mod with a uuid whose item has none", "no uuid")
    raises(lambda: patch(items_mod(uuid=U1, item_uuid=U1)), "an item with the mod's uuid", "have one uuid")
    raises(lambda: patch(items_mod(uuid=U1, item_uuid="x")), "an item uuid that isn't one", "is not a UUID")
    rows = {e["path"]: e for e in patch(items_mod(uuid=U1, item_uuid=U2)).identities()}
    check(rows[""]["kind"] == "mod" and rows[""]["legacy_id"] == "glyphs" and rows["item/glyph/refectio"]["owner"] == U1
          and rows["item/glyph/refectio"]["legacy_id"] == "glyphs/refectio" and
          rows["item/glyph/refectio"]["kind"] == "glyph", "identities(): kinds, owners, legacy ids")
    # packages (nathan, the cotm kit: built-in)
    built = hodmod.Patch(os.path.join(TOOLS, "dana_mods", "nathan.hodmod"))
    check(built.m["packages"][0]["uuid"] == make_hodmods.BUILTIN_UUIDS["nathan"]["package/%s" % built.m["packages"][0][
        "id"]] and built.m["packages"][0]["uuid_from"] == "stored", "a package's stored uuid (nathan)")
    # a mod without uuid is refused, even with UUIDs the catalog froze for its file
    m = items_mod(uuid=None)
    data = _zip(m)
    sha = __import__("hashlib").sha256(data).hexdigest()
    fz = {sha: {"": U3, "item/glyph/refectio": U4}}
    raises(lambda: hodmod.Patch(data, fz), "frozen UUIDs no longer rescue a mod without uuid", "has no uuid")
    was = identity.LEGACY_NAMES
    identity.LEGACY_NAMES = False
    try:
        raises(lambda: patch(man(uuid=None)), "legacy off: a mod without uuid is refused", "older version")
        check(patch(items_mod(uuid=U1, item_uuid=U2)).uuid == U1, "legacy off: a stored uuid reads")
    finally:
        identity.LEGACY_NAMES = was


# ---------------------------------------------------------------- depends / conflicts_with
def test_links():
    print("-- depends and conflicts_with by UUID; requires and conflicts as legacy")
    p = patch(man(uuid=U1, depends=[{"uuid": U2.upper(), "name": "Beta", "min_version": 3}],
                  conflicts_with=[{"uuid": U3}]))
    check(p.m["depends"] == [{"uuid": U2, "name": "Beta", "min_version": 3, "max_version": 0,
                                    "optional": False}] and
          p.m["conflicts_with"] == [{"uuid": U3, "name": ""}], "parsed (%s)" % p.m["depends"])
    check(patch(man()).m["depends"] is None, "no depends: None (requires is read instead)")
    raises(lambda: patch(man(uuid=U1, depends=[{"uuid": U1}])), "depending on itself", "own uuid")
    raises(lambda: patch(man(depends=[{"uuid": U2}, {"uuid": U2}])), "one mod twice", "named twice")
    raises(lambda: patch(man(depends=[{"uuid": U2, "version": 1}])), "an unknown key", "depends[0]")
    raises(lambda: patch(man(conflicts_with=[{"uuid": U2, "min_version": 1}])), "conflicts_with has no min_version",
           "conflicts_with[0]")
    raises(lambda: patch(man(depends=[{"uuid": "beta"}])), "a mod id in depends", "is not a UUID")
    raises(lambda: patch(man(depends=[{"uuid": U2}], conflicts_with=[{"uuid": U2}])), "both lists", "both name")
    raises(lambda: patch(man(depends={"uuid": U2})), "not a list", "a list")
    a = patch(man("alpha", uuid=U1, depends=[{"uuid": U2, "name": "Beta mod", "min_version": 2}], requires=["gamma"]))
    b1 = patch(man("beta", uuid=U2, version=1))
    b2 = patch(man("beta", uuid=U2, version=2))
    other = patch(man("beta", uuid=U3, version=5))   # (the id, another uuid: not the mod it needs)
    check(hodmod.conflicts([a]) == [("alpha", "needs the mod Beta mod on too")], "missing: by the name it gives")
    check(hodmod.conflicts([a, other]) == [("alpha", "needs the mod Beta mod on too")],
          "a mod with the id but another uuid doesn't count")
    check(hodmod.conflicts([a, b1]) == [("alpha", "needs version 2 or later of Beta (version 1 is here)")],
          "too old: min_version")
    check(hodmod.conflicts([a, b2]) == [], "on, new enough; requires ignored when depends is there")
    check(hodmod.conflicts([patch(man("alpha", uuid=U1, depends=[{"uuid": U2}]))]) ==
          [("alpha", "needs the mod %s on too" % identity.short(U2))], "no name: the short uuid")
    c = patch(man("gamma", uuid=U4, conflicts_with=[{"uuid": U2, "name": "x"}], conflicts=["alpha"]))
    check(hodmod.conflicts([c, b2]) == [("gamma", "can't be on together with Beta")] and
          hodmod.conflicts([c, a]) == [("alpha", "needs the mod Beta mod on too")], "conflicts_with by uuid; "
          "the legacy conflicts list is ignored when it is there")
    old = patch(man("old", requires=["beta"], conflicts=["gamma"]))
    check(hodmod.conflicts([old]) == [("old", "needs the patch beta on too")] and
          ("old", "can't be on together with gamma") in hodmod.conflicts([old, b2, c]) and
          not any(i == "old" for i, _t in hodmod.conflicts([old, b2])),
          "a mod without depends: requires and conflicts by id (legacy)")
    was = identity.LEGACY_NAMES
    identity.LEGACY_NAMES = False
    try:
        old2 = patch(man("old", uuid=U3, requires=["beta"], conflicts=["gamma"]))
        check(hodmod.conflicts([old2, c]) == [], "legacy off: requires / conflicts ids aren't read")
    finally:
        identity.LEGACY_NAMES = was
    uu = {U2: b2}
    check(hodmods.Mods.links_for_page(a, "depends", "requires", uu) == ["beta"] and
          hodmods.Mods.links_for_page(a, "depends", "requires", {}) == ["Beta mod (not added)"] and
          hodmods.Mods.links_for_page(old, "depends", "requires", uu) == ["beta"],
          "the page gets the ids of the mods here with those UUIDs (else the name: never on)")


# ---------------------------------------------------------------- item references by UUID
def test_refs():
    print("-- item references by UUID")
    tmp = tempfile.mkdtemp(prefix="b1_")
    try:
        st, gd, root = ti.stack_of(tmp)
        ov = ti.chest_overlay(st.get, [[9, {"item": U2}, 30]], [[9, 8, 30]])
        p = patch(items_mod(uuid=U1, item_uuid=U2, needs=["item-slots", "file-overlay", "table-edit"], overlays=[ov]))
        o = p.m["overlays"][0]
        check(o["raw_params"]["add"][0][1] == {"item": U2} and o["build"]["params"]["add"][0][1] == 8,
              "an own item by uuid: kept by uuid (C1), probed with its tested 8")
        ov_name = ti.chest_overlay(st.get, [[9, {"item": "refectio"}, 30]], [[9, 8, 30]])
        raises(lambda: patch(items_mod(uuid=U1, item_uuid=U2, needs=["item-slots", "file-overlay", "table-edit"],
                                       overlays=[ov_name])), "a mod with a uuid naming its item by id", "by uuid")
        raises(lambda: patch(items_mod(uuid=None, item_uuid=None, needs=["item-slots", "file-overlay", "table-edit"],
                                       overlays=[ov_name])), "a mod without uuid is refused, whatever it names",
               "has no uuid")
        # another mod's item by uuid
        fr = {"item": U4, "name": "Other glyph", "kind": "glyph", "tested": 8}
        dm = man("delta", uuid=U3, needs=["file-overlay", "table-edit"], groups=None,
                 overlays=[ti.chest_overlay(st.get, [[9, fr, 5]], [[9, 8, 5]])])
        d = patch(dm)
        raw = d.m["overlays"][0]["raw_params"]["add"][0][1]
        check(raw == {"item": U4, "name": "Other glyph", "kind": "glyph", "tested": 8},
              "another mod's item: kept by uuid, with its name for messages (%s)" % raw)
        raises(lambda: patch(dict(dm, overlays=[ti.chest_overlay(st.get, [[9, {"item": U4, "tested": 8}, 5]],
                                                                   [[9, 8, 5]])])),
               "another mod's item by uuid without its kind", "names its kind")
        raises(lambda: patch(dict(dm, overlays=[ti.chest_overlay(st.get, [[9, {"item": U4, "kind": "glyph"}, 5]],
                                                                   [[9, 8, 5]])])),
               "... in a recipe without tested", "tested")
        raises(lambda: patch(dict(dm, overlays=[ti.chest_overlay(st.get, [[9, dict(fr, name=7), 5]], [[9, 8, 5]])])),
               "a reference's name that isn't text", "name")
        # resolved against this start's items, as check(slots=) does
        owner = patch(items_mod("omega", uuid=identity.mint(), item_uuid=U4))
        s = itemslots.assign({}, [(owner.uuid, "omega", owner.m["item_slots"])], {"glyph": set(range(10))})
        check(s.resolve(raw, "delta", None, "x") == s.at[U4][1] and s.owner[U4] == owner.uuid,
              "found by uuid among this start's items")
        try:
            itemslots.assign({}, [], {}).resolve(raw, "delta", None, "overlay c")
            check(False, "an item that isn't on: no error")
        except itemslots.ItemError as e:
            check("Other glyph" in str(e) and "not on this start" in str(e), "an item that isn't on: named (%s)" % e)
        # behaviour rows and items by uuid
        lua = b"local IT = hod.data('items')\n"
        bh = {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}], "families": ["harmonyrecomp"],
              "rows": [{"item": U2, "default": "refuse"}], "items": {"refectio": {"item": U2}}}
        pb = hodmod.Patch(hodmod.build_patch(items_mod(uuid=U1, item_uuid=U2, needs=["item-slots", "behaviour"],
                                                       behaviour=bh), {"files/behaviour/main.lua": lua}))
        check(pb.m["behaviour"]["rows"] == [(6, 8, False)] and pb.m["behaviour"]["items"] == {
            "refectio": {"item": U2}} and pb.m["behaviour"]["raw_rows"] == [
            {"item": {"item": U2}, "default": "refuse"}], "behaviour rows and items by uuid")
        if os.path.isfile(EXE):   # (the whole scan: delta names omega's glyph by uuid)
            test_scan_refs(tmp, st, gd, root, owner, dm)
        else:
            print("(no older PC build here: the scan with a reference by uuid was skipped)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_scan_refs(tmp, st, gd, root, owner, dm):
    mods_dir = os.path.join(tmp, "mods")
    os.makedirs(mods_dir)
    om = items_mod("omega", uuid=owner.uuid, item_uuid=U4)
    open(os.path.join(mods_dir, "omega.hodmod"), "wb").write(hodmod.build_patch(om, {}))
    open(os.path.join(mods_dir, "delta.hodmod"), "wb").write(hodmod.build_patch(dm, {}))
    store = {"hodmods.json": {"omega": {"enabled": True, "order": 0}, "delta": {"enabled": True, "order": 1}}}
    m = hodmods.Mods(mods_dir, os.path.join(tmp, "data"), lambda n, d: store.get(n, d),
                     lambda n, v: store.__setitem__(n, v), lambda c: gd, lambda c: root, lambda c: [])
    rr, rn = hodmods.Mods.redirects_ready, hodmods.Mods.redirects_new_folders
    hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
    hodmods.Mods.redirects_new_folders = classmethod(lambda cls: False)
    try:
        mods, stack = m.scan({"exe": EXE, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        idx = stack.slots.at.get(U4, (None, None))[1]
        made = stack.data.get("dlc:01/data/stage/stage00_04_set.dat")
        check(by["delta"]["status"] == "compatible" and made is not None and (9, idx) in ti.chest_items(made),
              "scan: delta's chest gets omega's glyph by uuid, at this start's %s (%s)" % (idx, by["delta"]["reason"]))
        store["hodmods.json"]["omega"]["enabled"] = False
        mods, stack = m.scan({"exe": EXE, "content_root": tmp})
        by = {x["id"]: x for x in mods}
        check(by["delta"]["status"] == "incompatible" and "Other glyph" in by["delta"]["reason"],
              "omega off: delta can't be on, naming the glyph (%s)" % by["delta"]["reason"])
    finally:
        hodmods.Mods.redirects_ready, hodmods.Mods.redirects_new_folders = rr, rn


# ---------------------------------------------------------------- the Mod Loader: D1, the catalog
def test_loader():
    print("-- the Mod Loader: D1 at add, one uuid under two ids, the catalog")
    tmp = tempfile.mkdtemp(prefix="b1_")
    try:
        builtin, data = os.path.join(tmp, "builtin"), os.path.join(tmp, "data")
        os.makedirs(builtin)
        open(os.path.join(builtin, "tools-mod.hodmod"), "wb").write(hodmod.build_patch(man("tools-mod", uuid=U4), {}))
        store = {}
        m = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                         lambda c: None, None, lambda c: [])
        first = hodmod.build_patch(man("alpha", title="Alpha", author="Ann"), {})
        m.add(first)
        again = hodmod.build_patch(man("alpha", title="Alpha 2", author="ann", version=2), {})
        check(m.add(again)["title"] == "Alpha 2" and m.patch_of("alpha").m["version"] == 2,
              "one author's new version (one migrated uuid): replaces it")
        raises(lambda: m.add(hodmod.build_patch(man("alpha", title="Other Alpha", author="Bob"), {})),
               "D1: the id of an added mod, another author (another uuid): refused", "\"Alpha 2\" by ann")
        raises(lambda: m.add(hodmod.build_patch(man("alpha", title="Other Alpha", author="Bob"), {})),
               "D1 names the new one too", "\"Other Alpha\" by Bob")
        raises(lambda: m.add(hodmod.build_patch(man("alpha", uuid=U1, title="Stored"), {})),
               "D1: a stored uuid that isn't the added mod's", "can't share an id")
        raises(lambda: m.add(hodmod.build_patch(man("tools-mod", uuid=U2, title="Fake"), {})),
               "D1: the id of a built-in mod, another uuid", "that comes with the tools")
        raises(lambda: m.add(hodmod.build_patch(man("tools-mod", uuid=U4), {})), "a built-in mod itself",
               "comes with the tools already")
        raises(lambda: m.add(hodmod.build_patch(man("renamed", uuid=U4), {})),
               "a built-in mod's uuid under another id", "comes with the tools already")
        m.add(hodmod.build_patch(man("beta", uuid=U3, title="Beta"), {}))
        raises(lambda: m.add(hodmod.build_patch(man("beta-two", uuid=U3, title="Beta two"), {})),
               "an added mod's uuid under another id", "remove that one first")
        # two files with one uuid (copied in by hand): the second is listed as broken
        open(os.path.join(m.user_dir, "beta-copy.hodmod"), "wb").write(
            hodmod.build_patch(man("beta-copy", uuid=U3, title="Beta copy"), {}))
        mods, _stack = m.scan({"exe": ""})
        by = {x["id"]: x for x in mods}
        used = [x for x in mods if x.get("uuid") == U3]
        dup = [x for x in mods if x.get("broken") and "another version of" in (x.get("reason") or "")]
        check(len(used) == 1 and len(dup) == 1 and {used[0]["id"], dup[0]["file"]} & {"beta", "beta-copy"} and
              "remove one of them" in dup[0]["reason"],
              "one uuid, two ids: one file is used, the other can't be (%s)" % (dup[0]["reason"] if dup else None))
        cat = identity.Catalog.load(m.identity_path)
        alpha = m.patch_of("alpha")
        check(cat.kind(alpha.uuid) == "mod" and cat.get(alpha.uuid)["legacy_id"] == "alpha" and
              not cat.get(alpha.uuid)["migrated"] and cat.frozen_uuid(alpha.sha256) is None,
              "the catalog: a mod with a stored uuid is known with its id, not migrated and never frozen")
        check(cat.kind(U3) == "mod" and not cat.get(U3)["migrated"] and not any(
            U3 in e.values() for e in cat.frozen.values()), "a stored uuid is known, never frozen")
        check(cat.resolve_legacy("mod", "alpha") == alpha.uuid, "a legacy id (a level's needs_hodmods) resolves")
        # once legacy names are off, the frozen UUIDs keep the old file readable
        was = identity.LEGACY_NAMES
        identity.LEGACY_NAMES = False
        try:
            m2 = hodmods.Mods(builtin, data, lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
                              lambda c: None, None, lambda c: [])
            check(m2.patch_of("alpha") is not None and m2.patch_of("alpha").uuid == alpha.uuid,
                  "legacy off: the added mod still reads, by its stored uuid")
        finally:
            identity.LEGACY_NAMES = was
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------- the built-in mods
def test_every_builtin_loads():
    print("-- every built-in mod in tools/modloader/mods loads (hodmod.Patch)")
    names = sorted(n for n in os.listdir(make_hodmods.OUT) if n.endswith(hodmod.EXT))
    check(names, "there are built-in mods")
    for n in names:   # (one failure each, never a stop: 6991a83's KeyError 'params' hid every mod after it)
        try:
            hodmod.Patch(os.path.join(make_hodmods.OUT, n))
            check(True, "%s loads" % n)
        except Exception as e:  # noqa: BLE001
            check(False, "%s loads (%s: %s)" % (n, type(e).__name__, e))


def test_builtins():
    print("-- the built-in mods' stored UUIDs (make_hodmods.BUILTIN_UUIDS)")
    table = make_hodmods.BUILTIN_UUIDS
    flat = [u for t in table.values() for u in t.values()]
    check(len(flat) == len(set(flat)) and all(identity.parse(u) == u for u in flat), "every value a distinct uuid")
    check(table["glyphs"]["item/glyph/refectio"] == identity.migrate_item(table["glyphs"][""], "glyph", "refectio")
          == "b13f8b09-daa8-535d-96e0-7649388a674e", "Refectio keeps its migration uuid (item_slots.json, SEED)")
    check(table["collision-shapes"][""] == identity.migrate_hodmod("collision-shapes", "HoD Map Editor"),
          "collision-shapes keeps its migration uuid (levels name it by that id)")
    for path in sorted(os.listdir(make_hodmods.OUT)):
        if not path.endswith(hodmod.EXT):
            continue
        p = hodmod.Patch(os.path.join(make_hodmods.OUT, path))
        t = table.get(p.id, {})
        got = {e["path"]: e for e in p.identities()}
        if p.id in danamods.MODS:   # (Dana's: their folders name every uuid)
            check(p.uuid == danamods.MODS[p.id] and all(e["from"] == "stored" for e in got.values()), "%s: Dana's uuid, all stored" % path)
            continue
        left = set(t) - set(got)   # (entries the default build leaves out: DORMANT_UUIDS, which may list more)
        check(set(got) <= set(t) and left <= make_hodmods.DORMANT_UUIDS.get(p.id, set()) and
              all(got[k]["uuid"] == t[k] and got[k]["from"] == "stored" for k in got),
              "%s: stored UUIDs, the table's" % path)
    m = {"id": "glyphs", "item_slots": [{"id": "refectio", "kind": "glyph"}, {"id": "arma-custos", "kind": "glyph"}],
         "features": [{"id": "refectio", "settings": {"glyph_index": {"item": "refectio"}}}]}
    s = make_hodmods.stamp_uuids(m)
    check(s["features"][0]["settings"]["glyph_index"] == {"item": table["glyphs"]["item/glyph/refectio"]} and
          m["features"][0]["settings"]["glyph_index"] == {"item": "refectio"},
          "stamp_uuids: own items by uuid (a copy; the maker's manifest unchanged)")
    for what, bad in (("a mod not in the table", {"id": "nope"}),
                      ("an item not in the table", dict(m, item_slots=m["item_slots"] + [{"id": "x", "kind": "glyph"}])),
                      ("a table entry the mod no longer has", dict(m, item_slots=m["item_slots"][:1])),
                      ("a reference to an item it doesn't have", dict(m, features=[{"id": "f", "settings": {
                          "a": {"item": "zzz"}}}]))):
        try:
            make_hodmods.stamp_uuids(bad)
            check(False, "stamp_uuids refuses %s: no error" % what)
        except SystemExit as e:
            check(True, "stamp_uuids refuses %s (%s)" % (what, e))


def main():
    test_uuids()
    test_links()
    test_refs()
    test_loader()
    test_every_builtin_loads()
    test_builtins()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
