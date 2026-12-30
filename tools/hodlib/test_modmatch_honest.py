"""Every mod these tools ship, show or start somebody off with, through the online rule (modmatch.py): python -I tools/hodlib/test_modmatch_honest.py
Honest mods that must be free online (user, 2026-12-23 and 2026-12-24): characters, what they own, changes of the game's own
characters, own pictures, sounds and texts. Each mod that restricts is listed here with what makes it; a new example or template that restricts
fails until somebody has looked at it and written it down."""
import glob
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import modmatch, modnew  # noqa: E402
from hodlib.modmatch import ENEMIES, FILES, ITEMS, LEVELS, OTHER, SCRIPTS  # noqa: E402

FAILS = []
# Restricting on purpose. ITEMS: new items the game's own characters may use; SCRIPTS: a script that no character's entry lists hears everybody.
RESTRICT = {
    # the tools' own mods
    "collision-shapes": {ITEMS, SCRIPTS, LEVELS}, "survival-arena": {LEVELS},
    # Dana's (new items for Alucard, Shanoa, Soma and Charlotte; enemies): nathan and rusty are free
    "cotm-enemies": {ITEMS, ENEMIES, SCRIPTS, modmatch.SHOTS}, "familiars": {ITEMS, SCRIPTS, modmatch.SPRITES},
    "glyphs": {ITEMS, SCRIPTS}, "shield-rod": {ITEMS, SCRIPTS, modmatch.SPRITES},
    # templates
    "new-script": {SCRIPTS}, "new-item": {ITEMS, SCRIPTS}, "new-enemy": {ENEMIES, SCRIPTS}, "new-level-feature": {LEVELS},
    # examples
    "example-mod-enemies": {ENEMIES, SCRIPTS}, "example-module-func-patch": {OTHER},
}
KINDS = {ITEMS, ENEMIES, SCRIPTS, FILES, LEVELS, OTHER, modmatch.SHOTS, modmatch.SPRITES}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def folder(path):
    """(hodmod.json, files) of a mod's source folder; its files are found by the names the manifest gives them too."""
    with open(os.path.join(path, "hodmod.json"), encoding="utf-8") as f:
        m = json.load(f)
    files = {}
    for d, _dirs, names in os.walk(path):
        for n in names:
            rel = os.path.relpath(os.path.join(d, n), path).replace(os.sep, "/")
            with open(os.path.join(d, n), "rb") as f:
                files[rel] = f.read()
            files.setdefault("files/" + rel, files[rel])
    for s in scripts(m):   # (an example keeps main.lua beside hodmod.json)
        for k in ("lua", "wasm"):
            if s.get(k) and s[k] not in files:
                files[s[k]] = files[os.path.basename(s[k])]
    return m, files


def packed(path):
    z = zipfile.ZipFile(path)
    return json.loads(z.read("hodmod.json")), {n: z.read(n) for n in z.namelist() if n.startswith("files/") and not n.endswith("/")}


def scripts(m):
    return (m.get("scripts") if m.get("format_version") == 2 else (m.get("behaviour") or {}).get("scripts")) or []


def rules(m, files, **kw):
    return modmatch.rules(m, files, {o["id"]: o.get("default") for o in m.get("options") or []}, has_file=lambda t: False, **kw)


def judge(name, m, files, **kw):
    x = rules(m, files, **kw)
    want = RESTRICT.get(name)
    if want is None and (name.startswith("example-") or "/examples/" in name) and x["must"]:
        want = allowed(m)
    check(set(x["why"]) == (want or set()), "%s: %s" % (name, "free" if not x["must"] else "must match (%s)" % ", ".join(x["why"])))


def allowed(m):
    """What an example may restrict by, said by what it is made of, not by modmatch: an item for a game character; a script no character lists."""
    out = set()
    chars = [c for c in m.get("characters") or [] if isinstance(c, dict)]
    game = [c for c in chars if str(c.get("id")).startswith("game:")]
    own = [c for c in chars if c not in game]
    if m.get("items") and (game or not own) or any(not i.get("characters") for i in m.get("item_slots") or []):
        out.add(ITEMS)
    listed = {s for c in chars for s in c.get("scripts") or []}
    if any(s["id"] not in listed for s in scripts(m)):
        out.add(SCRIPTS)
    return out


def shipped():
    for p in sorted(glob.glob(os.path.join(glob.escape(HERE), "..", "modloader", "mods", "*.hodmod"))):
        m, files = packed(p)
        judge(m["id"], m, files, builtin=True)


def templates():
    tmp = tempfile.mkdtemp(prefix="honest_")
    try:
        for kind in modnew.KINDS:
            m, files = folder(modnew.create(kind, "new-" + kind, os.path.join(tmp, kind)))
            judge("new-" + kind, m, files)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def examples():
    top = os.path.join(ROOT, "examples")
    n = 0
    for p in sorted(glob.glob(os.path.join(glob.escape(top), "**", "hodmod.json"), recursive=True)):
        m, files = folder(os.path.dirname(p))
        if m["id"] == "survival-arena":   # (builtin_update: a newer survival arena)
            continue
        judge(m["id"] if m["id"] in RESTRICT else "/examples/" + m["id"], m, files)
        n += 1
    check(n > 25, "%d examples" % n)


def moves():
    """Every Lua script the Character Builder puts in a character."""
    n = 0
    for p in sorted(glob.glob(os.path.join(glob.escape(ROOT), "tools", "charhost", "**", "*.lua"), recursive=True)):
        with open(p, "rb") as f:
            n += 1
            if modmatch.lua_world(f.read()):
                check(False, "the Character Builder's %s would restrict its character" % os.path.relpath(p, ROOT))
    check(n > 5, "%d scripts of the Character Builder are free" % n)


def kinds_of_honest():
    """One mod of each honest kind that the examples don't have."""
    u = "22222222-2222-4222-8222-2222222222%02d"
    hero = {"id": "hero", "uuid": u % 1, "name": "Hero", "host": "simon", "start": {"main_hand": "blade"}, "equips": {"items": ["blade"]}}
    blade = {"id": "blade", "uuid": u % 2, "kind": "weapon", "copy_of": "game:weapon/x", "set": {"attack": 9999}}
    files = {"files/a.dds": b"a", "files/a.opd": b"b", "files/s.lua": b"-- hod.spawn_enemy, (hod)\nhod.on('x', function() hod.log('(hod)') end)"}
    ov = lambda *os_: {"overlays": [dict({"id": "o%d" % i}, **o) for i, o in enumerate(os_)]}   # noqa: E731
    for name, m in {
            "a character": {"characters": [hero], "items": [blade]},
            "a character with a script that talks about other calls": {"characters": [dict(hero, scripts=["s"])], "items": [blade], "scripts": [{"id": "s", "lua": "files/s.lua"}]},
            "a character with new sprite files": dict({"characters": [hero], "items": [blade]}, **ov(
                {"target": "data/opd/player/hero.opd", "file": "files/a.opd", "new": True}, {"target": "data/opd/player/hero.dds", "file": "files/a.dds", "new": True})),
            "a character whose weapon is in a chest and dropped": {"characters": [hero], "items": [blade], "loot": {
                "chests": [{"stage": "game:stage/00", "chest": 1, "item": "blade", "chance": 10}], "drops": [{"enemy": "game:enemy/bat", "item": "blade", "chance": 5}]}},
            "chests and drops of the game's items": {"loot": {"chests": [{"stage": "game:stage/00", "chest": 1, "item": "game:weapon/x", "chance": 100},
                {"stage": "game:stage/00", "chest": "boss", "item": "game:weapon/y", "remove": True}], "drops": [{"enemy": "game:enemy/bat", "item": "game:weapon/x", "chance": 50}]}},
            "a game character with a script": {"characters": [{"id": "game:character/soma", "scripts": ["s"]}], "scripts": [{"id": "s", "lua": "files/s.lua"}]},
            "looks": {"looks": [{"uuid": u % 3, "character": "game:character/soma", "name": "Red", "recolor": {"hue": 90}}]},
            "pictures": ov({"target": "data/texture/a.dds", "file": "files/a.dds"}, {"target": "data/texture/new.png", "file": "files/a.dds", "new": True}),
            "sounds and music": dict({"sounds": [{"id": "s", "file": "files/a.wav"}]}, **ov({"target": "data/sound/bgm.xwb", "file": "files/a.dds"}, {"target": "data/sound/bgm.xsb", "file": "files/a.dds"})),
            "texts": dict({"text_keys": {"a": "b"}}, **ov({"target": "data/text/menu.dds", "build": {"kind": "text-add", "params": {}}}, {"target": "data/font/a.fnt", "file": "files/a.dds"}))}.items():
        x = rules(dict({"format": "hodmod", "format_version": 2, "id": "m", "uuid": u % 9}, **m), files)
        check(not x["must"], "%s: %s" % (name, "free" if not x["must"] else "must match (%s)" % ", ".join(x["why"])))


if __name__ == "__main__":
    assert all(v <= KINDS for v in RESTRICT.values())
    for t in (shipped, templates, examples, moves, kinds_of_honest):
        t()
    print("%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)
