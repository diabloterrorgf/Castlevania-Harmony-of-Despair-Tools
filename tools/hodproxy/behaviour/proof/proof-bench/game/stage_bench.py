"""Stages the proof-bench mods for a game run (never launches the game).

Needs `python -I tools/hodproxy/tests/harness/bh_proof.py setup` done first (the game copy recomps/wrexxial/game_bhproof with the
dev proxy, and tools/hodproxy/tests/harness/out/proof_state.json naming its feature data root). Run it only with the test lock
held (it writes into that feature data folder, which belongs to the game copy).

  python -I stage_bench.py            show what it would do (a dry run: nothing is written)
  python -I stage_bench.py --go [--set key=value ...] [--state PATH]
        copies bench-lua and bench-wasm (and bench-compiled when it has a behaviour.txt) into <root>/behaviour/,
        applies the --set overrides to each settings.json (e.g. --set reps=4 --set window_frames=600), and writes one
        env file per variant next to the state file: tools/hodproxy/tests/harness/out/bench_env_<variant>.json (the engine's
        feature-data root, the redirects and HOD_BEHAVIOUR=<variant>). Prints the play_chapter command for each.
  --state PATH   another proof_state.json (tests)
  --timing N     also sets HOD_BH_TIMING=N in the env files: the proxy logs each mod's handler CPU per tier every N
                 stage frames (bh_tiertime.h; the in-game B5 number at the 60 fps cap). Read with timing_report.py

  python -I stage_bench.py run <variant>
        launches the game copy for that variant (the game-test runner's call: the user's OK and the lock first), as
        bh_proof.py's run() does: play_chapter.main() in-process with --start-env bench_env_<variant>.json."""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROOF_BENCH = os.path.normpath(os.path.join(HERE, ".."))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", ".."))
OUT = os.path.join(ROOT, "tools", "hodproxy", "tests", "harness", "out")
COPY = os.path.join(ROOT, "recomps", "wrexxial", "game_bhproof")
EXE = os.path.join(COPY, "harmonyrecomp.exe")
VARIANTS = ("bench-lua", "bench-wasm", "bench-compiled")


def launch(variant):
    """Starts the game copy for one variant as bh_proof.py run() does (in-process, so the --launch JSON is built by
    json.dumps): chapter 1, Shanoa (no glyph priming: the bench needs only a live player). Returns when the stage has
    started; close the game by its PID afterwards. ONLY with the user's OK and the lock."""
    env_file = os.path.join(OUT, "bench_env_%s.json" % variant)
    if not os.path.exists(env_file):
        sys.exit("no %s: run stage_bench.py --go first" % env_file)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from hodlib import enemyproxy
    enemyproxy.PROXY = os.path.join(OUT, "proxy", "dxgi.dll")
    import play_chapter
    sys.argv = ["play_chapter.py", "--number", "1", "--character", "5", "--exe", EXE, "--start-env", env_file,
                "--launch", json.dumps([EXE, "--user_data_root=" + os.path.join(COPY, "user")])]
    play_chapter.main()


def main():
    a = sys.argv[1:]
    if a[:1] == ["run"]:
        if len(a) != 2 or a[1] not in VARIANTS:
            sys.exit(__doc__)
        return launch(a[1])
    go, overrides, state_path, timing = False, {}, os.path.join(OUT, "proof_state.json"), 0
    while a:
        x = a.pop(0)
        if x == "--go":
            go = True
        elif x == "--set":
            k, v = a.pop(0).split("=")
            overrides[k] = int(v)
        elif x == "--state":
            state_path = a.pop(0)
        elif x == "--timing":
            timing = int(a.pop(0))
            if not 1 <= timing <= 36000:
                sys.exit("--timing: 1-36000 frames")
        else:
            sys.exit(__doc__)
    if not os.path.exists(state_path):
        sys.exit("no %s: run `python -I tools/hodproxy/tests/harness/bh_proof.py setup` first" % state_path)
    st = json.load(open(state_path))
    beh = os.path.join(st["root"], "behaviour")
    variants = [v for v in VARIANTS if os.path.exists(os.path.join(PROOF_BENCH, v, "behaviour.txt"))]
    for v in variants:
        if v != "bench-lua" and not os.path.exists(os.path.join(PROOF_BENCH, v, "main.wasm")):
            sys.exit("%s has no main.wasm: run offline/../build.cmd" % v)
    print("feature data root:", st["root"])
    print("overrides:", overrides or "(none: settings.json as committed)")
    print("handler timing:", "every %d frames (HOD_BH_TIMING)" % timing if timing else "off")
    for v in variants:
        env = {"HOD_FEATURE_DATA": st["root"], "HOD_BEHAVIOUR": v}
        if st.get("redirects"):
            env["HOD_REDIRECTS"] = st["redirects"]
        if timing:
            env["HOD_BH_TIMING"] = str(timing)
        env_file = os.path.join(OUT, "bench_env_%s.json" % v)
        print("%s -> %s (env file %s)" % (v, os.path.join(beh, v), env_file))
        if go:
            dst = os.path.join(beh, v)
            shutil.rmtree(dst, ignore_errors=True)
            os.makedirs(dst)
            for f in os.listdir(os.path.join(PROOF_BENCH, v)):
                if f.endswith((".txt", ".json", ".lua", ".wasm")):
                    shutil.copy2(os.path.join(PROOF_BENCH, v, f), dst)
            sp = os.path.join(dst, "settings.json")
            s = json.load(open(sp))
            s.update(overrides)
            json.dump(s, open(sp, "w"))
            json.dump(env, open(env_file, "w"))
    print("launch each variant in turn with: stage_bench.py run <variant> (user's OK + the lock; close the game between runs)")
    if not go:
        print("(dry run: nothing written; add --go)")


if __name__ == "__main__":
    main()
