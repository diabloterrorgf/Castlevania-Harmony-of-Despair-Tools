"""Dana's request 6, outside the game: the Lua check (hodlib/luacheck.py, tools/bin/luacheck/hodluac.exe: the behaviour
engine's own Lua) on scripts at Lua's limits and on every built-in mod's scripts, the Mod Loader's Add refusing a mod
whose script won't load, and `hodtools check` / `build-hashes` (hodlib/modcheck.py): the hashes written back into a
file, and, when the older PC build is here, a chest mod with zero hashes made whole again (none of Dana's mods, which
no longer ship, is needed). Nothing is installed and the game is never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_modcheck.py"""
import glob
import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, identity, luacheck, modcheck, modnew  # noqa: E402
from hodlib import gamefiles, gamepaths  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def behaviour_mod(lua_text, mid="luatest"):
    m = {"format": "hodmod", "format_version": 1, "id": mid, "version": 1, "title": mid.title(),
         "uuid": identity.mint(), "needs": ["behaviour"],
         "behaviour": {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                       "families": ["harmonyrecomp"]}}
    return hodmod.build_patch(m, {"files/behaviour/main.lua": lua_text.encode()})


def test_lua():
    print("-- the Lua check (the engine's own Lua 5.4.9)")
    if not luacheck.available():
        check(luacheck.check([("a", b"x(")]) is None, "no hodluac.exe: nothing checked (None)")
        print("   (tools/bin/luacheck/hodluac.exe not built: tools/luacheck/build.cmd; the rest of this part skipped)")
        return
    locals_ = lambda n: "".join("local v%d = %d\n" % (i, i) for i in range(n)).encode()
    cases = [("ok", b"local a = 1\nfunction on_tick(p) return a end\n", None),
             ("l200", locals_(200), None),
             ("l201", locals_(201), "l201:201: too many local variables (limit is 200)"),
             ("syntax", b"local x = = 1\n", "syntax:1:"),
             ("close", b"do local x <close> = nil end\n", "close:1: to-be-closed variables are not supported"),
             ("const", b"local x <const> = 1\n", None),
             ("nest60", b"local t = " + b"{" * 60 + b"}" * 60, None),
             ("nest70", b"local t = " + b"{" * 70 + b"}" * 70, "nest70: C stack overflow"),
             ("goto", b"goto nowhere\n", "goto:2: no visible label 'nowhere'"),
             ("bigstr", b"local s = '" + b"a" * (64 * 1024 + 1) + b"'\n", "bigstr:")]
    for sid, text, want in cases:
        got = luacheck.check([(sid, text)])
        check(got == [] if want is None else (len(got) == 1 and got[0].startswith(want)),
              "%s: %s (%s)" % (sid, "loads" if want is None else "refused", got))
    got = luacheck.check([(sid, text) for sid, text, _ in cases])
    check(len(got) == sum(w is not None for _, _, w in cases) and all(":" in m for m in got),
          "several scripts at once: one message for each that fails, named")
    n = 0
    for path in sorted(glob.glob(os.path.join(TOOLS, "modloader", "mods", "*.hodmod"))):
        p = hodmod.Patch(path)
        sc = luacheck.lua_scripts(p)
        n += len(sc)
        check(luacheck.check(sc) == [], "built-in %s: its %d Lua script(s) load" % (p.id, len(sc)))
    check(n >= 1, "%d built-in scripts checked" % n)
    nathan = os.path.join(TOOLS, "modloader", "mods", "nathan.hodmod")   # (Dana's mods no longer ship: 2026-12-02)
    dss = dict(luacheck.lua_scripts(hodmod.Patch(nathan))).get("dss") if os.path.isfile(nathan) else None
    if dss is not None:
        top = b"local extra_%d = 0\n"
        k = next((k for k in range(1, 260) if luacheck.check([("dss", b"".join(top % i for i in range(k)) + dss)])), None)
        check(k is not None and "too many local variables" in luacheck.check(
            [("dss", b"".join(top % i for i in range(k)) + dss)])[0],
            "Nathan's dss.lua: %s more top-level local(s) and it no longer loads (Lua's 200-local limit)" % k)
    print("-- Add refuses a mod whose script won't load")
    tmp = tempfile.mkdtemp()
    store = {}
    M = hodmods.Mods(os.path.join(tmp, "b"), os.path.join(tmp, "d"), lambda n, x: store.get(n, x),
                     lambda n, v: store.__setitem__(n, v), lambda c: None, None, lambda c: [])
    os.makedirs(os.path.join(tmp, "b"))
    try:
        M.add(behaviour_mod(locals_(201).decode(), "toomany"))
        check(False, "201 locals: Add refused")
    except hodmod.PatchError as e:
        check("won't load" in str(e) and "main:201: too many local variables" in str(e), "201 locals: Add refused (%s)" % e)
    r = M.add(behaviour_mod("local a = 1\n", "fine"))
    check(r["id"] == "fine" and os.path.isfile(os.path.join(tmp, "d", "hodmods", "fine.hodmod")), "a script that loads: added")


def test_sounds():
    print("-- finished sound banks a mod carries")
    from hodlib import cotm_enemy_audio as cea, hostparts, xact
    names = ["VX_A_HIT", "VX_SOM_CHAT_01", "VX_SOM_ATK1", "SE_MENU"]
    old = cea.soundbank("VX_A", names, [7, 24, 24, 17])
    new, got = hostparts.near_bank(old)
    sb = xact.read_soundbank(new, check_crc=False)
    check(got == ["VX_A_HIT", "VX_SOM_ATK1"] and [c.name for c in sb.cues] == names and
          [(sb.sounds[c.sound].flags, sb.sounds[c.sound].volume) for c in sb.cues] == [(2, 140), (0, 110), (2, 140), (0, 110)],
          "near_bank: the stage sounds get the distance; a chat line and a menu sound don't")
    check(hostparts.near_bank(new) == (new, []) and hostparts.near_bank(b"junk") == (b"junk", []), "near_bank: once; no bank at all: as it is")
    said = modcheck.sound_notes({"files/a/VX_A.xsb": old, "files/a/VX_B.xsb": new, "files/a.lua": b""})
    check(len(said) == 1 and "VX_A.xsb: 2 sound(s)" in said[0] and "hod.sound_everywhere" in said[0], "check tells the author: %r" % said)
    # a format 1 mod's own file in place of a game bank: its stage sounds get it too, and its sha256 is still the one of its file
    with tempfile.TemporaryDirectory() as gd:
        target, stock = "data/sound/VX_A.xsb", cea.soundbank("VX_A", names, [7, 24, 24, 17], 90)
        for p in (os.path.join(gd, target), os.path.join(gd, "data", target)):   # (the data folder, or the one above it)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(stock)
        sha = lambda x: hashlib.sha256(x).hexdigest()   # noqa: E731
        m = {"format": "hodmod", "format_version": 1, "id": "newvoice", "version": 1, "title": "New voice", "uuid": identity.mint(),
             "needs": ["file-overlay"], "overlays": [{"id": "v", "target": target, "file": "files/VX_A.xsb",
                                                      "expect_sha256": sha(stock), "sha256": sha(old)}]}
        patch, notes, rec = hodmod.Patch(hodmod.build_patch(m, {"files/VX_A.xsb": old})), [], {}
        out, _ = hodmod._overlays(patch, {}, gd, hodmod.Stack(gd), None, notes, record=rec)
        check(out == {target.lower(): new} and not notes and rec[("overlay", "v")]["sha256"] == sha(old),
              "an overlay's own bank: with the distance, as tested, its sha256 its file's (%r)" % notes)


def test_with_hashes():
    print("-- build-hashes writes the hashes back (no game needed)")
    z = "0" * 64
    m = {"format": "hodmod", "format_version": 1, "id": "hashme", "version": 1, "title": "Hash me",
         "uuid": identity.mint(), "needs": ["file-overlay", "table-edit"],
         "overlays": [{"id": "chest", "target": "data/stage/stage00_01_set.dat", "expect_sha256": z, "sha256": z,
                       "build": {"kind": "chest-items", "params": {"style": 5, "remove": [[3, 133]]}}},
                      {"id": "chest2", "target": "data/stage/stage00_01_set.dat", "expect_sha256": z, "sha256": z,
                       "build": {"kind": "chest-items", "params": {"style": 4, "add": [[3, 1, 5]]}}}]}
    data = hodmod.build_patch(m, {"files/readme.txt": b"kept"})
    rec = {("overlay", "chest"): {"expect_sha256": "a" * 64, "sha256": "b" * 64},
           ("overlay", "chest2"): {"expect_sha256": "b" * 64, "sha256": "c" * 64}}
    new, n = modcheck.with_hashes(data, rec)
    got = json.loads(zipfile.ZipFile(io.BytesIO(new)).read("hodmod.json"))
    check(n == 4 and [(o["expect_sha256"], o["sha256"]) for o in got["overlays"]] ==
          [("a" * 64, "b" * 64), ("b" * 64, "c" * 64)], "both overlays get their expect_sha256 and sha256 (%d)" % n)
    check(zipfile.ZipFile(io.BytesIO(new)).read("files/readme.txt") == b"kept" and
          {k: v for k, v in got.items() if k != "overlays"} == {k: v for k, v in m.items() if k != "overlays"},
          "every other file and key kept")
    hodmod.Patch(new)
    check(modcheck.with_hashes(new, rec)[1] == 0, "again: nothing to change")


def test_game():
    exe = gamefiles.TEST_EXE
    if not os.path.isfile(exe):
        print("-- (the older PC build is not here: the check / build-hashes run on it is skipped)")
        return
    print("-- check and build-hashes on the dev game: a chest mod with zero hashes (Dana's 20 overlays)")
    tmp = tempfile.mkdtemp()
    z = "0" * 64
    target = "data/stage/stage00_01_set.dat"
    m = {"format": "hodmod", "format_version": 1, "id": "zerohash", "version": 1, "title": "Zero hashes",
         "uuid": identity.mint(), "needs": ["file-overlay", "table-edit"],
         "overlays": [{"id": "a", "target": target, "expect_sha256": z, "sha256": z,
                       "build": {"kind": "chest-items", "params": {"style": 4, "add": [[3, 1, 5]]}}},
                      {"id": "b", "target": target, "expect_sha256": z, "sha256": z,
                       "build": {"kind": "chest-items", "params": {"style": 4, "add": [[3, 2, 5]]}}}]}
    bad = os.path.join(tmp, "zerohash.hodmod")
    open(bad, "wb").write(hodmod.build_patch(m, {}))
    r = modcheck.run(bad, None, tmp, exe)
    diff, missing = modcheck.differences(r)
    check(r["result"]["status"] == "potential" and len(diff) == 4 and not missing,
          "zero hashes: potential, 4 hashes differ (%s)" % r["result"].get("reason"))
    out = os.path.join(tmp, "fixed.hodmod")
    rc = modcheck.main(["build-hashes", bad, "--out", out, "--game", exe, "--loader-data", tmp])
    r = modcheck.run(out, None, tmp, exe)
    diff, missing = modcheck.differences(r)
    fixed = json.loads(zipfile.ZipFile(out).read("hodmod.json"))["overlays"]
    check(rc == 0 and r["result"]["status"] == "compatible" and not diff and
          fixed[1]["expect_sha256"] == fixed[0]["sha256"] != fixed[0]["expect_sha256"],
          "build-hashes: compatible, every hash matches, the second overlay starts from the first's result (exit %d)" % rc)
    check(modcheck.main(["check", out, "--game", exe, "--loader-data", tmp]) == 0, "check on it: exit 0")


def test_loader_says():
    """hodtools check gives the Mod Loader's own refusals: every mod here passes hodmod.check and is refused by the scan."""
    print("-- check refuses what the Mod Loader refuses")
    exe = gamefiles.TEST_EXE
    if not os.path.isfile(exe):
        print("-- (the older PC build is not here: skipped)")
        return
    tmp = tempfile.mkdtemp()
    base = {"format": "hodmod", "format_version": 1, "version": 1}
    lua = {"needs": ["behaviour"], "behaviour": {"api": 1, "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                                                 "families": ["harmonyrecomp"]}}
    builds = [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "tested": False}]
    for mid, more, word in (
            ("plain", lua, None),
            ("wantsfeature", dict(lua, needs_features=["enemy-grab" if gamefiles.OLD_BUILD else "no-such-part"]),
             "enemy-grab" if gamefiles.OLD_BUILD else "no-such-part"),
            ("wantscode", {"needs": ["pad-message-box"], "features": [{"id": "pad-message-box", "families": ["harmonyrecomp"]}]},
             "only the mods that" if gamefiles.OLD_BUILD else "pad-message-box")):
        path = os.path.join(tmp, mid + ".hodmod")
        open(path, "wb").write(hodmod.build_patch(dict(base, id=mid, title=mid, uuid=identity.mint(), builds=builds, **more),
                                                  {"files/behaviour/main.lua": b"local a = 1\n"}))
        game, gd, pk = modcheck._game(tmp, exe)
        own = hodmod.check(hodmod.Patch(path), game, gd, None, None, pk)["status"]
        r = modcheck.run(path, None, tmp, exe)["result"]
        # (the pad's message box is a part of the HoD proxy: on OpenHoD the mod itself is told so)
        check(own == ("compatible" if gamefiles.OLD_BUILD or mid != "wantscode" else "incompatible") and (r["status"] == "incompatible" and word in r["reason"] if word else r["status"] == "compatible"),
              "%s: by itself %s, the Mod Loader: %s: %s" % (mid, own, r["status"], r["reason"]))
    # (a file with a shipped mod's id that the Mod Loader would not add)
    ship = os.path.join(TOOLS, "modloader", "mods", "practice-mode.hodmod")
    if os.path.isfile(ship):
        z = zipfile.ZipFile(ship)
        files = {n: z.read(n) for n in z.namelist() if n != "hodmod.json"}
        man = json.loads(z.read("hodmod.json"))
        for what, more, word in (("another uuid", {"uuid": identity.mint(), "version": 99}, "uuid"),
                                 ("the same version, edited", {"summary": "Mine"}, "must have a higher version")):
            path = os.path.join(tmp, "p.hodmod")
            open(path, "wb").write(hodmod.build_patch(dict(man, **more), files))
            r = modcheck.run(path, None, tmp, exe)["result"]
            check(r["status"] == "incompatible" and word in r["reason"], "practice-mode with %s: %s" % (what, r["reason"]))
        r = modcheck.run(ship, None, tmp, exe)["result"]
        check(r["status"] == "compatible", "practice-mode as shipped: %s: %s" % (r["status"], r["reason"]))
    keep, hodmods.Mods.scan = hodmods.Mods.scan, lambda self, cfg: 1 / 0
    try:
        r = modcheck.run(os.path.join(tmp, "plain.hodmod"), None, tmp, exe)["result"]
        check(r["status"] == "incompatible" and "ZeroDivisionError" in r["reason"], "a scan that breaks is told, not raised: %s" % r["reason"])
    finally:
        hodmods.Mods.scan = keep
    check(modcheck._worst("needs-clone-building") < modcheck._worst("incompatible") < modcheck._worst("something new"), "every status has its place")
    fork = next((f for f in (os.path.join(REPO, "recomps", "hodfork", g, "harmonyrecomp.exe") for g in (
        "game_lpace", "game_train5", "game")) if os.path.isfile(f)), None)
    roots = gamepaths.default_content_roots   # (the test game's official DLC, never what this PC's user has in Documents)
    gamepaths.default_content_roots = lambda exe=None: [gamefiles.USER]
    if fork:   # (a mod that names another mod's item)
        item, owner = identity.mint(), identity.mint()
        two = {"format": "hodmod", "format_version": 2, "version": 1}
        a, b = os.path.join(tmp, "giver.hodmod"), os.path.join(tmp, "taker.hodmod")
        open(a, "wb").write(hodmod.build_patch(dict(two, id="giver", title="Giver", uuid=owner, items=[
            {"id": "axe", "uuid": item, "kind": "subweapon", "copy_of": "game:subweapon/axe", "name": "Axe"}]), {}))
        open(b, "wb").write(hodmod.build_patch(dict(two, id="taker", title="Taker", uuid=identity.mint(), characters=[
            {"id": "hero", "uuid": identity.mint(), "name": "Hero", "host": "simon", "hud_icon": "files/head.png", "skill_list": [item]}]),
            {"files/head.png": modnew._png(32, 32)}))
        r = modcheck.run(b, None, tmp, fork)["result"]
        check(r["status"] == "incompatible" and "--with" in r["reason"], "another mod's item, without that mod: %s" % r["reason"])
        r = modcheck.run(b, None, tmp, fork, [a])["result"]
        check(r["status"] == "compatible", "and with it: %s: %s" % (r["status"], r["reason"]))
        os.makedirs(os.path.join(tmp, "hodmods"))
        old = os.path.join(tmp, "hodmods", "old.hodmod")   # (the Mod Loader has an older mod this one takes the place of)
        gone, axe = identity.mint(), {"id": "axe", "uuid": item, "kind": "subweapon", "copy_of": "game:subweapon/axe", "name": "Axe"}
        open(old, "wb").write(hodmod.build_patch(dict(two, id="old", title="Old", uuid=gone, items=[axe]), {}))
        open(a, "wb").write(hodmod.build_patch(dict(two, id="giver", title="Giver", uuid=owner, items=[axe], summary=gone, _was=gone), {}))
        r = modcheck.run(a, None, tmp, fork)["result"]
        check(r["status"] == "compatible", "an older mod with the same item stays off: %s: %s" % (r["status"], r["reason"]))
        r = modcheck.run(b, None, tmp, fork)["result"]
        check(r["status"] == "compatible", "a mod it needs is found among the added ones: %s: %s" % (r["status"], r["reason"]))
    gamepaths.default_content_roots = roots
    check(modcheck.main(["check", os.path.join(tmp, "plain.hodmod"), "--game", exe, "--with", os.path.join(tmp, "nope.hodmod")]) == 1,
          "a --with file that isn't there is told")
    left = [d for d in os.listdir(tempfile.gettempdir()) if d.startswith("hodcheck")]
    check(not left, "the check's own folder is deleted again (%s)" % left)
    o = {"id": "p", "label": "P", "choices": [{"value": "a", "label": "A"}], "default": "a"}
    for what, more in (("options", {"needs": ["text-keys"], "text_keys": {"a": "b"}, "options": [o, o]}),
                       ("overlays", {"needs": ["file-overlay", "table-edit"], "overlays": [
                           {"id": "p", "target": "data/stage/stage00_01_set.dat", "expect_sha256": "0" * 64, "sha256": "0" * 64,
                            "build": {"kind": "chest-items", "params": {"style": 4, "add": [[3, 1, 5]]}}}] * 2})):
        try:
            hodmod.build_patch(dict(base, id="twice", title="Twice", uuid=identity.mint(), **more), {})
            check(False, "two %s with one id are refused" % what)
        except hodmod.PatchError as e:
            check("two %s have this id" % what in str(e), "two %s with one id are refused (%s)" % (what, e))


def test_missing_state():
    """B-charmods-missing-state-freezes: pack and check name the character and his states, whatever game is chosen."""
    print("-- pack and check refuse a state the character doesn't have")
    from hodlib import modnew, modpack
    tmp = tempfile.mkdtemp()
    where = os.path.join(tmp, "hero")
    check(modnew.main(["character", "state-test", "--out", where]) == 0, "a new character mod")
    manifest, files = modpack.collect(where)
    lua = next(n for n in files if n.endswith("main.lua"))
    rule, said = {"kind": 5, "state": 29}, "Soma has no state 29. Own states: 1-28, 30-39, 53."
    for what, host, more, text, bad in (("Simon, who has 29", "simon", {"hurt": [rule]}, "", False),
                                        ("Soma, a rule in hodmod.json", "soma", {"hurt": [rule]}, "", True),
                                        ("Soma, a rule in his script", "soma", {}, "\nhod.hurt_rule{kind = 5, state = 29}\n", True)):
        m = json.loads(json.dumps(manifest))
        m["characters"][0].update(host=host, **more)
        got = dict(files, **{lua: files[lua] + text.encode()})
        with open(os.path.join(where, "hodmod.json"), "w", encoding="utf-8") as f:
            json.dump(m, f)
        with open(os.path.join(where, *lua.split("/")), "wb") as f:
            f.write(got[lua])
        try:
            modpack.pack(where)
            why = ""
        except (ValueError, hodmod.PatchError) as e:
            why = str(e)
        check(said in why if bad else not why, "pack: %s (%s)" % (what, why))
        path = os.path.join(tmp, "x.hodmod")
        with open(path, "wb") as f:
            f.write(modpack.make_zip(m, got))
        try:   # (no game chosen: the mod's own fault is still told)
            why = modcheck.run(path, None, tmp, os.path.join(tmp, "none.exe"))["result"]["reason"]
        except hodmod.PatchError as e:
            why = str(e)
        check((said in why) == bad, "check: %s (%s)" % (what, why))


def test_motions():
    """A character's motions that name an animation its body lacks (T-tools-check-motion-anims)."""
    print("-- motions whose animation the body lacks")
    from hodlib import modpack, sharedpack, testmods2
    from hodlib.test_sotn_sprites import frame_head, make_opd

    def opd(count):   # (a sprite with one empty frame and this many animations of no step)
        return make_opd(["P_TEST0"], [frame_head()], [bytes(39)] * count)

    class Files:   # (the game's own files: its host body has 5 animations)
        def original(self, path):
            return opd(5) if path.endswith(".opd") else b"page"

    def said(motions, own=3, **char):
        m, files = testmods2.rusty(1)
        hero = m["characters"][0]
        hero["motions"] = "files/moves.json"
        hero.update(char)
        files["files/moves.json"] = json.dumps(motions).encode()
        files["files/art/hero/p_hero.opd"] = opd(own)
        files.update({"files/art/hero/P_TEST0.CSR": b"page", "files/art/hero/C_TEST.COL": b"colors"})
        if hero.get("body") is None:
            del hero["body"]
        p = hodmod.Patch(modpack.make_zip(m, files))
        return modcheck.missing_anims(p, Files())
    got = said({"fits": {"anim": 2}, "slide": {"anim": 3}, "stand": {"action": 1, "anim": 200}})
    check(len(got) == 2 and got[0].startswith("slide of character hero (files/moves.json) plays animation 3") and
          got[0].endswith("0-2") and "stand" in got[1] and "200" in got[1], "its own body has 3: 3 and 200 are named (%s)" % got)
    check(said({"fits": {"anim": 2}}) == [], "nothing said when every animation is there")
    got = said({"fits": {"anim": 4}, "slide": {"anim": 5}}, body=None)
    check(len(got) == 1 and "animation 5" in got[0] and got[0].endswith("0-4"), "without a body the host's counts (%s)" % got)

    made, run = [], sharedpack._recipes
    art = {"id": "look", "kind": "rom-sprite", "params": {}}

    def recipe(_want, _read, only):   # (what an art recipe makes: a sprite of 2 animations)
        made.extend(only)
        return {"look": {"look/p_look.opd": opd(2), "look/P_TEST0.CSR": b"", "look/C_TEST.COL": b""}}
    m, files = testmods2.rusty(1)
    m["characters"][0].update(motions="files/moves.json", body={"art": "look"})
    m["art"] = [art]
    files = {n: b for n, b in files.items() if not n.startswith("files/art/hero/")}
    files["files/moves.json"] = b'{"slide": {"anim": 2}}'
    p = hodmod.Patch(modpack.make_zip(m, files))
    try:
        sharedpack._recipes = recipe
        got = modcheck.missing_anims(p, Files())
        check(made == ["look"] and len(got) == 1 and "animation 2" in got[0] and got[0].endswith("0-1"), "a body from an art recipe (%s)" % got)
        sharedpack._recipes = lambda *_a: 1 / 0
        check(modcheck.missing_anims(p, Files()) == [], "a body that can't be made says nothing here")
    finally:
        sharedpack._recipes = run

    exe = gamefiles.TEST_EXE
    if not os.path.isfile(exe):
        print("-- (the test game is not here: the example held_spin is skipped)")
        return
    root = os.path.join(REPO, "examples", "script_features", "held_spin")
    sys.path.insert(0, os.path.join(REPO, "examples", "wasm"))
    import pack_hodmod
    tmp = tempfile.mkdtemp()
    f = pack_hodmod.pack(root)[1]
    good, bad = hodmod.Patch(f), hodmod.Patch(f)
    bad.files = dict(bad.files, **{"files/behaviour/motions.json": b'{"whip_spin": {"action": 191, "anim": 28, "loop": true}, '
                                                                   b'"whip_spin_crouch": {"action": 192, "anim": 17}}'})
    _exe, gd, pk = modcheck._game(tmp, exe)
    stack = hodmod.Stack(gd, None, pk)
    got = modcheck.missing_anims(bad, stack)
    check(modcheck.missing_anims(good, stack) == [] and len(got) == 1 and "whip_spin" in got[0],
          "held_spin on Simon's own body: fine, and its old number 28 is named (%s)" % got)
    m = json.loads(zipfile.ZipFile(io.BytesIO(f)).read("hodmod.json"))
    f = os.path.join(tmp, "bad-spin.hodmod")
    with open(f, "wb") as h:
        h.write(modpack.make_zip(m, bad.files))
    said = io.StringIO()
    modcheck._report(modcheck.run(f, None, tmp, exe), said)
    check("motions: whip_spin of character spinner" in said.getvalue(), "hodtools check prints it (%s)" % said.getvalue()[:300])


def main():
    test_lua()
    test_sounds()
    test_motions()
    test_loader_says()
    test_missing_state()
    test_with_hashes()
    test_game()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
