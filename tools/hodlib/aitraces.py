"""Frozen traces of the old AI engine (docs/research/SCRIPT_ENEMIES_STEP12_LIST.md, D7): what the bytecode interpreter and the engine
that was built into a DLC enemy's copy did, frame by frame, in the made-up games of tools/enemyrun. With them the converter
(enemylua.py) and today's engines can be held against the old ones after those are gone.

  replay("converter" | "base_copies" | "dlc_copies")   -> [(name, same?, text)]: today's converter and engine alone, against the trace
  py -3 -m hodlib.aitraces replay [GROUP ..]            the same, one line for each that differs
  py -3 -m hodlib.aitraces record GROUP                 writes a trace again. Only while the old engine is there, and only when every
                                                        case is the same in both

A trace (tools/enemyrun/traces/GROUP.xz) holds a line of JSON, then the tapes (tools/enemyrun/tape.h) one after the other. The JSON
has all a case needs besides today's code: the old script's text, the names of its states and values in the old order, its enemy, the
lengths. So nothing of the old language but its reader and the converter is needed for a replay. No file of the game is in a trace.

A change of today's engine on purpose makes a trace differ. While the old engine is there: change both, record again. Afterwards: look
at each difference, then take the case out of the trace by its name (drop) with a word in WHY.txt beside it; never record from
today's engine, which would prove nothing."""
import hashlib
import json
import lzma
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

from . import enemyai, enemyclone, enemylua, enemyrun, library, soundnames

FOLDER = os.path.join(enemyrun.TOOLS, "enemyrun", "traces")
GROUPS = ("converter", "base_copies", "dlc_copies")
FORMAT = 1
JOBS = 4
MODES = {"original": 0, "extend": 1, "replace": 2}


def path(group):
    return os.path.join(FOLDER, group + ".xz")


def read(group):
    """(the JSON's dict, [each case's tape])."""
    with lzma.open(path(group), "rb") as f:
        head = json.loads(f.readline())
        data = f.read()
    if head.get("format") != FORMAT or head.get("group") != group:
        raise enemyrun.RunError("%s is no trace these tools can read" % path(group))
    tapes, at = [], 0
    for c in head["cases"]:
        tapes.append(data[at:at + c["bytes"]])
        at += c["bytes"]
    if at != len(data):
        raise enemyrun.RunError("%s is damaged" % path(group))
    return head, tapes


def write(group, head, tapes):
    os.makedirs(FOLDER, exist_ok=True)
    text = json.dumps(dict(head, format=FORMAT, group=group), ensure_ascii=True, sort_keys=True).encode("ascii") + b"\n"
    with open(path(group) + ".tmp", "wb") as f:
        f.write(lzma.compress(text + b"".join(tapes), preset=9 | lzma.PRESET_EXTREME))
    os.replace(path(group) + ".tmp", path(group))


def drop(group, names):
    """Takes cases out of a trace (one that today's engine no longer has to be like: say why in traces/WHY.txt)."""
    head, tapes = read(group)
    keep = [i for i, c in enumerate(head["cases"]) if c["name"] not in names]
    if len(head["cases"]) - len(keep) != len(set(names)):
        raise ValueError("not every one of these is in the trace")
    write(group, dict(head, cases=[head["cases"][i] for i in keep]), [tapes[i] for i in keep])


# ------------------------------------------------------------------------------------------------ replay
def rows(c, folder, n, tape, lua=None, most=None):
    """The rows of one case for a replay: the converter's Lua of the old text, as it is today (or `lua` in its place). most: no
    more of its seeds than these (a copy's; the converter's lives are read one after the other)."""
    new = enemylua.convert(c["src"], c["id"], anims=c["anims"], base=c["base"], sounds=c["sounds"], own_shots=c["own_shots"] and {
        k: tuple(v) for k, v in c["own_shots"].items()})
    out = [["case", c["name"]]]
    out += enemyrun.Script(lua(new.lua) if lua else new.lua, c["id"], c["anims"] or (), c["sounds"] or (), (), enemylua.base_settings(c["base"])).rows(folder, "%d" % n)
    states, values = {s: i for i, s in enumerate(c["states"])}, {v: i for i, v in enumerate(c["values"])}
    out += [["state", states[old], name, int(enter)] for old, name, enter in new.states]
    out += [["value", values[old], name, kind] for old, name, kind in new.values]
    out += [["ownshot", s] for s in c["own_shots"] or ()]
    if "class" in c:
        out.append(["copy", *c["class"]])
    if "dlc" in c:
        d = c["dlc"]
        box, walk = enemyclone.fly_box(c["base"], d["scale"]), enemyclone.walk_box(c["base"], d["scale"]) or (0, 0, 0, 0)
        out.append(["dlc", c["base"], MODES[d["mode"]], "-", d["gravity"] or 0, "TAG1" if d["bank"] else "-", d["bank"], 1 if d["boss"] else -1, "-", *box, *walk, d["bank_at"]])
    p = os.path.join(folder, "%d.tape" % n)
    with open(p, "wb") as f:
        f.write(tape)
    few = most and most < c["seeds"]
    return out + [["replay", most if few else c["seeds"], c["frames"], c["each"], p, len(c["states"])] + (["part"] if few else [])]


def files_of(images):
    """{name: the start of its SHA-256} of the game's code and the DLC enemies' modules a trace of DLC copies was made with."""
    out = {}
    for n, _at, p in images:
        with open(p, "rb") as f:
            out[n] = hashlib.sha256(f.read()).hexdigest()[:16]
    return out


def _start(cmd, cwd, env=None, timeout=900):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL, creationflags=enemyrun._NO_WINDOW, timeout=timeout, env=env)
    except subprocess.TimeoutExpired:
        raise enemyrun.RunError("the replay took over %d s" % timeout) from None
    out = []
    for ln in r.stdout.decode("utf-8", "replace").split("\n"):
        w = ln.split("\t", 2)
        if w[0] in ("same", "DIFFERENT"):
            out.append((w[1], w[0] == "same", w[2]))
        elif out and ln:
            out[-1] = (out[-1][0], out[-1][1], out[-1][2] + "\n" + ln)
    return out, "code %s: %s" % (r.returncode, r.stderr.decode("utf-8", "replace")[-300:])


def replay(group, only=None, lua=None, moved=0, program=None, most=None):
    """[(name, same?, text)]. only: a part of a name, or a function of a case. lua: a function of the converter's Lua, to break it.
    moved: a DLC enemy's module that far from its own base. most: rows'. program: another build of the runner or of dlcproof's program."""
    head, tapes = read(group)
    some = [(c, t) for c, t in zip(head["cases"], tapes) if not only or (only(c) if callable(only) else only in c["name"])]
    env, first, verb = None, [], {"converter": ["compare"], "base_copies": ["copies"], "dlc_copies": []}[group]
    if group == "dlc_copies":
        from . import dlcproof
        lost = dlcproof.missing()
        if lost:
            raise enemyrun.RunError("missing: %s" % lost)
        program = program or dlcproof.exe()
        imgs = dlcproof.images(moved)
        here = files_of([i for i in imgs if "+" not in i[0]])
        other = sorted(n for n, h in head["files"].items() if here.get(n) != h)
        if other:   # (their bytes are in the traces' hashes: nothing could be the same)
            raise enemyrun.RunError("another version of the game's files than the trace was made with: %s" % ", ".join(other[:4]))
        first += [["image", n, "%X" % a, p] for n, a, p in imgs]
        env = dict(os.environ, HOD_DLC_MOVED="%X" % moved)
    program = program or enemyrun.exe()
    lots = [some[k::JOBS] for k in range(JOBS)]

    def one(lot):
        if not lot:
            return []
        with tempfile.TemporaryDirectory(prefix="hodenemy_") as tmp:
            all_rows = [["soundnames", soundnames.names_file(tmp)]] + first
            for n, (c, t) in enumerate(lot):
                all_rows += rows(c, tmp, n, t, lua, most if group != "converter" else None)
            p = os.path.join(tmp, "cases.txt")
            enemyrun._write(p, all_rows)
            got, end = _start([program, *verb, p], tmp, env)
        if len(got) != len(lot):
            raise enemyrun.RunError("the replay stopped after %d of %d (%s)" % (len(got), len(lot), end))
        return got
    with ThreadPoolExecutor(JOBS) as ex:
        res = list(ex.map(one, lots))
    return [res[i % JOBS][i // JOBS] for i in range(len(some))]


# ------------------------------------------------------------------------------------------------ record (while the old engine is there)
def about(c, seeds, frames, each):
    """A Case's part of the JSON."""
    return {"name": c.name, "src": c.src, "id": c.id, "base": c.base, "anims": list(c.anims) if c.anims else None, "sounds": list(c.sounds) if c.sounds else None,
            "own_shots": {k: list(v) for k, v in c.own_shots.items()} if c.own_shots else None, "states": list(c.meta["states"]), "values": list(c.meta["variables"]),
            "seeds": seeds, "frames": frames, "each": each}


def record(group, parts, may_differ=lambda name, text: False, files=None):
    """parts: [([enemyrun.Case], seeds, frames, each, [what a case has in the JSON besides] | None, run)], run(tapes): the comparison
    with a tape for each (a list of paths) -> its answers. may_differ: a case that differs for a known reason is left out, and
    its name is in the JSON ("left_out"). files: files_of the game's."""
    about_all, tapes, out = [], [], {}
    for cases, seeds, frames, each, extra, run in parts:
        with tempfile.TemporaryDirectory(prefix="hodtapes_") as tmp:
            paths = [os.path.join(tmp, "%d.tape" % i) for i in range(len(cases))]
            res = run(paths)
            bad = [(n, t) for n, same, t in res if not same and not may_differ(n, t)]
            if bad:
                raise enemyrun.RunError("%d cases differ, nothing is written: %s" % (len(bad), bad[:2]))
            for i, (n, same, t) in enumerate(res):
                if not same:
                    out[n] = t.split("\n")[0][:200]
                    continue
                with open(paths[i], "rb") as f:
                    tapes.append(f.read())
                about_all.append(dict(about(cases[i], seeds, frames, each), bytes=len(tapes[-1]), **(extra[i] if extra else {})))
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=enemyrun.ROOT, capture_output=True, text=True, creationflags=enemyrun._NO_WINDOW)
    write(group, dict({"made_from": r.stdout.strip(), "cases": about_all, "left_out": out}, **({"files": files} if files else {})), tapes)
    return len(tapes), sum(map(len, tapes)), os.path.getsize(path(group))


def main(argv):
    if argv[:1] == ["replay"]:
        failed = 0
        for g in argv[1:] or GROUPS:
            res = replay(g)
            bad = [(n, t) for n, same, t in res if not same]
            failed += len(bad)
            print("%s: %d cases, %d different" % (g, len(res), len(bad)))
            for n, t in bad:
                print("  %s: %s" % (n, t[:600]))
        return 1 if failed else 0
    if argv[:1] == ["record"] and len(argv) == 2 and argv[1] in GROUPS:
        from . import test_aitraces
        print("%s: %d cases, %d bytes, %d in the file" % ((argv[1],) + test_aitraces.record(argv[1])))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
