"""The player's Xbox 360 packages in OpenHoD's Android app: phone.py's commands game_look and game_build.

The app's screen (FilesActivity.java, PickedFolder.java) opens the files of the folder the player chose and hands them over open: Android gives no
paths there. ARGUMENT is JSON: {"files": [{"name", "fd", "size"}]}; this side closes them.
  game_look    {"ok", "text": one line, "lines": [for the player], "ready": a build has something to do, "missing": bool}
  game_build   unpacks what is new: the game with title update 2, DLC. {"ok", "text", "stopped"}
An app without the game's program gives two more things, "kit" and "lib": then the program is made too, after the files, whenever
it isn't there for exactly the files in place (phone_code.py).
While it builds it writes PROGRESS ({"done", "whole", "what", "bytes": they are bytes}) and looks for the file STOP, both in the app's folder."""
import json
import os
import sys
import time

LONG = ("The game's program is made on this device from your files. This takes from 10 minutes to an hour and a half, once. "
        "A few minutes after it began, this page says how long is left.")
AGAIN = "%d of %d parts of the game's program have to be made. The rest stays as it is."
NONE = "All parts of the game's program stay as they are. They only have to be put together again."
PROGRESS, STOP = ".build_progress", ".build_stop"
UNDONE = ".program_undone"   # (there while the program lacks something of the files in place: OwnProgram.java then looks before it plays)


def _state(folder):
    """What is in place: the game's and the update's package, {} when the game isn't there or came another way."""
    from hodlib import gamepackages as G
    try:
        with open(os.path.join(folder, "assets", G.STATE), encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    there = os.path.isfile(os.path.join(folder, "assets", "default.xex"))
    return state if there and isinstance(state, dict) else {}


def _write(folder, name, value):
    path = os.path.join(folder, name)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(value, f)
    os.replace(path + ".new", path)


def _drop(folder, name):
    try:
        os.remove(os.path.join(folder, name))
    except FileNotFoundError:
        pass


def _build(folder, opened, progress=lambda *a: None, stop=lambda: False):
    """(what the files are, the build of what isn't in place yet)."""
    from hodlib import gamepackages as G
    looks = []
    for name, f, size in opened:
        try:
            looks.append(G.look(f, size, name))
        except OSError:
            looks.append({"kind": "wrong", "name": name, "why": "can't be read from there: copy it to the device itself"})
    sorted_out, state = G.sort_out(looks), _state(folder)
    take = [(looks[i],) + tuple(opened[i][1:]) for i in sorted_out["take"]]
    if not sorted_out["ready"] or all(state.get(one[0]["kind"]) == one[0]["root"] for one in take if one[0]["kind"] != G.DLC):
        take = [one for one in take if one[0]["kind"] == G.DLC]   # (the same game is in place, or not both are here)
    build = G.Build(folder, take, progress, stop)
    build.packages = [one for one in take if not build._installed(one[0])]
    return sorted_out, os.path.isfile(os.path.join(folder, "assets", "default.xex")), build


def _room(folder, short):
    """Finished pictures of imported enemies go before a build fails for want of space (hodlib/enemy_made.py). -> the bytes that went"""
    from hodlib import enemy_made
    return enemy_made.make_room(short, os.path.join(folder, "modloader", enemy_made.FOLDER))


def _program(folder, asked, progress=lambda *a: None, stop=lambda: False):
    """The builder of the game's program, None in an app that brings the program."""
    if "kit" not in asked:
        return None
    import phone_code
    lib = asked["lib"]
    tool = os.path.join(lib, "libtool_llvm.so")
    return phone_code.Code(folder, asked["kit"], lib, asked.get("programs") or {
        "rexglue": [os.path.join(lib, "libtool_rexglue.so")], "clang": [tool, "clang++"], "ld": [tool, "ld.lld"]}, progress, stop)


def _again(program):
    """How long making the program takes: an update of the app leaves most parts as they are."""
    count = program.missing()
    return LONG if not count or count[0] == count[1] else AGAIN % count if count[0] else NONE


def _look(folder, opened, asked):
    from hodlib import gamepackages as G
    found, there, build = _build(folder, opened)
    program = _program(folder, asked)
    make = bool(program) and not (there and program.ready())   # (once the files are there)
    if program and not make:   # (a build that was stopped before it changed anything, or ended before it could say it was done)
        _drop(folder, UNDONE)
    if make and there and not build.packages:
        import phone_code
        short = program.short()
        return {"text": "There isn't enough space." if short > 0 else "The game's program has to be updated." if program.done() else
                "The game's program has to be made for these files.",
                "lines": [_again(program), "Not enough space: %d MB more are needed on this device." % ((short >> 20) + 1) if short > 0 else
                          "Space needed: %d MB." % ((program.needs() >> 20) + 1)], "ready": short <= 0, "missing": False}
    lines = list(found["text"])
    if not opened:
        return {"text": "There are no Xbox 360 packages in this folder.", "lines": [], "ready": False, "missing": not there}
    new = [one[0] for one in build.packages]
    if not found["ready"] and not there:
        return {"text": "Something is missing.", "lines": lines, "ready": False, "missing": True}
    if not new:
        return {"text": "Everything in this folder is in place already.", "lines": lines, "ready": False, "missing": False}
    need = build.needs() + (program.needs() if make or program else 0)   # (new DLC brings code too)
    short = need + G.SPARE - build.free()
    short -= _room(folder, short)
    if short > 0:
        lines.append("Not enough space: %d MB more are needed on this device." % ((short >> 20) + 1))
    else:
        lines.append("Space needed: %d MB." % ((need >> 20) + 1))
    if program:
        lines.append(LONG)
    what = [one["title"] for one in new if one["kind"] == G.DLC]
    game = any(one["kind"] == G.GAME for one in new)
    return {"text": "Ready to build." if game else "New: %s." % ", ".join(what), "lines": lines, "ready": short <= 0, "missing": False}


def _run(folder, opened, asked):
    from hodlib import gamepackages as G
    last = [0.0]

    def progress(done, whole, what, in_bytes=True):
        now = time.monotonic()
        if now - last[0] > 0.3 or done >= whole:
            last[0] = now
            _write(folder, PROGRESS, {"done": done, "whole": whole, "what": what, "bytes": in_bytes})

    def stop():
        return os.path.exists(os.path.join(folder, STOP))
    found, there, build = _build(folder, opened, progress, stop)
    program = _program(folder, asked, lambda done, whole, what: progress(done, whole, what, False), stop)
    if not found["ready"] and not there:
        raise G.PackageError("the game or its title update is missing")
    if not build.packages and (not program or program.ready()):
        _drop(folder, UNDONE)
        return {"text": "Everything in this folder is in place already.", "stopped": False}
    if os.path.exists(os.path.join(folder, "modloader", "start.json")):   # (the mods' files are made from the game's)
        with open(os.path.join(folder, "modloader", "changed"), "w") as f:
            f.write("1\n")
    if program:
        _write(folder, UNDONE, 1)
    _room(folder, build.needs() + G.SPARE - build.free())
    try:
        text = build.run() if build.packages else ""
    except G.Stopped:
        return {"text": "Stopped. What is unpacked stays: build again to go on.", "stopped": True}
    if program:
        import phone_code
        try:
            text = (text + " " + program.run()).strip()
            _drop(folder, UNDONE)
        except phone_code.Stopped:
            return {"text": "Stopped. What is made stays: build again to go on.", "stopped": True}
        except phone_code.CodeError as e:
            print("the game's program: %s\n%s" % (e, e.log), file=sys.stderr, flush=True)   # (the app's log)
            raise
    return {"text": text, "stopped": False}


def run(folder, command, argument):
    """The answer as a dict. Raises gamepackages.PackageError with words for the player."""
    opened, asked = [], json.loads(argument)
    try:
        for one in asked["files"]:
            opened.append((str(one["name"]), os.fdopen(int(one["fd"]), "rb", buffering=0), int(one["size"])))
        try:
            return (_look if command == "game_look" else _run)(os.path.abspath(folder), opened, asked)
        finally:
            _drop(folder, PROGRESS)
            _drop(folder, STOP)
    finally:
        for _, f, _ in opened:
            f.close()
