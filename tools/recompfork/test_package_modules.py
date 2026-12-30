"""A player's PC with nothing of ours: the unpacked HoD Tools package builds characters on a template, a character with moves of its own and
an enemy with a module, by its own program only (hodtools.exe), as the Mod Loader's and the Enemy Maker's pages ask for it.

  py -3 -u -I tools/recompfork/test_package_modules.py --package FOLDER --game FOLDER --dlc FOLDER [--template simon] [--base DLL_FCzombi]

--package: the unpacked "HoD Editor" folder; it must lie outside every checkout. --game: an OpenHoD copy with its assets, --dlc: the
user folder with the player's unpacked DLC (it holds 0000000000000000). Both are copied beside the package (the game's data as links), so
nothing of the player's changes. The game is never started. About 5 minutes."""
import argparse
import glob
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

FAILS = []
UUIDS = ["6f0c1d2e-3a4b-4c5d-8e6f-7a8b9c0d1e%02x" % i for i in range(8)]


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    def __init__(self, program, command, env):
        self.port = free_port()
        self.process = subprocess.Popen([program, command, "--port", str(self.port), "--no-browser"], cwd=os.path.dirname(program), env=env,
                                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True)   # (our own, with what it started)
        self.process.wait()

    def ask(self, path, body=None, raw=None, wait=120):
        data = raw if raw is not None else None if body is None else json.dumps(body).encode()
        request = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, headers={"Content-Type": "application/json", "X-HoD-Loader": "1", "X-HoD-Editor": "1"})   # (as its own pages do)
        try:
            with urllib.request.urlopen(request, timeout=wait) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            return {"error": e.read().decode("utf-8", "replace")[:600]}

    def up(self, path, seconds=120):
        for _ in range(seconds * 2):
            if self.process.poll() is not None:
                raise SystemExit("the server ended by itself (exit code %s)" % self.process.returncode)
            try:
                return self.ask(path)
            except (OSError, ValueError):
                time.sleep(0.5)
        raise SystemExit("the server didn't start")


def link_tree(source, to):
    """A copy that takes no room: every file a link to the player's, but for the settings, which HoD Tools writes in place."""
    for d, _, names in os.walk(source):
        there = os.path.join(to, os.path.relpath(d, source))
        os.makedirs(there, exist_ok=True)
        for n in names:
            if n.lower().endswith((".toml", ".json", ".ini")):
                shutil.copyfile(os.path.join(d, n), os.path.join(there, n))
                continue
            try:
                os.link(os.path.join(d, n), os.path.join(there, n))
            except OSError:
                shutil.copyfile(os.path.join(d, n), os.path.join(there, n))


def modules(content):
    """{name: how many packages hold it} of the built modules in the mods' packages."""
    out = {}
    for p in glob.glob(os.path.join(glob.escape(content), "HoD*", "**", "harmonyrecomp_*"), recursive=True):
        out[os.path.basename(p)] = out.get(os.path.basename(p), 0) + 1
    return out


def turn_on(loader, mod, content):
    said = loader.ask("/api/hodmods/apply", {"changes": {mod: {"enabled": True}}})
    if said.get("error"):
        return said["error"]
    for _ in range(240):   # (the page asks like this, and the loader goes on when a module is ready)
        state = loader.ask("/api/state")
        one = next((m for m in state.get("hodmods") or [] if m["id"] == mod), {})
        text = json.dumps([state.get("package_notes"), state.get("notes"), one.get("status"), one.get("reason")])
        if one.get("status") not in ("compatible", "potential"):
            return "%s: %s" % (one.get("status"), one.get("reason"))
        if modules(content) and "being built" not in text:
            return ""
        if "could not be built" in text or "can't be built on this PC" in text:
            return text[:1500]
        time.sleep(1)
    return "nothing was built: " + text[:1500]


def characters(loader, program, env, package, content, template):
    files = os.path.dirname(os.path.dirname(program))
    top = os.path.join(os.path.dirname(package), "mod")
    shutil.rmtree(top, ignore_errors=True)
    subprocess.run([program, "new", "character", "pc-test", "--out", top], env=env, check=True, capture_output=True, cwd=files)
    path = os.path.join(top, "hodmod.json")
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    m["characters"][0]["host"] = template
    with open(path, "w", encoding="utf-8") as f:
        json.dump(m, f)
    r = subprocess.run([program, "pack", top, "-o", top + ".hodmod"], env=env, capture_output=True, text=True, cwd=files)
    check(r.returncode == 0, "a new character on %s is packed %s" % (template, (r.stdout + r.stderr)[-600:] if r.returncode else ""))
    with open(top + ".hodmod", "rb") as f:
        said = loader.ask("/api/hodmods/upload?name=pc-test.hodmod", raw=f.read())
    start, mod = time.time(), (said.get("hodmod") or {}).get("id", "")
    why = said.get("error") or turn_on(loader, mod, content)
    first = modules(content)
    check(not why and first, "its module is built and in place: %.0f s %s %s" % (time.time() - start, sorted(first), why))
    parts = {"schema": "hod-charparts/1", "name": "Pc Mover", "frame": "jonathan", "stats": {"hp": 320, "mp": 120}, "body": {"from": "alucard"},
             "voice": {"from": "alucard"}, "uuids": UUIDS[:3], "moves": [{"id": "uppercut", "trigger": "rb"}]}
    said = loader.ask("/api/charbuild/make", {"parts": parts, "portrait": None})
    start, mod = time.time(), said.get("id") or (said.get("hodmod") or {}).get("id") or "charparts-pc-mover"
    why = said.get("error") or turn_on(loader, mod, content)
    for _ in range(120):
        if why or len(modules(content)) > len(first):
            break
        loader.ask("/api/state")
        time.sleep(1)
    both = modules(content)
    check(not why and len(both) > len(first), "a character with moves of its own (Build a character): %.0f s %s %s" % (time.time() - start, sorted(both), why))


def an_enemy(program, env, files, base):
    with Server(program, "editor", env) as editor:   # (as the program starts it: the first start makes the library from the game's files)
        start = time.time()
        editor.up("/api/enemylib", 900)
        print("the editor is up after %.0f s" % (time.time() - start), flush=True)
        said = editor.ask("/api/enemylib/new", {"base": base, "kind": "clone"})
        enemy = said.get("enemy") or {}
        check(enemy.get("id"), "a new enemy from %s %s" % (base, said.get("error") or ""))
        enemy["ai"] = {"mode": "replace", "level": "script", "script": "state a:\n  while 1 == 1:\n    turn\n"}   # (a loop without a wait: such a copy still needs a module, dlccopies.loops)
        said = editor.ask("/api/enemylib/save", {"enemy": enemy})
        check(not said.get("error"), "it is saved %s" % (said.get("error") or ""))
        start = time.time()
        said = editor.ask("/api/enemylib/build", {"id": enemy.get("id")})
        state = {"running": True}
        while state.get("running") and time.time() - start < 600 and not said.get("error"):
            time.sleep(1)
            state = editor.ask("/api/enemylib/build_status")
        built = glob.glob(os.path.join(glob.escape(files), "projects", "enemymods", "*", "hodfork", "harmonyrecomp_*"))
        check(built and not said.get("error"), "its module is built: %.0f s %s %s" % (time.time() - start, [os.path.basename(b) for b in built],
                                                                                    "" if built else said.get("error") or json.dumps(state)[-1500:]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--package", "--game", "--dlc"):
        p.add_argument(n, required=True)
    p.add_argument("--template", default="simon")
    p.add_argument("--base", default="DLL_FCzombi")
    p.add_argument("--only", choices=("characters", "enemy"), help="one half of it (both at once: two unpacked packages, each in a folder of its own)")
    a = p.parse_args()
    package = os.path.abspath(a.package)
    files = os.path.join(package, "HoD Editor Files")
    up = package
    while os.path.dirname(up) != up:
        up = os.path.dirname(up)
        if os.path.exists(os.path.join(up, ".git")) or os.path.isdir(os.path.join(up, "recomps")):
            raise SystemExit("%s is in a checkout: unpack the package elsewhere" % package)
    game = os.path.join(os.path.dirname(package), "OpenHoD test")
    for left in (game, os.path.join(files, "work"), os.path.join(files, "tools", "modloader", "loader_data"), os.path.join(files, "projects", "enemymods")):
        shutil.rmtree(left, ignore_errors=True)   # (of a run before)
    if not os.path.isdir(game):
        link_tree(a.game, game)
        shutil.rmtree(os.path.join(game, "user"), ignore_errors=True)
        shutil.copytree(a.dlc, os.path.join(game, "user"))
    exe = next((p for p in (os.path.join(game, n) for n in ("OpenHoD.exe", "harmonyrecomp.exe")) if os.path.isfile(p)), "")   # (its name up to 2026-12)
    content = os.path.join(game, "user", "0000000000000000", "58410A7A", "00000002")
    windows = os.environ["SystemRoot"]   # (no path to a compiler, no Visual Studio in sight)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("HOD_", "VS", "VC", "INCLUDE", "LIB"))}
    env["PATH"] = ";".join((os.path.join(windows, "System32"), windows))
    program = os.path.join(files, "tools", "hodtools.exe")
    with Server(program, "loader-server", env) as loader:
        loader.up("/api/state")
        said = loader.ask("/api/setup/save", {"exe": exe, "content_root": os.path.join(game, "user")})
        check(not said.get("error"), "the Mod Loader uses the test's game %s" % (said.get("error") or ""))
        if a.only != "enemy":
            characters(loader, program, env, package, content, a.template)
    if a.only != "characters":
        an_enemy(program, env, files, a.base)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
