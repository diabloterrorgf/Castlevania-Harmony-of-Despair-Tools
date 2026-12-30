"""Self-tests of scriptkind.py (script enemies, SCRIPT_ENEMIES_PLAN.md step 1), part of hodlib.scratch.selftest."""
import json
import os
import shutil

UID = "11111111-2222-4333-8444-555555555555"


def t_scriptkind():
    """An installed level's own enemy becomes a script enemy: its entry says what its description says, its module goes."""
    from . import ownedit, ownkind, scriptkind, soundlib
    from .selftest_m4 import _refused, _tmp, snort_own
    from .. import customenemies as ce
    tmp = _tmp()
    try:
        own = snort_own(tmp)
        own["anims"][1]["name"], own["anims"][2]["name"] = "Run Fast!", "run fast"
        own["anims"][2]["loop"] = False
        own = ownedit.validate(own)
        assert scriptkind.anim_names({"anims": [{"name": "2 legs"}, {"name": ""}, {"name": "2 legs"}]}) == \
            ["a_2_legs", "animation_1", "a_2_legs_2"]
        packed, _, files = ownedit.make_art(own, ownedit.frame_inputs(own, tmp))
        pkg = os.path.join(tmp, "HoDMod_20")
        sprites = os.path.join(pkg, "data", "enemy", own["name"])
        recipe = os.path.join(pkg, *ce.RECIPE.split("/"))
        dll = os.path.join(pkg, "dll", "enemy", own["name"] + ".dll")
        for d in (sprites, os.path.dirname(recipe), os.path.dirname(dll)):
            os.makedirs(d, exist_ok=True)
        for n, b in files.items():
            with open(os.path.join(sprites, n), "wb") as f:
                f.write(b)
        with open(dll, "wb") as f:
            f.write(b"x")
        with open(recipe, "w", encoding="utf-8") as f:
            json.dump({"installed": {"package": 20, "enemies": [
                {"id": "a", "name": "Zombie", "game_name": "zombi.200", "base": "zombi"},
                {"id": "b", "name": "Snort", "game_name": own["name"], "base": "own", "own": True}]}}, f)
        _refused(lambda: scriptkind.convert(pkg, own, "snort", assets=tmp), "openhod_ids.json")
        with open(os.path.join(pkg, "openhod_ids.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "enemies": [{"record": own["name"], "uuid": UID, "name": "Snort"}]}, f)
        _refused(lambda: scriptkind.convert(pkg, own, "Snort!", assets=tmp), "id is small letters")
        assert os.path.exists(dll) and not os.path.exists(os.path.join(pkg, scriptkind.FILE)), "a refusal changed the package"
        r = scriptkind.convert(pkg, own, "snort", {"file": "ai.lua"}, assets=tmp)
        assert r["removed"] == [dll] and not os.path.exists(dll) and r["uuid"] == UID
        with open(os.path.join(pkg, scriptkind.FILE), encoding="utf-8") as f:
            doc = json.load(f)
        assert doc["v"] == 1 and len(doc["enemies"]) == 1
        e = doc["enemies"][0]
        assert os.path.isfile(os.path.join(pkg, *e["sprite"].split("/"))) and e["name"] == "Snort"
        assert [a["name"] for a in e["anims"]][1:3] == ["run_fast", "run_fast_2"] and len(e["anims"]) == len(own["anims"])
        assert [a["loop"] for a in e["anims"]] == [a["loop"] for a in own["anims"]]
        assert e["box"] == list(ownedit.collision_box(own, packed)) and e["gravity"] is True and "touch" not in e
        assert e["script"] == {"file": "ai.lua"} and e["record"] == own["name"]
        scriptkind.write(pkg, [dict(e, id="other", uuid=UID[:-1] + "6")])
        scriptkind.write(pkg, [dict(e, id="snort2")])
        with open(os.path.join(pkg, scriptkind.FILE), encoding="utf-8") as f:
            assert [x["id"] for x in json.load(f)["enemies"]] == ["other", "snort2"], "entries are not kept by uuid"
        _refused(lambda: scriptkind.convert(pkg, dict(own, name="DLL_NOPES"), "x", assets=tmp), "not one of the enemies")
        # a level installed for a current OpenHoD: its record has a name of its own, "runs" says the module's
        with open(recipe, "w", encoding="utf-8") as f:
            json.dump({"enemies": [{"id": "b", "base": "own", "own": {"name": own["name"]}}], "installed": {"package": 20, "enemies": [
                {"id": "b", "name": "Snort", "game_name": "DLL_QWERTZUIOPA", "runs": own["name"], "base": "own", "own": True}]}}, f)
        with open(os.path.join(pkg, "openhod_ids.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "enemies": [{"record": "DLL_QWERTZUIOPA", "uuid": UID, "name": "Snort"}]}, f)
        with open(dll, "wb") as f:
            f.write(b"x")
        r = scriptkind.convert(pkg, own, "snort", {"file": "ai.lua"}, assets=tmp)
        o = ce._installed_enemies(pkg)[0]
        assert r["record"] == "DLL_QWERTZUIOPA" and r["removed"] == [dll] and o["script"] is True and "runs" not in o, (r, o)
        with open(recipe, "w", encoding="utf-8") as f:   # (as the rest of this test has it)
            json.dump({"installed": {"package": 20, "enemies": [{"id": "b", "name": "Snort", "game_name": own["name"], "base": "own", "own": True}]}}, f)
        with open(os.path.join(pkg, "openhod_ids.json"), "w", encoding="utf-8") as f:
            json.dump({"version": 1, "enemies": [{"record": own["name"], "uuid": UID, "name": "Snort"}]}, f)
        assert not {"attack_box", "boss", "shots", "sounds"} & set(e), "an enemy without them says nothing of them"
        # what it fights with
        own["attack_box"], own["boss"], own["sound_on"] = True, True, {"hurt": "Roar", "death": 40}
        own["shots"] = [{"name": "spit", "anim": 1, "at": [10, -12], "life": 2.0, "sound": "groan"},
                        {"name": "rock", "anim": 0, "life": 0.5, "walls": "pass", "hit": "pass", "sound": 9}]
        own["shot_id"] = ownkind.shot_id(UID)
        own = ownedit.validate(own)
        shot = os.path.join(pkg, "dll", "shot", ownkind.shot_module_name(own["name"]) + ".dll")
        os.makedirs(os.path.dirname(shot))
        with open(shot, "wb") as f:
            f.write(b"x")
        assert scriptkind.convert(pkg, own, "snort", assets=tmp, sounds=["roar", "groan"])["removed"] == [shot]
        with open(os.path.join(pkg, scriptkind.FILE), encoding="utf-8") as f:
            e = next(x for x in json.load(f)["enemies"] if x["uuid"] == UID)
        assert e["attack_box"] is True and e["boss"] is True and "script" not in e
        assert e["sounds"] == {"bank": soundlib.own_tag(own["name"]), "names": ["roar", "groan"], "hurt": "roar", "death": 40}, e["sounds"]
        packed, _, _ = ownedit.make_art(own, ownedit.frame_inputs(own, tmp))
        box = lambda a: list(packed.frames[own["anims"][a]["keys"][0][0]].box(0))   # noqa: E731
        assert e["shots"] == [
            {"name": "spit", "anim": "run_fast", "at": [10, -12], "life": 2.0, "walls": "end", "hit": "end", "box": box(1), "sound": "groan"},
            {"name": "rock", "anim": e["anims"][0]["name"], "at": [0, 0], "life": 0.5, "walls": "pass", "hit": "pass", "box": box(0), "sound": 9}], e["shots"]
        _refused(lambda: scriptkind.convert(pkg, own, "snort", assets=tmp), "is not one of its sounds")
        return "a converted level says what the enemy's description says, its attack box, shots, sounds and being a boss too"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


TESTS = ["scriptkind"]
