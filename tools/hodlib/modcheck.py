"""`hodtools check` and `hodtools build-hashes` (Dana's request 6): a .hodmod checked on this PC's game as the Mod
Loader checks it, and its result hashes made for real.

  hodtools check <file.hodmod> [--option id=value ...] [--game <harmonyrecomp.exe>] [--loader-data <folder>]
      reads the mod as the Mod Loader does (hodlib/hodmod.Patch: the manifest, its files), loads its Lua scripts with
      the behaviour engine's own Lua (hodlib/luacheck.py), runs its recipes and resource recipes on the game's own
      files (hodmod.check, as the first mod in the list) and lists every overlay and data file whose expect_sha256 or
      sha256 differs from what comes out. Exit code 0 when everything matches and the mod is compatible.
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
import sys
import zipfile

from . import gamepaths, hodmod, luacheck, luanames, resources

_TOOLS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TITLE_ID = "58410A7A"


def _game(loader_data, exe=None):
    """(exe, game data folder, installed packages folder) of the Mod Loader's game, or of `exe`."""
    cfg = {}
    try:
        with open(os.path.join(loader_data, "config.json"), encoding="utf-8") as f:
            v = json.load(f)
        cfg = v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        pass
    if exe:
        cfg = {"exe": os.path.abspath(exe)}
    elif not (cfg.get("exe") and cfg.get("content_root")):
        found = gamepaths.detect()
        cfg = {"exe": found.get("exe"), "content_root": found.get("content_root")}
    cands = gamepaths.game_data_candidates(cfg.get("exe") or None)   # (as the Mod Loader's game_data_dir)
    if cfg.get("content_root"):
        cands.append(os.path.join(os.path.dirname(os.path.abspath(cfg["content_root"])), "game-data"))
    gd = next((c for c in cands if os.path.isdir(os.path.join(c, "data", "sound"))), None)
    content = cfg.get("content_root")
    if not content and cfg.get("exe"):   # (--game: where that game keeps its DLC, as the Mod Loader's setup finds it)
        content = next((c["path"] for c in gamepaths.content_candidates(cfg["exe"]) if c.get("valid")), None)
    pk = os.path.join(content, "0000000000000000", TITLE_ID, "00000002") if content else None
    return cfg.get("exe"), gd, pk


def run(path, chosen=None, loader_data=None, exe=None):
    """The mod checked -> {"patch", "result" (hodmod.check's), "record", "lua" ([message] or None: not checked),
    "values", "resources" (None, or the mod's resources status: "ready" | "missing")}. Raises hodmod.PatchError for a
    file the Mod Loader can't read."""
    loader_data = loader_data or os.path.join(_TOOLS, "modloader", "loader_data")
    p = hodmod.Patch(path)
    try:
        lua = luacheck.check(luacheck.lua_scripts(p))
    except OSError as e:
        lua = ["(the Lua check could not run: %s)" % e]
    exe_path, gd, pk = _game(loader_data, exe)
    out = {"patch": p, "lua": lua, "record": {}, "values": p.option_values(chosen), "resources": None,
           "game": exe_path, "names": luanames.check(luacheck.lua_scripts(p))}
    if not exe_path:
        out["result"] = {"status": "incompatible", "reason": "no game found: choose it in the Mod Loader's Settings, or "
                                                             "pass --game <harmonyrecomp.exe>"}
        return out
    reader = None
    if p.m.get("resources"):
        res = resources.Resources(os.path.join(loader_data, "hodmods"), p.id, p.m["resources"])
        ready = bool(res.status()["ready"])
        out["resources"] = "ready" if ready else "missing"
        reader = res.reader() if ready else None
    out["result"] = hodmod.check(p, exe_path, gd, chosen, None, pk, hodmod.Stack(gd, None, pk), reader,
                                 record=out["record"])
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
    zin = zipfile.ZipFile(io.BytesIO(data))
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
    b = m.get("behaviour") or {}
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
    ap.add_argument("--loader-data", help="the Mod Loader's data folder (default: tools/modloader/loader_data)")
    ap.add_argument("--out", help="build-hashes: the file to write (default: <name>-hashed.hodmod)")
    ap.add_argument("--in-place", action="store_true", help="build-hashes: write over the file itself")
    a = ap.parse_args(argv)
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
        r = run(a.file, chosen, a.loader_data, a.game)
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
    return 0 if _report(run(dst, chosen, a.loader_data, a.game)) else 1


if __name__ == "__main__":
    sys.exit(main())
