"""The tools' mods that are part of OpenHoD (docs/research/BUILT_IN_MODS_DESIGN.md, hodlib/builtinmods.py): in no list, Enhanced
Level Editor Features on by itself when an installed level, a save or another mod uses it, the other two never; what old levels,
lists, profiles and hosts say about them; another game than OpenHoD as before. On the made-up game of test_mod2check; nothing is
installed in a real game and the game is never started.
  .venv/Scripts/python.exe -I tools/modloader/test_built_in_mods.py"""
import json
import os
import shutil
import sys
import tempfile
import types
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "hodlib"), os.path.join(TOOLS, "editor"), HERE]
import test_mod2check as t  # noqa: E402
from hodlib import builtinmods as B, enemyproxy, hodmod, levelrefs, mod2check, modmatch, saveconvert  # noqa: E402
from modloader import modlist, modloader as ml, modrules, profiles  # noqa: E402

FAILS = []
IDS = set(B.IDS)
ALL = ["heap-grow", "kinds", "behaviour", "file-table-any", "survival-chapters"]


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class All(frozenset):
    def __contains__(self, x):
        return True


def stamp(exe, features=ALL, api=5):
    for n in ("openhod.json", "hodfork.json"):
        p = os.path.join(os.path.dirname(exe), n)
        if os.path.exists(p):
            os.remove(p)
    if features is not None:
        with open(os.path.join(os.path.dirname(exe), "openhod.json"), "w") as f:
            json.dump({"mod_host_api": api, "features": features}, f)


def builds():
    print("-- which builds have them")
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        open(exe, "wb").close()
        stamp(exe, None)
        check(B.built_in(exe) == frozenset() and B.built_in("") == frozenset(), "another game: none")
        stamp(exe, ALL, api=1)
        check(B.built_in(exe) == frozenset(), "an OpenHoD build without its own mod host: none")
        stamp(exe, [])
        check(B.built_in(exe) == {B.PAD}, "a build that runs no kinds and whose heaps don't grow: the message boxes only")
        stamp(exe, ["kinds", "behaviour"])
        check(B.built_in(exe) == {B.PAD, B.LEVELS}, "without heap-grow the memory mod stays a mod (its sizes are taken there)")
        check(enemyproxy.fork_heap_lines(exe, None, (64, 48)) == {"sound_heap_mib": 64, "object_heap_mib": 48}, "... its sizes count")
        stamp(exe, [x for x in ALL if x != "survival-chapters"])
        check(B.built_in(exe) == {B.PAD, B.LEVELS, B.HEAP}, "a build whose Survival has no choice of the chapter: the Survival arena stays a mod")
        stamp(exe)
        check(B.built_in(exe) == set(B.IDS.values()), "a build of today: all four")
        check(enemyproxy.fork_heap_lines(exe, None, (64, 48)) == {}, "... and no chosen size is written for it")
        check(all(B.is_built_in(exe, n) or B.is_built_in(exe, None, n) for n in B.names(exe)) and len(B.names(exe)) == 12 and B.names("") == [],
              "the names a list without Python goes by: four mods and the two that went into one, by id and uuid")
        check(B.is_built_in(exe, "time-limit") and B.is_built_in(exe, "x", "1970ea17-e4ed-4613-9a06-ca0bbf80bea5") and
              not B.is_built_in(exe, "voice-language") and not B.is_built_in(exe, "collision-shapes", str(uuid.uuid4())),
              "the old folded ids and uuids count, another mod does not, nor one with its id and another uuid")


def uses():
    print("-- what uses the levels' extras")
    for need in ("collision-shapes", "hidden-warp", "time-limit", "music-zones"):
        check(B.level_uses(json.dumps({"needs_hodmods": [need]})), "a level that needs %s" % need)
    check(B.level_uses(json.dumps({"collision_shapes": [{"room": 1, "code": 17, "mod": B.LEVELS.upper(), "shape": "half-left"}]})),
          "a shape table with its uuid")
    check(all(B.level_uses(json.dumps({"item_slots": {u: {"kind": "consumable", "index": 64}}})) for u in B.BOOTS), "a level with a boot")
    check(not B.level_uses(json.dumps({"needs_hodmods": ["sound-heap"], "title": "collision-shapes"})) and
          not B.level_uses("{") and not B.level_uses('{"needs_hodmods": 5}'), "a level without them, a damaged one: no")


class Game:
    """A made-up OpenHoD game and its Mod Loader with the tools' three mods."""

    def __init__(self, tmp, features=ALL):
        self.exe = os.path.join(tmp, "exe", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(self.exe))
        open(self.exe, "wb").close()
        stamp(self.exe, features)
        self.ld = t.Loader(tmp, feats=All() if features is not None else None, exe=self.exe)
        self.ld.root = os.path.join(tmp, "content") if not os.path.isdir(self.ld.root) else self.ld.root
        for i in IDS:
            shutil.copyfile(os.path.join(HERE, "mods", i + ".hodmod"), os.path.join(self.ld.dir, i + ".hodmod"))
        self.saves = []
        self.ld.m._saves = lambda cfg: self.saves
        self.cfg = {"exe": self.exe, "content_root": self.ld.root}
        self.store = self.ld.store["hodmods.json"]

    def scan(self):
        mods, stack = self.ld.scan()
        return mods, stack

    def on(self):
        return {i for i, m in self.scan()[0].items() if m["enabled"]}

    def level(self, name, note, info):
        d = os.path.join(self.ld.root, name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, note), "w", encoding="utf-8") as f:
            json.dump(info, f)
        return d


def loader():
    print("-- the Mod Loader's list and starts")
    tmp = tempfile.mkdtemp(prefix="builtin_")
    try:
        g = Game(tmp)
        for i in IDS:   # (as an old hodmods.json has them)
            g.store[i] = {"enabled": True, "options": {"size": "64"} if i == "sound-heap" else {}, "order": 3}
        before = json.dumps(g.store, sort_keys=True)
        mods, stack = g.scan()
        check(IDS <= set(mods) and all(mods[i]["built_in"] for i in IDS), "the scan knows them as part of the game")
        check(g.on() == set(), "nothing uses them: none goes into a start, though all were on before")
        check(not stack.slots.at and not stack.data and not g.ld.m.shared_wants(list(mods.values()), True, dlc_root=g.ld.root),
              "... no item number, no file, no package: the stock game")
        check(not {m["id"] for m in g.ld.m.public(list(mods.values()))} & IDS, "the page's list has none of them")

        d = g.level("HoDMod_40", "mod.json", {"title": "Old", "needs_hodmods": ["time-limit"]})
        mods, stack = g.scan()
        elef = mods["collision-shapes"]
        check(g.on() == {"collision-shapes"} and elef["status"] == "compatible" and bool(elef["check"]["plan"]),
              "an old level: the levels' extras are on by themselves (%s)" % elef["reason"])
        check(set(B.BOOTS) <= set(stack.slots.at), "... with the boots, by their uuids")
        check(not ml.chapter_needs([{"kind": "mod", "mod": {"needs_hodmods": ["time-limit", "hidden-warp"]}, "title": "Old", "name": "x"}],
                                   {"kinds": "x"}, {"collision-shapes"}, {"collision-shapes": "x"}, {"collision-shapes"})[0],
              "... and the start's own check finds its need met")
        check(json.dumps(g.store, sort_keys=True) == before, "the stored choices are not changed (another game may ask them)")
        shutil.rmtree(d)
        check(g.on() == set(), "the level is gone: off again")

        d = g.level("HoDEditor_31", "editor_project.json", {"item_slots": {B.BOOTS[0]: {"kind": "consumable", "index": 4999}}})
        check(g.on() == {"collision-shapes"}, "the level editor's Play copy with Jump Boots")
        os.rename(d, d + ".old")
        check(g.on() == set(), "a folder an install put aside doesn't count")
        d = g.level("HoDMod_41", "mod.json", {"title": "Script"})
        with open(os.path.join(d, "script.lua"), "w") as f:
            f.write('hod.item("%s")' % B.BOOTS[1])
        check(g.on() == {"collision-shapes"}, "a level script that names a boot by uuid")
        shutil.rmtree(d)

        folder = os.path.join(tmp, "save")
        os.makedirs(folder)
        g.saves.append(("p", folder))
        stock = bytes(saveconvert.STOCK_SIZE)
        def save(b):
            with open(os.path.join(folder, "savedata.dat"), "wb") as f:
                f.write(b)
        save(saveconvert.with_items(stock, [B.BOOTS[1]]))
        check(g.on() == {"collision-shapes"}, "a save that holds Speed Boots")
        save(saveconvert.with_items(stock, [str(uuid.uuid4())]))
        check(g.on() == set(), "a save with another mod's item")
        save(stock)
        check(g.on() == set(), "a save of the stock game")

        g.ld.put(({"format": "hodmod", "format_version": 2, "id": "other", "uuid": str(uuid.uuid4()), "version": 1, "title": "Other",
                   "summary": "x", "author": "t", "depends": [{"uuid": B.LEVELS, "name": "x"}],
                   "items": [{"id": "a", "uuid": str(uuid.uuid4()), "kind": "consumable", "blank": True, "name": "A", "description": "x"}]}, {}))
        mods, _ = g.scan()
        check({"other", "collision-shapes"} == g.on() and mods["other"]["requires"] == [],
              "another mod that depends on them: on with it, and the page asks for nothing (%s)" % mods["other"]["reason"])
        g.store["other"]["enabled"] = False
        check(g.on() == set(), "... off with it")

        g.ld.put(({"format": "hodmod", "format_version": 2, "id": "other", "uuid": str(uuid.uuid4()), "version": 1, "title": "Other",
                   "summary": "x", "author": "t", "scripts": [{"id": "a", "lua": "files/a.lua"}]},
                  {"files/a.lua": b'local b = hod.item("' + B.BOOTS[0].encode() + b'")'}))
        check("collision-shapes" in g.on(), "a mod whose script names a boot")
        g.store["other"]["enabled"] = False

        import server
        real = (server.mod_loader, server.library.PATHS)
        try:
            server.mod_loader = lambda: type("ML", (), {"HODMODS": g.ld.m, "config": staticmethod(lambda: g.cfg), "cant_run": staticmethod(ml.cant_run),
                                                        "chapter_needs": staticmethod(ml.chapter_needs)})
            server.library.PATHS = dict(server.library.PATHS or {}, exe=g.exe)
            why = server.game_mod_need_problem({}, ["collision-shapes", "music-zones", "sound-heap"])
            check(g.on() == set() and why == "", "the editor's Play starts the first level with boots or shapes (%s)" % why)
            why = server.game_mod_need_problem({}, ["voice-language"])
            check("turn it on" in why or "does not have" in why, "... and still asks for another mod (%s)" % why[:80])
        finally:
            server.mod_loader, server.library.PATHS = real

        new = g.ld.m.planned(g.cfg, {"collision-shapes": {"enabled": False}, "sound-heap": {"options": {"size": "32"}}, "other": {"enabled": True}}, None)
        check(new["collision-shapes"]["enabled"] is True and new["sound-heap"]["options"] == {"size": "64"} and new["other"]["enabled"],
              "a change of one from an old page or kit is passed over, the rest is taken")
        g.ld.m.game = lambda: g.cfg
        try:
            with open(os.path.join(HERE, "mods", "sound-heap.hodmod"), "rb") as f:
                g.ld.m.add(f.read())
            check(False, "adding one is refused")
        except hodmod.PatchError as e:
            check("part of OpenHoD" in str(e), "adding one says it is part of OpenHoD (%s)" % e)

        try:
            with open(os.path.join(HERE, "mods", "survival-arena.hodmod"), "rb") as f:
                g.ld.m.add(f.read())
            check(False, "adding the Survival arena is refused")
        except hodmod.PatchError as e:
            check("in Survival" in str(e), "adding the Survival arena says where the chapter is chosen (%s)" % e)

        print("-- online, lists and profiles")
        g.level("HoDMod_40", "mod.json", {"title": "Old", "needs_hodmods": ["collision-shapes"]})
        act = g.ld.m.active(g.ld.m.list(g.cfg))
        check([m["id"] for m in act] == ["collision-shapes"] and modrules.mod_rows(act) == [], "no player has to match them")
        host = modmatch.fork_text([{"uuid": B.LEVELS, "fp": "0123456789abcdef", "title": "Enhanced Level Editor Features", "version": 13,
                                    "options": {}, "id": "collision-shapes", "why": []}])
        r = modrules.plan(host, g.ld.m.list(g.cfg))
        check(not any(r[k] for k in ("changes", "on", "off", "set", "cant")), "a host's list that names it asks nothing (%s)" % r)

        theirs = [{"id": "collision-shapes", "uuid": B.LEVELS, "title": "Enhanced Level Editor Features", "sha256": "a" * 64, "options": {}},
                  {"id": "other", "uuid": str(uuid.uuid4()), "title": "Other", "sha256": "b" * 64, "options": {}}]
        lst = {"game_mods": theirs, "chapters": [], "code_ok": True, "levels_in_hashes": True, "set_code": modlist.set_code([], theirs)}
        got, gone = ml._without_built_in(g.cfg, lst)
        check(gone == ["Enhanced Level Editor Features"] and [x["id"] for x in got["game_mods"]] == ["other"] and
              got["set_code"] == modlist.set_code([], theirs[1:]) and len(lst["game_mods"]) == 2, "an old mod list: read without it, its set code too")
        import phone_content
        import zipfile
        path, asked = os.path.join(tmp, "host.hodlist"), []
        theirs[1]["file"] = "files/b.hodmod"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("files/b.hodmod", b"x")

        class ML:
            _without_built_in = staticmethod(ml._without_built_in)

            @staticmethod
            def check_list(p):
                rows = ml._without_built_in(g.cfg, lst)[0]["game_mods"]
                return {"game_mods": [dict(x, status="in-file") for x in rows], "chapters": []}

            @staticmethod
            def listed_mod(p, one):
                asked.append(one["id"])
                raise ValueError("enough")
        room = object.__new__(phone_content.Content)
        room.ml, room.cfg = ML, g.cfg
        read, modlist.read = modlist.read, lambda p: (lst, [])
        try:
            room.add_host(path, tmp, lambda *a: None)
        except Exception:  # noqa: BLE001  (nothing went in: only what was asked for counts)
            pass
        finally:
            modlist.read = read
        check(asked == ["other"], "a phone joining an older host takes the mod it lacks, not the one that is part of the game (%s)" % asked)
        kept = {"profiles.json": {"format": "hodprofile", "format_version": 1, "current": "Old", "profiles": [{"name": "Old", "mods": [
            {"id": "pad-message-box", "uuid": B.PAD, "title": "Gamepad on message boxes", "version": 1, "options": {}},
            {"id": "time-limit", "uuid": "", "title": "Custom time limit", "version": 1, "options": {}},
            {"id": "other", "uuid": "", "title": "Other", "version": 1, "options": {}}]}]}}
        real = (ml.PROFILES, ml.HODMODS)
        try:
            ml.PROFILES, ml.HODMODS = profiles.Profiles(kept.get, kept.__setitem__), g.ld.m
            was = json.dumps(kept)
            p = ml._profile_store(g.cfg).read()["profiles"][0]
            changes, order, res = profiles.plan(p, ml._listed(g.cfg))
            check([x["id"] for x in p["mods"]] == ["other"] and set(changes) == {"other"} and not {"missing", "cant"} & {x["state"] for x in res},
                  "an old profile: no word about them")
            g.store["other"]["enabled"] = True
            shown = ml._profiles_shown(g.cfg, g.ld.m.list(g.cfg))["profiles"][0]
            check(shown["matches"] and [x["id"] for x in shown["mods"]] == ["other"] and "collision-shapes" in g.on(),
                  "... and it shows as the one in use, with the levels' extras on by themselves")
            check(json.dumps(kept) == was and len(ml._profile_store({"exe": ""}).read()["profiles"][0]["mods"]) == 3, "... and it keeps them for another game")
        finally:
            ml.PROFILES, ml.HODMODS = real
        mods, _ = g.scan()
        text = ml.needs_text({"collision-shapes": ["Old"]}, {"collision-shapes": "x"}, [dict(m, status="incompatible") for m in mods.values()])
        check("update OpenHoD" in text and "turn it on" not in text, "a build that can't run them: the text says what to do (%s)" % text)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def other_game():
    print("-- another game than OpenHoD")
    tmp = tempfile.mkdtemp(prefix="builtin_")
    try:
        g = Game(tmp, None)
        g.store["pad-message-box"] = {"enabled": True}
        g.level("HoDMod_40", "mod.json", {"title": "Old", "needs_hodmods": ["collision-shapes"]})
        mods, _ = g.scan()
        check(IDS == {m["id"] for m in g.ld.m.public(list(mods.values()))} and g.on() == {"pad-message-box"},
              "the three are in its list, on or off as the player chose")
        check(g.ld.m.planned(g.cfg, {"sound-heap": {"enabled": True}}, None)["sound-heap"]["enabled"], "and can be turned on")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def arena_block():
    print("-- another mod with an old survival_arena block")
    for feats in (ALL, [x for x in ALL if x != "survival-chapters"]):
        with tempfile.TemporaryDirectory(prefix="builtin_") as tmp:
            g = Game(tmp, feats)
            from hodlib import testmods2
            os.makedirs(os.path.join(tmp, "data", "hodmods"), exist_ok=True)
            with open(os.path.join(tmp, "data", "hodmods", "mine.hodmod"), "wb") as f:   # (as a player added it)
                f.write(testmods2.pack({"format": "hodmod", "format_version": 1, "id": "mine", "uuid": str(uuid.uuid4()), "version": 1, "title": "Mine",
                                        "summary": "x", "author": "t", "needs": ["survival-arena"], "builds": [], "groups": [],
                                        "survival_arena": {"families": ["harmonyrecomp"]}}, {}))
            g.store["mine"] = {"enabled": True}
            real, hodmod.identify = hodmod.identify, lambda exe: {"family": "harmonyrecomp", "build": None, "sha256": "0" * 64, "path": exe}
            try:
                m = g.scan()[0]["mine"]
            finally:
                hodmod.identify = real
            if feats is ALL:
                check(m["status"] == "compatible" and m["enabled"] and any("choose the chapter in the game" in x for x in m["changes"]),
                      "it loads, and its row says where the chapter is chosen (%s; %s)" % (m["reason"], m["changes"]))
                check(modrules.mod_rows([m]) == [], "no other player has to match it")
            else:
                check(m["status"] == "incompatible" and modrules.rules([m])["mine"]["must"], "on an older build it is refused as before (%s)" % m["reason"])


def boots():
    print("-- the boots in the level editor")
    p = hodmod.Patch(os.path.join(HERE, "mods", "collision-shapes.hodmod"))
    items = p.m["mod2"].items
    check({str(i.uuid) for i in items} == set(B.BOOTS), "the boots keep their uuids")
    check(not p.m["mod2"].chests and not p.m["mod2"].drops and not any(getattr(i, "shop", None) for i in items),
          "no shop, chest or drop of the game gives them")
    on = {"collision-shapes": {"enabled": True}}
    none = levelrefs.slot_numbers([p], on, os.devnull)
    check(not levelrefs.picker_items(none), "without a place no start has numbered them: not offered (as before)")
    n = levelrefs.slot_numbers([p], on, os.devnull, places=B.PLACES)
    check([x["name"] for x in levelrefs.picker_items(n)] == ["Jump Boots", "Speed Boots"] and len({n["at"][u] for u in B.BOOTS}) == 2,
          "part of the game: offered before any start (%s)" % sorted(n["at"][u] for u in B.BOOTS))
    given = {B.BOOTS[0]: ("consumable", 70), B.BOOTS[1]: ("consumable", 71)}
    n = levelrefs.slot_numbers([p], on, os.devnull, given=given, places=B.PLACES)
    check({u: v for u, v in n["at"].items() if u in B.BOOTS} == given, "a start's numbers win")
    from hodlib import itemwords
    old = {B.BOOTS[0]: {"kind": "consumable", "index": B.PLACES[B.BOOTS[0]][1]}}
    check(itemwords.moves(old, given) == {13 << 16 | B.PLACES[B.BOOTS[0]][1]: 13 << 16 | 70}, "and a start moves a level's word to them")


def depending():
    print("-- an old mod that depends on the memory mod or the message boxes")
    with tempfile.TemporaryDirectory(prefix="builtin_") as tmp:
        g = Game(tmp)
        for what, link in (("by uuid", {"depends": [{"uuid": u, "name": "x"} for u in (B.HEAP, B.PAD)]}),
                           ("by id", {"requires": ["sound-heap", "pad-message-box"]})):
            p = types.SimpleNamespace(id="old", uuid="u", m=dict({"touches": [], "requires": [], "conflicts": [], "version": 1,
                                                                  "title": "Old", "load_after": [], "load_before": []}, **link))
            check(hodmod.conflicts([p], B.met(g.exe)) == [] and len(hodmod.conflicts([p])) == 2,
                  "%s: nothing is missing on OpenHoD, elsewhere both are asked for" % what)
        g.ld.put(({"format": "hodmod", "format_version": 2, "id": "other", "uuid": str(uuid.uuid4()), "version": 1, "title": "Other",
                   "summary": "x", "author": "t", "depends": [{"uuid": B.HEAP, "name": "x"}, {"uuid": B.PAD, "name": "y"}],
                   "items": [{"id": "a", "uuid": str(uuid.uuid4()), "kind": "consumable", "blank": True, "name": "A", "description": "x"}]}, {}))
        said = {}
        for what, fn in (("on", lambda: g.ld.m.apply(g.cfg, {"other": {"enabled": True}}, None)),
                         ("start", lambda: g.ld.m.before_start(g.cfg, False))):
            try:
                fn()
            except hodmod.PatchError as e:
                said[what] = str(e)
        check("on" not in said and g.ld.m.saved()["other"]["enabled"], "it can be turned on (%s)" % said.get("on"))
        check("needs the mod" not in said.get("start", ""), "the start asks for neither (%s)" % said.get("start"))


if __name__ == "__main__":
    mod2check.TOOLS_READY = True
    t.fake_images()
    builds()
    uses()
    loader()
    depending()
    other_game()
    arena_block()
    boots()
    print("\n%s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
    sys.exit(1 if FAILS else 0)
