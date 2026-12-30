"""Offline tests of `hodtools new` and `hodtools pack` (modnew.py, modpack.py): python -I tools/hodlib/test_modnew.py

Every kind makes a skeleton that packs and passes `hodtools check` (the Mod Loader's checks: the Lua scripts load, the
manifest reads, no `hod.*` name the engine lacks, and, when a game is found, the status "compatible"); the files each
kind promises are there; bad names and an existing folder are refused; the zip is the same bytes on a second pack;
packing refuses a manifest the Mod Loader would refuse and never writes then; files outside files/ (the README, the
autocomplete) are not packed; the autocomplete in the skeleton is the generator's current output."""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import behaviourmod, hodmod, hodmod2, modcheck, modnew, modpack  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="modnew_")
    keep, hodmod.ENEMY_BY_MODULE = hodmod.ENEMY_BY_MODULE, True   # (the enemy skeleton has no slot)
    try:
        run(tmp)
    finally:
        hodmod.ENEMY_BY_MODULE = keep
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


def run(tmp):
    for kind in modnew.KINDS:
        name = "t-" + kind
        dst = modnew.create(kind, name, os.path.join(tmp, name))
        for f in ("hodmod.json", "README.md", ".luarc.json", os.path.join("luals", "hod_api.lua")):
            check(os.path.isfile(os.path.join(dst, f)), "%s: has %s" % (kind, f))
        check(not any("{{" in open(os.path.join(d, f), encoding="utf-8", errors="ignore").read()
                      for d, _, fs in os.walk(dst) for f in fs if not f.endswith(".png") and "luals" not in d),
              "%s: no placeholder is left in any file" % kind)
        check(all("{{" not in p for d, _, fs in os.walk(dst) for p in fs + [d]), "%s: none in a file name" % kind)
        m = json.load(open(os.path.join(dst, "hodmod.json"), encoding="utf-8"))
        check(any(k.startswith("_") for k in m), "%s: the manifest carries notes (keys starting with _)" % kind)
        check(open(os.path.join(dst, "luals", "hod_api.lua"), encoding="utf-8").read() ==
              open(os.path.join(modnew.LUALS, "hod_api.lua"), encoding="utf-8").read(), "%s: the autocomplete is the generated file" % kind)
        mod_id, data, _ = modpack.pack(dst)
        check(mod_id == name, "%s: packs (the Mod Loader's own read passes)" % kind)
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        check("hodmod.json" in names and not any(n.startswith(("luals", ".luarc", "README")) for n in names),
              "%s: only the manifest and files/ are packed (%s)" % (kind, ", ".join(names)))
        check(modpack.pack(dst)[1] == data, "%s: packing twice gives the same bytes" % kind)
        out = os.path.join(tmp, name + ".hodmod")
        with open(out, "wb") as f:
            f.write(data)
        r = modcheck.run(out)
        check(r["lua"] == [], "%s: every Lua script loads" % kind)
        check(r["names"] == [], "%s: no hod.* name the engine lacks (%s)" % (kind, r["names"]))
        check(m["format_version"] == 2, "%s: a mod of format 2" % kind)
        text = json.dumps({k: v for k, v in m.items() if not k.startswith("_")})
        check(not re.search(r'"(slot|seat|tested_index|row|built_package|needs|builds)"', text), "%s: no slot numbers" % kind)
        if r.get("game") and r["result"]["status"] == "incompatible" and "only OpenHoD runs" in r["result"]["reason"]:
            print("note: the game on this PC isn't OpenHoD: the status is not checked")
        elif r.get("game"):
            check(r["result"]["status"] == "compatible", "%s: hodtools check: %s" % (kind, r["result"]["status"]))
        else:
            print("note: no game on this PC: the status is not checked")
        if kind == "enemy":
            check(m["needs_features"] == [behaviourmod.MODULE_FEATURE], "enemy: the OpenHoD feature it needs")
            check(open(os.path.join(dst, "files", "kit", "portrait.png"), "rb").read(8) == b"\x89PNG\r\n\x1a\n",
                  "enemy: a portrait.png is made")
        if kind == "character":
            check("hud_icon" in m["characters"][0], "character: its head in the HUD is written in the manifest")
            del m["characters"][0]["hud_icon"]
            try:
                hodmod2.parse(m, set(names))
                check(False, "character: refused without hud_icon")
            except hodmod2.Mod2Error as e:
                check("hud_icon" in str(e), "character: refused without hud_icon (%s)" % e)
    # refusals
    for bad in ("Bad Name", "UPPER", "-x", "a" * 41, ""):
        try:
            modnew.create("script", bad, os.path.join(tmp, "bad"))
            check(False, "name %r is refused" % bad)
        except ValueError:
            check(True, "name %r is refused" % bad)
    check(not os.path.exists(os.path.join(tmp, "bad")), "a refused name leaves nothing")
    try:
        modnew.create("script", "t-script", os.path.join(tmp, "t-script"))
        check(False, "an existing folder is refused")
    except ValueError:
        check(True, "an existing folder is refused")
    for kind in modnew.KINDS:   # (a title with a quote and a backslash, as the Mod Loader's New mod... may send)
        q = modnew.create(kind, "q-" + kind, os.path.join(tmp, "q-" + kind), 'Simon\'s "Best" C:\\x')
        try:
            m = json.load(open(os.path.join(q, "hodmod.json"), encoding="utf-8"))
        except ValueError as e:
            m = {"title": "not JSON: %s" % e}
        check(m.get("title") == 'Simon\'s "Best" C:\\x', "%s: a title with quotes and a backslash keeps hodmod.json valid (%r)"
              % (kind, m.get("title")))
        q_out = os.path.join(tmp, "q-%s.hodmod" % kind)
        check(modpack.main([q, "-o", q_out]) == 0, "%s: that skeleton packs" % kind)
    try:
        modnew.create("nope", "x", os.path.join(tmp, "x"))
        check(False, "an unknown kind is refused")
    except ValueError:
        check(True, "an unknown kind is refused")
    # pack refuses a broken manifest and a native file; writes nothing
    dst = os.path.join(tmp, "t-script")
    mp = os.path.join(dst, "hodmod.json")
    good = open(mp, encoding="utf-8").read()
    m = json.loads(good)
    m["scripts"][0]["lua"] = "files/behaviour/missing.lua"
    open(mp, "w", encoding="utf-8").write(json.dumps(m))
    check(modpack.main([dst, "-o", os.path.join(tmp, "o.hodmod")]) == 1 and not os.path.exists(os.path.join(tmp, "o.hodmod")),
          "pack: a script the manifest names but the folder lacks is refused, nothing written")
    open(mp, "w", encoding="utf-8").write(good)
    open(os.path.join(dst, "files", "behaviour", "x.dll"), "wb").write(b"MZ")
    check(modpack.main([dst, "-o", os.path.join(tmp, "o.hodmod")]) == 1, "pack: native code in files/ is refused")
    os.remove(os.path.join(dst, "files", "behaviour", "x.dll"))
    open(os.path.join(dst, "files", "behaviour", "bad.lua"), "w").write("this is not lua (")
    m = json.loads(good)
    m["scripts"].append({"id": "bad", "lua": "files/behaviour/bad.lua"})
    open(mp, "w", encoding="utf-8").write(json.dumps(m))
    check(modpack.main([dst, "-o", os.path.join(tmp, "o.hodmod")]) == 1, "pack: a Lua syntax error is refused")


if __name__ == "__main__":
    sys.exit(main())
