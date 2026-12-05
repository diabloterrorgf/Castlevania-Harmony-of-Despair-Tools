"""The Voice language built-in mod (tools/make_hodmods.py voice_language; the HoD proxy's hod.voice_language): the
shipped .hodmod is the builder's, one option per row of voices.json with the choices game / en / ja (default the
game's), every tag a valid hod.voice_language tag, no tag in two rows, "*" only in the last row, the options data
carries the chosen values, and the .hodmod format takes 24 options (25 refused).
Run: .venv/Scripts/python.exe -I tools/modloader/test_voice_language.py"""
import copy
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
from hodlib import behaviourmod, hodmod  # noqa: E402
import hodmods  # noqa: E402
import make_hodmods  # noqa: E402

FAILS = []
TAG_RE = re.compile(r"[A-Za-z0-9]{1,15}\Z")


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    with open(os.path.join(HERE, "mods", "voice-language.hodmod"), "rb") as f:
        p = hodmod.Patch(f.read())
    m = p.m
    built, files = make_hodmods.voice_language()
    check(m["id"] == "voice-language" and m["needs"] == ["behaviour"] and m["version"] == built["version"],
          "manifest: id, needs, the builder's version")
    rows = json.loads(p.files[make_hodmods.VOICE_LANGUAGE_DATA])["rows"]
    check(rows == json.loads(files[make_hodmods.VOICE_LANGUAGE_DATA])["rows"], "voices.json: the builder's rows")
    check(p.files[make_hodmods.VOICE_LANGUAGE_SCRIPT] == files[make_hodmods.VOICE_LANGUAGE_SCRIPT],
          "script: the builder's")
    opts = [o for o in m["options"] if o["id"] != behaviourmod.DEBUG_OPTION]   # (the loader adds its Debug switch)
    check([o["id"] for o in opts] == [r["option"] for r in rows], "options: one per row, in order")
    check(all(o["default"] == "game" and [c["value"] for c in o["choices"]] == ["game", "en", "ja"] for o in opts),
          "options: The game's setting / English / Japanese, default the game's")
    tags = [t for r in rows for t in r["tags"]]
    check(all(TAG_RE.match(t) for t in tags if t != "*"), "tags: [A-Za-z0-9], 1-15 characters")
    check(len(tags) == len(set(tags)), "tags: none in two rows")
    check(rows[-1]["tags"] == ["*"] and tags.count("*") == 1, "tags: \"*\" only in the last row (other enemies)")
    check({"SOMA", "SOM", "ALUCARD", "ALC", "CIMON", "CIM", "CH13", "C13", "DRA", "DEATH"} <= set(tags),
          "tags: the characters' banks and cues, a host seat's, the bosses'")
    check(len(opts) <= 24, "options: within the format's 24")
    chosen = p.option_values({"soma": "ja", "alucard": "en"})
    act = [{"id": m["id"], "title": m["title"], "patch": p, "chosen": chosen,
            "check": {"plan": {"features": ["behaviour"]}}}]
    (mid, block, _files, _debug), = hodmods.Mods.behaviour_mods(act)
    data = json.loads(block["built"]["data"]["options"])
    check(mid == "voice-language" and data["soma"] == "ja" and data["alucard"] == "en" and data["death"] == "game",
          "start: options data holds the chosen values (the rest the game's)")
    script = files[make_hodmods.VOICE_LANGUAGE_SCRIPT].decode("utf-8")
    check("hod.voice_language(tag, lang)" in script and 'OPT[row.option] or "game"' in script,
          "script: each row's tags set to its option (the game's when not chosen)")
    many = copy.deepcopy(built)
    many["options"] = [dict(built["options"][0], id="o%d" % i) for i in range(24)]
    try:
        hodmod.build_patch(make_hodmods.stamp_uuids(many), files)
        ok24 = True
    except hodmod.PatchError:
        ok24 = False
    many["options"].append(dict(built["options"][0], id="o24"))
    try:
        hodmod.build_patch(make_hodmods.stamp_uuids(many), files)
        ok25 = True
    except hodmod.PatchError:
        ok25 = False
    check(ok24 and not ok25, "format: 24 options load, 25 are refused")
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
