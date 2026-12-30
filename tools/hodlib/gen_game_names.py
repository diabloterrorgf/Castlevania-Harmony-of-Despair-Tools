"""Writes tools/hodlib/game_names.json, the list behind "game:<kind>/<name>" (gamenames.py), from the official tables:
the item sets and enemy tables of the base game and every official DLC, and their English text.

  .venv/Scripts/python.exe -I tools/hodlib/gen_game_names.py            add what is missing
  .venv/Scripts/python.exe -I tools/hodlib/gen_game_names.py --check    exit 1 when something is missing

The list is FROZEN: mods name things by it. A name already in the file is kept as it is, whatever the tables say now;
only official things that have no name yet are added, at the end of their kind. Needs every official DLC installed.
"""
import json
import os
import struct
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import gamenames, items, itemslots, library, txrc  # noqa: E402

# The official characters (identity.official("character", id)): the short name mods and the character hosts use.
CHARACTERS = ((1, "soma", "Soma Cruz"), (2, "alucard", "Alucard"), (3, "jonathan", "Jonathan Morris"),
              (4, "julius", "Julius Belmont"), (5, "richter", "Richter Belmont"), (6, "shanoa", "Shanoa"),
              (7, "charlotte", "Charlotte Aulin"), (8, "yoko", "Yoko Belnades"), (9, "maria", "Maria Renard"),
              (10, "simon", "Simon Belmont"), (11, "fuma", "Getsu Fuma"), (16, "axe-armor", "Axe Armor"))
DIFFICULTIES = ((0, "normal", "Normal"), (1, "hard", "Hard"))
# Enemy record name -> English name. The game's bestiary text isn't in record order, so the pairs are written down here
# (the Level Editor's ENEMY_NAMES, with the game's own spelling); official() stops at one the game doesn't have.
ENEMIES = {
    "zombi": "Zombie", "armc02": "Bat", "ya_skl": "Skeleton", "sf_bor": "Ghost", "axe_am": "Axe Knight",
    "eye": "Peeping Eye", "amala": "Amalaric Sniper", "nirus": "Fleaman", "fm68": "Merman", "boosk": "Spittle Bone",
    "honeb": "Bone Pillar", "minoHD": "Minotaur", "sf_une": "Une", "syoku": "Man-eating Plant", "matan0": "Moldy Corpse",
    "ent": "Treant", "pros": "Persephone", "oferia": "Frozen Shade", "fu_he": "Ectoplasm", "imp": "Imp",
    "wdrag": "White Dragon", "maze": "Aliorumnas", "succ": "Yorick", "grasha": "Glasya Labolas", "cyupa": "Cave Troll",
    "medusa": "Medusa Head", "majo": "Witch", "sakyu": "Succubus", "frdm": "Fire Demon", "buer": "Buer",
    "snip0": "Lerajie", "troop": "Gurkha Master", "frank": "The Creature", "dula00": "Dullahan", "harpy": "Harpy",
    "fu_sg": "Skeleton Gunman", "disk00": "Disc Armor", "sedm": "Sea Demon", "mimi00": "Mimic", "halfh": "Dead Warrior",
    "YA_SK7": "Nova Skeleton", "thdm": "Thunder Demon", "spec00": "Specter", "evil": "Malachi", "final": "Final Guard",
    "fafni": "Gergoth", "puppet": "Puppet Master", "last": "Menace", "brau": "Brauner", "death": "Death",
    "x1dr00": "Dracula", "x1dr01": "Dracula", "DRA3": "Dracula",   # (his three forms: dracula, dracula-2, dracula-3)
    "asyu": "Astarte", "mum": "Mummy",
    "DLL_PSfishh": "Fish Head", "DLL_PSkillerf": "Killer Fish", "DLL_PSukobach": "Ukoback", "DLL_Region": "Legion",
    "DLL_PSanfauglir": "Warg", "DLL_PSberrigan": "Slogra", "DLL_PSgaibon": "Gaibon", "DLL_PsBeel": "Beelzebub",
    "DLL_FcDraPet": "R. Dracula's Pet", "DLL_FcGuillotine": "R. Guillotine",
    "DLL_FCzombi": "R. Zombie", "DLL_FClance": "R. Black Knight", "DLL_FCaxe": "R. Axe-Man",
    "DLL_FCpanther": "R. Black Leopard", "DLL_FCghost": "R. Ghost", "DLL_FCbat": "R. Vampire Bat",
    "DLL_FCbonep": "R. Dragon Cannon", "DLL_FCcrow": "R. Raven", "DLL_FCredskl": "R. Red Skeleton",
    "DLL_FCskl": "R. Skeleton", "DLL_FCwhitedra": "R. Skele-Dragon", "DLL_FCmeduhead": "R. Medusa",
    "DLL_FCnomi": "R. Hunchback", "DLL_FCfishman": "R. Fish Man", "DLL_FCaltair": "R. Eagle",
    "DLL_FCbigbat": "R. Phantom Bat", "DLL_FCmedusa": "R. Queen Medusa", "DLL_FCmummy": "R. Mummy Man",
    "DLL_FCfranc": "R. The Creature", "DLL_FCdeath": "R. Grim Reaper", "DLL_FcDracula": "R. The Count",
    "DLL_FuFugubara": "Kung Fugu", "DLL_FuHisyouka": "Flying Flower", "DLL_FuSimon": "Hellmont",
    "DLL_FuHannya": "Pejora's Mask", "DLL_FuKetsugan": "Peepillary", "DLL_FuHiguruma": "Gyropyre",
    "DLL_FuDokugan": "Decapiclops", "DLL_FuKyokotsu": "Oxocutioner", "DLL_FuRyukibi": "Chimyriad",
    "DLL_Ryukotsu": "Ryukotsuki", "DLL_FuHbsr": "Fire Pillar",
}
NO_GAME_TEXT = {"DLL_FcDraPet", "DLL_FcGuillotine", "DLL_FuHbsr"}   # (parts of a boss fight or stage: our own names)
ENEMY_GROUP, STAGE_GROUP = 9, 12   # (text groups)
STAGE_TITLES = {"stage00_04": "Beauty, Desire, Situation Dire"}   # (its package's bank has no title text)
ENEMY_FIRST_DLC, ENEMY_PER_PACKAGE = 56, 10   # (package N's records: the fork's ids/gen_official.py)


def _text(pkg, folder):
    p = os.path.join(library.GAME_DATA, "data", "text", "textres_en.txrc") if not pkg else \
        os.path.join(folder, "data", "text", "textres%02d_en.txrc" % pkg)
    return txrc.read(open(p, "rb").read())[1][0]


def official():
    """{kind: [(number, title, key)]} of every official thing, in number order (characters and difficulties: with
    their fixed name as a 4th value)."""
    out = {k: [] for k in gamenames.KINDS}
    by_type = {k.type: k for k in itemslots.KINDS.values()}
    for e in items.catalog():
        k = by_type.get(e["type"])
        if k is not None and e["index"] < k.official:
            out[k.name].append((k.base + e["index"], e["name"], ""))
    folders = {0: None}
    folders.update((library.package_number(f), f) for f in library.official_folders())
    texts = {n: _text(n, f) for n, f in folders.items()}
    known = {t for x in texts.values() if len(x) > ENEMY_GROUP for t in x[ENEMY_GROUP]}
    for n, f in sorted(folders.items()):
        p = os.path.join(library.GAME_DATA, "data", "enemy", "EnemyParam.dat") if not n else \
            os.path.join(f, "data", "enemy", "EnemyParam%02d.dat" % n)
        if not os.path.exists(p):
            continue
        b = open(p, "rb").read()
        first = ENEMY_FIRST_DLC + (n - 1) * ENEMY_PER_PACKAGE if n else 0
        for i in range(struct.unpack_from(">I", b, 8)[0]):
            rec = b[12 + 0x60 * i + 0x50:12 + 0x60 * (i + 1)].split(b"\0")[0].decode("ascii")
            if rec not in ENEMIES:
                raise SystemExit("enemy record %s has no English name here" % rec)
            if rec not in NO_GAME_TEXT and ENEMIES[rec] not in known and rec != "asyu":   # (the game: "Ashtarte" for
                raise SystemExit("the game has no enemy named %r (%s)" % (ENEMIES[rec], rec))   # her, "Astarte" for her soul
            out["enemy"].append((first + i, ENEMIES[rec], rec))
    for s in library.stages():
        tid = s.sdef.stage_id & 0xFFFF
        group = texts[s.package][STAGE_GROUP]
        title = STAGE_TITLES.get(s.key) or group[tid]
        out["stage"].append((s.sdef.chapter, " ".join(title.split()), s.key))
    out["character"] = [(n, t, "", name) for n, name, t in CHARACTERS]
    out["difficulty"] = [(n, t, "", name) for n, name, t in DIFFICULTIES]
    return {k: sorted(v) for k, v in out.items()}


def complete(have, rows):
    """`have` ({kind: [[name, number, title, key?]]}) kept as it is, with a name added for each thing of `rows`
    (official()) that has none."""
    out = {}
    for kind in gamenames.KINDS:
        lst = [list(r) for r in have.get(kind, [])]
        numbers, used = {r[1] for r in lst}, {r[0] for r in lst}
        for row in rows[kind]:
            number, title, key = row[:3]
            if number in numbers:
                continue
            base = row[3] if len(row) > 3 else key[5:].replace("_", "-") if kind == "stage" else gamenames.slug(title)
            name, n = base, 1   # (a stage is named by its file, stage00_03: "00-03")
            while name in used:
                n += 1
                name = "%s-%d" % (base, n)
            used.add(name)
            lst.append([name, number, title] + ([key] if key else []))
        out[kind] = lst
    return out


def render(d):
    lines = ['{', ' "about": "game:<kind>/<name> -> [name, number, English name, file or record]: gen_game_names.py. '
             'FROZEN: never change a name; new ones go at the end of their kind.",', ' "names": {']
    for i, kind in enumerate(gamenames.KINDS):
        lines.append('  "%s": [' % kind)
        lines.append(",\n".join("   " + json.dumps(r, ensure_ascii=False) for r in d[kind]))
        lines.append("  ]" + ("," if i < len(gamenames.KINDS) - 1 else ""))
    return "\n".join(lines + [" }", "}"]) + "\n"


def main(argv):
    have = {}
    if os.path.exists(gamenames.FILE):
        have = json.load(open(gamenames.FILE, encoding="utf-8"))["names"]
    rows = official()
    short = [k.name for k in itemslots.KINDS.values() if len(rows[k.name]) != k.official]
    if short or len(rows["stage"]) != 11:
        raise SystemExit("an official DLC is missing here (%s): install them all first" % (", ".join(short) or "stages"))
    d = complete(have, rows)
    new = sum(map(len, d.values())) - sum(map(len, have.values()))
    if "--check" in argv:
        print("game_names.json %s" % ("misses %d names: run gen_game_names.py" % new if new else "is complete"))
        return 1 if new else 0
    with open(gamenames.FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(d))
    print("%d names (%d new) -> %s" % (sum(map(len, d.values())), new, gamenames.FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
