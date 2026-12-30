"""Loot of format 2 mods for the shared package: the `chests` and `drops` lists of `openhod_items.json`
(MODS_100_INSTALL_PLAN.md section 4 and 4.5; the writer and checker are sharedicons.items_json / read_items_json).

  entries(mods, read_set, records=(), known=()) -> Loot(chests, drops, problems)
      mods:     the parsed hodmod2.Mod of every mod that is on, in load order (a later mod's chance wins when two mods give
                one item the same chest or enemy).
      read_set: read_set(stage_key, hard) -> bytes or None: the bytes of the stage's set file ("stage00_03", True for
                stage00_03_set_hard.dat). None: the file is not installed. library_reader() reads the player's own
                game files; a test gives its own function.
      records:  ((enemy UUID, record name), ...) of the mods' enemies in the installed levels: a mod's enemy has another
                record name in each. known: the UUIDs of every enemy of the mods on this PC, on or off.
      chests:   [{stage, hard, style, x, y, add: [{uuid, chance}], remove: [uuid]}], one entry for each chest, whatever
                the number of mods that name it, sorted by stage, difficulty and place. Ready for items_json(chests=).
      drops:    [{enemy, record, add: [{uuid, chance}]}], one entry for each enemy and record (a mod's enemy in no
                installed level has none). Ready for items_json(drops=).
      problems: one text for each entry that was left out: "<mod id>: loot.chests[2]: ...". Never raises for a mod's
                entry; a mod with a bad entry only loses that entry.
  chance: the mod's percentage as 1/10,000 (2.5% is 250), never below 1.

A chest is found by its stage, its difficulty (a mod that gives none means both) and "boss" (the one treasureBox of style 4)
or its place n: the n-th treasureBox in file order, counted from 1, not counting style 6 (mimics).

  list_chests(read_set) -> [(stage name, hard, place, style, x, y)]   every chest of every official stage; place is
      "boss", n, or "mimic" (a mimic has no place number)
  hodtools list-chests [--stage 00-03] [--hard | --normal]            prints them
"""
import argparse
import dataclasses
import struct
import sys

from . import gamenames, stage

BOSS_STYLE = 4
MIMIC_STYLE = 6
CHANCE_MAX = 10000


@dataclasses.dataclass(frozen=True)
class Loot:
    chests: list
    drops: list
    problems: list

    def __iter__(self):
        return iter((self.chests, self.drops, self.problems))


@dataclasses.dataclass(frozen=True)
class Chest:
    stage: str      # (the stage's file name: "stage00_03")
    hard: bool
    place: object   # ("boss", a number from 1, or "mimic")
    style: int
    x: int
    y: int


def library_reader():
    """read_set for the player's own game files (the base game and the official DLC the editor finds)."""
    from . import library
    by_key = {s.key: s for s in library.stages()}

    def read_set(key, hard):
        s = by_key.get(key)
        path = s and (s.set_hard if hard else s.set_normal)
        try:
            with open(path, "rb") as f:
                return f.read()
        except (OSError, TypeError):
            return None
    return read_set


def chests_of(data, key, hard):
    """The Chest of every treasureBox in a set file's bytes, in file order, each with its place."""
    sf = stage.SetFile.parse(data)
    boxes = [g for g in sf.gimmicks if g.name == "treasureBox" and len(g.params) >= 4]
    styles = [struct.unpack_from(">I", g.params, 0)[0] for g in boxes]
    bosses = styles.count(BOSS_STYLE)
    out, n = [], 0
    for g, st in zip(boxes, styles):
        if st == MIMIC_STYLE:
            place = "mimic"
        else:
            n += 1
            place = "boss" if st == BOSS_STYLE and bosses == 1 else n
        out.append(Chest(key, hard, place, st, g.x, g.y))
    return out


def _stage_key(ref):
    n = gamenames.find("stage", ref.name) if ref.source == "game" else None
    return n.key if n is not None and n.key else None


def list_chests(read_set, only_stage=None, hards=(False, True)):
    """[(stage name, hard, place, style, x, y)] for every official stage (only_stage: a name such as "00-03")."""
    out = []
    for g in gamenames.names()["stage"].values():
        if only_stage and g.name != only_stage:
            continue
        for hard in hards:
            data = read_set(g.key, hard)
            if data is None:
                continue
            for c in chests_of(data, g.key, hard):
                out.append((g.name, hard, c.place, c.style, c.x, c.y))
    return out


class _Problem(Exception):
    pass


class _Finder:
    def __init__(self, read_set):
        self.read_set, self.cache = read_set, {}

    def chests(self, key, hard):
        if (key, hard) not in self.cache:
            try:
                data = self.read_set(key, hard)
            except OSError as e:
                raise _Problem("can't read %s_set%s.dat (%s)" % (key, "_hard" if hard else "", e)) from None
            if data is None:
                raise _Problem("the game has no %s_set%s.dat here" % (key, "_hard" if hard else ""))
            try:
                self.cache[(key, hard)] = chests_of(data, key, hard)
            except (ValueError, struct.error) as e:
                raise _Problem("%s_set%s.dat is not a stage set file (%s)" % (key, "_hard" if hard else "", e)) from None
        return self.cache[(key, hard)]

    def find(self, key, hard, place):
        found = self.chests(key, hard)
        diff = "hard" if hard else "normal"
        if place == "boss":
            boss = [c for c in found if c.style == BOSS_STYLE]
            if len(boss) != 1:
                raise _Problem("%s on %s has %d boss chests (style 4), not one: name it by its place (hodtools "
                               "list-chests)" % (key, diff, len(boss)))
            return boss[0]
        counted = [c for c in found if c.style != MIMIC_STYLE]
        if isinstance(place, bool) or not isinstance(place, int) or not 1 <= place <= len(counted):
            raise _Problem("%s on %s has %d chests, so there is no chest %s (hodtools list-chests)" % (
                key, diff, len(counted), place))
        return counted[place - 1]


def _chance(percent):
    return max(1, min(CHANCE_MAX, int(round(percent * 100))))


def _put(adds, uuid, chance):
    """adds: {uuid: chance} in first-seen order; a later mod's chance for the same item wins."""
    adds[uuid] = chance


def entries(mods, read_set, records=(), known=()):
    """See the module text."""
    finder, places = _Finder(read_set), {}
    for u, record in records:
        places.setdefault(u, []).append(record)
    chests, drops, problems = {}, {}, []
    for mod in mods:
        mid = getattr(mod, "id", None) or getattr(mod, "title", None) or "?"
        for i, e in enumerate(mod.chests):
            where = "%s: loot.chests[%d]" % (mid, i)
            try:
                key = _stage_key(e.stage)
                if key is None:
                    raise _Problem("%s is not one of the game's stages" % e.stage)
                for hard in (False, True) if e.difficulty is None else (e.difficulty == "hard",):
                    try:
                        c = finder.find(key, hard, e.chest)
                    except _Problem as p:
                        problems.append("%s: %s" % (where, p))
                        continue
                    slot = chests.setdefault((key, hard, c.style, c.x, c.y), {"add": {}, "remove": []})
                    if e.remove:
                        if str(e.item.uuid) not in slot["remove"]:
                            slot["remove"].append(str(e.item.uuid))
                    else:
                        _put(slot["add"], str(e.item.uuid), _chance(e.chance))
            except _Problem as p:
                problems.append("%s: %s" % (where, p))
        for i, d in enumerate(mod.drops):
            where = "%s: loot.drops[%d]" % (mid, i)
            if d.enemy.source != "game":
                for record in places.get(d.enemy.uuid, ()):
                    _put(drops.setdefault((d.enemy.uuid, record), {}), str(d.item.uuid), _chance(d.chance))
                if d.enemy.uuid not in places and d.enemy.uuid not in known:
                    problems.append("%s: no mod here has the enemy %s" % (where, d.enemy))
                continue
            g = gamenames.find("enemy", d.enemy.name)
            if g is None or not g.key:
                problems.append("%s: %s is not an enemy of the game's with a record name, so its drops can't be listed" % (
                    where, d.enemy))
                continue
            _put(drops.setdefault((str(d.enemy.uuid), g.key), {}), str(d.item.uuid), _chance(d.chance))
    out_c = []
    for (key, hard, style, x, y), s in sorted(chests.items()):
        c = {"stage": key, "hard": hard, "style": style, "x": x, "y": y}
        if s["add"]:
            c["add"] = [{"uuid": u, "chance": n} for u, n in s["add"].items()]
        if s["remove"]:
            c["remove"] = list(s["remove"])
        out_c.append(c)
    out_d = [{"enemy": u, "record": record, "add": [{"uuid": a, "chance": n} for a, n in add.items()]}
             for (u, record), add in sorted(drops.items())]
    return Loot(out_c, out_d, problems)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools list-chests", description="Lists the chests of the game's stages with the "
                                 "place an author writes in a mod's loot.chests (\"boss\" or a number from 1).")
    ap.add_argument("--stage", help="only this stage, such as 00-03 (hodtools names --kind stage)")
    ap.add_argument("--hard", action="store_true", help="only the Hard files")
    ap.add_argument("--normal", action="store_true", help="only the Normal files")
    a = ap.parse_args(argv)
    hards = (True,) if a.hard and not a.normal else (False,) if a.normal and not a.hard else (False, True)
    if a.stage and gamenames.find("stage", a.stage) is None:
        print("no stage %r (%s)" % (a.stage, ", ".join(gamenames.names()["stage"])))
        return 1
    rows = list_chests(library_reader(), a.stage, hards)
    if not rows:
        print("no chests found (is the game installed?)")
        return 1
    print("%-26s %-6s %-6s %5s %6s %6s" % ("stage", "level", "place", "style", "x", "y"))
    for name, hard, place, style, x, y in rows:
        print("%-26s %-6s %-6s %5d %6d %6d" % ("game:stage/" + name, "hard" if hard else "normal", place, style, x, y))
    print("%d chests" % len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
