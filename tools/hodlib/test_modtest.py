"""Offline tests of `hodtools test` (hodlib/modtest.py, follow-up B part 6): test files checked, the runner's script,
a recording's log lines turned into a test, and (when the runner is there or can be built) the example mod's tests and
a recording of them played again. python -I tools/hodlib/test_modtest.py"""
import io
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import modtest as mt  # noqa: E402

FAILS = []
EXAMPLE = os.path.join(mt.ROOT, "examples", "script_features", "offline_test")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, part):
    try:
        fn()
    except mt.TestError as e:
        return part in str(e)
    return False


def test_parse():
    t = mt.parse_test({"fields": {"hp": 50, "is_local": True, "state": None},
                       "steps": [{"event": "input", "held": 16, "expect": {"held": 24, "log": ["x"]}},
                                 {"event": "update", "repeat": 3},
                                 {"event": "state", "phase": "enter", "base": 38}]}, "t1")
    check(t["name"] == "t1" and t["stage_start"] and len(t["steps"]) == 3 and t["fields"]["state"] is None,
          "parse: a test with defaults")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "jump"}]}, "t"), "event is one of"), "parse: an unknown event")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "update", "held": 1}]}, "t"), "update takes no held"),
          "parse: a key the event doesn't take")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "update", "expect": {"held": 1}}]}, "t"),
                 "expect has no held"), "parse: an answer the event doesn't give")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "input", "fields": {"Bad Name": 1}}]}, "t"),
                 "not a field name"), "parse: a bad field name")
    check(raises(lambda: mt.parse_test({"steps": []}, "t"), "steps is a list"), "parse: no steps")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "state", "phase": 1}]}, "t"), "phase is enter"),
          "parse: phase by name only (review round 3)")
    check(raises(lambda: mt.parse_test({"steps": [{"event": "update"}], "extra": 1}, "t"), "unknown key"),
          "parse: an unknown key")
    s = mt.script("m", [("C:\\r oot", t, 13)])
    check("root C:\\r oot\ntest t1\nfield character i 13\nfield hp i 50\nfield is_local b 1\nfield state nil -\n"
          "step 0 stage_start\nstep 1 input held=16\nstep 2 update repeat=3\nstep 3 state phase=0 base=38\nend\n" in s,
          "script: fields, the stage start, the steps with their keys")


LOG = """hodproxy: started
m1: [info] 0.5 t=1 - stage_start main:1: loaded ok
m1: [info] 1.0 t=5 p1 record 3: {"begin": 1, "player": 1, "character": 13, "local": true, "ticks": 4, "events": "all"}
m1: [info] 1.0 t=6 p1 record 3: {"u": 0, "ev": "frame", "args": [null, 0.016666666666666666], "reads": {"hp": 90}}
m1: [info] 1.0 t=6 p1 record 3: {"u": 0, "ev": "tick", "args": [null, 0.016666666666666666]}
m1: [info] 1.0 t=6 p1 frame main:3: hello
m1: [info] 1.0 t=6 p1 record 3: {"u": 0, "ev": "frame", "args": ["p", 0.03], "reads": {"state": 14}}
m1: [info] 1.0 t=7 p1 input main:9: pressed
m1: [info] 1.0 t=7 p1 record 3: {"u": 1, "ev": "input", "args": ["p", 16, 16, 0], "reads": {"grounded": false}, "answer": {"held": 24, "pressed": 24, "released": 0, "consume": false}}
m1: [info] 1.0 t=7 p1 record 3: {"u": 1, "ev": "hit", "args": ["h:enemy", "p", 5, 0, null]}
m2: [info] 1.0 t=7 p1 record 4: {"begin": 1, "player": 1, "ticks": 1, "events": "all"}
m1: [info] 1.0 t=8 p1 record 3: {"u": 1, "ev": "hurt", "args": ["p", null, 30, 0, 0, null], "answer": {"amount": 15, "cancel": false}}
m1: [info] 1.0 t=8 p1 record 3: {"end": "ticks", "updates": 4, "bytes": 900}
"""


# A recording started from an input handler, as the game wrote it (slot-17 game check 2026-12-05): the handler logs
# after its hod.debug.record call, at the begin's tick; update 0's frame (same tick) logs too
LOG_HANDLER = """fb: [info] 53.875 t=2624 p1 record 1: {"begin": 1, "player": 1, "character": 7, "local": true, "ticks": 3, "events": ["frame", "input"]}
fb: [info] 53.875 t=2624 p1 input main:12: jump, record true
fb: [info] 53.875 t=2624 - frame main:6: frame 301
fb: [info] 53.875 t=2624 p1 record 1: {"u": 0, "ev": "frame", "args": [null, 0.016666666666666666]}
fb: [info] 53.891 t=2625 p1 input main:20: held
fb: [info] 53.891 t=2625 p1 record 1: {"u": 1, "ev": "input", "args": ["p", 16, 0, 0], "answer": {"held": 16, "pressed": 0, "released": 0, "consume": false}}
fb: [info] 53.891 t=2626 p1 record 1: {"end": "ticks", "updates": 3, "bytes": 500}
"""
# The same handler, the first step a tick later: every line at the begin's tick is the starting handler's
LOG_LATER = """fb: [info] 1.0 t=40 p1 record 2: {"begin": 1, "player": 1, "ticks": 2, "events": ["input"]}
fb: [info] 1.0 t=40 p1 input main:12: jump, record true
fb: [info] 1.0 t=41 p1 input main:20: held
fb: [info] 1.0 t=41 p1 record 2: {"u": 0, "ev": "input", "args": ["p", 16, 0, 0], "answer": {"held": 16, "pressed": 0, "released": 0, "consume": false}}
fb: [info] 1.0 t=42 p1 record 2: {"end": "ticks", "updates": 2, "bytes": 300}
"""


def test_recording_openhod_log():
    """OpenHoD's log: date, level, module and thread before each engine line, other modules' lines between them."""
    fork = "2026-12-26 23:41:43.900 I gpu        t1 swap\n" + "".join(
        "2026-12-26 23:41:43.942 I core       t22712 openhod: %s\n" % l for l in LOG_HANDLER.splitlines())
    check(mt.recordings(fork, "fb") == mt.recordings(LOG_HANDLER, "fb") and mt.recordings(fork, "fb")[1] == [1],
          "recordings: an OpenHoD log gives the same as the bare lines")
    said = 'fb: [info] 1.0 t=1 p1 input main:1: openhod: hello'
    check(mt._FORK_HEAD.sub("", said) == said, "recordings: a script's own words are no log head")


def test_recording_from_handler():
    recs, order = mt.recordings(LOG_HANDLER, "fb")
    t = mt.from_recording(recs[order[0]], "rec")
    s = json.dumps(t)
    check("jump, record true" not in s, "from_recording: the starting handler's line after the call is no step's")
    check(t["steps"][0].get("expect", {}).get("log") == ["frame 301"],
          "from_recording: update 0's own line at the begin's tick is kept")
    check(t["steps"][1]["expect"].get("log") == ["held"], "from_recording: a later step's line is kept")
    recs, order = mt.recordings(LOG_LATER, "fb")
    t = mt.from_recording(recs[order[0]], "rec")
    check("jump, record true" not in json.dumps(t) and t["steps"][0]["expect"].get("log") == ["held"],
          "from_recording: a first step a tick later: the begin tick's lines go, the step's own stay")


def test_recording():
    recs, order = mt.recordings(LOG, "m1")
    check(order == [3] and len(recs[3]) == 10, "recordings: the mod's one recording, its lines and log lines")
    t = mt.from_recording(recs[3], "rec")
    st = t["steps"]
    check(t["fields"] == {"character": 13, "is_local": True} and t["recorded"]["end"] == "ticks",
          "from_recording: the player's character and side, how it ended")
    check(st[0] == {"event": "update", "fields": {"hp": 90, "state": 14}, "dt": 0.03, "expect": {"log": ["hello"]}},
          "from_recording: update 0's events are one update step (its reads, the player's dt, its log)")
    check(st[1] == {"event": "input", "held": 16, "pressed": 16, "released": 0, "fields": {"grounded": False},
                    "expect": {"held": 24, "pressed": 24, "released": 0, "consume": False, "log": ["pressed"]}},
          "from_recording: an input step with its reads, the game's answer and its log line")
    check(st[2]["event"] == "hurt" and st[2]["amount"] == 30 and st[2]["expect"] == {"amount": 15, "cancel": False},
          "from_recording: a hurt step with its answer")
    check(t["skipped"] == ["hit (update 1): not run offline"], "from_recording: what the runner can't play is listed")
    check(len(st) == 4 and st[3] == {"event": "update", "repeat": 3},
          "from_recording: the updates with no recorded event, up to the recording's end (4 updates)")
    t2 = mt.from_recording(recs[3], "rec", logs=False)
    check("expect" not in t2["steps"][0] and "log" not in t2["steps"][1]["expect"], "from_recording: --no-log")
    check(raises(lambda: mt.from_recording(recs[3][1:], "r"), "begin line is missing"), "from_recording: a cut log")
    check("loaded ok" not in json.dumps(t), "from_recording: the mod's lines before the recording are no step's (review)")
    check(mt._same(False, False) and not mt._same(True, 1) and not mt._same(0, False) and mt._same(15, 15.0) and
          not mt._same(None, 0), "check: booleans and nil compare strictly")


def format1(dst):
    """The example's script and tests as a format 1 mod (api 1: the HoD proxy's engine) in the folder dst."""
    os.makedirs(os.path.join(dst, "tests"))
    with open(os.path.join(EXAMPLE, "hodmod.json"), encoding="utf-8") as fh:
        m = json.load(fh)
    b = {k: m[k] for k in ("scripts", "data") if k in m}
    man = {"format": "hodmod", "format_version": 1, "id": m["id"], "uuid": m["uuid"], "version": 1, "title": m["title"], "needs": ["behaviour"],
           "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp"}], "behaviour": dict(b, api=1, families=["harmonyrecomp"])}
    with open(os.path.join(dst, "hodmod.json"), "w") as fh:
        json.dump(man, fh)
    for d in ("", "tests"):
        for n in os.listdir(os.path.join(EXAMPLE, d)):
            if n != "hodmod.json" and os.path.isfile(os.path.join(EXAMPLE, d, n)):
                shutil.copyfile(os.path.join(EXAMPLE, d, n), os.path.join(dst, d, n))
    return dst


def test_runner():
    with tempfile.TemporaryDirectory() as tmp:
        runner_1(format1(os.path.join(tmp, "old")))


def runner_1(EXAMPLE):
    try:
        exe = mt.runner()
    except mt.TestError as e:
        print("skip the runner's tests: %s" % e)
        return
    why = mt.helperprog.foreign(exe, mt.sources(1))
    check(not why, "the runner is this tree's own" + (": " + why if why else ""))
    out = io.StringIO()
    p, f = mt.run(EXAMPLE, out=out, exe=exe)
    print(out.getvalue())
    check(p == 2 and f == 0, "run: the example's two tests pass")
    with tempfile.TemporaryDirectory() as tmp:   # (a failing expectation, a mod error)
        bad = {"steps": [{"event": "update"}, {"event": "hurt", "amount": 40, "fields": {"hp": 50, "hp_max": 200},
                                                "expect": {"amount": 40, "calls": ["strike"], "log": ["nothing"]}}]}
        with open(os.path.join(tmp, "bad.json"), "w") as fh:
            json.dump(bad, fh)
        out = io.StringIO()
        p, f = mt.run(EXAMPLE, tests_dir=tmp, out=out, exe=exe)
        text = out.getvalue()
        check(p == 0 and f == 1 and "step 2 (hurt): amount 20, expected 40" in text and "no call 'strike'" in text
              and "no log line with 'nothing'" in text, "run: a failing test says which step and what differs")
        # a recording made offline (the example records in debug mode), turned into a test, played again
        out = io.StringIO()
        mt.run(EXAMPLE, out=out, exe=exe, verbose=True, only="quick_jump")
        lines = [l.split(": ", 1)[1] for l in out.getvalue().splitlines() if "example-offline-test: [info]" in l]
        log = os.path.join(tmp, "hodproxy.log")
        with open(log, "w") as fh:
            fh.write("\n".join(lines) + "\n")
        dst = mt.convert(EXAMPLE, log, out_path=os.path.join(tmp, "rt", "rec.json"), out=io.StringIO())
        with open(dst) as fh:
            rec = json.load(fh)
        check(sum(s["event"] == "input" for s in rec["steps"]) >= 4 and rec["recorded"]["end"] == "stage",
              "convert: the recording's inputs became steps")
        out = io.StringIO()
        p, f = mt.run(EXAMPLE, tests_dir=os.path.dirname(dst), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "convert: the recording played offline passes (same answers, same log lines)")
    with tempfile.TemporaryDirectory() as tmp:   # (a mod whose script errors: the test says it went off)
        os.makedirs(os.path.join(tmp, "m", "tests"))
        man = json.load(open(os.path.join(EXAMPLE, "hodmod.json")))
        with open(os.path.join(tmp, "m", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:
            fh.write("hod.on('input', function() error('boom') end)\n")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "input", "held": 1}, {"event": "update"}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        check(f == 1 and "step 1 (input): the mod went off" in out.getvalue(), "run: a stop fails the test, with why")
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:   # (review round 3: off at the stage start)
            fh.write("hod.on('stage_start', function() error('boom') end)\n")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "update", "expect": {"no_log": ["x"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        check(f == 1 and "stage_start: the mod went off" in out.getvalue(), "run: off at the stage start fails the test")
    _counts_stage_starts(man, exe, "run: a mod hears each stage_start once (api 1)", "number")
    with tempfile.TemporaryDirectory() as tmp:   # (hod.modify_item: the runner's fake inventory, filled by the drain)
        os.makedirs(os.path.join(tmp, "g", "tests"))
        man = json.load(open(os.path.join(EXAMPLE, "hodmod.json")))
        man["behaviour"]["items"] = {"sword": {"item": "11111111-2222-4333-8444-555555555555", "kind": "weapon",
                                               "name": "Sword", "tested": 5}}
        with open(os.path.join(tmp, "g", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "g", "main.lua"), "w") as fh:
            fh.write("local id = hod.data('items').sword.id\n"
                     "hod.on('input', function(p) hod.log('info', 'queued ' .. tostring(hod.modify_item(p, id, 2))) end)\n"
                     "hod.on('after_update', function(p) hod.log('info', 'owned ' .. tostring(hod.owned(p, id))) end)\n")
        sword = {"kind": "weapon", "type": 3, "index": 5, "id": 56, "cast": 0, "uuid": None}
        with open(os.path.join(tmp, "g", "tests", "t.json"), "w") as fh:
            json.dump({"data": {"items": {"sword": sword}},
                       "steps": [{"event": "input", "held": 1, "expect": {"log": ["queued true"]}},
                                 {"event": "update", "expect": {"calls": ["modify_item 56 +2 -> 2"]}},
                                 {"event": "update", "expect": {"log": ["owned 2"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "g"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: hod.modify_item gives at the drain; hod.owned reads the runner's inventory")
        # an official entry: its real numbers with no data override; the other entry's offline id is its own
        man["behaviour"]["items"]["potion"] = {"official": 2, "kind": "consumable"}
        with open(os.path.join(tmp, "g", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "g", "main.lua"), "w") as fh:
            fh.write("hod.on('input', function(p) hod.modify_item(p, 'consumable', 2, 1)\n"
                     "  hod.log('info', 'ids ' .. hod.data('items').sword.id .. ' ' .. hod.data('items').potion.id) end)\n")
        with open(os.path.join(tmp, "g", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "input", "held": 1, "expect": {"log": ["ids 1 2323"]}},
                                 {"event": "update", "expect": {"calls": ["modify_item 2323 +1 -> 1"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "g"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: an official entry is granted by its real number")
    with tempfile.TemporaryDirectory() as tmp:   # (an enemy with its own field lines, as the CotM enemies mod has: the
        # runner's engine reads them, as the Mod Loader writes them for a proxy with field lines; was refused)
        os.makedirs(os.path.join(tmp, "e", "tests"))
        man = json.load(open(os.path.join(EXAMPLE, "hodmod.json")))
        man["behaviour"]["enemies"] = [{"id": "bat", "slot": "0x87600000", "think": "beside", "base": "bat",
                                        "fields": ["setup attributes or 0x4000"]}]
        with open(os.path.join(tmp, "e", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "e", "main.lua"), "w") as fh:
            fh.write("hod.on('after_update', function() hod.log('info', 'up') end)\n")
        with open(os.path.join(tmp, "e", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "update", "expect": {"log": ["up"]}}]}, fh)
        out = io.StringIO()
        try:
            p, f = mt.run(os.path.join(tmp, "e"), out=out, exe=exe, verbose=True)
        except mt.TestError as e:
            p, f = 0, -1
            out.write(str(e))
        print(out.getvalue())
        check(p == 1 and f == 0 and "1 field lines (hodfields 1)" in out.getvalue(),
              "run: an enemy's own field lines are written and read by the runner (B-tools-hodtools-test-enemy-fields)")
        was = mt.RUNNER_API   # (a mod made for a newer API than the runner's: said up front, not "went off")
        mt.RUNNER_API = 0
        try:
            check(raises(lambda: mt.run(os.path.join(tmp, "e"), out=io.StringIO(), exe=exe),
                         "the offline runners have API 0 at most"), "run: a mod for a newer API than the runner's is refused up front")
        finally:
            mt.RUNNER_API = was


SOMA = os.path.join(mt.ROOT, "examples", "silly_soma_item")   # (a format 2 mod: behaviour API 2, with its own tests)


def _counts_stage_starts(manifest, exe, what, probe):
    """One stage_start handler call for the start before the steps, one for each stage_start step
    (B-tools-modtest-no-stage-start: OpenHoD's engine heard of none). probe: what a game call in the handler answers, "nil" on
    OpenHoD (no game scope there, bh_stagestart.h). In stage_end's it is nil in both (B-tools-modtest-stage-end-scope)."""
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "m", "tests"))
        with open(os.path.join(tmp, "m", "hodmod.json"), "w") as fh:
            json.dump(manifest, fh)
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:
            fh.write("local starts, ends, probe, last = 0, 0, nil, 'none'\n"
                     "hod.on('stage_start', function() starts, probe = starts + 1, hod.floor_push(1, 1) end)\n"
                     "hod.on('stage_end', function() ends, last = ends + 1, type(hod.floor_push(1, 1)) end)\n"
                     "hod.on('input', function(p) hod.log('info', 'heard ' .. starts .. ' and ' .. ends .. ' ' .. type(probe) .. ' ' .. last) end)\n")
        ask = lambda n, e: {"event": "input", "held": 1, "expect": {"log": [   # noqa: E731
            "heard %d and %d %s %s" % (n, e, probe if n else "nil", "nil" if e else "none")]}}
        with open(os.path.join(tmp, "m", "tests", "a.json"), "w") as fh:
            json.dump({"steps": [ask(1, 0), {"event": "stage_end"}, ask(1, 1), {"event": "stage_start"}, ask(2, 1),
                                 {"event": "stage_start"}, ask(3, 1)]}, fh)
        with open(os.path.join(tmp, "m", "tests", "b.json"), "w") as fh:
            json.dump({"stage_start": False, "steps": [ask(0, 0), {"event": "stage_start"}, ask(1, 0)]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        if f:
            print(out.getvalue())
        check(p == 2 and f == 0, what)


def test_runner2():
    """hodmod_test2.exe (behaviour API 2, OpenHoD's engine): skipped where neither it nor an OpenHoD checkout is."""
    try:
        exe = mt.runner(api=2)
    except mt.TestError as e:
        print("skip the API 2 runner's tests: %s" % e)
        return
    why = mt.helperprog.foreign(exe, mt.sources(2)) if os.path.isdir(os.path.join(mt.FORK_TREE, "src", "hod")) else ""
    check(not why, "the API 2 runner is this tree's own" + (": " + why if why else ""))
    check(mt.mod_api(mt.read_mod(SOMA)[0]) == 2, "mod_api: a format 2 mod runs as api 2")
    out = io.StringIO()
    p, f = mt.run(SOMA, out=out, exe=exe)
    print(out.getvalue())
    check(p >= 1 and f == 0, "run: an API 2 mod's tests pass offline (hod.item, hod.character, equip values)")
    p, f = mt.run(EXAMPLE, out=io.StringIO(), exe=exe)
    check(p == 2 and f == 0, "run: and the example's two tests")
    with tempfile.TemporaryDirectory() as tmp:   # (the stand-ins for OpenHoD's own calls: logged, plain answers)
        os.makedirs(os.path.join(tmp, "m", "tests"))
        man = json.load(open(os.path.join(SOMA, "hodmod.json")))   # (a format 2 mod's: api 2 is never a format 1 one's)
        for k in ("items", "characters", "data"):
            man.pop(k, None)
        with open(os.path.join(tmp, "m", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:
            fh.write("hod.on('input', function(p)\n"
                     "  local t = hod.spawn_enemy('bat', 10, 20, {facing = -1})\n"
                     "  hod.log('info', 'got ' .. tostring(hod.clear_stage()) .. ' ' .. tostring(hod.clear_stage()) .. ' '\n"
                     "          .. t .. ' ' .. tostring(hod.spawned(t)) .. ' ' .. tostring(hod.held(p)))\n"
                     "  hod.sound_everywhere('SE_X') hod.sound('SE_Y', 1, 2)\n"
                     "  hod.end_survival() hod.end_survival(p) hod.end_survival({[1] = 3, [2] = 2})\n"
                     "  hod.log('info', 'bad ' .. tostring((pcall(hod.end_survival, {[0] = 1}))) .. tostring((pcall(hod.end_survival, {[1] = -1}))))\n"
                     "  hod.log('info', 'char ' .. tostring(hod.character('game:character/alucard') ~= nil))\n"
                     "  hod.log('info', 'fight ' .. tostring(hod.skeletons_go_on()) .. ' ' .. tostring(hod.skeletons_go_on(false)))\n"
                     "  hod.next_chapter('e3aba805-1edb-410a-894d-fca76d81b2ad') hod.next_chapter(nil)\n"
                     "end)\n")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "input", "held": 1, "expect": {
                "log": ["got true false 1 nil nil", "bad falsefalse", "char true", "fight true true"],
                "calls": ["spawn_enemy bat x=10 y=20 facing=-1", "clear_stage", "sound_everywhere SE_X", "sound SE_Y", "end_survival", "end_survival a winner", "end_survival points for 2",
                          "skeletons_go_on true", "skeletons_go_on false",
                          "next_chapter e3aba805-1edb-410a-894d-fca76d81b2ad", "next_chapter none"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: hod.clear_stage, hod.spawn_enemy, hod.spawned and hod.held offline (api 2)")
        _counts_stage_starts(man, exe, "run: a mod hears each stage_start once, OpenHoD's engine (api 2)", "nil")
        # (a stage's start and end, a skill cast by its item's name, an item's name as a field's value)
        man.update(items=[{"id": "star", "uuid": "6f1c2f0e-3a55-4b0e-9a63-1d6f0c5b7a01", "kind": "subweapon", "copy_of": "game:subweapon/knife", "name": "Star"},
                          {"id": "no", "uuid": "6f1c2f0e-3a55-4b0e-9a63-1d6f0c5b7a02", "kind": "subweapon", "copy_of": "game:subweapon/knife", "name": "No"}])
        with open(os.path.join(tmp, "m", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:
            fh.write("hod.claim_skill{item = 'star', result = 'handled'}\nhod.claim_skill{item = 'no', result = 'refuse'}\n"
                     "hod.on('stage_start', function() hod.log('info', 'START') end)\nhod.on('stage_end', function() hod.log('info', 'END') end)\n"
                     "hod.on('cast_fire', function(p, e) hod.log('info', 'fire ' .. tostring(e.item == hod.item('star')) .. ' ' .. e.level .. ' ' .. e.x .. ' ' .. e.dir) end)\n"
                     "hod.on('after_update', function(p) if hod.get(p, 'equip.8') == hod.item('star') then hod.log('info', 'WORN') end end)\n")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [
                {"event": "cast", "item": "star", "level": 2, "x": 50, "y": 60, "dir": -1, "expect": {"result": "handled"}},
                {"event": "update", "fields": {"equip.8": "star"}, "expect": {"log": ["fire true 2 50.0 -1", "WORN"]}},
                {"event": "cast", "item": "no", "expect": {"result": "refuse"}},
                {"event": "cast", "item": "game:subweapon/knife", "expect": {"result": "native"}},
                {"event": "update", "expect": {"no_log": ["fire"]}},
                {"event": "stage_end", "expect": {"log": ["END"]}}, {"event": "stage_start", "expect": {"log": ["START"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: stage events, casts by item name and item names as field values (api 2)")
        # (a script one of the mod's characters lists: it hears that character's casts and updates, and no other player's)
        hero = {"id": "hero", "uuid": "6f1c2f0e-3a55-4b0e-9a63-1d6f0c5b7a03", "name": "Hero", "host": "game:character/julius",
                "hud_icon": "files/head.png", "scripts": [man["scripts"][0]["id"]]}
        own = dict(man, characters=[hero])
        for d in ("tests", "files"):
            os.makedirs(os.path.join(tmp, "h", d))
        with open(os.path.join(tmp, "h", "hodmod.json"), "w") as fh:
            json.dump(own, fh)
        with open(os.path.join(tmp, "h", "files", "head.png"), "wb") as fh:
            fh.write(b"\x89PNG")
        with open(os.path.join(tmp, "h", "main.lua"), "w") as fh:
            fh.write("hod.claim_skill{item = 'star', result = 'handled'}\n"
                     "hod.on('cast', function(p, e) hod.log('info', 'cast ' .. tostring(e.item == hod.item('star')) .. ' '\n"
                     "       .. tostring(p.character == hod.character('hero'))) end)\n"
                     "hod.on('cast', function(p, e) hod.log('info', 'mine') end, {filter = {item = 'star', character = 'hero'}})\n"
                     "hod.on('after_update', function(p) hod.log('info', 'power ' .. tostring(hod.skill_power(p, 'star', 0)) .. ' owned '\n"
                     "       .. tostring(hod.owned(p, 'star'))) hod.add_mastery(p, 'star', 2) hod.modify_item(p, 'star', 3) end)\n")
        cast = {"event": "cast", "item": "star"}
        with open(os.path.join(tmp, "h", "tests", "own.json"), "w") as fh:
            json.dump({"steps": [cast, {"event": "update", "expect": {"log": ["cast true true", "mine", "power 20.0 owned 0"],
                                                                         "calls": ["add_mastery", "modify_item"]}},
                                 {"event": "update", "expect": {"log": ["owned 3"]}}], "fields": {"skill_power": 20}}, fh)
        with open(os.path.join(tmp, "h", "tests", "other.json"), "w") as fh:
            json.dump({"fields": {"character": 1}, "steps": [cast, {"event": "update", "expect": {"no_log": ["mine"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "h"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 2 and f == 0, "run: the script of a format 2 character hears its own player's casts (api 2)")
        # (B-tools-hodmodtest-frame-mark-scope: a hit is told at the stage task's update, where the game answers no game call;
        #  the player's own update answers)
        with open(os.path.join(tmp, "h", "main.lua"), "w") as fh:
            fh.write("hod.on('hit', function(a) hod.log('info', 'at the hit ' .. tostring(hod.skill_power(a, 'star', 0))) end)\n"
                     "hod.on('after_update', function(p) hod.log('info', 'at the update ' .. tostring(hod.skill_power(p, 'star', 0))) end)\n")
        os.remove(os.path.join(tmp, "h", "tests", "other.json"))
        with open(os.path.join(tmp, "h", "tests", "own.json"), "w") as fh:
            json.dump({"fields": {"skill_power": 20}, "steps": [{"event": "hit", "direct": 1}, {"event": "update", "expect": {
                "log": ["at the hit nil", "at the update 20.0"]}}]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "h"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: a hit handler gets no answer from the game's calls, as in the game (api 2)")
        # (B-fork-attack-of-mod-weapon: a mod's weapon has an extension id, above 65535; both attack values were nil for it)
        man["items"].append({"id": "blade", "uuid": "6f1c2f0e-3a55-4b0e-9a63-1d6f0c5b7a03", "kind": "weapon", "copy_of": "game:weapon/mace", "name": "Blade"})
        with open(os.path.join(tmp, "m", "hodmod.json"), "w") as fh:
            json.dump(man, fh)
        with open(os.path.join(tmp, "m", "main.lua"), "w") as fh:
            fh.write("hod.on('after_update', function(p) hod.log('info', 'atk ' .. tostring(p.atk) .. ' ' .. tostring(p.weapon_atk)) end)\n")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "update", "fields": {"equip.0": w}, "expect": {"log": [want]}} for w, want in (
                ("game:weapon/mace", "atk 50.0 50.0"), ("blade", "atk 50.0 50.0"), (None, "atk nil nil"))]}, fh)
        out = io.StringIO()
        p, f = mt.run(os.path.join(tmp, "m"), out=out, exe=exe)
        print(out.getvalue())
        check(p == 1 and f == 0, "run: p.atk and p.weapon_atk with a mod's weapon in the main hand (api 2)")
        with open(os.path.join(tmp, "m", "tests", "t.json"), "w") as fh:
            json.dump({"steps": [{"event": "cast", "item": "nothing"}]}, fh)
        try:
            mt.run(os.path.join(tmp, "m"), out=io.StringIO(), exe=exe)
            check(False, "an item nobody has is told")
        except mt.TestError as e:
            check("nothing" in str(e), "an item nobody has is told (%s)" % e)


def test_examples():
    """Every example mod that brings tests passes them."""
    top = os.path.join(mt.ROOT, "examples")
    mods = sorted(d for d, dirs, names in os.walk(top) if "hodmod.json" in names and "tests" in dirs)
    check(len(mods) >= 20, "the examples with tests (%d)" % len(mods))
    for d in mods:
        try:
            exe = mt.runner(api=mt.mod_api(mt.read_mod(d)[0]))
        except mt.TestError as e:
            print("skip %s: %s" % (os.path.relpath(d, top), e))
            continue
        out = io.StringIO()
        try:
            p, f = mt.run(d, out=out, exe=exe)
        except mt.TestError as e:
            p, f = 0, str(e)
        check(p and not f, "example %s: %s" % (os.path.relpath(d, top).replace(os.sep, "/"), "%d passed" % p if p and not f else "%s failed\n%s" % (f, out.getvalue()[-1500:])))


if __name__ == "__main__":
    test_parse()
    test_recording()
    test_recording_openhod_log()
    test_recording_from_handler()
    test_runner()
    test_runner2()
    test_examples()
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    sys.exit(1 if FAILS else 0)
