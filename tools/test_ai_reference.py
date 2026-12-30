"""docs/HODMOD_REFERENCE_FOR_AI.md against the code: every name the tools and the script engine take is in the text, every hod.* name in the
documents for script writers exists, and every example passes the Mod Loader's own reader.

  py -3 -I tools/test_ai_reference.py

A new manifest key, capability, recipe, event, hod.* function or hodtools command fails here until the text says what it is.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(HERE, "modloader")]
from hodlib import behaviourmod, hodmod, hodmod2, kinds, luaast, luaenemy, mod2enemies, recipes, resrecipes   # noqa: E402
from hodlib.scratch import ownedit   # noqa: E402

DOC = "docs/HODMOD_REFERENCE_FOR_AI.md"
FAILED = []
# hod.* names that hod_api.lua doesn't hold on purpose, with the reason.
OTHER_SCRIPTS = {"enemy": "an enemy's own script (ENEMY_LUA_GUIDE.md), another environment"}
# hodtools commands nobody who writes a mod needs.
ABSENT = {"floor_below", "shot", "time"}   # (the text says that there is no such call)
INNER = {"editor", "loader", "editor-server", "loader-server", "hodsense-pad", "hodsense-softpad", "play", "use-game", "extract-library",
         "extract-portraits", "extract-sprites", "extract-gimmick-sprites"}


def check(good, what):
    print(("ok    " if good else "FAIL  ") + what)
    if not good:
        FAILED.append(what)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def missing(names, text):
    """The names the text has nowhere as a word of its own."""
    return sorted(n for n in names if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(n), text))


def names(doc):
    lists = {
        "capabilities (needs)": hodmod.CAPABILITIES,
        "table recipes": recipes.KINDS,
        "resource recipes": resrecipes.KINDS,
        "format 2 keys": hodmod2.TOP_KEYS,
        "format 2 item keys": hodmod2.ITEM_KEYS,
        "format 2 character keys": hodmod2.CHARACTER_KEYS + hodmod2.SCRIPT_KEYS + hodmod2.CHANGE_KEYS,
        "format 2 enemy keys": mod2enemies.ENEMY_KEYS,
        "format 2 look keys": hodmod2.LOOK_KEYS,
        "what format 2 refuses": hodmod2.OLD_BLOCKS,
        "level keys": kinds.LEVEL_KEYS + kinds.LEVEL_SHAPE_KEYS,
        "shape and tag keys": kinds.SHAPE_KEYS | kinds.TAG_KEYS | kinds.ICON_KEYS | kinds.LABEL_KEYS,
        "a host character's keys": behaviourmod.HOST_KEYS,
        "an enemy's keys in a behaviour block": behaviourmod.ENEMY_KEYS,
    }
    for what, of in lists.items():
        gone = missing(of, doc)
        check(of and not gone, "%s: all %d in the text %s" % (what, len(of), gone))
    main = read("tools/hodtools.py")
    commands = {c for line in re.findall(r"cmd (?:==|in) (.*?):\s", main) for c in re.findall(r'"([a-z-]+)"', line)} - INNER
    gone = [c for c in sorted(commands) if "hodtools " + c not in doc]
    check(len(commands) > 8 and not gone, "hodtools commands: all %d in the text %s" % (len(commands), gone))


def scripts(doc):
    api = read("tools/hodlib/luals/hod_api.lua")
    calls = set(re.findall(r"^function hod\.([\w.]+)\(", api, re.M)) | {c.split(".")[0] for c in re.findall(r"^hod\.([\w.]+) *=", api, re.M)}
    events = set(re.findall(r'event: *"([a-z_]+)"', api))
    gone = sorted(c for c in calls if not re.search(r"\bhod\.%s\b" % re.escape(c), doc))
    check(len(calls) > 150 and not gone, "hod.* names: all %d in the text %s" % (len(calls), gone))
    gone = missing(events, doc)
    check(len(events) > 40 and not gone, "events: all %d in the text %s" % (len(events), gone))
    groups = {c.split(".")[0] for c in calls}
    known = calls | groups | set(re.findall(r"\bhod\.([\w.]+)", api))
    for path in (DOC, "docs/HOD_AUTOCOMPLETE.md", "docs/ENEMY_LUA_GUIDE.md"):
        used = {u.rstrip(".") for u in re.findall(r"(?<![\w./])hod\.([a-z_][\w.]*)", read(path))}
        used = {u for u in used if u not in known and u.split(".")[0] not in OTHER_SCRIPTS and u not in ("lua", "name") and u not in ABSENT}
        used = {u for u in used if not (u.split(".")[0] in known and "." in u and u.split(".")[0] not in groups)}   # (hod.stage().x)
        check(not used, "%s: every hod.* name exists %s" % (path, sorted(used)))


def enemies(doc):
    keys = set(ownedit.SHOT_KEYS)
    gone = sorted(k for k in keys if not re.search(r'[`"]%s[`"]' % re.escape(k), doc))
    check(len(keys) > 12 and not gone, "a shot's keys: all %d in the text %s" % (len(keys), gone))
    real = {row[0] for _title, rows in luaenemy.DOCS for row in rows}
    used = {c for c in re.findall(r"\bme:([a-z_]+)", doc) if not c.endswith("_")}   # ("me:part_...": a group)
    check(len(real) > 40 and not used - real, "every me:* call exists %s" % sorted(used - real))
    bad = []
    for text in re.findall(r"^```lua[^\n]*\n(.*?)^```", doc, re.M | re.S):
        try:
            luaast.parse(text)
        except luaast.LuaError as e:
            bad.append("%s: %s" % (text[:40], e))
    check(not bad, "every Lua example can be read %s" % bad)


def examples(doc):
    blocks = re.findall(r"^```json\n(.*?)^```", doc, re.M | re.S)
    whole, bad = 0, []
    for n, text in enumerate(blocks):
        value, minted = None, iter(range(100))   # ("<a uuid>": the author mints one)
        text = re.sub(r'"<[^">]*(?:uuid|identity)[^">]*>"', lambda _m: '"5b0c7e9a-3f1d-4c62-9a8e-1d2f3b4c%04x"' % next(minted), text)
        for form in (text, "{%s}" % text.strip().rstrip(","), "[%s]" % text):
            try:
                value = json.loads(form)
                break
            except ValueError:
                continue
        if value is None:
            if "..." not in text:   # (a shortened one says so)
                bad.append("block %d is no JSON: %s" % (n, text[:60]))
            continue
        if isinstance(value, dict) and set(value) == {"levels"}:
            value = dict(value, format="hodmod", format_version=2, uuid="5b0c7e9a-3f1d-4c62-9a8e-1d2f3b4c5d6e", id="made-up", title="Made up")
        if not isinstance(value, dict) or value.get("format") != "hodmod":
            continue
        whole += 1
        files = sorted(set(re.findall(r'"(files/[^"]+[^"/])"', text)))
        try:
            if value["format_version"] == 2:
                files += [f + "x.opd" for f in re.findall(r'"(files/[^"]+/)"', text)] + [f + "hurt.wav" for f in re.findall(r'"(files/[^"]+/)"', text)]
                hodmod2.parse(value, files)
            else:
                files += ["files/packages/%s/data/x.dat" % q["id"] for q in value.get("packages") or ()]   # (the zip holds them)
                hodmod.parse_manifest(value, files)
        except ValueError as e:
            bad.append("%s: %s" % (value.get("id"), e))
    check(whole >= 6 and not bad, "%d whole examples pass the reader, %d blocks are JSON %s" % (whole, len(blocks), bad))
    guide = read("docs/MARKUP_AND_BUILD.md")
    bad = []
    for text in re.findall(r"^```json\n(\{\s*\"format\".*?)^```", guide, re.M | re.S):
        try:
            hodmod.parse_manifest(json.loads(text), [])
        except ValueError as e:
            bad.append(str(e))
    check(not bad, "the guide's own example passes too %s" % bad)


def main():
    doc = read(DOC)
    names(doc)
    scripts(doc)
    enemies(doc)
    examples(doc)
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main())
