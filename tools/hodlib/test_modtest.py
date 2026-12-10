"""Offline tests of `hodtools test` (hodlib/modtest.py, follow-up B part 6): test files checked, the runner's script,
a recording's log lines turned into a test, and (when the runner is there or can be built) the example mod's tests and
a recording of them played again. python -I tools/hodlib/test_modtest.py"""
import io
import json
import os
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


def test_runner():
    try:
        exe = mt.runner()
    except mt.TestError as e:
        print("skip the runner's tests: %s" % e)
        return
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


if __name__ == "__main__":
    test_parse()
    test_recording()
    test_recording_from_handler()
    test_runner()
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    sys.exit(1 if FAILS else 0)
