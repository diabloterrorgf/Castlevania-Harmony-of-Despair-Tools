"""Boss rooms: rooms that seal their doors when a player walks in and open again when the room's enemies are beaten.

Design: docs/research/OPENHOD_MODDING_GAPS.md §4a; only OpenHoD runs them (its src/hod/bossroom, feature "boss-rooms").
A level keeps them in its project as "boss_rooms" (the editor's Rules panel):

    [{"room": editor room number, "end": "clear"|"none"|"chest", "camera": bool, "bar": bool,
      "label": "text or text key", "diff": "n"|"h" (absent: both), "doors": [{"x", "y", "name"}],
      "bind": [{"x", "y", "name"}], "survival_camera": true (absent: no)}]

A door is a bossDoor, shutterV or shutterH placement (x, y: the gimmick record's words); a bind row is an extra enemy
placement whose death the room waits for (boss_rules' "boss" and "need" rows in the room are bound by the game itself).
In Survival no room fights. With "survival_camera" the view stays on the room there while the player is in it, for a level that
is one screen (a "hold" row, only for a build whose stamp lists "survival-camera": T-recomp-fork-survival-camera).
A package carries the same list with game room ids ("boss_rooms"), the Mod Loader writes the kind file boss_rooms.txt
from the installed chapters (text()), only for an OpenHoD build whose stamp lists "boss-rooms". On any other game the
doors stay shut, as they are placed.
"""
import re

from . import toolcaps
from .stage import MAX_G_WORD, MAX_X_WORD, MAX_Y_WORD

HUB_ID = "boss-rooms"
HOLD_FEATURE = "survival-camera"   # (OpenHoD: a room holds the view in Survival)
FILE = "boss_rooms.txt"
ENDS = ("clear", "none", "chest")
DIFFS = {"n": ":n", "h": ":h"}
DOOR_NAMES = ("bossDoor", "shutterV", "shutterH")
MAX_LABEL = 63                # (bytes)
MAX_ROOM = 0xFFFF             # (an editor room number; a game room id is 1-255)
NAME_RE = re.compile(r"^[\x21-\x7e]{1,16}\Z")
STAGE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def clean_label(v):
    """A label: a single line of at most 63 UTF-8 bytes (cut at a whole character), "" none."""
    if not isinstance(v, str):
        return ""
    s = "".join(c for c in v if c >= " " and c != "\x7f").strip()
    while len(s.encode("utf-8", "replace")) > MAX_LABEL:
        s = s[:-1]
    return s.strip()


def _marks(v, door):
    """[{"x", "y", "name"}] cleaned, each once; a door's name is a door class, x / y its record words (stage.py: 0-65535,
    past them in a level over 512 cells a side)."""
    out, seen = [], set()
    for r in v if isinstance(v, list) else []:
        if not isinstance(r, dict) or not (_int(r.get("x")) and _int(r.get("y"))):
            continue
        name = r.get("name")
        if not isinstance(name, str):
            continue
        if door:
            name = name.lstrip("+")   # (a linked gimmick's marks: the game strips them too)
            if name not in DOOR_NAMES:
                continue
        else:
            if name.startswith("@"):   # (an enemy made from scratch: named at install, matched by position)
                name = "*"
            if not NAME_RE.match(name):
                continue
        x, y = r["x"], r["y"]
        if not (-0x8000 <= x <= (MAX_G_WORD if door else MAX_X_WORD) and -0x8000 <= y <= (MAX_G_WORD if door else MAX_Y_WORD)):
            continue
        k = (x & 0xFFFF if x < 0 else x, y & 0xFFFF if y < 0 else y, name)
        if k not in seen:
            seen.add(k)
            out.append({"x": k[0], "y": k[1], "name": name})
    return out


def clean_entries(v):
    """The entries cleaned (project or manifest "boss_rooms"); one per room and difficulty (a both-difficulties entry and
    a Normal / Hard one of the same room overlap: the first stays). Bad ones are left out, none for their number (the
    game's table: text())."""
    out, taken = [], {}
    for e in v if isinstance(v, list) else []:
        if not isinstance(e, dict):
            continue
        room, end, diff = e.get("room"), e.get("end", "clear"), e.get("diff")
        if not (_int(room) and 1 <= room <= MAX_ROOM) or end not in ENDS or (diff not in (None, "") and diff not in DIFFS):
            continue
        diff = diff or None
        have = taken.setdefault(room, set())
        if diff is None and have or None in have or diff in have:
            continue
        have.add(diff)
        item = {"room": room, "end": end, "camera": e.get("camera") is not False, "bar": e.get("bar") is not False,
                "doors": _marks(e.get("doors"), True), "bind": _marks(e.get("bind"), False)}
        label = clean_label(e.get("label"))
        if label:
            item["label"] = label
        if diff:
            item["diff"] = diff
        if e.get("survival_camera") is True:
            item["survival_camera"] = True
        out.append(item)
    return out


def project_entries(project):
    return clean_entries(project.get("boss_rooms")) if isinstance(project, dict) else []


def has_rooms(project):
    return bool(project_entries(project))


def game_entries(entries, mapping):
    """The entries with their editor room numbers as game room ids (mapping: roomids.Assignment.mapping, {} = same);
    a room with no game id 1-255 is left out."""
    out = []
    for e in clean_entries(entries):
        room = mapping.get(e["room"]) if mapping else e["room"]
        if room and 1 <= room <= 255:
            out.append(dict(e, room=room))
    return out


def left_out(dropped, titles=None):
    """text()'s dropped in words: "Castle: 3 rooms, 1 door; ..." (titles: {stage: the level's name}), "" for none."""
    return "; ".join("%s: %s" % ((titles or {}).get(s, s), ", ".join(
        "%d %s" % (n, what if n != 1 else {"rooms": "room", "doors": "door", "enemies": "enemy"}[what])
        for what, n in d.items())) for s, d in sorted(dropped.items()))


def _label_field(label):
    """A label row's last field: bare when it is one word (a text key or a one-word text), else quoted."""
    return '"%s"' % label if " " in label or label.startswith('"') else label


def text(stage_entries, dropped=None, caps=toolcaps.WREX, hold=False):
    """The kind file's text for {stage: entries (game room ids)}, "" with no room rows. What is over the game's limits
    (caps: toolcaps.limits of the game, all stages together) is left out and counted in dropped (a dict): {stage:
    {"rooms" | "doors" | "enemies": how many}}; a second room row of a stage's room for a difficulty it already has is
    left out. hold: the game holds the view in Survival (HOLD_FEATURE), so the rows for it are written, one an entry."""
    def drop(stage, what):
        if dropped is not None:
            d = dropped.setdefault(stage, {})
            d[what] = d.get(what, 0) + 1

    lines, rooms, doors, binds = ["kinds 1"], 0, set(), set()
    for stage in sorted(stage_entries):
        if not STAGE_RE.match(stage):
            continue
        have, labelled = {}, set()
        for e in clean_entries(stage_entries[stage]):
            room = e["room"]
            if room > 255:
                continue
            diff = e.get("diff")
            seen = have.setdefault(room, set())
            if diff is None and seen or None in seen or diff in seen:
                continue
            seen.add(diff)
            if toolcaps.over(rooms + 1, caps["boss_rooms"]):
                drop(stage, "rooms")
                continue
            rooms += 1
            flags = ",".join(f for f, on in (("cam", e["camera"]), ("bar", e["bar"])) if on) or "-"
            lines.append("room%s %s %d %s %s" % (DIFFS.get(diff, ""), stage, room, e["end"], flags))
            for kind, marks, used, cap in (("door", e["doors"], doors, caps["boss_room_doors"]),
                                           ("bind", e["bind"], binds, caps["boss_room_enemies"])):
                for m in marks:
                    k = (stage, room, m["x"], m["y"], m["name"])
                    if k in used:
                        continue
                    if toolcaps.over(len(used) + 1, cap):
                        drop(stage, "doors" if kind == "door" else "enemies")
                    else:
                        used.add(k)
                        lines.append("%s %s %d %d %d %s" % (kind, stage, room, m["x"], m["y"], m["name"]))
            if e.get("label") and room not in labelled:
                labelled.add(room)
                lines.append("label %s %d %s" % (stage, room, _label_field(e["label"])))
            if hold and e.get("survival_camera"):
                lines.append("hold%s %s %d" % (DIFFS.get(diff, ""), stage, room))
    return "\n".join(lines) + "\n" if rooms else ""
