"""The Practice mode built-in mod (tools/make_hodmods.py practice_mode, docs/research/PRACTICE_MODE.md): the shipped
.hodmod parses and is the tools' own (the shipped record, the Mod Loader's layout and listing), it depends on the
Hitbox overlay, its options reach the script as the "options" data, its keys avoid the game's and the tools' keys, its
status line uses the overlay's bold font, and its offline tests (hodtools test, the mock game) pass.
Run: .venv/Scripts/python.exe -I tools/modloader/test_practice_mode.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import behaviourmod, debug_font_art, hodmod, shippedmods  # noqa: E402
import hodmods  # noqa: E402

FAILS = []
MOD = os.path.join(HERE, "mods", "practice-mode.hodmod")
SRC = os.path.join(HERE, "builtin", "practice-mode")
RESERVED = {"F%d" % i for i in range(1, 13)} | {"END"}   # (the recomp's, Windows', Steam's and the overlay's keys)


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    p = hodmod.Patch(MOD)
    m = p.m
    over = hodmod.Patch(os.path.join(HERE, "mods", "hitbox-overlay.hodmod")).m
    check(m["id"] == "practice-mode" and m["needs"] == ["behaviour"] and m.get("online") == "local-only",
          "manifest: a behaviour-only mod, online local-only")
    dep = m.get("depends") or []
    check(len(dep) == 1 and dep[0]["uuid"] == over["uuid"] and dep[0]["min_version"] <= over["version"],
          "manifest: depends on the shipped Hitbox overlay")
    rec = shippedmods.load(os.path.join(HERE, "mods"))
    check(rec and rec.get("practice-mode", {}).get("uuid") == m["uuid"] and
          rec["practice-mode"]["version"] == m["version"] and rec["practice-mode"]["privileged"] == [],
          "shipped.json: the tools' own, no privileged powers")
    keys = [o for o in m["options"] if o["id"].startswith("key_")]
    check(len(keys) == 4 and all(not (RESERVED & {c["value"] for c in o["choices"]}) for o in keys),
          "options: four keys, none of F1-F12 or End")
    check(len({o["default"] for o in keys}) == 4, "options: the four default keys differ")
    with open(os.path.join(SRC, "practice_mode.lua"), encoding="utf-8") as f:
        lua = f.read()
    check(p.files.get("files/behaviour/practice_mode.lua", b"").decode("utf-8") == lua,
          "the .hodmod carries the builtin folder's script (rebuilt after the last change)")
    adv = re.search(r'^local B_ADV = "([^"]*)"$', lua, re.M)
    check(adv and adv.group(1) == debug_font_art.bold_advances() and
          'hod.sprite("data/opd/skill/dbg/p_%s.opd")' % debug_font_art.BOLD_NAME in lua,
          "lua: the status line draws the overlay's bold font with its advances")
    for o in m["options"]:
        if o["id"] == behaviourmod.DEBUG_OPTION:   # (the parser's own Debug switch)
            continue
        if not o["id"].startswith("key_"):
            check(('opt("%s", "%s")' % (o["id"], o["default"])) in lua, "lua: option %s defaults as the manifest" % o["id"])
        else:
            check(('key_opt("%s", "%s")' % (o["id"], o["default"])) in lua, "lua: key %s defaults as the manifest" % o["id"])

    chosen = dict(p.option_values({"hp_mp": "key", "key_onehit": "NUM2"}), **{behaviourmod.DEBUG_OPTION: "off"})
    act = [{"id": m["id"], "title": m["title"], "patch": p, "chosen": chosen,
            "check": {"plan": {"features": ["behaviour"]}}}]
    (mid, block, _files, debug), = hodmods.Mods.behaviour_mods(act)
    opts = json.loads(block["built"]["data"]["options"])
    check(mid == "practice-mode" and not debug and opts["hp_mp"] == "key" and opts["key_onehit"] == "NUM2" and
          opts["key_refill"] == "HOME" and opts["invincible"] == "on", "start: the options data holds the chosen values")

    with tempfile.TemporaryDirectory() as d:
        store = {}
        M = hodmods.Mods(os.path.join(HERE, "mods"), d, lambda n, x: store.get(n, x),
                         lambda n, v: store.__setitem__(n, v), lambda c: None, None, lambda c: [])
        check((MOD, True) in M.listing(), "Mod Loader listing: the file is in the tools' own folder")
        paths, refused, _ = M.layout()
        check((MOD, True) in paths and not any(r[0] == MOD for r in refused), "Mod Loader layout: used as the tools' own")

    r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "hodtools.py"), "test", MOD, "--tests",
                        os.path.join(SRC, "tests")], capture_output=True, text=True)
    last = (r.stdout.strip().splitlines() or [""])[-1]
    check(r.returncode == 0 and re.match(r"\d+ passed, 0 failed", last) is not None,
          "hodtools test: the mock runs pass (%s)" % last)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
