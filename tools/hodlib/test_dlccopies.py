"""Suite of copies of DLC enemies on the official module (dlccopies.py, T-em-script-enemies step 10).

    py -3 tools/hodlib/test_dlccopies.py [--files] [--random N] [--quick] [NAME ..]

  * the proof (dlcproof.py): the engine such a copy has now (tools/enemyai/hodai_dlc.h) beside the one that was built into its own
    module (hodai_engine.cpp), in a made-up game with the real images: the same calls and the same memory after every frame. Every
    preset of the 40 DLC enemies, beside its base's own AI and instead of it, copies without an AI, with gravity, sounds, a boss
    setting and another size, and random scripts of the whole language (--random N for each enemy, 2 when not given). --files: the
    author's own AIs on this PC too, read only;
  * what the game gets: the dlccopy line of a level installed by these tools, by older ones (its module's file still there), of a game
    mod's enemy; what keeps a module of its own; a game without the feature.
Without this PC's DLC files or the game's code (dlcproof.missing) all but the proof."""
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import aioriginals, clonescript, customenemies as ce, dlccopies as D, dlcproof as P, enemyai, enemyclone, enemylua, enemyproxy, enemyrun as R, enemysounds, toolcaps   # noqa: E402
from hodlib import test_clonescript, test_enemylua   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    if not ok:
        FAILS.append(what)
    print(("ok   " if ok else "FAIL ") + str(what) + ("" if ok or not more else "\n" + str(more)[:1800]))


# ------------------------------------------------------------------------------------------------ the proof
def presets():
    out = {}
    for p in aioriginals.files():
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if D.is_copy(d["base"]):
            out[d["base"]] = d["script"]
    return out


def case(name, src, base, sounds=None):
    """An AI in both languages, None for one that keeps a module of its own (a loop without a wait)."""
    c = R.Case(name, src, id=clonescript.ID, base=base, anims=enemylua.base_anims(base), sounds=sounds or None)
    return None if any(t == enemylua.LOOP_NOTE for _, t in c.new.notes) else c


def random_scripts(base, n):
    out, k = [], sorted(enemyclone.THINK).index(base) * 1000
    while len(out) < n:
        k += 1
        src = test_enemylua.Random(k).text()
        # (the old engine counts a sound or effect whose number is none, -1, for its 8 a second; the Lua made from it leaves it out)
        src = re.sub(r'(?m)^( *)(sound|effect) (?!")[^#\n]*', lambda m: "%s%s %d" % (m[1], m[2], 700 + k % 9 if m[2] == "sound" else 3 + k % 5), src)
        # (`move path` did nothing for a DLC enemy in the old engine; now it follows its path, and stands without one: T-recomp-fork-paths-dlc)
        src = re.sub(r"(?m)^( *)move path\b[^#\n]*", r"\1move hover", src)
        try:
            enemyai.compile_script(src, base=base, sounds=["squeal"])
        except enemyai.ScriptError:
            continue
        c = case("%s: random %d" % (base, k), src, base, ["squeal"])
        if c:
            out.append(c)
    return out


MOVED = 0x05340000   # (nothing else of the made-up game is at 0x8BF00000 + this, nor at any other module's base + this)


def named(c, base, mode, what="", **k):
    """A Copy of a case, with its mode in its name."""
    r = R.Case.__new__(R.Case)
    r.__dict__.update(c.__dict__, name="%s (%s%s)" % (c.name, mode, ", " + what if what else ""))
    return P.Copy(r, base, mode, **k)


def proof_copies(randoms=2, files=False):
    """([dlcproof.Copy], [the names that keep a module of their own])."""
    all_presets = presets()
    copies, kept = [], []

    def add(*a, **k):
        copies.append(named(*a, **k))

    # (its bank is loaded while it plays. One difference to the old engine is known: a sound of its own asked for before that counts for
    #  the script's 8 sounds a second, so the random scripts have theirs from the start)
    own_sound = "state a:\n  sound \"squeal\"\n  wait 0.3\n  if chance(50):\n    sound \"squeal\"\n  wait 0.2\n  goto a\n"
    for base in ("DLL_FCzombi", "DLL_FCbat", "DLL_Region"):
        for mode in ("extend", "replace"):
            add(case(base + ": its own sound", own_sound, base, ["squeal"]), base, mode, sounds=["squeal"])
    for base in sorted(all_presets):
        c = case(base, all_presets[base], base)
        if c is None:
            kept.append(base)
            c = case(base, "state a:\n  turn\n  wait 1\n  goto a\n", base)
        else:
            for mode in ("extend", "replace"):
                add(c, base, mode)
                add(c, base, mode, "gravity 1.6, sounds, a boss", gravity=1.6, sounds=["squeal", "roar"], boss=True)
        add(c, base, "original")
        add(c, base, "original", "gravity 0.5, sounds, a boss", gravity=0.5, sounds=["squeal"], boss=True)
        for r in random_scripts(base, randoms):
            for mode in ("extend", "replace"):
                add(r, base, mode, sounds=["squeal"], bank_at=0)
        if base in P.SCALED:
            for mode in ("extend", "replace"):
                add(c, base, mode, "size %.1f" % P.SCALE, scale=P.SCALE)
                for r in random_scripts(base, max(randoms, 2)):
                    add(r, base, mode, "size %.1f" % P.SCALE, scale=P.SCALE, sounds=["squeal"], bank_at=0)
    if files:
        for name, src, base, sounds in test_clonescript.own_ais(D.is_copy):
            c = case(name, src, base, sounds)
            if c is None:
                kept.append(name)
                continue
            for mode in ("extend", "replace"):
                add(c, base, mode, sounds=sounds)
    return copies, kept


def proof(only, files, randoms, quick):
    print("---- the proof")
    lost = P.missing()
    if lost:
        return print("SKIP the proof: missing %s" % lost)
    try:
        P.exe()
    except R.RunError as e:
        return check(False, "the proof's program is built", e)
    all_presets = presets()
    check(sorted(all_presets) == sorted(enemyclone.THINK), "a preset for each of the %d DLC enemies" % len(enemyclone.THINK), set(enemyclone.THINK) ^ set(all_presets))
    copies, kept = proof_copies(randoms, files)
    # its own leaps and flights go on beside a script that moves it for good (enemyclone.OWN_TRIPS)
    moves = [P.Copy(case(b + ": own flights", "state a:\n  velocity 1, 0\n  wait 100\n  goto a\n", b), b, "extend") for b in sorted(enemyclone.OWN_TRIPS)
             if not only or any(o in b for o in only)]
    bad = ["%s %s" % (n, t) for n, same, t in P.compare(moves, judge="trips") if not same] if moves else []
    check(not bad, "%d DLC enemies: their own leaps and flights go on beside a script that moves them, in both engines" % len(moves), "\n".join(bad))
    # a patrol turns round at the end of its leash, a chase stops there (T-em-patrol-turns-at-leash)
    for judge, move in (("paces", "patrol 1"), ("stays", "toward player 1")):
        walks = [P.Copy(case(b + ": " + judge, "state a:\n  leash 60\n  move %s\n  wait 100\n  goto a\n" % move, b), b, mode) for mode in ("extend", "replace") for b in sorted(all_presets)
                 if not only or any(o in b for o in only)]
        bad = ["%s %s" % (n, t) for n, same, t in P.compare(walks, judge=judge) if not same] if walks else []
        check(not bad, "%d copies of DLC enemies, by their script alone and beside their own AI: %s, in both engines at 30, 60 and 120 FPS" % (len(walks), "a patrol turns at the end of its leash" if judge == "paces" else "a chase stops there"), "\n".join(bad))
    copies = [c for c in copies if not only or any(o in c.case.name for o in only)]
    out = P.compare(copies, **({"seeds": 2, "frames": 600} if quick else {"seeds": 6, "frames": 1800}))
    bad = [(n, t) for n, same, t in out if not same]
    for n, t in bad[:60]:
        check(False, n, t)
    check(len(out) == len(copies) and not bad, "%d copies of %d DLC enemies: the same calls and memory, frame by frame (%d different)" % (len(out), len({c.base for c in copies}), len(bad)))
    # the same with its module somewhere else than its own base (two of the big bosses share one: OpenHoD moves the second)
    for name, some, k in (("the big bosses", [c for c in copies if c.base in ce.BOSSES], {"seeds": 2, "frames": 600} if quick else {"seeds": 3, "frames": 1200}),
                          ("the others", [c for c in copies if c.base not in ce.BOSSES and "random" not in c.case.name], {"seeds": 1, "frames": 400})):
        out = P.compare(some, moved=MOVED, **k) if some else []
        bad = [(n, t) for n, same, t in out if not same]
        for n, t in bad[:30]:
            check(False, "moved: " + n, t)
        check(not bad, "%d copies of %s with their module moved: the same (%d different)" % (len(out), name, len(bad)))
    print("     keep a module of their own (a loop without a wait): %s" % (", ".join(sorted(set(kept))) or "none"))
    if not only:   # (the proof sees a difference when there is one)
        c = case("DLL_FCzombi", "state a:\n  move toward player 90\n  wait 0.5\n  goto a\n", "DLL_FCzombi")
        broken = named(c, "DLL_FCzombi", "replace")
        lua = broken.case.new.lua
        broken.case.new = type("Broken", (), dict(broken.case.new.__dict__))()
        broken.case.new.lua = lua.replace("me:walk_toward(", "me:walk_away(")
        got = P.compare([broken], seeds=2, frames=600)[0]
        check(broken.case.new.lua != lua and not got[1], "a script that walks the other way: seen", (lua, got))
        whole = P.Copy(case("DLL_FCzombi", "state a:\n  turn\n  wait 1\n  goto a\n", "DLL_FCzombi"), "DLL_FCzombi", "original", gravity=0.5)
        area = P.Copy(whole.case, "DLL_FCzombi", "original", gravity=2.0).area
        whole.area = area
        check(not P.compare([whole], seeds=2, frames=600)[0][1], "another gravity than the old module's: seen")


# ------------------------------------------------------------------------------------------------ the lines
AI = {"mode": "replace", "level": "script", "script": "state a:\n  move toward player 90\n  if distance(player) < 60:\n    goto b\nstate b:\n  sound \"clang\"\n  turn\n  wait 0.5\n  goto a\n"}
LOOP = {"mode": "replace", "level": "script", "script": "state a:\n  while 1 == 1:\n    turn\n"}
SOUND = {"name": "clang", "file": "clang.wav"}


def market(tmp, name, enemies, installed, modules=()):
    """A content folder with one installed level: its recipe, and the module files older tools left there."""
    d = os.path.join(tmp, name, "HoDMod_31")
    rec = {"format": ce.RECIPE_FORMAT_MOD, "enemies": enemies, "art": {}, "installed": {"enemies": installed}}
    p = os.path.join(d, *ce.RECIPE.split("/"))
    os.makedirs(os.path.dirname(p))
    with open(p, "w", encoding="utf-8") as f:
        json.dump(rec, f)
    for m, data in modules:
        q = os.path.join(d, "dll", "enemy", m + ".dll")
        os.makedirs(os.path.dirname(q), exist_ok=True)
        with open(q, "wb") as f:
            f.write(data)
    return os.path.join(tmp, name)


def snapshot(top):
    return {os.path.relpath(os.path.join(d, f), top): open(os.path.join(d, f), "rb").read() for d, _, fs in os.walk(top) for f in fs}


def enemy(i, base, module, **more):
    return dict({"id": "e%d" % i, "name": "Copy %d" % i, "base": base, "hp": 40, "clone": {"name": module, "slot": i}}, **more)


def entry(i, base, module, **more):
    return dict({"id": "e%d" % i, "name": "Copy %d" % i, "game_name": module, "base": base, "clone": True}, **more)


def old_module(base, folder, main):
    """The start of a module file as older tools made it: the image's paths, the main one replaced."""
    at = max(a for a, _ in D.OPDS[base]) + 200
    img = bytearray(at)
    for k, (a, stock) in enumerate(D.OPDS[base]):
        p = ("data/enemy/%s/%s" % (folder, main) if k == 0 else stock).encode() + b"\0"
        img[a:a + len(p)] = p
    return b"XEX2" + bytes(4) + (0x20).to_bytes(4, "big") + bytes(0x14) + bytes(img)


def lines(tmp):
    print("---- what the game gets")
    base = "DLL_FCzombi"
    m = market(tmp, "new", [enemy(0, base, "DLL_Ab12C", ai=AI, sounds=[SOUND], gravity=1.5)],
               [entry(0, base, "DLL_Ab12C", official=True, tag="Tag12", paths=[[D.OPDS[base][0][1], "data/enemy/DLL_Ab12C/pab12c.opd"]])])
    before = snapshot(m)
    got, notes, lost = D.lines(m)
    check(len(got) == 1 and not notes and not lost, "a level from these tools: one line", (got, notes, lost))
    if got:
        record, d = D.read(got[0])
        check(record == "DLL_Ab12C" and d["base"] == base and d["dlc"] == ce.BASES[base][0] and d["module"] == "DLL_Ab12C", "whose copy it is", d)
        check(d["mode"] == 2 and 'hod.enemy("copy")' in d["lua"] and d["sounds"] == ["clang"], "its AI as Lua", d)
        check(d["gravity"] == 1.5 and d["bank"] == ["Tag12", 1] and d["paths"] == [[D.OPDS[base][0][1], "data/enemy/DLL_Ab12C/pab12c.opd"]] and "box" not in d, "its gravity, sounds and pictures", d)
        check(got[0].count(" ") == 2 and "\n" not in got[0], "a line of three words")
    check(snapshot(m) == before, "the level's own files stay as they are")

    old = [(("DLL_Ab12C"), old_module(base, "DLL_Ab12C", "pab12c.opd"))]
    m = market(tmp, "old", [enemy(0, base, "DLL_Ab12C", ai=AI, sounds=[SOUND])], [entry(0, base, "DLL_Ab12C")], old)
    before = snapshot(m)
    got, notes, lost = D.lines(m)
    d = D.read(got[0])[1] if got else {}
    check(d.get("paths") == [[D.OPDS[base][0][1], "data/enemy/DLL_Ab12C/pab12c.opd"]] and not lost and not notes, "one from older tools: its pictures' names from its module", (d, notes, lost))
    check(d.get("bank") == [enemysounds.clone_tag("DLL_Ab12C"), 1], "and its sounds' bank by the old name", d)
    check(snapshot(m) == before, "its files stay too")
    # (the game turns a whole package off for a module nobody accounts for: dlc.cpp, dlccopy.h ModuleFiles)
    check([(d.get("module") or "") + ".dll"] == os.listdir(os.path.join(m, "HoDMod_31", "dll", "enemy")), "and the line names the module file that is left in the package", d)

    # an enemy of a format 1 mod with a slot: its script finds it by its module's address, so it keeps the module
    slot = dict(entry(0, "mod:cotm/worm", "DLL_Worm1"), mod="cotm", template="DLL_FCbat")
    for more, want in (({}, 0), ({"enemy": "b41a41d1-0000-4000-8000-000000000001"}, 1), ({"official": True, "paths": []}, 1)):
        got, notes, lost = D.lines(market(tmp, "slot%d%d" % (want, len(more)), [], [dict(slot, **more)], [("DLL_Worm1", old_module("DLL_FCbat", "DLL_Worm1", "w.opd"))]))
        check(len(got) == want and not notes and lost == ({} if want else {("HoDMod_31", "DLL_Worm1"): ""}), "a mod's enemy %s" % ("found by its UUID or without a module: on the official one" if want else "with a slot: keeps its module"), (got, notes, lost))

    m = market(tmp, "loop", [enemy(0, base, "DLL_Ab12C", ai=LOOP), enemy(1, base, "DLL_Ab12D", ai=LOOP)], [entry(0, base, "DLL_Ab12C"), entry(1, base, "DLL_Ab12D", official=True)], old)
    got, notes, lost = D.lines(m)
    check(lost == {("HoDMod_31", "DLL_Ab12C"): ""} and [D.read(x)[0] for x in got] == ["DLL_Ab12D"] and D.read(got[0])[1]["mode"] == 0 and len(notes) == 1,
          "an old AI with a loop without a wait keeps its module; without one it runs as its base, said", (got, notes, lost))

    big = sorted(ce.BOSSES)[:2]
    two = [enemy(0, big[0], "DLL_Ab12C"), enemy(1, big[1], "DLL_Ab12D")], [entry(0, big[0], "DLL_Ab12C"), entry(1, big[1], "DLL_Ab12D")]
    mods = [("DLL_Ab12C", old_module(big[0], "DLL_Ab12C", "a.opd")), ("DLL_Ab12D", old_module(big[1], "DLL_Ab12D", "b.opd"))]
    got, notes, lost = D.lines(market(tmp, "two", *two, mods))
    check(not got and set(lost.values()) == {""}, "two different big bosses with their modules: both keep them", (got, lost))
    got, notes, lost = D.lines(market(tmp, "two_new", *two))
    check(not got and all(" can't be in one level: " in w for w in lost.values()) and len(lost) == 2, "without them: said", (got, lost))
    got, notes, lost = D.lines(market(tmp, "one", [two[0][0]], [two[1][0]], mods[:1]))
    check(len(got) == 1 and not lost, "one of them: on the official module", (got, lost))
    check(not D.crowded([big[0], big[0]]) and D.crowded(big) and not D.crowded([big[0], base]), "crowded: two different ones only")

    m = market(tmp, "bad", [enemy(0, base, "DLL_Ab12C", ai=dict(AI, script="state a:\n  mvoe toward player\n"))], [entry(0, base, "DLL_Ab12C", official=True), {"clone": True, "game_name": "DLL_Zz", "base": 5}, 7])
    got, notes, lost = D.lines(m)
    check(len(got) == 1 and D.read(got[0])[1]["mode"] == 0 and len(notes) == 1 and len(lost) == 1, "an AI with a mistake, a damaged entry: said, no error", (got, notes, lost))
    check(D.lines(os.path.join(tmp, "nothing")) == ([], [], {}), "no installed level: nothing")


def together(tmp):
    print("---- two big bosses in one level, on a game that moves the second")
    big = sorted(ce.BOSSES)
    two = [enemy(k, b, "DLL_Ab%dzC" % k) for k, b in enumerate(big)]
    installed = [entry(k, b, "DLL_Ab%dzC" % k, official=True) for k, b in enumerate(big)]
    with mock.patch.object(D, "together", lambda exe=None: True):
        got, notes, lost = D.lines(market(tmp, "four", two, installed))
        check(len(got) == 4 and not notes and not lost, "copies of all four: each on its official module", (got, notes, lost))
        check(not D.crowded(big) and not any(D.why_own(e, two) for e in two) and not D.clash(two, big), "nothing to build, nothing refused at install")
    with mock.patch.object(toolcaps, "has_feature", lambda name, exe=None: name == "big-bosses-together"):
        check(D.together(), "it says so in its stamp")


def one_mind(tmp):
    """Install (why_own, clash) and the start of the game (lines) decide the same: whose copy needs a module of its own."""
    print("---- who needs a build, at install and at the start")
    count, legion, bat = "DLL_FcDracula", "DLL_Region", "DLL_FCbat"
    kits = {"mod:m/worm": {"template": bat, "official": True}, "mod:m/cerberus": {"template": legion, "official": True},
            "mod:m/lord": {"template": count, "official": True}, "mod:old/cerberus": {"template": legion, "official": False}}
    mod = lambda i, b: {"id": "m%d" % i, "name": b, "base": b}
    real = ce.read_mod_enemy

    def fake(base, *a, **k):
        if base not in kits:
            raise ce.CustomEnemyError("no such mod")
        return kits[base]
    ce.read_mod_enemy = fake
    try:
        dracula = enemy(0, count, "DLL_Ab12C")
        check(D.on_official(dracula, [dracula, mod(1, "mod:m/worm")]) and not D.clash([dracula, mod(1, "mod:m/worm")]), "a boss copy beside a mod's common enemy: nothing to build")
        for m in ("mod:m/cerberus", "mod:old/cerberus"):
            check("big DLC bosses" in D.why_own(dracula, [dracula, mod(1, m)]) and not D.clash([dracula, mod(1, m)]), "beside a mod's copy of Legion (%s): it needs its build, said at install" % m)
        check(D.clash([mod(1, "mod:m/cerberus"), mod(2, "mod:m/lord")]) == [count, legion], "two mods' copies of different ones: refused at install")
        check(D.clash([mod(1, "mod:m/cerberus")], [count]) == [count, legion] and not D.clash([mod(1, "mod:m/cerberus")], [legion]), "a mod's copy beside the official one of another: refused; of the same: fine")
        check(not D.clash([mod(1, "mod:old/cerberus"), mod(2, "mod:m/lord")]) and not D.clash([], [count, legion]) and not D.clash([mod(1, "mod:gone/x"), 5]), "one with a module of its own, none of a mod's, a mod that is gone: not refused here")
        # the same level at the start of the game: the author's copy keeps its build, the mod's runs on the official module
        o = dict(entry(1, "mod:m/cerberus", "DLL_Cerb1"), mod="m", official=True, template=legion, paths=[])
        built = [("DLL_Ab12C", old_module(count, "DLL_Ab12C", "a.opd"))]
        got, notes, lost = D.lines(market(tmp, "mixed", [dracula, mod(1, "mod:m/cerberus")], [entry(0, count, "DLL_Ab12C"), o], built))
        check([D.read(x)[0] for x in got] == ["DLL_Cerb1"] and lost == {("HoDMod_31", "DLL_Ab12C"): ""} and not notes, "and starts so", (got, notes, lost))
        # a variant has no entry of its own in the list, but it runs on the official module
        v = {"id": "v1", "name": "Red Count", "base": count}
        check(D.clash([v, mod(1, "mod:m/cerberus")]) == [count, legion] and not D.clash([v, mod(1, "mod:m/lord")]), "a mod's copy beside a variant of another: refused")
        balore = enemy(0, legion, "DLL_Ab12C")
        got, notes, lost = D.lines(market(tmp, "variant", [balore, v], [entry(0, legion, "DLL_Ab12C"), {"id": "v1", "base": count, "clone": False, "game_name": "dLL_FcDracula"}],
                                          [("DLL_Ab12C", old_module(legion, "DLL_Ab12C", "a.opd"))]))
        check(not got and lost == {("HoDMod_31", "DLL_Ab12C"): ""} and "big DLC bosses" in D.why_own(balore, [balore, v]), "a copy beside a variant of another: keeps its module", (got, lost))
        # a mod's "boss"
        for boss, want in ((True, True), (None, None)):
            o = dict(entry(1, "mod:m/worm", "DLL_Worm1"), mod="m", official=True, template=bat, paths=[], **({"boss": True} if boss else {}))
            got = D.lines(market(tmp, "boss%s" % boss, [mod(1, "mod:m/worm")], [o]))[0]
            check(got and D.read(got[0])[1].get("boss") == want, "a mod's enemy %s" % ("that says it is a boss: it is" if boss else "that says nothing: as the one it copies"), got)
    finally:
        ce.read_mod_enemy = real
    loop = enemy(0, bat, "DLL_Ab12C", ai=LOOP)
    check(D.loops(loop) and "loop without a wait" in D.why_own(loop, [loop]) and not D.loops(enemy(0, bat, "DLL_Ab12C", ai=AI, sounds=[SOUND])), "an old AI with a loop without a wait: needs its build")
    check(not D.loops(enemy(0, bat, "DLL_Ab12C", ai={"mode": "replace", "level": "lua", "lua": "x"})) and not D.loops(enemy(0, bat, "DLL_Ab12C", ai=dict(AI, script="mvoe\n"))) and not D.loops({"base": bat}), "Lua, a mistake, no AI: none of that")
    # write_recipe: refused without a build, with the reason; with one it is carried
    real = toolcaps.has_feature, ce.module_profiles
    toolcaps.has_feature = lambda name, exe=None: name == D.FEATURE
    try:
        for e, words in ((loop, "loop without a wait"), (dict(loop, ai=AI, sounds=[]), None)):
            ce.module_profiles = lambda name, store=None: {}
            dst = os.path.join(tmp, "recipe%d" % bool(words))
            os.makedirs(dst)
            try:
                ce.write_recipe(dst, {"format": ce.RECIPE_FORMAT_MOD, "enemies": [e], "art": {}})
                check(words is None, "a copy without a build is installed" if words is None else "a loop without a build: refused", "not refused")
            except ce.CustomEnemyError as ex:
                check(words is not None and words in str(ex), "a copy with such a loop and no build: refused, with why", ex)
    finally:
        toolcaps.has_feature, ce.module_profiles = real
    m = market(tmp, "odd", [enemy(0, bat, "DLL_Ab12C")], [dict(entry(0, bat, "DLL_Ab12C"), id=[1])])
    check(len(D.lines(m)[0]) == 1, "an installed entry whose id is a list: no error")


def real_installs(tmp):
    """A copy of each DLC enemy put into a package from this PC's DLC files (read only), as Install does for a game with the feature."""
    print("---- installed from the official DLC")
    from hodlib import library, stage
    if P.missing():
        return print("SKIP: missing %s" % P.missing())
    has = toolcaps.has_feature
    toolcaps.has_feature = lambda name, exe=None: name in (D.FEATURE, enemyproxy.FORK_RUNS_FEATURE)
    listing = lambda: sorted((e.name, e.stat().st_mtime_ns) for e in os.scandir(library.CONTENT))   # noqa: E731
    before = listing()

    def one(k):
        base, module = sorted(ce.BASES)[k], "DLL_Q%02dzC" % k
        top = os.path.join(tmp, "real%d" % k)
        dst = os.path.join(top, "HoDMod_31")
        e = dict(enemy(0, base, module, ai=dict(AI, script="state a:\n  turn\n  wait 0.5\n  goto a\n")), art={"scale": 1.5} if base in P.SCALED else {})
        try:
            for f, text in (("000info/package31.dat", b"PackageInfo\r\n"),):
                os.makedirs(os.path.dirname(os.path.join(dst, f)))
                with open(os.path.join(dst, f), "wb") as h:
                    h.write(text)
            clean = ce.check_project({"custom_enemies": [e]})[0]
            _, recipe = ce.placeholders({"custom_enemies": clean, "normal": {"enemies": [{"name": "@e0"}]}})
            os.makedirs(os.path.join(dst, "data", "stage"))
            with open(os.path.join(dst, "data", "stage", "stage31_00_set.dat"), "wb") as h:
                h.write(stage.SetFile(players=[(10, 10)], enemies=[stage.Enemy(5, 5, ce.PLACEHOLDER % 0)]).serialize())
            ce.write_recipe(dst, recipe)
            out = ce.finalize(dst, 31, library.CONTENT)
            got, notes, lost = D.lines(top)
            code = [f for _, _, fs in os.walk(dst) for f in fs if f.lower().endswith(".dll")]
            d = D.read(got[0])[1] if got else {}
            files = [os.path.isfile(os.path.join(dst, *to.split("/"))) for _from, to in d.get("paths") or []]
            ok = len(got) == 1 and not notes and not lost and not code and d["base"] == base and d["mode"] == 2 and all(files) and D.read(got[0])[0] == out[0]["game_name"]
            return base, ok, bool(files), (notes, lost, code, d.get("paths"), files)
        except Exception as ex:   # noqa: BLE001 (each enemy's own answer)
            return base, False, False, repr(ex)
        finally:
            shutil.rmtree(top, ignore_errors=True)
    try:
        with ThreadPoolExecutor(4) as ex:
            res = list(ex.map(one, range(len(ce.BASES))))
    finally:
        toolcaps.has_feature = has
    bad = [r for r in res if not r[1]]
    check(len(res) == 40 and not bad, "a copy of each of the 40: no code in the package, its pictures where its line says, one line at the start", bad[:4])
    print("     with pictures under names of their own: %d; without: %s" % (sum(r[2] for r in res), ", ".join(r[0] for r in res if not r[2]) or "none"))
    check(listing() == before, "the official files stay as they are")


def without(tmp):
    print("---- a game with the feature and one without")
    base = "DLL_FCzombi"
    m = market(tmp, "game", [enemy(0, base, "DLL_Ab12C", ai=AI, sounds=[SOUND])], [entry(0, base, "DLL_Ab12C", official=True, tag="Tag12")])
    real = toolcaps.has_feature
    try:
        got = D.lines(m)[0]
        text, _ = enemyproxy.base_clone_settings(m, any_number=True, runs=True, scripts=True, official=got)
        check([ln for ln in text.splitlines() if ln.startswith("dlccopy ")] == got and text.splitlines()[-1] == got[-1], "the lines come last in baseclones.txt", text)
        lua = {"mode": "replace", "level": "lua", "lua": 'local copy = hod.enemy("copy")\ncopy.first = "a"\n\nfunction copy.states.a(me)\n  local names = {"a", "b"}\n  me:wait(0.5)\n  if #names == 2 then me:turn() end\nend\n'}
        toolcaps.has_feature = lambda name, exe=None: name == D.FEATURE
        clean, src, blob = enemyai.check(lua, base)
        check(clean["lua"] == lua["lua"] and src == "" and blob == b"", "Lua the old engine has no words for: fine with the feature", clean)
        toolcaps.has_feature = lambda name, exe=None: name == clonescript.FEATURE
        try:
            enemyai.check(lua, base)
            check(False, "without it: refused with its line", "not refused")
        except enemyai.ScriptError as e:
            check("can't run this line yet" in str(e), "without it: refused with its line", e)
        # (Preview in game of a copy whose build an update of OpenHoD made useless)
        em = importlib.import_module("editor.enemymaker")
        e = enemy(0, base, "DLL_Ab12C", ai=AI, kind="clone")
        for official in (True, False):
            with mock.patch.object(toolcaps, "has_feature", lambda name, exe=None: official and name == D.FEATURE), \
                    mock.patch.object(em.enemylib, "load", lambda eid: e), mock.patch.object(em.enemylib, "other_sdk", lambda name, prof: True), \
                    mock.patch.object(em.enemyproxy, "runtime_of", lambda exe: ("rexruntime.dll", "hodfork")), mock.patch.object(em, "_game_running", lambda: False), \
                    mock.patch.object(ce, "module_profiles", lambda name, store=None: {"hodfork": tmp}):
                try:
                    em.preview_check({"id": "x"})
                    got = ""
                except ValueError as ex:
                    got = str(ex)
            check(got == ("" if official else em.OTHER_SDK_AGAIN), "an old build of it: %s" % ("not needed, tried in the game" if official else "it has to be built again"), got)
    finally:
        toolcaps.has_feature = real


def main(argv):
    files, quick = "--files" in argv, "--quick" in argv
    randoms = int(argv[argv.index("--random") + 1]) if "--random" in argv else 2
    only = [a for i, a in enumerate(argv) if not a.startswith("--") and (not i or argv[i - 1] != "--random")]
    tmp = tempfile.mkdtemp(prefix="hod_dlccopies_")
    try:
        if not only:
            with mock.patch.object(D, "together", lambda exe=None: False):   # (not what the game of this PC can do)
                lines(tmp)
                one_mind(tmp)
            together(tmp)
            real_installs(tmp)
            without(tmp)
        proof(only, files, randoms, quick)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
