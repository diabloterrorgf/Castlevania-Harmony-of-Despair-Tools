"""Suite of the AIs in Lua of copies of base-game enemies (clonescript.py, T-em-script-enemies step 9).

    py -3 tools/hodlib/test_clonescript.py [--files] [NAME ..]

  * the proof: every preset of a base-game enemy, beside its base's own AI and instead of it: the copy's whole engine
    (tools/enemyai/hodai_exe.h with the class's own data) in a made-up game, on the old bytecode and on the Lua, the same calls of
    the game, the same memory after every frame (tools/enemyrun/copies.h). --files: the author's own AIs on this PC too, read only;
  * what the game gets: the clone line, the description, what stays bytecode;
  * an installed level: its files stay as they are, for a game with the feature and for one without.
Without the script runner (no OpenHoD checkout to build it from) all but the proof."""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import aioriginals, clonescript as C, customenemies as ce, enemyai, enemylua, enemyproxy, enemyrun as R, toolcaps   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    if not ok:
        FAILS.append(what)
    print(("ok   " if ok else "FAIL ") + str(what) + ("" if ok or not more else "\n" + str(more)[:1800]))


def refused(fn, words, what):
    try:
        fn()
    except enemyai.ScriptError as e:
        return check(words in str(e), what, e)
    check(False, what, "not refused")


# ------------------------------------------------------------------------------------------------ the proof
def presets():
    """[(name, its AI's text, base)] of the presets for base-game enemies."""
    out = []
    for p in aioriginals.files():
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if C.is_copy(d["base"]):
            out.append((os.path.basename(p)[:-5], d["script"], d["base"], []))
    return out


def own_ais(is_copy=C.is_copy):
    """The author's own copies with an AI: the enemy library and the level projects of this checkout (or of HOD_FILES_ROOT)."""
    out, seen = [], set()
    root = os.environ.get("HOD_FILES_ROOT") or os.path.dirname(TOOLS)
    for folder in ("library", "projects"):
        for d, _, fs in os.walk(os.path.join(root, folder)):
            for f in fs:
                if not f.endswith(".json"):
                    continue
                try:
                    with open(os.path.join(d, f), encoding="utf-8") as x:
                        v = json.load(x)
                except (OSError, ValueError):
                    continue
                for e in ([v] + list(v.get("custom_enemies") or [])) if isinstance(v, dict) else []:
                    ai = e.get("ai") if isinstance(e, dict) else None
                    if not isinstance(ai, dict) or ai.get("mode") not in ("extend", "replace") or not is_copy(e.get("base")):
                        continue
                    sounds = [s["name"] for s in e.get("sounds") or [] if isinstance(s, dict) and s.get("name")]
                    try:
                        text = enemyai.check(ai, e["base"], sounds)[1]
                    except enemyai.ScriptError:
                        continue   # (a draft)
                    if text and (text, e["base"]) not in seen:
                        seen.add((text, e["base"]))
                        out.append(("%s: %s" % (f, e.get("name")), text, e["base"], sounds))
    return out


def proof_cases(only=(), files=False):
    """([enemyrun.Case], [(base-game class, mode's number)] of each, [the names that stay bytecode])."""
    cases, copies, kept = [], [], []
    for name, src, base, sounds in presets() + (own_ais() if files else []):
        if only and not any(o in name for o in only):
            continue
        for mode in ce.basegame_modes(base):
            if mode == "original":
                continue
            c = R.Case("%s (%s)" % (name, mode), src, id=C.ID, base=base, anims=enemylua.base_anims(base), sounds=sounds or None)
            if any(t == enemylua.LOOP_NOTE for _, t in c.new.notes):
                kept.append(name)
                continue
            cases.append(c), copies.append((base, enemyproxy.MODE_NUM[mode]))
    return cases, copies, kept


def proof(only, files):
    print("---- the proof")
    if not R.available():
        try:
            R.exe()
        except R.RunError as e:
            return print("SKIP the proof: %s" % e)
    cases, copies, kept = proof_cases(only, files)
    out = R.compare(cases, seeds=8, frames=2400, copies=copies)
    for name, same, text in out:
        if not same:
            check(False, name, text)
    classes = len({b for b, _ in copies})
    check(len(out) == len(cases) and all(s for _, s, _ in out), "%d AIs on %d of the game's enemies: the same, frame by frame, in all their memory" % (len(out), classes))
    print("     stay bytecode (a loop without a wait): %s" % (", ".join(sorted(set(kept))) or "none"))
    if not only and not files:   # (the proof sees a difference when there is one)
        n = next(i for i, c in enumerate(cases) if "ya_skl" in c.name.lower())
        c = cases[n]
        c.new.lua = c.new.lua.replace("me:walk_toward(", "me:walk_away(")
        got = R.compare([c], seeds=8, frames=2400, copies=[copies[n]])[0]
        check(not got[1] or "walk_toward" not in cases[n].new.lua, "a script that walks the other way: seen", got[2])


# ------------------------------------------------------------------------------------------------ the clone line
OLD = {"mode": "replace", "level": "script", "script": "state a:\n  move toward player 90\n  if distance(player) < 60:\n    goto b\nstate b:\n  turn\n  wait 0.5\n  goto a\n"}
LUA = 'local boney = hod.enemy("boney")\nboney.first = "walk"\n\nfunction boney.states.walk(me)\n  me:walk_toward("player", 90)\n  local names = {"a", "b"}\n  if #names == 2 and me:distance("player") < 60 then return "rest" end\nend\n\n' \
      "function boney.states.rest(me)\n  me:stop()\n  me:wait(0.5)\n  return \"walk\"\nend\n"
BASE = "ya_skl"


def lines():
    print("---- what the game gets")
    p = C.program(OLD, BASE, ["clang"])
    d = C.read(p)
    check(p.startswith("lua:") and set(d) == {"id", "lua", "anims", "sounds", "settings"} - (set() if enemylua.base_settings(BASE) else {"settings"}), "an AI from before goes as Lua", d)
    check(d["id"] == C.ID and 'hod.enemy("copy")' in d["lua"] and d["sounds"] == ["clang"] and d["anims"] == enemylua.base_anims(BASE), "with its names", d)
    check(" " not in p and "\n" not in p, "as one word of the line")
    new = {"mode": "extend", "level": "lua", "lua": LUA}
    d = C.read(C.program(new, BASE))
    check(d["lua"] == LUA and d["id"] == "boney", "one in Lua goes letter for letter", d)
    check(C.program(dict(OLD, mode="original"), BASE) is None, "its base's own AI: none")
    check(C.program(dict(new, lua=LUA.replace("me:stop()", "me:stpo()")), BASE) is None, "a mistake: none")
    check(C.program({"mode": "replace", "level": "script", "script": "state a:\n  while 1 == 1:\n    turn\n"}, BASE) is None, "a loop that relied on being cut stays bytecode")
    check(C.program({"mode": "replace", "level": "rules", "rules": 5}, BASE) is None and C.program({"mode": "replace"}, BASE) is not Ellipsis, "damaged: none, no error")

    print("---- what an author may write")
    real = toolcaps.has_feature
    try:
        toolcaps.has_feature = lambda name, exe=None: False
        refused(lambda: enemyai.check(new, BASE), "can't run this line yet", "a table, in a game from before: refused with the line")
        toolcaps.has_feature = lambda name, exe=None: name == C.FEATURE
        clean, text, blob = enemyai.check(new, BASE)
        check(clean["lua"] == LUA and text == "" and blob == b"" and clean["mode"] == "extend", "in a game that runs Lua: fine", clean)
        refused(lambda: enemyai.check(new, "DLL_FCzombi"), "can't run this line yet", "a DLC enemy's copy still needs its build")
        refused(lambda: enemyai.check(dict(new, lua=LUA.replace("me:stop()", "me:stpo()")), BASE), "stpo", "a mistake is said, with its line")
        check(enemyai.check(OLD, BASE)[2], "an AI from before still has its bytecode")
    finally:
        toolcaps.has_feature = real


def market(tmp, enemies):
    """A content folder with one installed level of copies."""
    d = os.path.join(tmp, "content", "HoDMod_31")
    recipe = {"format": ce.RECIPE_FORMAT_MOD, "enemies": [dict({"id": "e%d" % i, "name": "Boney %d" % i, "base": BASE, "hp": 40}, **e) for i, e in enumerate(enemies)], "art": {},
              "installed": {"enemies": [{"id": "e%d" % i, "game_name": ce.basegame_name(BASE, 31, i), "basegame": True, "base": BASE, "ai": True} for i in range(len(enemies))]}}
    p = os.path.join(d, *ce.RECIPE.split("/"))
    os.makedirs(os.path.dirname(p))
    with open(p, "w", encoding="utf-8") as f:
        json.dump(recipe, f)
    return os.path.join(tmp, "content"), p


def installed(tmp):
    print("---- an installed level")
    real = toolcaps.has_feature
    toolcaps.has_feature = lambda name, exe=None: name in (C.FEATURE, enemyproxy.FORK_COPIES_FEATURE)
    try:
        content, path = market(tmp, [{"ai": OLD}, {"ai": {"mode": "extend", "level": "lua", "lua": LUA}},
                                     {"ai": {"mode": "replace", "level": "script", "script": "state a:\n  while 1 == 1:\n    turn\n"}}])
        before = open(path, "rb").read()
        text, notes = enemyproxy.base_clone_settings(content, any_number=True, scripts=True)
        got = [ln.split() for ln in (text or "").splitlines() if ln.startswith("clone ")]
        check([g[2] for g in got] == ["2", "1", "2"] and [g[4][:4] for g in got] == ["lua:", "lua:", b"HAI1".hex()[:4]] and not notes, "a game that runs Lua: Lua, and bytecode where it has to be", (got, notes))
        check(open(path, "rb").read() == before, "the level's own files stay as they are")
        check(enemyproxy.clone_ai_names(text) == sorted(g[1] for g in got), "each counts as one with an AI")
        toolcaps.has_feature = lambda name, exe=None: name == enemyproxy.FORK_COPIES_FEATURE
        text, notes = enemyproxy.base_clone_settings(content, any_number=True)
        got = [ln.split() for ln in (text or "").splitlines() if ln.startswith("clone ")]
        check("lua:" not in (text or "") and any("AI" in n for n in notes), "a game from before: the old way as before, and what it can't run is said", (got, notes))
    finally:
        toolcaps.has_feature = real


def main(argv):
    files = "--files" in argv
    only = [a for a in argv if not a.startswith("--")]
    tmp = tempfile.mkdtemp(prefix="hod_clonescript_")
    try:
        if not only:
            lines()
            installed(tmp)
        proof(only, files)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
