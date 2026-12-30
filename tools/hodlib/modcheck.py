"""`hodtools check` and `hodtools build-hashes` (Dana's request 6): a .hodmod checked on this PC's game as the Mod
Loader checks it, and its result hashes made for real.

  hodtools check <file.hodmod> [--option id=value ...] [--with <other.hodmod> ...] [--game <OpenHoD.exe>]
                 [--loader-data <folder>]
      reads the mod as the Mod Loader does (hodlib/hodmod.Patch: the manifest, its files), loads its Lua scripts with
      the behaviour engine's own Lua (hodlib/luacheck.py), runs its recipes and resource recipes on the game's own
      files (hodmod.check, as the first mod in the list) and lists every overlay and data file whose expect_sha256 or
      sha256 differs from what comes out. Then the Mod Loader's own scan (tools/modloader/hodmods.py) looks at the mod,
      turned on as a mod you add: its answer counts, so what the Mod Loader refuses is refused here with the
      same words. Exit code 0 when everything matches and the mod is compatible.
  hodtools build-hashes <file.hodmod> [--out <new.hodmod> | --in-place] [same options]
      the same run, then writes the mod again with those hashes (overlays' expect_sha256 and sha256, features' and the
      behaviour block's made data files' sha256); everything else in the file is kept as it is. Default output:
      <name>-hashed.hodmod next to it. The new file is read back and checked.

The game: the Mod Loader's (loader_data/config.json next to tools/modloader/modloader.py, or the folder given with
--loader-data), else the one the tools find themselves; --game names another exe. Resource recipes (art and sounds
from the player's own ROM or disc) need the mod's files taken first: add the mod in the Mod Loader and take them in its
settings (the gear), then run this again (the files are found by the mod's id and resources block). The hashes are
made with the numbers the mod was tested with (item and character references: tested_index / tested), on the game
files of this PC: run it on an unmodded game (the tools' Mod Loader never writes into the install, so the files there
are the game's own)."""
import argparse
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

from . import gamepaths, hodmod, luacheck, luanames, mod2enemies, resources, shippedmods, ziputil

_TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TITLE_ID = "58410A7A"
WORST = ("compatible", "potential", "needs-clone-building", "needs-files", "incompatible")   # (a mod's statuses in the Mod Loader)
UUID_RE = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}(?=/|\Z)")
NOT_NEEDED = ("conflicts_with", "load_after", "load_before", "store_from")   # (they name other mods this one runs without)


def _config(loader_data, exe=None):
    """{"exe", "content_root"}: the Mod Loader's game, or `exe`."""
    cfg = {}
    try:
        with open(os.path.join(loader_data, "config.json"), encoding="utf-8") as f:
            v = json.load(f)
        cfg = v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        pass
    if exe:
        cfg = {"exe": os.path.abspath(exe),   # (--game: where that game keeps its DLC, as the Mod Loader's setup finds it)
               "content_root": next((c["path"] for c in gamepaths.content_candidates(os.path.abspath(exe)) if c.get("valid")), None)}
    elif not (cfg.get("exe") and cfg.get("content_root")):
        found = gamepaths.detect()
        cfg = {"exe": found.get("exe"), "content_root": found.get("content_root")}
    if cfg.get("exe") and not cfg.get("content_root"):
        cfg["content_root"] = next((c["path"] for c in gamepaths.content_candidates(cfg["exe"]) if c.get("valid")), None)
    return cfg


def _game(loader_data, exe=None):
    """(exe, game data folder, installed packages folder) of the Mod Loader's game, or of `exe`."""
    cfg = _config(loader_data, exe)
    cands = gamepaths.game_data_candidates(cfg.get("exe") or None)   # (as the Mod Loader's game_data_dir)
    if cfg.get("content_root"):
        cands.append(os.path.join(os.path.dirname(os.path.abspath(cfg["content_root"])), "game-data"))
    gd = next((c for c in cands if os.path.isdir(os.path.join(c, "data", "sound"))), None)
    content = cfg.get("content_root")
    pk = os.path.join(content, "0000000000000000", TITLE_ID, "00000002") if content else None
    return cfg.get("exe"), gd, pk


def _others(p, raw, given, folders):
    """(the mod files `raw` needs beside itself, whether one of them was not found): the mods whose items, characters or
    enemies it names by UUID, or that it depends on (and theirs), looked for in `given`, then in the folders."""
    def named(q, manifest):
        out, todo = set(), [manifest]
        while todo:
            v = todo.pop()
            if isinstance(v, dict):
                todo += [x for k, x in v.items() if k not in NOT_NEEDED and not k.startswith("_")]
            elif isinstance(v, list):
                todo += v
            elif isinstance(v, str) and UUID_RE.match(v):   # (a UUID alone, or a level name's "<uuid>/<id>")
                out.add(v[:36].lower())
        return out - own(q)

    def own(q):
        return {r["uuid"] for r in q.identities()} | {q.uuid}

    want, found, there = named(p, raw), [], None
    while want:
        if there is None:
            there = []
            for f in list(given) + [os.path.join(d, n) for d in folders if os.path.isdir(d) for n in sorted(os.listdir(d))
                                    if n.lower().endswith(hodmod.EXT)]:
                try:
                    q = hodmod.Patch(f)
                    with ziputil.SafeZip(f) as z:
                        m = json.loads(z.read("hodmod.json").decode("utf-8"))
                except (hodmod.PatchError, OSError, ValueError, KeyError, zipfile.BadZipFile):
                    continue
                if q.id != p.id and not own(q) & own(p) and q.uuid not in {o[1].uuid for o in there}:   # (an older mod
                    # this one replaces has things of the same UUID: never both)
                    there.append((f, q, m))
        hits = [o for o in there if o not in found and own(o[1]) & want]
        if not hits:
            break
        found += hits
        want = {u for o in hits for u in named(o[1], o[2])} | want
        want -= {u for o in found for u in own(o[1])} | own(p)
    return [(f, q) for f, q, _m in found], bool(want)


def loader_result(path, p, chosen, cfg, gd, pk, loader_data, others=()):
    """The Mod Loader's own answer for the mod: {"status", "reason"}. It is added (hodmods.Mods.add) and then looked at
    (Mods.scan) turned on with the options `chosen`, in a folder of its own that is deleted again; its files from the
    player's own games are the ones taken in the Mod Loader (loader_data). The mods it needs (_others: `others`, else the
    Mod Loader's and the tools' own) are on beside it. A mod that comes with the tools is looked at as one of theirs, and
    a newer version of one as its update."""
    if _TOOLS not in sys.path:
        sys.path.insert(0, _TOOLS)
    from modloader import hodmods
    ours = os.path.join(_TOOLS, "modloader", "mods")
    tmp = tempfile.mkdtemp(prefix="hodcheck")
    try:
        builtin, user = os.path.join(tmp, "mods"), os.path.join(tmp, "data", "hodmods")
        os.makedirs(builtin)
        os.makedirs(user)
        record = shippedmods.load(ours) or {}
        if record:
            shutil.copyfile(os.path.join(ours, shippedmods.RECORD), os.path.join(builtin, shippedmods.RECORD))
        with open(path, "rb") as f:
            data = f.read()
        raw = json.loads(ziputil.SafeZip(io.BytesIO(data)).read("hodmod.json").decode("utf-8"))
        with_, missing = _others(p, raw, others, [os.path.join(loader_data, "hodmods"), ours])
        store = {"hodmods.json": {q.id: {"enabled": True} for _f, q in with_}}
        store["hodmods.json"][p.id] = {"enabled": True, "options": dict(chosen or {})}
        for f, q in with_:
            home = builtin if os.path.dirname(os.path.abspath(f)) == ours else user
            shutil.copyfile(f, os.path.join(home, q.id + hodmod.EXT))
        same = False
        for mid, e in record.items():   # (the tools' own file of this mod, or of this uuid)
            shipped = os.path.join(ours, mid + hodmod.EXT)
            if (mid == p.id or e.get("uuid") == p.uuid) and os.path.isfile(shipped):
                shutil.copyfile(shipped, os.path.join(builtin, mid + hodmod.EXT))
                with open(shipped, "rb") as f:
                    same = same or f.read() == data
        mods = hodmods.Mods(builtin, os.path.join(tmp, "data"), lambda n, d: store.get(n, d), store.__setitem__,
                            lambda _c: gd, lambda _c: pk, None)
        mods._swept = True   # (nothing of the player's to clean up)
        taken = os.path.join(loader_data, "hodmods")
        mods.resources_of = lambda q: resources.Resources(taken, q.id, q.m["resources"]) if q.m.get("resources") else None
        try:
            if not same:
                mods.add(data)
            rows, stack = mods.scan(cfg)
        except hodmod.PatchError as e:
            return {"status": "incompatible", "reason": str(e)}
        except Exception as e:  # noqa: BLE001  (the check's other results are still worth showing)
            return {"status": "incompatible", "reason": "the Mod Loader can't look at it (%s: %s)" % (type(e).__name__, e)}
        want = os.path.normcase(os.path.join(builtin if same else user, p.id + hodmod.EXT))
        row = next((m for m in rows if os.path.normcase(m.get("file") or "") == want), None)
        if row is None:
            return {"status": "incompatible", "reason": "the Mod Loader uses another version of it"}
        got = {"status": row["status"], "reason": row.get("reason") or ""}
        if getattr(stack, "item_error", None) and got["status"] != "incompatible":
            got = {"status": "incompatible", "reason": "the game would not start with it: " + stack.item_error}
        if missing and got["status"] == "incompatible":
            got["reason"] += " (it names things of another mod that isn't here: give that mod's file with --with)"
        return got
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def missing_anims(p, stack, res=None):
    """[message]: motions of the mod's own characters that name an animation their body lacks. The game doesn't refuse
    one: the animation before it just goes on. The body is the mod's folder, what its art recipe makes (res: the mod's
    resources.Resources, when they are taken) or the host's own; one that can't be read is passed over, the start says why."""
    from . import opd, sharedchars, sharedpack
    mod, out = p.m.get("mod2"), []
    for c in mod.characters if mod else ():
        if not (c.motions and c.scripts):   # (without a script nothing plays them: the status line says that)
            continue
        try:
            rd = sharedchars._Reader(stack.original)
            art = sharedpack._recipes(sharedpack.Want(mod, p.files, p.sha256, res), rd, (c.body.art,)) \
                if c.body is not None and c.body.source == "art" else {}
            body = next(b for n, b in sharedchars._body(c, p.files, art, rd, []).items() if n.lower().endswith(".opd"))
            count = len(opd.records(body, "anim"))
            motions = json.loads(p.files[c.motions].decode("utf-8-sig"))
        except Exception:  # noqa: BLE001  (a recipe can fail in any way of its own)
            continue
        for name, e in motions.items():
            if e["anim"] >= count:
                out.append("%s of character %s (%s) plays animation %d, which its body lacks: it has %s" % (
                    name, c.id, c.motions, e["anim"], "0-%d" % (count - 1) if count else "none"))
    return out


def sound_notes(files):
    """[text] for the finished sound banks (.xsb) a mod carries: their stage sounds without the game's distance block
    (hostparts.near_bank adds it when the mod is made; the author should know, and may have meant it)."""
    from . import hostparts
    out = []
    for n, b in sorted(files.items()):
        if n.lower().endswith(".xsb"):
            cues = hostparts.near_bank(b)[1]
            if cues:
                out.append("%s: %d sound(s) without a distance (%s): the tools add it, so each is heard near its place. "
                           "Meant for everybody? Play it with hod.sound_everywhere(cue)" % (
                               n, len(cues), ", ".join(cues[:4]) + (", ..." if len(cues) > 4 else "")))
    return out


def _players_need(p):
    """[text]: the official DLC that every player of the mod needs, whatever the author has."""
    from . import gamepaths, mod2check
    mod = p.m.get("mod2")
    if not mod:
        return [gamepaths.OFFICIAL_NAMES.get(n, "package %d" % n) for n in sorted(hodmod.package_dlc(p))]
    try:
        return mod2check.players_need(mod)
    except (ValueError, KeyError, AttributeError, TypeError):   # (a mod with a fault of its own: the status line says it)
        return []


def _worst(status):
    return WORST.index(status) if status in WORST else len(WORST)


def run(path, chosen=None, loader_data=None, exe=None, others=()):
    """The mod checked -> {"patch", "result" (hodmod.check's), "record", "lua" ([message] or None: not checked),
    "values", "resources" (None, or the mod's resources status: "ready" | "missing"), "anims" (missing_anims), "sounds" (sound_notes)}. Raises hodmod.PatchError for a
    file the Mod Loader can't read."""
    loader_data = loader_data or os.path.join(_TOOLS, "modloader", "loader_data")
    p = hodmod.Patch(path)
    try:
        lua = luacheck.check(luacheck.lua_scripts(p))
    except OSError as e:
        lua = ["(the Lua check could not run: %s)" % e]
    exe_path, gd, pk = _game(loader_data, exe)
    problem = p.m.get("mod2_problem")   # (its own fault, whatever the game: told first)
    out = {"patch": p, "lua": lua, "record": {}, "values": p.option_values(chosen), "resources": None,
           "game": exe_path, "names": luanames.check(luacheck.lua_scripts(p)),
           "sounds": sound_notes(p.files), "dlc": _players_need(p)}
    if problem:
        out["result"] = {"status": "incompatible", "reason": "it can't be turned on: %s" % problem}
        return out
    bad = mod2enemies.own_problem(p.m["mod2"], p.files) if p.m.get("mod2") else ""   # (the Mod Loader would say it at its Start)
    if bad:
        out["result"] = {"status": "incompatible", "reason": bad}
        return out
    if not exe_path:
        out["result"] = {"status": "incompatible", "reason": "no game found: choose it in the Mod Loader's Settings, or "
                                                             "pass --game <OpenHoD.exe>"}
        return out
    reader = res = None
    if p.m.get("resources"):
        res = resources.Resources(os.path.join(loader_data, "hodmods"), p.id, p.m["resources"])
        ready = bool(res.status()["ready"])
        out["resources"] = "ready" if ready else "missing"
        reader = res.reader() if ready else None
    out["anims"] = missing_anims(p, hodmod.Stack(gd, None, pk), res)
    out["result"] = hodmod.check(p, exe_path, gd, chosen, None, pk, hodmod.Stack(gd, None, pk), reader,
                                 record=out["record"])
    said = loader_result(path, p, chosen, _config(loader_data, exe), gd, pk, loader_data, others)
    if _worst(said["status"]) > _worst(out["result"]["status"]):   # (it refuses more than the mod's own check)
        out["result"] = dict(out["result"], **said)
    return out


def differences(r):
    """[(where, key, in the file, comes out as)] of everything whose hash differs; [(where, why)] in "missing" for the
    parts that were not made on this run (their conditions are off, or the run stopped before them)."""
    p, rec = r["patch"], r["record"]
    diff, missing = [], []
    for o in p.m["overlays"]:
        got = rec.get(("overlay", o["id"]))
        if got is None:
            missing.append(("overlay %s (%s)" % (o["id"], o["target"]),
                            "not made: its conditions are off with these options" if not hodmod._holds(o["if"], r["values"])
                            else "not made (the run stopped before it)"))
            continue
        if got["expect_sha256"] is not None and got["expect_sha256"] != o.get("expect_sha256"):
            diff.append(("overlay %s (%s)" % (o["id"], o["target"]), "expect_sha256", o.get("expect_sha256"),
                         got["expect_sha256"]))
        if got["sha256"] != o["sha256"]:
            diff.append(("overlay %s (%s)" % (o["id"], o["target"]), "sha256", o["sha256"], got["sha256"]))
    for f in p.m.get("features") or []:
        for d in f.get("data", []):
            got = rec.get(("feature", f["id"], d["file"]))
            if got is None:
                missing.append(("feature %s data %s" % (f["id"], d["file"]), "not made on this run"))
            elif got["sha256"] != d["sha256"]:
                diff.append(("feature %s data %s" % (f["id"], d["file"]), "sha256", d["sha256"], got["sha256"]))
    for key in hodmod.BEHAVIOUR_OUTPUTS:
        for d in (p.m.get("behaviour") or {}).get(key) or []:
            if "build" not in d:
                continue
            got = rec.get(("behaviour", key, d["name"]))
            if got is None:
                missing.append(("behaviour %s %s" % (key, d["name"]), "not made on this run"))
            elif got["sha256"] != d["sha256"]:
                diff.append(("behaviour %s %s" % (key, d["name"]), "sha256", d["sha256"], got["sha256"]))
    return diff, missing


def with_hashes(data, record):
    """The .hodmod's bytes again with the hashes of `record` written into its hodmod.json (overlays by id, features'
    data by feature id and file, the behaviour block's made data and bins by name); every other entry is copied as it
    is. -> (bytes, number of hashes changed)."""
    zin = ziputil.SafeZip(io.BytesIO(data))
    m = json.loads(zin.read("hodmod.json").decode("utf-8"))
    n = 0

    def put(obj, key, value):
        nonlocal n
        if value is not None and obj.get(key) != value:
            obj[key] = value
            n += 1
    for o in m.get("overlays") or []:
        got = record.get(("overlay", o.get("id")))
        if got:
            if got["expect_sha256"] is not None:
                put(o, "expect_sha256", got["expect_sha256"])
            put(o, "sha256", got["sha256"])
    for f in m.get("features") or []:
        for d in f.get("data") or []:
            got = record.get(("feature", f.get("id"), d.get("file")))
            if got:
                put(d, "sha256", got["sha256"])
    b = m if m.get("format_version") == 2 else m.get("behaviour") or {}   # (format 2 has "data" and "bins" at its top)
    for key in hodmod.BEHAVIOUR_OUTPUTS:
        for name, x in (b.get(key) or {}).items():
            got = record.get(("behaviour", key, name))
            if got and isinstance(x, dict) and "build" in x:
                put(x, "sha256", got["sha256"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            if info.filename == "hodmod.json":
                zout.writestr(info, json.dumps(m, indent=1, ensure_ascii=False).encode("utf-8"))
            else:
                zout.writestr(info, zin.read(info.filename))
    return buf.getvalue(), n


def _report(r, out=sys.stdout):
    """Prints the run; -> whether everything matched (exit code 0)."""
    p, res = r["patch"], r["result"]
    w = out.write
    w("%s %s (version %s), %s\n" % (p.m["title"], p.id, p.m["version"], os.path.basename(p.path or "")))
    w("game: %s\n" % (r.get("game") or "none found"))
    ok = True
    if r["lua"] is None:
        w("Lua: not checked (tools/bin/luacheck/hodluac.exe is not there: tools/luacheck/build.cmd builds it)\n")
    elif r["lua"]:
        ok = False
        w("Lua: %d script(s) won't load:\n" % len(r["lua"]))
        for m in r["lua"]:
            w("  %s\n" % m)
    else:
        w("Lua: %s\n" % ("every script loads" if luacheck.lua_scripts(p) else "no Lua scripts"))
    for m in r.get("names") or []:   # (warnings: the run's exit code doesn't change; luanames.py)
        w("hod names: %s\n" % m)
    for m in r.get("sounds") or []:   # (told, no fault: the exit code doesn't change)
        w("sounds: %s\n" % m)
    for m in r.get("dlc") or []:   # (told, no fault)
        w("players need the DLC: %s\n" % m)
    for m in r.get("anims") or []:   # (warnings too: the game takes such a mod and shows the wrong animation)
        w("motions: %s\n" % m)
    if r["resources"] == "missing":
        w("resources: not taken: add the mod in the Mod Loader and take its files (the gear), then run this again\n")
    w("status: %s%s\n" % (res["status"], ": " + res["reason"] if res.get("reason") else ""))
    ok = ok and res["status"] == "compatible"
    diff, missing = differences(r)
    for where, key, was, now in diff:
        w("  %s: %s %s, comes out %s\n" % (where, key, was or "(none)", now))
    for where, why in missing:
        w("  %s: %s\n" % (where, why))
    if not diff and not missing:
        w("hashes: every one matches\n")
    return ok and not diff


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools check | build-hashes", description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("check", "build-hashes"))
    ap.add_argument("file")
    ap.add_argument("--option", action="append", default=[], metavar="ID=VALUE",
                    help="a choice for one of the mod's options (default: each option's default)")
    ap.add_argument("--game", help="the game's exe (default: the Mod Loader's)")
    ap.add_argument("--with", dest="others", action="append", default=[], metavar="FILE",
                    help="another .hodmod whose items or characters this one names (default: looked for among the mods in the Mod Loader)")
    ap.add_argument("--loader-data", help="the Mod Loader's data folder (default: tools/modloader/loader_data)")
    ap.add_argument("--out", help="build-hashes: the file to write (default: <name>-hashed.hodmod)")
    ap.add_argument("--in-place", action="store_true", help="build-hashes: write over the file itself")
    a = ap.parse_args(argv)
    for f in a.others:
        try:
            hodmod.Patch(f)
        except (hodmod.PatchError, OSError) as e:
            print("--with %s: %s" % (f, e))
            return 1
    chosen = {}
    for o in a.option:
        k, sep, v = o.partition("=")
        if not sep:
            ap.error("--option is id=value")
        try:
            chosen[k] = json.loads(v)
        except ValueError:
            chosen[k] = v
    try:
        r = run(a.file, chosen, a.loader_data, a.game, a.others)
    except (hodmod.PatchError, OSError) as e:
        print("%s: %s" % (a.file, e))
        return 1
    if a.command == "check":
        return 0 if _report(r) else 1
    if r["result"]["status"] in ("incompatible", "needs-files") and not r["record"]:
        _report(r)
        print("no hashes written: nothing was made")
        return 1
    with open(a.file, "rb") as f:
        data = f.read()
    new, n = with_hashes(data, r["record"])
    dst = a.file if a.in_place else a.out or os.path.splitext(a.file)[0] + "-hashed" + hodmod.EXT
    try:
        hodmod.Patch(new)   # (it must still read: a carried file's own sha256 is never changed here)
    except hodmod.PatchError as e:
        print("the file with the new hashes doesn't read back (%s): nothing written" % e)
        return 1
    tmp = dst + ".tmp"
    with open(tmp, "wb") as f:
        f.write(new)
    os.replace(tmp, dst)
    print("%d hash(es) written to %s; checked again:" % (n, dst))
    return 0 if _report(run(dst, chosen, a.loader_data, a.game, a.others)) else 1


if __name__ == "__main__":
    sys.exit(main())
