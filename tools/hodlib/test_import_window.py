"""Enemy Import by the way players take: the Enemy Maker's real server (tools/editor/server.py, unchanged, a program of its own in a copy
of these tools under the temp folder) and the requests its window sends: the games, the player's ROM taken, the enemies marked Ready, each imported,
looked for in the library, and exported as a .hodenemy. Each must be the enemy that hodlib/enemyimport.py makes straight from the ROM. (test_enemyimport.py makes
them another way: until 30 December 2026 two enemies could not be imported from the window, and no test saw it.)

  py -3 -I tools/hodlib/test_import_window.py              a few of each game (as the whole suite does)
  py -3 -I tools/hodlib/test_import_window.py --all        every enemy the window offers, and whom they bring along (HOD_IMPORT_WINDOW=all does it too)
       [--game ooe|cotm] [--part 2/4] [--keys a,b]         one game; the second of four parts; these
       [--packs FOLDER]                                    compare with the .hodenemy files there instead of making each anew
       [--keep FOLDER]                                     leave the exported files there

Needs the player's own ROMs (HOD_COTM_ROM, HOD_OOE_ROM, or in the main checkout as test_enemyimport.py finds them); a game without its ROM is left out.
"""
import argparse
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import enemyimport as ei, enemylib, forkids, test_enemyimport as T, toolcaps  # noqa: E402

# (one with a second box in a shot, one of parts, one that brings another along, one with a script of its own numbers, a plain one)
FEW = {"ooe": ["lorelai", "decarabia", "owl_knight", "skull_spider"], "cotm": ["wind_armor", "skeleton"]}
ROMS = {"ooe": T.OOE, "cotm": T.ROM}
EACH = 20              # (enemies in one level)
FAILS = []
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def check(ok, what, detail=""):
    print("%s  %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else "\n      " + str(detail)[:1500]), flush=True)
    if not ok:
        FAILS.append(what)
    return ok


def game_data():
    """The game's files in the main checkout (None without them: the window doesn't need them)."""
    from worktree_data import main_checkout
    p = os.path.join(main_checkout() or os.path.dirname(TOOLS), "game", "game-data")
    return p if os.path.isdir(p) else None


def a_game(folder):
    """A stand-in for the player's OpenHoD: a program that is none, and the stamp that says what it can: all that imported enemies ask for."""
    from hodlib import enemyproxy, scriptenemies
    from hodlib.scratch import ownedit
    os.makedirs(folder)
    with open(os.path.join(folder, "OpenHoD.exe"), "wb") as f:
        f.write(b"MZ")
    can = sorted({scriptenemies.FEATURE} | {v for k, v in vars(ownedit).items() if k.endswith("_FEATURE") and isinstance(v, str)})
    with open(os.path.join(folder, enemyproxy.FORK_STAMP), "w", encoding="utf-8") as f:
        json.dump({"openhod": 1, "hodfork": 1, "version": "1.0.0", "platform": "windows-x64", "mod_host_api": 2, "game_api": [1, 33], "features": can}, f)


class Editor:
    """The server in a folder of its own: nothing of the player's library, settings or ROM copies is read or written."""
    program, words, more, page = ("editor", "server.py"), "HoD map editor on", (), {}

    def __init__(self, top):
        self.top, self.root, self.count = top, os.path.join(top, "HoD Tools"), 0
        shutil.copytree(TOOLS, os.path.join(self.root, "tools"), ignore=shutil.ignore_patterns("__pycache__", "loader_data", "test_*.py", "bin", "enemyrun", "hodproxy", "ffmpeg", "paths.json"))
        os.makedirs(os.path.join(self.root, "library"))
        with open(os.path.join(self.root, "library", "index.json"), "w") as f:       # (the levels' pictures: not asked for here)
            f.write("{}")
        game = os.path.join(top, "OpenHoD")
        a_game(game)
        with open(os.path.join(top, "paths.json"), "w", encoding="utf-8") as f:
            json.dump({"exe": os.path.join(game, "OpenHoD.exe"), "game_data": game_data(), "content_root": os.path.join(game, "user")}, f)
        env = {k: v for k, v in os.environ.items() if k not in ("HOD_IMPORT_ALL", "HOD_LOADER_DATA")}       # (what a player has: only the enemies marked Ready)
        env["HOD_PATHS_JSON"] = os.path.join(top, "paths.json")
        env["HOD_TEST_GAME_LIBRARY"] = os.path.join(top, "your_games")      # (run_all_tests.py names one for all: here each PC has a list of its own)
        with socket.socket() as k:
            k.bind(("127.0.0.1", 0))
            self.port = k.getsockname()[1]
        self.log = os.path.join(top, "server.txt")
        with open(self.log, "wb") as out:
            self.p = subprocess.Popen([sys.executable, "-X", "utf8", "-u", os.path.join(self.root, "tools", *self.program), "--port", str(self.port), *self.more], cwd=self.root, env=env,
                                      stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)

        for _ in range(240):
            if self.p.poll() is not None or self.words in self.said():
                break
            time.sleep(0.25)
        if self.p.poll() is not None or self.words not in self.said():
            self.close()
            raise RuntimeError("the server didn't start: " + self.said()[-1500:])

    def get(self, path):
        with OPEN("http://127.0.0.1:%d%s" % (self.port, path), timeout=60) as r:
            return r.read()

    def post(self, op, body, timeout=900):
        """As the page's post(): {"error": its words} where the server refuses. op: of the Enemy Maker, or a path."""
        data, kind = (body, "application/octet-stream") if isinstance(body, bytes) else (json.dumps(body).encode(), "application/json")
        r = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, op if op.startswith("/") else "/api/enemylib/" + op), data, {"Content-Type": kind, **self.page})
        try:
            with OPEN(r, timeout=timeout) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            try:
                return dict(json.loads(text), refused=e.code)
            except ValueError:
                return {"error": text, "refused": e.code}

    def said(self):
        with open(self.log, encoding="utf-8", errors="replace") as f:
            return f.read()

    def close(self):
        self.p.kill()
        self.p.wait()


class Loader(Editor):
    """The Mod Loader's server, the same way: a friend's PC."""
    program, words, more, page = ("modloader", "modloader.py"), "HoD Mod Loader on", ("--no-browser",), {"X-HoD-Loader": "1"}      # (as its own page says it)


def pack(data):
    """A .hodenemy's enemy (its bytes or its path), and what else is in the file."""
    with zipfile.ZipFile(data) as z:
        return json.loads(z.read("enemy.json")), {n: z.read(n) for n in z.namelist() if n not in ("enemy.json", forkids.PACK_IDS)}


def plain(e, names):
    """An enemy without what is another at every import: its ids, its names from them, its version and dates. names: {uuid: who it is}, for whom it lets go."""
    e = json.loads(json.dumps(e))
    own = e["own"]
    for k in ("id", "uuid", "version", "created", "updated", "modified"):
        e.pop(k, None)
    for k in ("name", "stem"):
        own.pop(k, None)
    e["name"] = re.sub(r" \((OoE|CotM)[^)]*\)( \d+)?$", "", e["name"])
    own.pop("shot_id", None)                                     # (drawn from its uuid)
    for r in own.get("lets_go") or []:
        r["enemy"] = names.get(r["enemy"], "nobody we know: " + r["enemy"])
    return e


def said(v):
    return any(v) if isinstance(v, list) else v


def differs(a, b, at=""):
    """The places where two enemies differ, in words. (A new enemy of the library has every field, empty: as good as none.)"""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) if k in a and k in b or said(a.get(k)) or said(b.get(k)) for x in (differs(a[k], b[k], "%s.%s" % (at, k)) if k in a and k in b else ["%s.%s only %s" % (at, k, "from the window" if k in a else "straight from the ROM")])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for n, (p, q) in enumerate(zip(a, b)) for x in differs(p, q, "%s[%d]" % (at, n))]
    return [] if a == b and type(a) is type(b) else ["%s: %.90r / %.90r" % (at, a, b)]


def straight(game, key, top):
    """{name: (its enemy, its files)} of one enemy and whom it brings along, made straight from the ROM."""
    toolcaps.has_feature, real = lambda *_a, **_k: True, toolcaps.has_feature
    try:
        return named(p for _, _, p, _ in ei.import_to(ROMS[game], [key], tempfile.mkdtemp(dir=top)))
    finally:
        toolcaps.has_feature = real


def who(e):
    """Which enemy it is: by its name and by the pictures it takes (Ecclesia has two Mermen, and two kinds of owl with the same pictures)."""
    return "%s (%s)" % (re.sub(r" \((OoE|CotM)[^)]*\)( \d+)?$", "", e["name"]), e["own"]["rom"]["enemy"])


def named(paths, game=None):
    """{who: (its enemy, its files)} of .hodenemy files; game: only that one's (two games can have an enemy of one name)."""
    packs = [pack(p) for p in paths]
    return {who(e): (e, files) for e, files in packs if game in (None, e["own"]["rom"]["table"])}


def one_game(ed, game, top, a):
    from hodlib.scratch import ownrom
    t = next((t for t in ed.post("own_rom_games", {})["tables"] if t.get("table") == game), {})
    offered = {i: k for i, k in ei.ready(game).items() if k in ei.seen()}
    check(t.get("imports") == len(offered) > 0 and not t["ready"], "%s: the window has %d enemies to import, and no ROM yet" % (game, len(offered)), t)
    r = ed.post("own_rom_import", {"table": game, "id": next(iter(offered)), "strength": "hod"})
    check("error" in r, "without the ROM it says so: %s" % r.get("error"), r)
    r = ed.post("own_rom_take", {"table": game, "path": ROMS[game], "enemy": None})
    if not check(r.get("ready"), "the player's ROM is taken", r):
        return
    rows = ed.post("own_rom_enemies", {"table": game})["enemies"]
    check({x["id"] for x in rows if x["behaviour"]} == set(offered), "those marked Ready are the ones seen in the game (%d)" % len(offered), sorted(set(offered) ^ {x["id"] for x in rows if x["behaviour"]}))
    check(not [x["id"] for x in rows if x["behaviour"] and not x.get("picture")], "each of them has its picture", [(x["id"], x.get("error")) for x in rows if x["behaviour"] and not x.get("picture")])
    want = [i for i in offered if i in a.keys] if a.keys else list(offered) if a.all else [i for i in FEW[game] if i in offered]
    if not a.all and not a.keys:
        check(want == FEW[game], "the few are all offered", want)
    n, of = map(int, a.part.split("/"))
    packs, exported, got = named(glob.glob(os.path.join(glob.escape(a.packs), "*.hodenemy")), game) if a.packs else {}, {}, {}
    seen = {e["uuid"]: e for e in json.loads(ed.get("/api/enemylib"))["enemies"]}
    for i in want[n - 1::of]:
        t0, before = time.time(), set(seen)
        r = ed.post("own_rom_import", {"table": game, "id": i, "strength": "hod"})
        if not check(isinstance(r.get("enemy"), dict), "%s is imported (%.0f s)" % (i, time.time() - t0), r):
            continue
        for e in json.loads(ed.get("/api/enemylib"))["enemies"]:
            seen[e["uuid"]] = e
        check(not r.get("old_game") and not r["enemy"].get("ai_error"), "%s: its script runs in this OpenHoD" % i, r["enemy"].get("ai_error"))
        came = set(seen) - before
        check(r["enemy"]["uuid"] in came, "%s: it is in the library" % i)
        for u in came:
            x = ed.post("export", {"id": seen[u]["id"]})
            if check("url" in x, "%s: %s is exported" % (i, seen[u]["name"]), x):
                exported[u] = pack_from(ed.get(x["url"]), a.keep, os.path.basename(x["url"]))
        got[i] = came
    names = {u: who(e) for u, (e, _) in exported.items()}
    for i, came in got.items():
        others = packs or straight(game, offered[i], top)
        theirs = {e["uuid"]: who(e) for e, _ in others.values()}
        for u in came & set(exported):
            e, files = exported[u]
            if not check(who(e) in others, "%s: %s has its like" % (i, who(e)), sorted(others)):
                continue
            other, more = others[who(e)]
            d = differs(plain(e, names), plain(other, theirs)) + ["file " + n for n in sorted(set(files) ^ set(more)) + [n for n in files if n in more and files[n] != more[n]]]
            check(not d, "%s: %s is the same enemy" % (i, who(e)), "\n      ".join(d[:12]))
    if a.chapters:
        friend = Loader(os.path.join(top, "friend_" + game))
        phone = None
        try:
            phone = Phone(os.path.join(top, "app_" + game), os.path.join(ed.top, "OpenHoD", "openhod.json")) if game_data() else print("      no game files here: nothing for the app")
            every = [seen[u] for came in got.values() for u in came if u in exported]
            for n in range(0, len(every), EACH):
                in_a_chapter(ed, friend, phone, every[n:n + EACH], [ROMS[game]], "zz_import_%s_%d" % (game, n // EACH + 1))
            if FAILS:
                print(friend.said()[-3000:])
        finally:
            friend.close()
            if phone:
                phone.close()
    if a.all and not a.keys and of == 1:
        book = {k: e for k, e in ei.behaviours(game)["enemies"].items() if e.get("companion") and k in {f for o in offered.values() for f in ei.friends_of(o)}}
        check(len(exported) >= len(offered) + len(book), "all %d offered and %d companions came" % (len(offered), len(book)), len(exported))


def a_level(name, enemies):
    """The plain test level with these library enemies placed in it: as the Level Editor saves it."""
    from worktree_data import main_checkout
    here = os.path.join(os.path.dirname(TOOLS), "projects", "test_level_bosses.json")
    with open(here if os.path.isfile(here) else os.path.join(main_checkout() or "", "projects", "test_level_bosses.json"), encoding="utf-8") as f:
        p = json.load(f)
    p.update(name=name, id=name.replace("_", ""), title=name.replace("_", " "), custom_enemies=[dict(enemylib.to_level(e)[0], id="e%d" % n) for n, e in enumerate(enemies)])
    for mode in ("normal", "hard"):
        p[mode].update(spawners=[], gimmicks=[], enemies=[{"x": (400 + 16 * n) << 1, "y": 735, "name": "@e%d" % n, "flags": 0, "params": "0000000000000000"} for n in range(len(enemies))])
    return p


def installed(packages, only="*"):
    """{an enemy's name: (its line in the chapter's list, its script, the kinds of its files)} of the chapters in a game's folder."""
    out = {}
    for f in glob.glob(os.path.join(glob.escape(packages), only, "data", "enemy", "custom_enemies.json")):
        with open(f, encoding="utf-8") as g:
            rows = json.load(g)["enemies"]
        for e in rows:
            d, lua = os.path.join(os.path.dirname(f), e["own"]["name"]), ""
            if os.path.isfile(os.path.join(d, "ai.lua")):
                with open(os.path.join(d, "ai.lua"), encoding="utf-8") as g:
                    lua = g.read().replace("\r\n", "\n").strip()
            kinds = {os.path.splitext(n)[1]: open(os.path.join(d, n), "rb").read() for n in os.listdir(d)} if os.path.isdir(d) else {}
            out[e["name"]] = (e, lua, kinds)
    return out


def in_a_chapter(ed, friend, phone, enemies, roms, name):
    """These library enemies in one level: exported by the Level Editor's server, installed on a friend's PC and by the Android app's own Python."""
    level = a_level(name, enemies)
    r = ed.post("/api/project?name=" + name, level)
    check(not r.get("refused"), "%s: the level with %d enemies is saved" % (name, len(enemies)), r)
    r = ed.post("/api/chapter/export", level)
    if not check(r.get("url"), "%s: it is exported as a .hodchapter" % name, r):
        return
    print("      %s" % (r.get("warnings") or "no warnings"))
    data, want, theirs = ed.get(r["url"]), {e["name"]: e for e in enemies}, None
    r = friend.post("/api/mods/upload?name=%s.hodchapter" % name, data)
    if check(r.get("mod"), "%s: the friend's PC takes the file" % name, r):
        mod, number = r["mod"]["id"], 13 + friend.count
        friend.count += 1
        if friend.count == 1:
            r = friend.post("/api/install", {"id": mod, "chapter": number})
            check("error" in r and "Castlevania" in str(r["error"]), "without their own ROM they are told which game it needs", r)
            for rom in roms:
                r = friend.post("/api/games/link", {"path": rom})
                check("linked" in r, "their ROM is linked in Your games", r)
        r = friend.post("/api/install", {"id": mod, "chapter": number})
        check(r.get("ok"), "%s: it is installed" % name, r)
        theirs = same_installed(name + " on the friend's PC", want, installed(os.path.join(friend.top, "OpenHoD", "user", "0000000000000000", "58410A7A", "00000002")))
    if phone:
        ours = phone.take(data, name, want, roms)
        bad = ["%s %s" % (n, k) for n in ours for k in (".opd", ".col", ".csr") if theirs and n in theirs and ours[n][2].get(k) != theirs[n][2].get(k)]
        check(ours and theirs and not bad, "%s: the app made the very pictures the PC made" % name, bad)


def same_installed(where, want, got):
    got = {n: g for n, g in got.items() if n in want}
    check(set(got) == set(want), "%s: all %d are in the game" % (where, len(want)), sorted(set(want) - set(got)))
    for n, (e, lua, kinds) in got.items():
        w = want[n]
        bad = [k for k in ("hp", "attack", "defense", "points", "resist") if said(w.get(k)) and e.get(k) != w.get(k)]
        bad += ["its script"] * (lua != w["ai"]["lua"].replace("\r\n", "\n").strip()) + ["no " + k for k in (".opd", ".col", ".csr") if len(kinds.get(k, b"")) <= 100]
        check(not bad, "%s: %s has its numbers, its script and its pictures" % (where, n), bad)
    return got


class Phone:
    """The Android app's Mod Loader on this PC (tools/modloader/test_phone_content.py: the archive the app carries, a made-up app folder)."""

    def __init__(self, top, stamp):
        sys.path.insert(0, os.path.join(TOOLS, "modloader"))
        import test_phone
        import test_phone_content
        import phone_tools
        self.C, folder = test_phone_content, os.path.join(top, "phone")
        os.makedirs(folder)
        test_phone.tell_letters_apart(folder)
        phone_tools.make(os.path.join(folder, "tools.zip"))
        with zipfile.ZipFile(os.path.join(folder, "tools.zip")) as z:
            z.extractall(os.path.join(folder, "tools_unpacked"))
        self.folder, app = folder, os.path.join(folder, "app")
        test_phone.app_folder(app, game_data(), None, stamp)
        with mock.patch.dict(os.environ, {"HOD_TEST_GAME_LIBRARY": os.path.join(folder, "your_games")}):
            self.at, self.run = test_phone_content.App(app), test_phone.Phone(app, os.path.join(folder, "tools_unpacked"), python=("-I",))
        self.fails, self.had = test_phone.FAILS, set()

    def take(self, data, name, want, roms):
        from hodlib import dumps
        f = os.path.join(self.folder, name + ".hodchapter")
        with open(f, "wb") as g:
            g.write(data)
        before = {p for p in self.at.folders()}
        r = self.run("add_many", self.at.copies(f))
        check(r["ok"] and "went wrong" not in r["text"], "%s: the app takes it" % name, r["text"])
        check(self.had or "your own copy of" in r["text"], "%s: it says which game it needs" % name, r["text"])
        row = next(x for x in self.at.shown() if x["title"] == name.replace("_", " ") and x["id"] not in self.had)
        for rom in roms:
            if row["on"]:
                break
            kind = "gba-rom" if rom.lower().endswith(".gba") else "nds-rom"
            made = tempfile.mkdtemp(dir=self.folder)
            p = os.path.join(self.folder, "cache", "chosen-0" + (".gba" if kind == "gba-rom" else ".nds"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            shutil.copy(rom if kind == "gba-rom" else dumps.unpacked_rom(rom, kind, made) or rom, p)
            r = self.run("take_rom", json.dumps({"id": row["id"], "path": p}))
            check(r["ok"] or "another game" in r["text"], "%s: the app takes the ROM" % name, r["text"])
            shutil.rmtree(made)
            row = next(x for x in self.at.shown() if x["id"] == row["id"])
        self.had = self.had | {row["id"]}
        check(row["on"] and not row["problem"], "%s: it is in the app's game" % name, row)
        got = {}
        for d in set(self.at.folders()) - before:
            got.update(installed(self.at.packages, glob.escape(d)))
        return same_installed(name + " in the app", want, got)

    def close(self):
        self.run.close()
        FAILS.extend(self.fails)                                 # (what test_phone.py finds at the end)
        self.fails.clear()


def pack_from(data, keep, name):
    import io
    if keep:
        os.makedirs(keep, exist_ok=True)
        with open(os.path.join(keep, urllib.request.unquote(name)), "wb") as f:
            f.write(data)
    return pack(io.BytesIO(data))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--all", action="store_true", default=os.environ.get("HOD_IMPORT_WINDOW") == "all")
    ap.add_argument("--game", choices=sorted(ROMS))
    ap.add_argument("--part", default="1/1")
    ap.add_argument("--keys", type=lambda t: t.split(","))
    ap.add_argument("--no-chapters", dest="chapters", action="store_false")
    ap.add_argument("--packs")
    ap.add_argument("--keep")
    a = ap.parse_args()
    games = [g for g in ("cotm", "ooe") if ROMS[g] and a.game in (None, g)]
    if not games:
        print("skip: no ROM of Circle of the Moon or Order of Ecclesia here")
        return 0
    with tempfile.TemporaryDirectory(prefix="importwin_") as top:
        ed = Editor(top)
        try:
            for g in games:
                one_game(ed, g, top, a)
        finally:
            ed.close()
        if FAILS:
            print(ed.said()[-3000:])
    print("\n%s" % ("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
