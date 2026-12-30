"""A format 2 mod (hodlib/mod2check.py) in the parts of the Mod Loader around installing (T11 of the 100 character mods plan):
profiles, Update / Roll back between the old form and format 2, the mod list and its hashes, the names a save keeps for a
mod that is off, and the page text. A made-up game and a faked OpenHoD stamp (hodlib/test_mod2check.py's Loader); nothing
is installed, no game is started and the loader's own data folder is never written. mod2check.TOOLS_READY is set only
while the tests run.
  py -3 -I tools/modloader/test_mods2_page.py"""
import json
import os
import struct
import sys
import tempfile
import types
import uuid as uuidlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, identity, mod2check, saveconvert, test_mod2check as T, testmods2  # noqa: E402
from modloader import hodmods, modlist, modloader as ml, modupdates, profiles  # noqa: E402

FAILS = []
FEATS = T.FORK | {"script-values"}   # (a stamp that lists everything the Rusty-shaped test mod needs)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def cfg_of(ld):
    return {"exe": ld.exe, "content_root": ld.root}


def old_form(n, version=1, published=None):
    """The format 1 mod with the same id and UUID as testmods2.rusty(n): its bytes."""
    mid = "rusty-%02d" % n
    m = {"format": "hodmod", "format_version": 1, "id": mid, "uuid": testmods2.uid(mid), "version": version,
         "title": "Rusty %02d" % n, "author": "Test", "needs": ["memory-patch"],
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                       "rva": "0x30F8"}, "expect": "00", "write": "01"}]}]}
    if published:
        m["published"] = published
    return hodmod.build_patch(m, {})


def new_form(n, version=2, published=None):
    m, files = testmods2.rusty(n)
    m = dict(m, version=version)
    if published:
        m["published"] = published
    return testmods2.pack(m, files)


# ================================================================ 1. profiles
def test_profiles(tmp):
    print("-- a profile that holds a format 2 mod")
    ld = T.Loader(tmp, feats=FEATS)
    ld.m.restore_files = lambda cfg: []   # (nothing of a game install is touched)
    ld.put(testmods2.rusty(1), testmods2.nathan(1), on=False)
    cfg = cfg_of(ld)
    store = {}
    P = profiles.Profiles(lambda k, d: store.get(k, d), store.__setitem__)
    ld.m.apply(cfg, {"rusty-01": {"enabled": True, "options": {"behaviour-debug": "on"}}, "nathan-01": {"enabled": True}},
               ["rusty-01", "nathan-01"])
    mods = ld.m.list(cfg)
    r = next(m for m in mods if m["id"] == "rusty-01")
    check(r["enabled"] and r["status"] == "compatible" and r["chosen"] == {"behaviour-debug": "on"},
          "the mod is on with its option (%s, %s)" % (r["status"], r["chosen"]))
    prof = P.save("both", mods)
    e = next(x for x in prof["mods"] if x["id"] == "rusty-01")
    check([x["id"] for x in prof["mods"]] == ["rusty-01", "nathan-01"] and e["uuid"] == testmods2.uid("rusty-01") and
          e["version"] == 1 and e["title"] == "Rusty 01" and e["options"] == {"behaviour-debug": "on"},
          "saved with its UUID, version, title and options")
    check([x["name"] for x in P.read()["profiles"]] == ["both"] and P.read()["profiles"][0]["mods"] == prof["mods"],
          "read back from the file as it was saved")
    check(profiles.same(prof, mods), "the setup matches its own profile")
    # (off, with another option: the profile switches both on again, with the option)
    ld.m.apply(cfg, {"rusty-01": {"enabled": False, "options": {"behaviour-debug": "off"}}}, None)
    mods = ld.m.list(cfg)
    check(not profiles.same(prof, mods) and not [m for m in mods if m["id"] == "rusty-01"][0]["enabled"], "off: no match")
    changes, order, res = profiles.plan(P.read()["profiles"][0], mods)
    check(changes == {"rusty-01": {"enabled": True, "options": {"behaviour-debug": "on"}}} and order[:2] == ["rusty-01", "nathan-01"]
          and [x["state"] for x in res] == ["here", "here"], "the switch turns it on with its option: %s" % changes)
    ld.m.apply(cfg, changes, order)
    mods = ld.m.list(cfg)
    r = next(m for m in mods if m["id"] == "rusty-01")
    check(r["enabled"] and r["chosen"] == {"behaviour-debug": "on"} and profiles.same(prof, mods), "switched: on, option back, matches")
    # (the file out and in again, and a profile of a mod this Mod Loader doesn't have)
    path = os.path.join(tmp, "both.json")
    path = P.export("both", path)["path"]
    other_store = {}
    P2 = profiles.Profiles(lambda k, d: other_store.get(k, d), other_store.__setitem__)
    p2 = P2.import_file(path)
    check(p2["mods"] == prof["mods"], "exported and imported: the same entries")
    p2["mods"][0] = dict(p2["mods"][0], id="renamed-id")
    check(profiles.resolve(p2, mods)[0]["state"] == "here" and profiles.resolve(p2, mods)[0]["now"] == "rusty-01",
          "an entry finds a format 2 mod by its UUID when the id differs")
    # (cannot be on: a build without script-values)
    ld.m.__class__.stamp = T.FORK
    mods = ld.m.list(cfg)
    r = next(m for m in mods if m["id"] == "rusty-01")
    ld.m.__class__.stamp = FEATS
    res = profiles.resolve(prof, [dict(m, status="incompatible", reason="r") if m["id"] == "rusty-01" else m for m in mods])
    check(r["status"] == "incompatible" and res[0]["state"] == "cant" and res[0]["why"],
          "a profile entry of a mod this build refuses is 'cant' (%s)" % r["status"])


# ================================================================ 2. updates, both ways
def test_updates(tmp):
    print("-- an update from the old form to format 2 and back")
    ld = T.Loader(tmp, feats=FEATS)
    ld.m.restore_files = lambda cfg: []
    cfg = cfg_of(ld)
    pub = {"github": "ann/rusty"}
    rel = "https://api.github.com/repos/ann/rusty/releases/latest"
    asset = "https://api.github.com/repos/ann/rusty/releases/assets/9"
    data = os.path.join(tmp, "data")
    os.makedirs(ld.m.user_dir)
    v1 = old_form(1, 1, pub)
    with open(os.path.join(ld.m.user_dir, "rusty-01.hodmod"), "wb") as f:
        f.write(v1)
    from modloader import test_modupdates as U
    saved = (ml.DATA, ml.HODMODS, ml.config, modupdates._opener)
    try:
        ml.DATA, ml.HODMODS, ml.config = data, ld.m, lambda: cfg
        fake = U.Fake({rel: U.release("v2", (("rusty.hodmod", asset),)), asset: new_form(1, 2, pub)})
        modupdates._opener = lambda: fake
        ld.store["hodmods.json"]["rusty-01"] = {"enabled": True, "order": 0}   # (on; this made-up game's exe can't be read, so
        # the old form is "incompatible" here, which is not what the test is about)
        prof = {"name": "p", "mods": profiles.snapshot(ld.m.list(cfg))}
        r1 = next(m for m in ld.m.list(cfg) if m["id"] == "rusty-01")
        check(r1["version"] == 1 and r1["uuid"] == testmods2.uid("rusty-01") and r1["enabled"] and
              not r1["patch"].m.get("mod2"), "version 1 is the old form, on")
        # old -> format 2 (same id, same UUID)
        r = ml.update_install("rusty-01")
        mods = ld.m.list(cfg)
        r2 = next(m for m in mods if m["id"] == "rusty-01")
        backs = modupdates.backups(data, "rusty-01")
        check(r["version"] == 2 and r2["version"] == 2 and r2["patch"].m.get("mod2") and r2["uuid"] == r1["uuid"] and
              len(backs) == 1 and open(backs[0], "rb").read() == v1, "Update: format 2 at version 2, the old file backed up")
        check(r2["enabled"] and r2["status"] == "compatible" and [c["name"] for c in r2["characters"]] == ["Rusty 01"],
              "it keeps its switch and now has its character (%s)" % r2["status"])
        check(profiles.resolve(prof, mods)[0]["state"] == "here" and profiles.resolve(prof, mods)[0]["version_now"] == 2,
              "a profile made before the update still finds it, now at version 2")
        check(len([m for m in mods if m["id"] == "rusty-01"]) == 1 and not [m for m in mods if m.get("broken")],
              "one mod, the file in the added mods' folder replaced")
        # format 2 -> a higher old-form version
        v3 = old_form(1, 3, pub)
        fake.answers.update({rel: U.release("v3", (("rusty.hodmod", asset),)), asset: v3})
        r = ml.update_install("rusty-01")
        r3 = next(m for m in ld.m.list(cfg) if m["id"] == "rusty-01")
        check(r["version"] == 3 and r3["version"] == 3 and not r3["patch"].m.get("mod2") and r3["characters"] == [] and
              len(modupdates.backups(data, "rusty-01")) == 2, "Update back to the old form: version 3, both earlier files backed up")
        # roll back: the format 2 file returns
        r = ml.update_rollback("rusty-01")
        r4 = next(m for m in ld.m.list(cfg) if m["id"] == "rusty-01")
        check(r["version"] == 2 and r4["version"] == 2 and r4["patch"].m.get("mod2") and r4["uuid"] == r1["uuid"],
              "Roll back brings the format 2 file back")
        # another UUID under the id is refused, in either form
        bad = old_form(2, 5, pub)
        fake.answers.update({rel: U.release("v5", (("rusty.hodmod", asset),)), asset: bad})
        try:
            ml.update_install("rusty-01")
            check(False, "another mod (id rusty-02) is refused")
        except modupdates.UpdateError as e:
            check("another mod" in str(e), "another mod is refused: %s" % e)
        try:   # (a plain Add of the old form over the format 2 file: one UUID, one id)
            ld.m.add(old_form(1, 9))
            check(next(m for m in ld.m.list(cfg) if m["id"] == "rusty-01")["version"] == 9, "Add takes the old form over format 2")
        except hodmod.PatchError as e:
            check(False, "Add of the old form over format 2: %s" % e)
    finally:
        ml.DATA, ml.HODMODS, ml.config, modupdates._opener = saved


# ================================================================ 3. the mod list
def test_room_list(tmp):
    print("-- the room list and the hash of a format 2 mod")
    ld = T.Loader(tmp, feats=FEATS)
    ld.m.restore_files = lambda cfg: []
    cfg = cfg_of(ld)
    ld.put(testmods2.rusty(1), testmods2.nathan(2), on=False)
    ld.m.apply(cfg, {"rusty-01": {"enabled": True, "options": {"behaviour-debug": "store"}}}, None)
    saved = (ml.DATA, ml.HODMODS, ml.packages, ml.headers_dir)
    try:
        ml.DATA, ml.HODMODS = os.path.join(tmp, "data"), ld.m
        ml.packages, ml.headers_dir = (lambda c: []), (lambda c: tmp)
        chapters, game_mods, _official, _notes = ml.current_setup(cfg)
        path = os.path.join(ld.dir, "rusty-01.hodmod")
        raw = open(path, "rb").read()
        g, = game_mods
        check(g["id"] == "rusty-01" and g["title"] == "Rusty 01" and g["version"] == 1 and g["online"] == "safe" and
              g["options"] == {"behaviour-debug": "store"} and g["status"] == "compatible" and
              g["uuid"] == identity.parse(testmods2.uid("rusty-01")), "its entry in the setup: %s" % {
                  k: v for k, v in g.items() if k in ("id", "version", "online", "options", "status")})
        check(g["sha256"] == modlist.hodmod_hash(path) == modlist.hodmod_hash(raw) and len(g["sha256"]) == 64,
              "its hash is the file's, from the path or from the bytes")
        # (made_with changes with the tools' version: the hash must not)
        m, files = testmods2.rusty(1)
        stamped = testmods2.pack(dict(m, made_with={"tool": "t", "version": "9.9.9"}), files)
        check(modlist.hodmod_hash(stamped) == g["sha256"], "restamping at another tools version keeps the hash")
        m3, files3 = testmods2.rusty(1)
        files3 = dict(files3, **{"files/hero.lua": files3["files/hero.lua"] + b"-- changed\n"})
        check(modlist.hodmod_hash(testmods2.pack(m3, files3)) != g["sha256"], "a changed script changes the hash")
        # (the list, written and read as a room or a friend gets it)
        lst = {"format": modlist.FORMAT, "format_version": modlist.FORMAT_VERSION, "uuid": identity.mint(), "made": "t",
               "tools": "t", "game_mods": ml._public(game_mods, keep=("status",)), "chapters": [], "official_dlc": []}
        lst["game_mods"][0]["file"] = "files/%s.hodmod" % g["sha256"]
        out = os.path.join(tmp, "x" + modlist.EXT)
        modlist.write(out, lst, {lst["game_mods"][0]["file"]: path})
        back = modlist.read(out)
        e = (back[0] if isinstance(back, tuple) else back)["game_mods"][0]
        check(e["id"] == "rusty-01" and e["sha256"] == g["sha256"] and e["options"] == g["options"] and
              str(e["uuid"]) == testmods2.uid("rusty-01"),
              "the list file holds it again by id, UUID, hash and option")
        code = modlist.set_code(chapters, game_mods)
        ld.m.apply(cfg, {"rusty-01": {"options": {"behaviour-debug": "off"}}}, None)
        code2 = modlist.set_code(*ml.current_setup(cfg)[:2])
        check(code == code2 and len(code) == 9, "a character is free online: its option isn't part of the set code (%s, %s)" % (code, code2))
        must = [[dict(x, online="same-set", options={"behaviour-debug": o}) for x in game_mods] for o in ("store", "off")]
        check(len({code, *(modlist.set_code(chapters, x) for x in must)}) == 3, "a mod that must match is, with its options")
        # (the other one, off: not in the setup; turned on: in it, with no seat to mark)
        ld.m.apply(cfg, {"nathan-02": {"enabled": True}}, None)
        gm = ml.current_setup(cfg)[1]
        check([x["id"] for x in gm] == ["rusty-01", "nathan-02"] and all(not x["_chars"] for x in gm),
              "two format 2 mods in load order; they have no seat to name for the room")
    finally:
        ml.DATA, ml.HODMODS, ml.packages, ml.headers_dir = saved


# ================================================================ 4. names kept for a mod that is off
def test_dormant(tmp):
    print("-- names of the items and characters of a mod that is off")
    ld = T.Loader(tmp, feats=FEATS)
    ld.put(testmods2.rusty(1), testmods2.nathan(1), on=False)
    cfg = cfg_of(ld)
    mods, _st = ld.scan()
    check(not mods["rusty-01"]["enabled"], "off")
    cat = identity.Catalog.load(ld.m.identity_path)
    mod_u = testmods2.uid("rusty-01")
    want = {"item/whip": "Whip 01", "item/bomb": "Bomb 01", "item/flame": "Flame 01", "character/hero": "Rusty 01"}
    got = {}
    for key, name in want.items():
        kind, i = key.split("/")
        u = testmods2.uid("rusty-01", kind, i)
        got[key] = (cat.name(u), cat.root_owner(u) if u in cat else None)
    check(all(got[k] == (want[k], mod_u) for k in want), "named, and owned by the mod: %s" % got)
    n_items = sum(1 for m in mods["nathan-01"]["patch"].identities() if m["kind"] not in ("mod", "character"))
    cn = [cat.name(e["uuid"]) for e in mods["nathan-01"]["patch"].identities()]
    check(n_items == 23 and all(cn) and cat.name(testmods2.uid("nathan-01", "item", "card-07")) == "Card 7 of nathan-01",
          "a second mod with 20 souls: all %d items named" % n_items)
    # (the save page's "kept for a mod that is off")
    whip = identity.parse(testmods2.uid("rusty-01", "item", "whip"))
    bomb = identity.parse(testmods2.uid("rusty-01", "item", "bomb"))
    card = identity.parse(testmods2.uid("nathan-01", "item", "card-07"))
    ohit = b"".join(uuidlib.UUID(str(u)).bytes + bytes([c, 0, 0, 0, 0]) for u, c in ((whip, 2), (bomb, 3), (card, 1)))
    save = os.path.join(tmp, "savedata.dat")
    with open(save, "wb") as f:
        f.write(bytes(saveconvert.STOCK_SIZE) + saveconvert.build_area([(b"OHIT", 1, 1, ohit)]))
    saved = (ml.DATA, ml.HODMODS)
    try:
        ml.DATA, ml.HODMODS = os.path.join(tmp, "data"), ld.m
        r = ml.dormant_content(cfg, newest=save)
        lines = {m["title"]: m["line"] for m in r["mods"]}
        check(lines == {"Rusty 01": "this save keeps 2 items of Rusty 01 while it is off",
                        "Nathan 01": "this save keeps 1 item of Nathan 01 while it is off"} and not r["unowned"] and not r["other"],
              "the list says whose they are: %s" % lines)
        ld.m.apply(cfg, {"rusty-01": {"enabled": True}}, None)
        r = ml.dormant_content(cfg, newest=save)
        check({m["title"]: m["line"] for m in r["mods"]}["Rusty 01"] == "this save keeps 2 items of Rusty 01",
              "on: no 'while it is off'")
    finally:
        ml.DATA, ml.HODMODS = saved


# ================================================================ 5. the page text
def test_page_text(tmp):
    print("-- the page text of a format 2 mod")
    ld = T.Loader(tmp, feats=FEATS)
    ld.put(testmods2.rusty(1), testmods2.nathan(1), on=False)
    cfg = cfg_of(ld)
    items = ("adds weapon Whip 01; subweapons Bomb 01, Ring 01, Shot 01, Flame 01 (OpenHoD: in the shared package, "
             "numbered by the Mod Loader)")
    chars = ("adds the character Rusty 01 (OpenHoD: no character seat and no 4-character limit; at most 4 mod "
             "characters play in one stage)")
    # off
    mods, st = ld.scan()
    r = mods["rusty-01"]
    check(items in r["changes"] and chars in r["changes"] and not any("id 12-15" in c for c in r["changes"]),
          "off: its items and its character, with no seat (%s)" % r["changes"])
    ch, = r["characters"]
    check(ch["name"] == "Rusty 01" and ch["seatless"] and ch["seat"] is None and ch["bench"] is None and ch["no_seat"] is None
          and ch["uuid"] == testmods2.uid("rusty-01", "character", "hero") and ch["short"] == identity.short(ch["uuid"]),
          "off: characters_for_page: %s" % ch)
    check(hodmods.Mods.describe(r["patch"], (r["check"] or {}).get("plan")) == r["changes"], "describe is what the page shows")
    n = mods["nathan-01"]
    check(any(c.startswith("adds weapons Hunter Whip 01, Card Swap 01") and "souls Card 1 of nathan-01" in c and
              "martial Tackle 01" in c for c in n["changes"]), "a mod with 20 souls: kinds in order: %s" % n["changes"][:1])
    # on
    ld.m.apply(cfg, {"rusty-01": {"enabled": True}}, None)
    mods, st = ld.scan()
    r = mods["rusty-01"]
    ch, = r["characters"]
    check(r["status"] == "compatible" and items in r["changes"] and chars in r["changes"] and ch["seatless"] and
          ch["no_seat"] is None, "on: the same text, no refusal")
    # on, but this build can't run it: the reason, and no seat claimed
    ld.m.__class__.stamp = T.FORK
    try:
        mods, st = ld.scan()
    finally:
        ld.m.__class__.stamp = FEATS
    r = mods["rusty-01"]
    ch, = r["characters"]
    check(r["status"] == "incompatible" and "format 2" in r["reason"] and "script-values" in r["reason"] and
          ch["no_seat"] == r["reason"] and ch["seat"] is None and items in r["changes"] and chars in r["changes"],
          "refused: the reason is on its character: %s" % ch["no_seat"])
    # a build that is no OpenHoD at all
    ld.m.__class__.stamp = None
    try:
        mods, st = ld.scan()
    finally:
        ld.m.__class__.stamp = FEATS
    r = mods["rusty-01"]
    ch, = r["characters"]
    check(r["status"] == "incompatible" and "format 2" in r["reason"] and ch["no_seat"] == r["reason"] and
          "the Mod Loader gives each a character id" not in " ".join(r["changes"]),
          "not OpenHoD: refused, reason on the character: %s" % r["reason"])
    # the switch for the tools (TOOLS_READY off, as shipped): refused with its reason
    mod2check.TOOLS_READY = False
    try:
        mods, st = ld.scan()
    finally:
        mod2check.TOOLS_READY = True
    r = mods["rusty-01"]
    ch, = r["characters"]
    check(r["status"] == "incompatible" and r["reason"] and ch["no_seat"] == r["reason"],
          "tools not ready: refused, said once: %s" % r["reason"])
    # an old-form mod is described as before
    old = hodmod.Patch(old_form(3))
    d = hodmods.Mods.describe(old)
    check(not any("shared package" in x or "character" in x for x in d) and hodmods.Mods.characters_for_page(old, None, None, True) == [],
          "an old-form mod: no format 2 text (%s)" % d[:1])


# ================================================================ 6. the page's whole state
def test_page_state(tmp):
    """modloader.state(), what the page asks for, with a mod whose character has a typed command (27 Dec 2026: a missing import
    in mod2check.dlc_needs took the whole page down for it)."""
    print("-- the page's state with a character that has typed commands")
    ld = T.Loader(tmp, feats=FEATS)
    m, files = testmods2.nathan(1)
    m["characters"][0]["commands"] = {"weapon-skill": "tackle"}
    ld.put((m, files), testmods2.rusty(1))
    cfg = cfg_of(ld)
    saved = (ml.DATA, ml.IMPORTS, ml.HODMODS, ml.config)
    try:
        ml.DATA, ml.IMPORTS = os.path.join(tmp, "data"), os.path.join(tmp, "data", "imports")
        ml.HODMODS, ml.config = ld.m, lambda: cfg
        st = ml.state(running=False, sync=False)
    finally:
        ml.DATA, ml.IMPORTS, ml.HODMODS, ml.config = saved
    text = json.dumps(st, default=str)
    check(all(t in text for t in ("nathan-01", "rusty-01")), "both mods are in it")
    got = {x["id"]: x["status"] for x in st.get("hodmods") or [] if isinstance(x, dict)}
    check(got.get("nathan-01") == got.get("rusty-01") == "compatible", "and both can be on: %s" % got)


def main():
    from hodlib import playerhost
    ready, image = mod2check.TOOLS_READY, playerhost.image_status
    mod2check.TOOLS_READY = True   # (the tests look past the switch; test_page_text turns it off for itself)
    T.fake_images()
    try:
        for test in (test_profiles, test_updates, test_room_list, test_dormant, test_page_text, test_page_state):
            with tempfile.TemporaryDirectory(prefix="mods2page_") as tmp:
                test(tmp)
    finally:
        mod2check.TOOLS_READY, playerhost.image_status = ready, image
    assert mod2check.TOOLS_READY is ready
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
