"""The Enemy Maker's Timeline tab outside the page (hodlib/enemytimeline.py; docs/research/EM_TIMELINE_EDITOR_PLAN.md):
every block kind's exact lines, lane ends, phase checks, refusals, the made scripts compiled and run in the preview VM
(event timing, phase switch at a block end, random ends, until deadlines), the round trip (made -> read -> identical;
hand edits within the shapes read back; anything else read-only with its line), the block map and the preview's pc.
Nothing is written.
  .venv/Scripts/python.exe -I tools/hodlib/test_enemytimeline.py"""
import copy
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import enemyai as A, enemytimeline as T  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def one(blocks, end=None, lanes=()):
    """A timeline of one phase: lane "a" with these blocks (and extra empty lanes)."""
    return {"phases": [{"name": "p1", "lanes": [{"name": "a", "blocks": blocks, "end": end or {"to": "loop"}}] +
                        [{"name": n, "blocks": []} for n in lanes]}]}


def body(tl):
    """Lane a's lines between its first block marker and its end marker, without markers."""
    s = T.timeline_to_script(tl).split("\n")
    i = next(k for k, x in enumerate(s) if x.strip().startswith("# block"))
    j = next(k for k, x in enumerate(s) if x.strip().startswith("# end"))
    return [x for x in s[i:j] if not x.strip().startswith("#")]


def refused(tl, words, what):
    try:
        T.timeline_to_script(tl)
    except T.TimelineError as e:
        ok("refused: " + what, words in str(e), str(e))
        return e
    ok("refused: " + what, False, "it was made")


C120 = {"what": "player_distance", "op": "<", "value": 120}
# ---- each block kind -> its lines
CASES = [
    ({"kind": "move", "mode": "toward", "speed": 1.5}, ["    move toward player 1.5"]),
    ({"kind": "move", "mode": "patrol", "speed": 1, "seconds": 2}, ["    move patrol 1", "    wait 2"]),
    ({"kind": "move", "mode": "fly", "speed": 2, "until": C120, "max": 4},
     ["    move fly toward player 2", "    tl_t = time_in_state + 4",
      "    while not (distance(player) < 120) and time_in_state < tl_t:", "        wait 0"]),
    ({"kind": "move", "mode": "stop", "seconds": 0.5}, ["    move stop", "    wait 0.5"]),
    ({"kind": "move", "mode": "path"}, ["    move path"]),
    ({"kind": "move", "mode": "path", "speed": 2}, ["    move path 2"]),
    ({"kind": "move", "mode": "away", "speed": 1}, ["    move away player 1"]),
    ({"kind": "wait", "seconds": 1.25}, ["    wait 1.25"]),
    ({"kind": "wait", "seconds": 1, "to": 2}, ["    wait random(1, 2)"]),
    ({"kind": "windup", "anim": 2, "seconds": 0.4, "face": True}, ["    face player", "    anim 2", "    wait 0.4"]),
    ({"kind": "windup", "anim": 2, "until_done": True, "max": 3},
     ["    anim 2", "    tl_t = time_in_state + 3", "    wait 0", "    while not anim_done and time_in_state < tl_t:",
      "        wait 0"]),
    ({"kind": "attack", "anim": 3, "seconds": 1, "events": [{"at": 0.5, "do": "shoot", "name": "axe", "speed": 3, "angle": 20},
                                                            {"at": 0, "do": "sound", "n": 98}]},
     ["    attack 3", "    sound 98", "    wait 0.5", '    shoot "axe" speed 3 angle 20', "    wait 0.5"]),
    ({"kind": "attack", "anim": 3, "seconds": 0.6, "events": [{"at": 0.6, "do": "voice", "name": "VX_PROS_ATK"}]},
     ["    attack 3", "    wait 0.6", '    voice "VX_PROS_ATK"']),
    ({"kind": "attack", "anim": 1, "until_done": True, "max": 2, "events": [{"at": 0.3, "do": "effect", "n": 2}]},
     ["    attack 1", "    tl_t = time_in_state + 2", "    wait 0.3", "    effect 2", "    wait 0",
      "    while not anim_done and time_in_state < tl_t:", "        wait 0"]),
    ({"kind": "cooldown", "seconds": 0.8}, ["    move stop", "    wait 0.8"]),
    ({"kind": "cooldown", "seconds": 0.8, "stop": False}, ["    wait 0.8"]),
    ({"kind": "face", "to": "away"}, ["    face away"]),
    ({"kind": "turn"}, ["    turn"]),
    ({"kind": "jump", "height": 64}, ["    jump 64"]),
    ({"kind": "jump", "height": 64, "land": True, "max": 3},
     ["    jump 64", "    tl_t = time_in_state + 3", "    wait 0", "    while not on_ground and time_in_state < tl_t:",
      "        wait 0"]),
    ({"kind": "shoot", "name": "fireball", "speed": 2.5, "angle": -10, "from": [6, -24]},
     ['    shoot "fireball" speed 2.5 angle -10 from 6, -24']),
    ({"kind": "sound", "name": "roar"}, ['    sound "roar"']),
    ({"kind": "voice", "name": "VX_PROS_ATK"}, ['    voice "VX_PROS_ATK"']),
    ({"kind": "effect", "n": 2, "pos": [10, -5]}, ["    effect 2 at 10, -5"]),
    ({"kind": "say", "text": "Hello, there!"}, ['    say "Hello, there!"']),
    ({"kind": "set", "what": "gravity", "on": False}, ["    gravity off"]),
    ({"kind": "set", "what": "walls", "on": True}, ["    walls on"]),
    ({"kind": "set", "what": "harmless", "on": True}, ["    harmless on"]),
    ({"kind": "set", "what": "leash", "value": 200}, ["    leash 200"]),
    ({"kind": "set", "what": "attack_own", "n": 2}, ["    attack own 2"]),
    ({"kind": "set", "what": "own_state", "n": 2, "column": 5}, ["    own state 2, 5"]),
    ({"kind": "goto_if", "when": {"what": "hp_percent", "op": "<=", "value": 30}, "lane": "b"},
     ["    if hp_percent <= 30:", "        goto b"]),
    ({"kind": "goto_if", "when": {"what": "always"}, "lane": "b"}, ["    if 1:", "        goto b"]),
    ({"kind": "goto_chance", "percent": 25, "lane": "b"}, ["    if chance(25):", "        goto b"]),
]
for b, want in CASES:
    got = body(one([b], lanes=("b",)))
    ok("block %s %s -> its lines" % (b["kind"], {k: v for k, v in b.items() if k != "kind"}), got == want, got)
    tl = one([b], lanes=("b",))
    rb = T.read_back(T.timeline_to_script(tl))
    ok("block %s: reads back identical" % b["kind"], rb.get("timeline") == T.canonical(tl) or
       (b["kind"] == "attack" and T.timeline_to_script(rb.get("timeline") or one([])) == T.timeline_to_script(tl)),
       rb)
# (every kind the module has is covered above)
ok("every block kind has a case", set(T.KINDS) == {b["kind"] for b, _ in CASES}, set(T.KINDS) - {b["kind"] for b, _ in CASES})

# ---- lane ends
s = T.timeline_to_script(one([], {"to": "random", "choices": [{"lane": "a", "weight": 1}, {"lane": "b", "weight": 2},
                                                               {"lane": "c", "weight": 1.5}]}, ("b", "c")))
ok("random end: random(0, total), cumulative bounds, else last",
   "    tl_r = random(0, 4.5)\n    if tl_r < 1:\n        goto a\n    elif tl_r < 3:\n        goto b\n    else:\n        goto c\n" in s, s)
s = T.timeline_to_script(one([], {"to": "lane", "lane": "b"}, ("b",)))
ok("lane end: goto", "    # end lane\n    goto b\n" in s, s)
s = T.timeline_to_script(one([{"kind": "wait", "seconds": 1}]))
ok("loop end: nothing after the marker (the state starts over)", s.rstrip().endswith("# end loop"), s)
ok("header and phase line", s.startswith("# timeline 1\n# phase p1\nstate a:\n"), s)

# ---- phases
TL3 = {"phases": [
    {"name": "p1", "lanes": [{"name": "a", "blocks": [{"kind": "wait", "seconds": 1}]}]},
    {"name": "p2", "when": {"what": "hp_percent", "op": "<", "value": 50}, "lanes": [{"name": "b", "blocks": [{"kind": "wait", "seconds": 1}]}]},
    {"name": "p3", "when": {"what": "hp_percent", "op": "<", "value": 20}, "lanes": [{"name": "c", "blocks": [{"kind": "wait", "seconds": 1}]}]}]}
s = T.timeline_to_script(TL3)
lane_a = s.split("state a:")[1].split("# phase p2")[0]
ok("phase 1's lane checks phase 3 before phase 2, before each block and its end",
   lane_a.count("if hp_percent < 20:\n        goto c\n    if hp_percent < 50:\n        goto b") == 2, lane_a)
lane_b = s.split("state b:")[1].split("# phase p3")[0]
ok("phase 2's lane checks phase 3 only", "goto c" in lane_b and "goto b" not in lane_b, lane_b)
lane_c = s.split("state c:")[1]
ok("the last phase checks nothing", "if " not in lane_c, lane_c)
ok("phase lines name their conditions", "# phase p2 when hp_percent < 50\n" in s and "# phase p3 when hp_percent < 20\n" in s, s)

# ---- refusals
refused({"phases": []}, "no phase", "no phase")
refused({"phases": [{"name": "p", "lanes": []}]}, "no lane", "a phase with no lane")
refused({"phases": [{"name": "p", "lanes": [{"name": "a"}, {"name": "a"}]}]}, "two lanes", "duplicate lane names")
refused({"phases": [{"name": "p", "lanes": [{"name": "move"}]}]}, "lane names", "a lane named like a command")
refused({"phases": [{"name": "p", "lanes": [{"name": "tl_t"}]}]}, "own name", "a lane named like the timeline's variable")
refused(one([{"kind": "goto_if", "when": C120, "lane": "zz"}]), "does not exist", "a goto to no lane")
e = refused({"phases": [{"name": "p1", "lanes": [{"name": "a"}]},
                        {"name": "p2", "when": {"what": "hp_percent", "op": "<", "value": 50},
                         "lanes": [{"name": "b", "end": {"to": "lane", "lane": "a"}}]}]}, "another phase",
            "a lane going to an earlier phase's lane")
ok("the error says where (phase, lane, end)", e is not None and e.where == (1, 0, "end"), getattr(e, "where", None))
refused({"phases": [{"name": "p1", "lanes": [{"name": "a", "blocks": [{"kind": "goto_if", "when": C120, "lane": "b"}]}]},
                    {"name": "p2", "when": {"what": "hp_percent", "op": "<", "value": 50}, "lanes": [{"name": "b"}]}]},
        "another phase", "a lane going to a later phase's lane")
refused({"phases": [{"name": "p1", "lanes": [{"name": "a"}]}, {"name": "p2", "lanes": [{"name": "b"}]}]},
        "needs a condition", "a later phase without a condition")
refused({"phases": [{"name": "p1", "lanes": [{"name": "a"}]},
                    {"name": "p2", "when": {"what": "time_in_state", "op": ">", "value": 5}, "lanes": [{"name": "b"}]}]},
        "can't start on", "a phase on seconds in this state")
refused(one([{"kind": "attack", "anim": 1, "seconds": 0.5, "events": [{"at": 0.7, "do": "sound", "n": 1}]}]),
        "after the attack's end", "an event after its attack")
refused(one([{"kind": "move", "mode": "toward", "speed": 1, "until": C120, "max": 61}]), "60", "an until longer than 60 s")
refused(one([{"kind": "wait", "seconds": 2, "to": 1}]), "above its shortest", "a random wait upside down")
refused(one([{"kind": "say", "text": 'a "quote"'}]), "say", "say with a quote")
refused(one([{"kind": "say", "text": "a # hash"}]), "say", "say with #")
refused(one([{"kind": "voice", "name": "VXJ_X"}]), "VX_", "a voice that is not VX_")
refused(one([{"kind": "fly"}]), "unknown block", "an unknown kind")
refused(one([{"kind": "windup", "anim": 1.5, "seconds": 1}]), "whole", "a half animation")
refused(one([], {"to": "random", "choices": [{"lane": "a", "weight": 1}]}), "between 2", "a random end with one way")
refused(one([{"kind": "wait", "seconds": 1, "label": "bad#label"}]), "label", "a label with #")
refused({"phases": [{"name": "p", "lanes": [{"name": "l%d" % i} for i in range(33)]}]}, "at most 32", "33 lanes")
refused({"phases": [{"name": "p%d" % i, "when": {"what": "hp_percent", "op": "<", "value": 90 - i}, "lanes": [{"name": "l%d" % i}]}
                    for i in range(9)]}, "at most 8", "9 phases")

# ---- the made scripts compile and run
BIG = {"phases": [
    {"name": "calm", "lanes": [
        {"name": "stalk", "blocks": [
            {"kind": "set", "what": "walls", "on": True},
            {"kind": "move", "mode": "toward", "speed": 1.2, "until": C120, "max": 4},
            {"kind": "goto_if", "when": C120, "lane": "slash"},
            {"kind": "wait", "seconds": 0.5, "to": 1.5, "label": "Look around"}]},
        {"name": "slash", "blocks": [
            {"kind": "windup", "anim": 2, "seconds": 0.4, "face": True},
            {"kind": "attack", "anim": 3, "seconds": 1.2, "events": [{"at": 0.2, "do": "sound", "n": 98},
                                                                     {"at": 0.5, "do": "say", "text": "slash"}]},
            {"kind": "cooldown", "seconds": 0.8}],
         "end": {"to": "random", "choices": [{"lane": "stalk", "weight": 70}, {"lane": "slash", "weight": 30}]}}]},
    {"name": "rage", "when": {"what": "hp_percent", "op": "<", "value": 50}, "lanes": [
        {"name": "fury", "blocks": [{"kind": "move", "mode": "toward", "speed": 2, "seconds": 1},
                                    {"kind": "say", "text": "Rage"}], "end": {"to": "lane", "lane": "fury"}}]}]}
c = A.check({"mode": "replace", "level": "timeline", "timeline": BIG})
ok("enemyai.check takes level timeline (clean keeps it; script is the timeline's)",
   c[0].get("level") == "timeline" and c[0].get("timeline") == BIG and c[1] == T.timeline_to_script(BIG) and c[2], c[0])
ok("a timeline AI on a DLC base and a base-game base passes the AI check",
   A.check({"mode": "replace", "level": "timeline", "timeline": BIG}, base="DLL_FCzombi")[2] is not None and
   A.check({"mode": "extend", "level": "timeline", "timeline": BIG}, base="zombi")[2] is not None)
try:
    A.check({"mode": "replace", "level": "timeline", "timeline": {"phases": "x"}})
    ok("a damaged timeline is refused by the AI check", False)
except A.ScriptError as ex:
    ok("a damaged timeline is refused by the AI check", "phase" in str(ex), str(ex))
blob, meta = A.compile_script(c[1])
ok("meta lines: (code offset, line) in order, offsets rising", meta["lines"] and
   all(a[0] <= b[0] for a, b in zip(meta["lines"], meta["lines"][1:])), meta["lines"][:8])


def run(blob, seconds, player_x=300.0, hp_at=None):
    """Steps the preview VM; -> [(time, state name, events, pc)] per frame. hp_at: (time, hp) sets its HP then."""
    vm, host = A.Vm(blob), A.SimHost(player_x=player_x)
    names = vm.p.get("names") or meta["states"]
    rows = []
    for f in range(int(seconds * A.FPS)):
        if hp_at and abs(vm.time - hp_at[0]) < 0.5 / A.FPS:
            host.hp = hp_at[1]
        vm.step(host)
        host.physics()
        rows.append((round(vm.time, 3), vm.state, list(host.events), vm.pc))
        host.events = []
    return rows


SAY = lambda ev: [e[1] for e in ev if e[0] == "say"]   # noqa: E731
# (a wait resumes on the frame after its time is up, as in the engines: each wait in a row can add up to 1/60 s)
F = 1.0 / A.FPS
# the player at 300, the enemy at 600: it walks until within 120 px, then winds up, attacks
rows = run(blob, 8)
slash = meta["states"].index("slash")
t_in = next((t for t, s, _, _ in rows if s == slash), None)
t_snd = next((t for t, s, ev, _ in rows if ("sound", 98) in ev), None)
t_say = next((t for t, s, ev, _ in rows if "slash" in SAY(ev)), None)
ok("it walks to the player, then enters slash", t_in is not None and 1.0 < t_in < 4.2, t_in)
ok("the attack's sound comes 0.2 s into the attack (0.4 s wind-up first)", t_snd is not None and t_in is not None and
   -F < t_snd - (t_in + 0.6) < 3 * F, (t_in, t_snd))
ok("the attack's say comes at 0.5 s into the attack", t_say is not None and -F < t_say - (t_in + 0.9) < 4 * F, (t_in, t_say))
# phase switch: HP to 40 during the attack (0.7 s into slash) -> fury only after the attack block ends
rows = run(blob, 8, hp_at=(t_in + 0.7, 40))
fury = meta["states"].index("fury")
t_fury = next((t for t, s, _, _ in rows if s == fury), None)
ok("phase 2 starts at the end of the attack that was running (not in its middle)",
   t_fury is not None and -F < t_fury - (t_in + 1.6) < 5 * F, (t_in, t_fury))
ok("and never goes back to phase 1", all(s == fury for t, s, _, _ in rows if t_fury and t > t_fury), "")
# random end: over seeds both ways are taken
seen = set()
for seed in range(1, 40):
    vm, host = A.Vm(blob), A.SimHost(player_x=300.0)
    host.seed = seed * 7919
    prev = None
    for f in range(int(9 * A.FPS)):
        vm.step(host)
        host.physics()
        if prev == slash and vm.state != slash:
            seen.add(meta["states"][vm.state])
        if prev == slash and vm.state == slash and vm.time - vm.entered < 0.02:
            seen.add("slash")
        prev = vm.state
ok("the random end goes to both lanes over many seeds", {"stalk", "slash"} <= seen, seen)
# an until never hangs: a player never in range -> the move block ends at its max (4 s)
far = T.timeline_to_script(one([{"kind": "move", "mode": "stop", "until": C120, "max": 1.5}, {"kind": "say", "text": "done"}]))
fb = A.compile_script(far)[0]
rows = run(fb, 3, player_x=-100000)
t_done = next((t for t, s, ev, _ in rows if "done" in SAY(ev)), None)
ok("an until block ends at its longest time when its condition never comes", t_done is not None and -F < t_done - 1.5 < 3 * F,
   t_done)

# ---- block map and the preview's pc
s, bm = T.compile_timeline(BIG)
lines = s.split("\n")
ok("block map: each block's first line is its marker", all(lines[e["first"] - 1].strip().startswith("# block" if e["block"] != "end" else "# end")
                                                           for e in bm), bm[:3])
ok("block map: every block and lane end once", len(bm) == sum(len(l.get("blocks") or []) + 1 for p in BIG["phases"] for l in p["lanes"]))
rows = run(blob, 3)
hits = set()
for t, st, ev, pc in rows:
    e = T.block_at(bm, T.pc_line(meta["lines"], pc))
    if e and e["block"] != "end":
        hits.add((e["state"], BIG["phases"][e["phase"]]["lanes"][e["lane"]]["blocks"][e["block"]]["kind"]))
ok("the preview's pc maps to the blocks that run (move in stalk, windup and attack in slash)",
   {("stalk", "move"), ("slash", "windup"), ("slash", "attack")} <= hits, hits)
tr = A.simulate(blob, seconds=1, every=6, detail=True)
ok("simulate(detail) rows carry pc", all("pc" in r[5] for r in tr) and len(tr[0]) == 6, tr[:1])
tr = A.simulate(blob, seconds=1, every=6)
ok("simulate without detail is as before (5 fields)", all(len(r) == 5 for r in tr), tr[:1])

# ---- round trip
s = T.timeline_to_script(BIG)
rb = T.read_back(s)
ok("made -> read back: the same timeline", rb.get("timeline") == T.canonical(BIG), rb)
ok("canonical(read back) is a fixed point", T.canonical(rb["timeline"]) == rb["timeline"])
rb = T.read_back(s.replace("    wait 0.8\n", "    wait 1.25\n").replace("distance(player) < 120)", "distance(player) < 90)"))
ok("a hand-changed number and condition read back", rb.get("timeline") and
   rb["timeline"]["phases"][0]["lanes"][1]["blocks"][2]["seconds"] == 1.25 and
   rb["timeline"]["phases"][0]["lanes"][0]["blocks"][1]["until"]["value"] == 90, rb)
rb = T.read_back(s.replace("    wait 0.8\n", "    wait   0.80\n").replace("\n", "\r\n"))
ok("spacing, 0.80 and CRLF read back", "timeline" in rb, rb)
rb = T.read_back(s.replace("    attack 3\n", "\tattack 3\n"))
ok("a tab for the indent reads back", "timeline" in rb, rb)


def ro(script, line_words, what):
    r = T.read_back(script)
    ln = r.get("line")
    bad_line = script.replace("\t", "    ").split("\n")[ln - 1] if ln else ""
    ok("read-only: " + what, "readonly" in r and line_words in bad_line and "Edit it as a script" in r["readonly"], (r, bad_line))


ro(s.replace("    wait 0.8\n", "    wait 0.8\n    turn\n"), "turn", "an extra line")
ro(s.replace("    wait 0.8\n", "    wait 0.8  # mine\n"), "mine", "a comment of the user's")
ro(s.replace("    # block cooldown\n", ""), "", "a marker removed")
ro(s.replace("    move toward player 2\n", "    move toward player 2 + 1\n"), "2 + 1", "an expression for a value")
ro(s.replace("        goto fury\n", "        goto stalk\n", 1), "goto stalk", "a phase check changed")
ro(s.replace("# timeline 1\n", ""), "# phase calm", "no header")
ro("state a:\n    move patrol 1\n", "state a", "a hand-written script")
ro(A.rules_to_script(A.PRESETS["walker"][1]["rules"]), "state", "a Rules AI shown as script")
ro(s.replace("    tl_r = random(0, 100)\n", "    tl_r = random(0, 100)\n    x = 1\n"), "x = 1", "a variable of its own")
ro(s.replace("    # end random\n", "    # end random\n    every 1:\n        turn\n"), "every 1", "an every block")
# an AI made by each preset (rules/graph) is never mistaken for a timeline
wrong = [k for k, p in A.PRESETS.items() if "timeline" in T.read_back(A.to_script(p[1]))]
ok("no Rules / State machine preset reads as a timeline", not wrong, wrong)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s %s%s" % ("ok  " if good else "FAIL", what, (": %s" % (detail,))[:600] if not good and detail != "" else ""))
print("%d of %d passed" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
