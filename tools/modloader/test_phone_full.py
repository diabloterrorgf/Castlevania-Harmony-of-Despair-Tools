"""The storage runs out in the middle of making the game's program on the device (phone_code.py), or on a PC (pc_code.py): the player is told so, and
how much is missing; what is compiled stays. With made-up programs in the compiler's place: no game, no kit.

  py -3 -I tools/modloader/test_phone_full.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import pc_code  # noqa: E402
import phone_code as P  # noqa: E402

FAILS, MB = [], 1 << 20
SAYS = {"compiler": "fatal error: error in backend: IO failure on output stream: No space left on device", "linker": "ld.lld: error: failed to open libx.so: No space left on device",
        "windows": "lld-link: error: failed to write output: there is not enough space on the disk.", "windows2": "lld-link: error: failed to write output: no space on device", "mistake": "a.cpp:3: error: expected ';'", "nothing": ""}


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def failing(kind, tmp, says, free, code=1, made=0):
    """A build whose one step says this and fails. free: the storage left at each look. made: bytes compiled before it. -> (its words, its log, the objects there)"""
    top = tempfile.mkdtemp(dir=tmp)
    kit = os.path.join(top, "kit")
    os.makedirs(kit)
    with open(os.path.join(kit, "recipe.json"), "w", encoding="utf-8") as f:
        json.dump({"space": 700 * MB, "modules": [], "main": {"folder": "main"}, "stamp": "x"}, f)
    looks = list(free)
    b = kind(top, kit, top, {}, jobs=1, free=lambda: looks.pop(0) if len(looks) > 1 else looks[0])
    os.makedirs(b.objects)
    with open(os.path.join(b.objects, "done.o"), "wb") as f:
        f.truncate(made)
    for n in ("half.o.part", "half.o.part-1a2b.tmp"):
        with open(os.path.join(b.objects, n), "wb") as f:
            f.truncate(50 * MB)
    b.modules, b.key, b.done, b.plan, b._translate = lambda: [], lambda modules: "k", lambda: None, lambda modules: {}, lambda modules: None
    script = "import os, sys; sys.stdout.write(%r); sys.stdout.flush(); os._exit(%d)" % (says, code)
    b._compile = lambda folders, update: b._all([("dllAlucard", [sys.executable, "-I", "-c", script], 1, lambda: None)], "compiling", 0, 900)
    b.folders = lambda modules: []
    try:
        b.run()
        return None, "", []
    except P.CodeError as e:
        return str(e), e.log, os.listdir(b.objects)


def main():
    with tempfile.TemporaryDirectory(prefix="phonefull_") as tmp:
        lots = 2000 * MB
        for kind, full in ((P.Code, "the device is full"), (pc_code.Code, "the drive is full")):
            for name in ("compiler", "linker", "windows", "windows2"):
                text, log, there = failing(kind, tmp, SAYS[name], [lots, lots, 300 * MB])
                check(text and text.startswith(full + ": free ") and "MB more" in text and "failed at" not in text and SAYS[name] in log and there == ["done.o"],
                      "%s, the %s says so: %s" % (kind.__module__, name, text))
            text, log, _there = failing(kind, tmp, SAYS["nothing"], [lots, lots, 0])
            check(text and text.startswith(full), "%s, no word from the program and nothing free: %s" % (kind.__module__, text))
            text, log, _there = failing(kind, tmp, SAYS["mistake"], [lots])
            check(text == "making the program failed at dllAlucard" and SAYS["mistake"] in log, "%s, another fault with room enough stays what it is: %s" % (kind.__module__, text))
        first, second = (int(failing(P.Code, tmp, SAYS["linker"], [lots, lots, 0], made=n)[0].split("free ")[1].split(" MB")[0]) for n in (0, 200 * MB))
        check(first - second == 200, "what is compiled is not asked for again: %d MB, then %d" % (first, second))
        text, _log, _there = failing(P.Code, tmp, SAYS["linker"], [lots, lots, lots])
        check(text.startswith("the device is full: free some space"), "room again when it is looked at: no number: %s" % text)
        text, _log, _there = failing(P.Code, tmp, "", [lots, lots, 0], code=137)
        check(text == P.Code.ENDED, "ended by Android: said as before: %s" % text)
        text, _log, _there = failing(P.Code, tmp, "", [100 * MB])
        check(text.startswith("there isn't enough space on this device: "), "too little before it begins: said as before: %s" % text)
    print("\n%s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
