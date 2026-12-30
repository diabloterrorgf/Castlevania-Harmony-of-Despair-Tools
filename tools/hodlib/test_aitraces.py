"""Suite of the frozen traces of the old AI engine (aitraces.py; docs/research/SCRIPT_ENEMIES_STEP12_LIST.md, D7).

    py -3 tools/hodlib/test_aitraces.py [--without-old]

  * what is in them: the 85 presets, every base-game enemy with an AI of its own, all 40 DLC enemies;
  * today's converter and engines do what the old ones did, frame by frame, with nothing but the traces;
  * a script that does something else, and a damaged trace, are seen;
  * --without-old: both programs are built with the old engine left out (HOD_OLD_AI=0) and replay the same.
Without the script runner, or this PC's DLC files for the third, that part is skipped; all of it in the public snapshot, which has no
traces (publish/publish_snapshot.py TEST_RECORDS)."""
import lzma
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)

from hodlib import aioriginals, aitraces as T, customenemies as ce, enemyclone, enemyrun as R   # noqa: E402

FAILS = []


def check(ok, what, more=""):
    if not ok:
        FAILS.append(what)
    print(("ok   " if ok else "FAIL ") + str(what) + ("" if ok or not more else "\n" + str(more)[:1800]))


# ------------------------------------------------------------------------------------------------ writing them (the old engine is needed)
def record(group):
    """As much as the tests beside the old engine compare: test_enemylua, test_clonescript, test_dlccopies."""
    from hodlib import dlcproof as P, enemylua as C, test_clonescript, test_dlccopies, test_enemylua as E
    if group == "converter":
        def cases(rows):
            return [R.Case(name, src, "enemy", base, sounds, own, C.base_anims(base) or None) for name, src, base, sounds, own in rows]
        real, rand = cases(E.every_script()), cases(E.randoms(300))
        loops = {c.name for c in real if any(t == C.LOOP_NOTE for _, t in c.new.notes)}   # (the old cut after 2,000 steps)

        def known(name, text):   # (E.same: and numbers that grow without an end, an angle of 180 that is -180)
            return name in loops or name.startswith("random ")
        return T.record(group, [(real, 6, 400, 6, None, lambda p: R.compare(real, 6, 400, tapes=p)), (rand, 3, 120, 3, None, lambda p: R.compare(rand, 3, 120, tapes=p))], known)
    if group == "base_copies":
        cases, classes, _ = test_clonescript.proof_cases()
        return T.record(group, [(cases, 8, 2400, 0, [{"class": list(k)} for k in classes], lambda p: R.compare(cases, 8, 2400, copies=classes, tapes=p))])
    copies, _ = test_dlccopies.proof_copies()
    extra = [{"dlc": {"mode": c.mode, "gravity": c.gravity, "bank": len(c.sounds), "boss": c.made_boss(), "scale": c.scale, "bank_at": c.bank_at}} for c in copies]
    return T.record(group, [([c.case for c in copies], 6, 1800, 0, extra, lambda p: P.compare(copies, 6, 1800, tapes=p))], files=T.files_of(P.images()))


# ------------------------------------------------------------------------------------------------ the traces
def contents():
    print("---- what is in them")
    heads = {g: T.read(g)[0]["cases"] for g in T.GROUPS}
    presets = {os.path.basename(p)[:-5] for p in aioriginals.files()}
    names = {c["name"] for c in heads["converter"]}
    check(len(presets) == 85 and presets <= names, "the %d presets, each from the start and from each of its states" % len(presets), presets - names)
    lost = T.read("converter")[0]["left_out"]
    check(sum(n.startswith("starting point ") for n in names) >= 30 and "Snort" in names and sum(n.startswith("random ") for n in names) == 300 and
          sum(bool(re.search(r":\d+$", n)) for n in names) >= 20, "the starting points, Snort, those in tests and documents, random scripts of the whole language: %d in all" % len(names))
    check(len(lost) <= 3, "left out, for they differed for a known reason: %s" % (", ".join(sorted(lost)) or "none"), lost)
    from hodlib import clonescript, enemylua
    want = set()
    for p in aioriginals.files():
        import json
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        if clonescript.is_copy(d["base"]) and all(t != enemylua.LOOP_NOTE for _, t in enemylua.convert(d["script"], "copy", anims=enemylua.base_anims(d["base"]), base=d["base"]).notes):
            want |= {(d["base"], m) for m in ce.basegame_modes(d["base"]) if m != "original"}
    got = {(c["base"], {1: "extend", 2: "replace"}[c["class"][1]]) for c in heads["base_copies"]}
    check(got == want, "%d cases of %d base-game enemies: beside their own AI and in its place" % (len(got), len({b for b, _ in got})), got ^ want)
    modes = {}
    for c in heads["dlc_copies"]:
        modes.setdefault(c["base"], set()).add(c["dlc"]["mode"])
    check(set(modes) == set(enemyclone.THINK) and len(modes) == 40 and all(m == {"original", "extend", "replace"} for m in modes.values()),
          "%d copies of all 40 DLC enemies: beside their own AI, in its place and without one" % len(heads["dlc_copies"]), modes)
    check(any(c["dlc"]["gravity"] for c in heads["dlc_copies"]) and any(c["dlc"]["boss"] for c in heads["dlc_copies"]) and any(c["dlc"]["bank"] for c in heads["dlc_copies"]) and
          any(c["dlc"]["scale"] != 1 for c in heads["dlc_copies"]), "also with gravity, sounds and a size of their own, and made a boss")


def old_words(lua):
    """`move path` did nothing for a DLC enemy in the old engine; now it follows its path, and stands without one (T-recomp-fork-paths-dlc)."""
    return re.sub(r"me:follow_path\([^()]*(?:\([^()]*\)[^()]*)*\)", "do end", lua)


def replays(programs=None):
    programs = programs or {}
    for g in T.GROUPS:
        print("---- %s%s" % (g, " (built without the old engine)" if programs else ""))
        if g == "dlc_copies":
            from hodlib import dlcproof
            if dlcproof.missing():
                print("SKIP: missing %s" % dlcproof.missing())
                continue
        try:
            res = T.replay(g, lua=old_words if g == "dlc_copies" else None, program=programs.get(g))
        except R.RunError as e:   # (other game files than the trace's, a program that can't be built)
            check(False, "it can be replayed", e)
            continue
        bad = [(n, t) for n, same, t in res if not same]
        check(res and not bad, "%d cases: as the old engine did it, in every frame" % len(res), "\n".join("%s: %s" % b for b in bad[:4]))
        if programs:
            continue
        # one that does something else
        turned = lambda lua: lua.replace("me:walk_toward(", "me:walk_away(")   # noqa: E731
        walks = [c["name"] for c in T.read(g)[0]["cases"] if "move toward" in c["src"]][:3]
        got = [T.replay(g, lambda c, n=n: c["name"] == n, turned)[0] for n in walks]
        check(got and any(not same for _, same, _ in got), "a script that walks the other way: seen", got)
        if g == "dlc_copies":
            res = T.replay(g, lambda c: "random" not in c["name"] or c["base"] in ce.BOSSES, old_words, moved=0x05340000, most=1)
            bad = [(n, t) for n, same, t in res if not same]
            check(res and not bad, "%d of them with their module somewhere else: the same" % len(res), "\n".join("%s: %s" % b for b in bad[:4]))


def damaged(tmp):
    print("---- a damaged trace")
    real = T.FOLDER
    try:
        head, tapes = T.read("base_copies")
        T.FOLDER = tmp
        short = [t[:len(t) // 2] if not i else t for i, t in enumerate(tapes[:2])]
        T.write("base_copies", {"cases": [dict(c, bytes=len(t)) for c, t in zip(head["cases"], short)]}, short)
        got = T.replay("base_copies")
        check([same for _, same, _ in got] == [False, True] and "tape ends" in got[0][2], "a tape that ends too early: said", got)
        got = T.replay("base_copies", most=1)
        check([same for _, same, _ in got] == [True, True], "its first seed alone: the same", got)
        other = bytearray(tapes[0])
        other[len(other) // 2] ^= 1
        T.write("base_copies", {"cases": [dict(head["cases"][0], bytes=len(other))]}, [bytes(other)])
        got = T.replay("base_copies")
        check([same for _, same, _ in got] == [False], "one changed bit: seen", got)
        T.write("base_copies", {"cases": [dict(c) for c in head["cases"][:2]]}, tapes[:2])
        T.drop("base_copies", [head["cases"][0]["name"]])
        check([c["name"] for c in T.read("base_copies")[0]["cases"]] == [head["cases"][1]["name"]] and T.read("base_copies")[1] == [tapes[1]], "a case taken out")
        with open(T.path("base_copies"), "wb") as f:
            f.write(lzma.compress(b'{"format": 9}\n'))
        try:
            T.read("base_copies")
            check(False, "another format: refused", "read")
        except R.RunError as e:
            check("no trace" in str(e), "another format: refused", e)
    finally:
        T.FOLDER = real


def without_old(tmp):
    """Both programs with the old engine left out, as step 12 leaves them."""
    from hodlib import dlcproof
    out = {"converter": R.build(os.path.join(tmp, "run"), old=False)}
    out["base_copies"] = out["converter"]
    if not dlcproof.missing():
        out["dlc_copies"] = dlcproof.exe(old=False)
    replays(out)


def main(argv):
    if not os.path.isdir(T.FOLDER):
        print("SKIP: no traces here (%s): the public snapshot has none" % T.FOLDER)
        return 0
    tmp = tempfile.mkdtemp(prefix="hod_aitraces_")
    try:
        contents()
        try:
            R.exe()
        except R.RunError as e:
            print("SKIP the replays: %s" % e)
        else:
            replays()
            damaged(tmp)
            if "--without-old" in argv:
                without_old(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
