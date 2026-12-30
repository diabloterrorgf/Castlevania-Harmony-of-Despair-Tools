"""Enemy Import, the making half (docs/research/ENEMY_IMPORT.md): what a game's reader gives (cotm_enemies.read) and one of our
scripts become an ordinary enemy made from scratch (hodlib/scratch/ownedit.py) for the library.

  numbers(rom, entry, anims)   {name: value in the game's own units}: the entry's places read from the player's ROM
  script(data, entry, values)  our Lua with these numbers, in HoD's units, as named lines on top
  make(data, rom, options)     the library enemy's parts: {"name", stats, "own", "ai", "sounds", "left_out"}

enemy_import/<game>/behaviours.json says for each enemy which script it has, what its animations are called and where each number
stands. A place: {"at": file offset, "kind": ...}, checked against what has to stand there:
  "imm"    the number inside a Thumb instruction (movs, cmp, adds or subs with an 8-bit number)
  "imm<<"  the same, moved left by the lsls that follows it
  "word"   the word a Thumb "ldr rX, [pc, ...]" loads
  "1<<"    2 as often as a Thumb lsls, lsrs or asrs moves by a fixed number of bits
  "s16", "s32"   two or four bytes of a table
  "arm"    the number inside an ARM instruction (mov, mvn, cmp, add, sub, rsb: 8 bits turned to their place; mvn: minus the number, minus 1)
  "f32"    a number with a point, in four bytes
In a DS game "at" is an address in memory, and the ROM is that game's reader (ds_room.Rom.code), not its bytes. An enemy whose code is in an
overlay of its own names it: "overlay": [38].
"fixed": 16.16, or a number of bits after the point ("fixed": 12 in the DS games); "times": this place's number times that. A number is the sum of its "sum" (places and plain numbers), divided by
"over", to the power of "power" (60: what is left after a second of what is left after a tick), times "times" (a number, or a list that is summed up too). With "anim" it starts from how long that animation's steps take, from step
"from" (0) up to "steps" (all of them); with "first" and "of" from the place of the first such value in a table of 16-bit numbers. Nothing is written; no value of the game stands in our files.
"""
import contextlib
import importlib
import json
import math
import os
import re
import struct

from . import enemy_watch

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "enemy_import")
TICKS = 60.0
# unit: (times this, in words, which option of the author's scales it)
UNITS = {"px": (1, "pixels", None), "sight": (1, "pixels", "sight"), "ticks": (1 / TICKS, "seconds", None),
         "px/tick": (TICKS, "pixels a second", "speed"), "px/tick/tick": (TICKS * TICKS, "pixels a second, each second", "speed"),
         "turn": (360, "degrees", None), "turn/tick": (360 * TICKS, "degrees a second", None), "turn/tick/tick": (360 * TICKS * TICKS, "degrees a second, each second", None), "one": (1, "", None)}
TAGS = {"cotm": "CotM", "hodis": "HoDis", "aos": "AoS", "dos": "DoS", "por": "PoR", "ooe": "OoE", "sotn": "SotN"}    # (as in ENEMIES_HOD_LACKS.md)
OPTIONS = {"strength": "hod", "speed": 1.0, "sight": 1.0}


class ImportProblem(ValueError):
    pass


def _need(ok, text):
    if not ok:
        raise ImportProblem(text)


def behaviours(game):
    """The game's book. An enemy "like" another has all of that one's, but for what it says itself (its numbers one by one).
    Beside behaviours.json there may be behaviours_<part>.json files, each only {"enemies": {...}}: so several can write at one book."""
    with open(os.path.join(FOLDER, game, "behaviours.json"), encoding="utf-8") as f:
        book = json.load(f)
    for name in sorted(n for n in os.listdir(os.path.join(FOLDER, game)) if n.startswith("behaviours_") and n.endswith(".json")):
        with open(os.path.join(FOLDER, game, name), encoding="utf-8") as f:
            more = json.load(f)["enemies"]
        twice = sorted(set(more) & set(book["enemies"]))
        _need(not twice, "%s: %s stands in the book already" % (name, ", ".join(twice)))
        book["enemies"].update(more)
    for key, e in book["enemies"].items():
        if "like" in e:
            of = book["enemies"][e["like"]]
            book["enemies"][key] = dict({k: v for k, v in of.items() if k not in ("table", "also")}, **dict(e, numbers=dict(of["numbers"], **e.get("numbers", {}))))
    for key, e in book["enemies"].items():
        if "ways" in e or any("ways" in d or "arcs" in d for d in e.get("drawn", {}).values()):
            book["enemies"][key] = all_ways(e)
    return book


def all_ways(entry):
    """The entry with each of its "drawn" shots that says "ways": n as n shots: the shot's own name, name_1, name_2 ..., the same but for the picture, which is
    turned an n-th of a circle more each time, clockwise on the screen of one that looks to the right. (OpenHoD turns an enemy's picture, but not a shot's.)
    The same for a shot the reader gave: "ways": {its name: {"n", "from": a free animation number, "steps": [[ticks, frame], ...], "box"}}; or with pictures of
    their own, "others": {what is added to its name: as one of "pictures"} in place of "n", "steps" and "box".
    A "drawn" shot thrown at different heights that points along its fall: "arcs": {"up", "down": so many beside the level one, "each": degrees between two of
    them, and "ahead", "falls", "lasts" of an "arc" (see pictured)}: the shot's own name, name_up_1 ..., name_down_1 ... Its "of" is then a picture with "part"."""
    out = dict(entry, **{k: dict(entry.get(k, {})) for k in ("pictures", "drawn", "known", "elements", "look")}, shots=list(entry["shots"]))
    for name, of in out["drawn"].copy().items():
        n, arcs = of.get("ways", 1), of.get("arcs")
        out["drawn"][name] = of = {k: v for k, v in of.items() if k not in ("ways", "arcs")}
        for i in range(-arcs["down"], arcs["up"] + 1) if arcs else ():
            new, number = name + ("_up_%d" % i if i > 0 else "_down_%d" % -i if i else ""), of["of"] + (i if i >= 0 else arcs["up"] - i)
            out["pictures"][str(number)] = dict(entry["pictures"][str(of["of"])], arc=dict({k: arcs[k] for k in ("ahead", "falls", "lasts")}, up=i * arcs["each"]))
            out["drawn"][new] = dict(of, of=number)
            if i:
                out["shots"].append(new)
            for k in ("known", "elements", "look", "flies"):
                if name in out.get(k, ()):
                    out[k] = dict(out[k], **{new: out[k][name]})
        for i in range(1, n):
            new, turn = "%s_%d" % (name, i), round(65536 * (n - i) / n)      # (its pictures look to the left and are mirrored, so they turn the other way round)
            still = out["pictures"][str(of["of"])]
            out["pictures"][str(of["of"] + i)] = dict(still, steps=[[ticks, [dict(p, turn=turn) for p in parts], *box] for ticks, parts, *box in still["steps"]])
            out["drawn"][new] = dict(of, of=of["of"] + i)
            out["shots"].append(new)
            for k in ("known", "elements", "look"):
                if name in out[k]:
                    out[k][new] = out[k][name]
    for name, of in out.pop("ways", {}).items():                             # (a shot the reader gave: its own pictures stay as they are)
        out["anims"] = dict(out["anims"])
        more = list(of.get("others", {}).items()) or [(str(i), {"steps": [[ticks, [{"frame": frame, "turn": round(65536 * (of["n"] - i) / of["n"])}]] for ticks, frame in of["steps"]], "box": of["box"]})
                                                     for i in range(1, of["n"])]
        for i, (added, shown) in enumerate(more, 1):
            new = "%s_%s" % (name, added)
            out["others"] = dict(out.get("others", {}), **{name: out.get("others", {}).get(name, []) + [new]})
            out["pictures"][str(of["from"] + i)] = shown
            out["anims"][new] = of["from"] + i
            out["known"][new] = dict(out["known"].get(name, {}), of=name, **{"as": new})
            out["shots"].append(new)
            for k in ("elements", "look"):
                if name in out[k]:
                    out[k][new] = out[k][name]
    return out


def script_text(game, entry):
    """Our Lua of an enemy: its parts, one after the other (what a family shares, then its own)."""
    out = []
    for name in entry["script"]:
        with open(os.path.join(FOLDER, game, name), encoding="utf-8") as f:
            out.append(f.read())
    text = "\n".join(out)
    def shared(name):
        with open(os.path.join(FOLDER, "shared", name), encoding="utf-8") as f:
            return f.read()
    at = text.index("\n", text.index("hod.enemy(")) + 1              # (behind its first line of code, so what it says about itself stays on top)
    for name in ("way_on", "turned", "arms"):                            # (each only where a script uses it)
        if name + "(me" in text:
            text = text[:at] + "\n" + shared(name + ".lua") + text[at:].lstrip("\n")
    # (it waits for a player; not one that another lets go, and not one whose book says "at_once": its first state can't be begun twice)
    begins = "" if entry.get("companion") or entry.get("at_once") else "\n\nlocal WAITS = %s" % ('"waits"' if entry.get("waits") else "nil") + shared("begins.lua")
    # ("turns_to_you": it looks at him from the start. Only where the book says so: the others stay as their level places them until their script turns them)
    begins += shared("looks_at_you.lua") if begins and entry.get("turns_to_you") else ""
    if "show(me, " not in text:
        return text + begins
    # (a script that plays its animations with `show` gets the sounds that belong to them: hodlib/enemy_import/shared, noises())
    return text[:at] + "\n" + shared("sounds_first.lua") + text[at:].lstrip("\n") + shared("sounds_last.lua") + begins


HURT = re.compile(r"_DM(_|\Z)")               # (the DS games' own names: *_DM is its cry when it is hit)
ALWAYS, RARE = 0.8, 0.03
TURNS = "the direction you give it in the Level Editor hardly counts: it turns to the player at once, as in its own game"
NOT_ITS_OWN = re.compile(r"SAR_(PL_(?!G_)|EN_HIT_|GM_W_)")   # (the player's, and the blow of a weapon: HoD has these itself. SAR_PL_G_: a spell, enemies cast it too)


def body_shot(entry):
    """What the reader calls the body when the enemy of the list only makes the one that is seen (the book's "room": {"body"}); else None."""
    body = entry.get("room", {}).get("body")
    return "shot%x" % (int(body, 16) - 0x02000000) if body else None


def uncut(data, entry, anims):
    """{animation: its [[frame, ticks], ...]} as the numbers of the book count its steps: one that is cut in more for what is beside it ("beside") has the
    steps it had before, and goes round once. (A script's "first step of the run" is as long as in its own game, whatever we lay beside it.)"""
    said = {a["number"]: a["steps"] for a in data["anims"] if a.get("steps")}
    out = {}
    for a in anims:
        keys, was = a["keys"], said.get(entry["anims"].get(a["name"], next((q["number"] for q in data["anims"] if q.get("name") == a["name"]), None)))
        if was and len(was) == len(keys) and a["name"] not in entry.get("made", {}):
            keys = []
            for (frame, ticks), n in zip(a["keys"], was):
                if n == 0 and keys:
                    break                            # (the next round)
                if n is None:
                    keys[-1][1] += ticks
                else:
                    keys.append([frame, ticks])
        out[a["name"]] = keys
    return out


def noises(data, entry, anims):
    """{animation: [length or None, [[ticks, sound, percent], ...]]}: which sound comes at which moment of an animation, as the reader heard it ("at"),
    and in how many of 100 showings ("often"; below RARE: never, from ALWAYS on: each time; one that comes several times in a step is spread over it), also in animations our book puts together. Not here: what is heard when it is hit or dies, and what belongs to a shot."""
    called = {a["name"]: a["number"] for a in data["anims"]}
    called.update({name: number for name, number in entry["anims"].items()})
    bare = {int(n): of["of_number"] for n, of in entry.get("pictures", {}).items() if "of_number" in of}      # (one with a thing in its hand sounds like the one without)
    cut = {name: next((a["steps"] for a in data["anims"] if a["number"] == number and a.get("steps")), None) for name, number in called.items()}      # (whose steps are cut in more: what each is there)
    called = {name: bare.get(number, number) for name, number in called.items()}
    heard = {}
    itself = (None, body_shot(entry))      # (the enemy of the list may only make the one that is seen)
    for s in data.get("sounds") or ():
        if s.get("name") and s.get("at") and (s.get("by") or None) in itself and s.get("when") not in ("hurt", "death") and not HURT.search(s["name"]) and not NOT_ITS_OWN.match(s["name"]) \
                and s["name"] not in entry.get("unheard", ()):      # (unheard: what the original says only now and then, by chance)
            for (number, step), often in zip(s["at"], s.get("often") or [1] * len(s["at"])):
                heard.setdefault((0x7000 + step, 0) if number is None else (number, step), []).append((s["name"], often))
    out = {}
    for a in [a for a in anims if a["name"] not in entry.get("quiet", ())]:      # (quiet: heard only where a made animation has its steps)
        made = entry.get("made", {}).get(a["name"])
        steps = [(called.get(of), n) for of, n, _ in made] if made else [(called.get(a["name"]), n) for n in cut.get(a["name"]) or range(len(a["keys"]))]
        t, rows, last = 0, [], {}
        for i, ((number, step), k) in enumerate(zip(steps, a["keys"])):
            more = 0 if made else sum(q[1] for q in a["keys"][i + 1:i + 1 + next((n for n, (_, x) in enumerate(steps[i + 1:]) if x is not None), len(steps))])      # (the rest of a step that is cut)
            again, last[number, step] = made and t - last.get((number, step), -99) < 15, t      # (our book lets a picture tremble: it sounds once)
            for name, often in () if again else heard.get((number, step), ()):
                if made and RARE <= often < ALWAYS and any(called.get(q) == number for q in entry.get("quiet", ())):
                    often = 1                        # (our book parts the silent use of these pictures from the one that is heard: the share is of both)
                whole = math.floor(often + 1 - ALWAYS)
                comes = [100] * whole + ([round(100 * (often - whole))] if often - whole > (1 - ALWAYS if whole else RARE) else [])
                rows += [[t + (k[1] + more) * n // len(comes), name, percent] for n, percent in enumerate(comes)]
            t += k[1]
        if rows:
            out[a["name"]] = [t if a["loop"] else None, rows]
    return out


def _spec(table, s):
    """The source of one of the reader's sounds; ownrom.RomError when the ROM's table doesn't offer it (a DS game's voices go by the name of
    their stream, its effects and a GBA game's sounds by number)."""
    from .scratch import ownrom
    return ownrom.sound_spec(table, s["name"] if s["number"] & 0x70000000 == 0x40000000 else s["number"])


def _without_lost(data, entry):
    """The entry without the sounds that can't come along (_sounds names them among what is left out): its script must not ask for them."""
    from .scratch import ownrom
    t, lost = ownrom.table(data["rom"]["table"]), []
    for s in data.get("sounds") or ():
        try:
            _spec(t, s)
        except ownrom.RomError:
            lost.append(s.get("name"))
    return dict(entry, unheard=list(entry.get("unheard", ())) + lost) if lost else entry


def _heard(data, entry, anims):
    return sorted({row[1] for _, rows in noises(data, entry, anims).values() for row in rows})


SOUNDS_A_FRAME, SOUNDS_A_SECOND = 2, 8               # (what OpenHoD lets an enemy make that says nothing else: hodai_vm.h, Rate)


def _limits(data, entry, anims):
    """The book's limits, and as many sounds a frame and a second as its animations have (and one more in a frame when its script has some too), or
    the last of them would be lost."""
    own, frame, second = dict(entry.get("limits") or {}), 0, 0
    for again, rows in noises(data, entry, anims).values():
        at = [t + n * again for n in range(math.ceil(TICKS / again) + 1) for t, _, _ in rows] if again else [t for t, _, _ in rows]
        frame = max([frame] + [sum(t <= u < t + 1 for u in at) for t in at])
        second = max([second] + [sum(t <= u < t + TICKS for u in at) for t in at])
    if frame and entry.get("sounds"):
        frame += 1
    for name, most, usual in (("sounds_a_frame", frame, SOUNDS_A_FRAME), ("sounds_a_second", second, SOUNDS_A_SECOND)):
        if most > own.get(name, usual):
            own[name] = most
    return own


def _noises_lua(got):
    lines = ["-- Which sound comes with which animation, and how many seconds after it began (again: it starts anew after so many; a third number: only so many times in 100)", "local SOUNDS = {"]
    for name, (again, rows) in got.items():
        lines.append("  %s = {%s%s}," % (name, "again = %.5g, " % (again / TICKS) if again else "", ", ".join('{%.5g, "%s"%s}' % (t / TICKS, s, "" if often == 100 else ", %d" % often) for t, s, often in rows)))
    return "\n".join(lines + ["}", ""])


# ------------------------------------------------------------------------------------------------ the numbers
def _bytes(rom, at, n):
    """n bytes of the ROM; of a DS game's reader: at an address of its code."""
    if hasattr(rom, "code"):
        try:
            got = rom.code(at, n)
        except ValueError as e:
            raise ImportProblem(str(e)) from None
    else:
        got = rom[at:at + n] if at >= 0 else b""
    _need(len(got) == n, "0x%X is outside the ROM" % at)
    return bytes(got)


class _Overlay:
    """A DS game's reader with an enemy's own overlays there too ("overlay" in its entry): several lie at the same address."""

    def __init__(self, rom, which):
        self.rom, self.which = rom, tuple(which)

    def code(self, at, n):
        return self.rom.code(at, n, self.which)


def _half(rom, at):
    return struct.unpack("<H", _bytes(rom, at, 2))[0]


def place(rom, p):
    """The number at one place. ImportProblem when something else stands there (another release, a changed ROM)."""
    at, kind = int(p["at"], 16), p["kind"]
    if kind == "s16":
        v = _half(rom, at)
        v -= (v & 0x8000) << 1
    elif kind == "s32":
        v = struct.unpack("<i", _bytes(rom, at, 4))[0]
    elif kind == "f32":
        v = struct.unpack("<f", _bytes(rom, at, 4))[0]
        _need(v == v and 1e-6 < abs(v) < 1e6, "0x%X: no number with a point there" % at)
    elif kind == "arm":
        w = struct.unpack("<I", _bytes(rom, at, 4))[0]
        _need(w >> 28 != 15 and w >> 25 & 7 == 1 and (w >> 21 & 15 in (2, 3, 4, 13, 15) or w >> 20 & 31 == 21), "0x%X: no ARM instruction with a number there" % at)
        turn = (w >> 8 & 15) * 2
        v = ((w & 255) >> turn | (w & 255) << 32 - turn) & 0xFFFFFFFF
        if w >> 21 & 15 == 15:
            v = -v - 1
    elif kind == "word":
        h = _half(rom, at)
        _need(h >> 11 == 0b01001, "0x%X: no load of a number there" % at)
        q = ((at + 4) & ~3) + (h & 255) * 4
        v = struct.unpack("<i", _bytes(rom, q, 4))[0]
    elif kind == "1<<":
        h = _half(rom, at)
        _need(h >> 13 == 0 and h >> 11 != 3 and h >> 6 & 31, "0x%X: nothing is moved by bits there" % at)
        v = 1 << (h >> 6 & 31)
    elif kind in ("imm", "imm<<"):
        h = _half(rom, at)
        _need(h >> 13 == 0b001, "0x%X: no number in the instruction there" % at)
        v = h & 255
        if kind == "imm<<":
            s = _half(rom, at + 2)
            r = h >> 8 & 7
            _need(h >> 11 == 0b00100 and s >> 11 == 0 and s >> 6 & 31 and s & 7 == r and s >> 3 & 7 == r, "0x%X: its number isn't moved left there" % at)
            v <<= s >> 6 & 31
    else:
        raise ImportProblem("unknown kind of place: %s" % kind)
    fixed = p.get("fixed")
    return (v / (65536 if fixed is True else 1 << fixed) if fixed else v) * p.get("times", 1)


def _sum(rom, parts):
    return sum(place(rom, p) if isinstance(p, dict) else p for p in parts)


def numbers(rom, entry, anims):
    """anims: {name: [[frame, ticks], ...]}"""
    out = {}
    if entry.get("overlay"):
        rom = _Overlay(rom, entry["overlay"])
    for name, n in entry["numbers"].items():
        _need(n["unit"] in UNITS, "%s: unknown unit %s" % (name, n["unit"]))
        if "list" in n:                     # (a table: {"at", "count", and as a place's}, one after the other)
            p = n["list"]
            _need(p["kind"] in ("s16", "s32"), "%s: a list of %s" % (name, p["kind"]))
            out[name] = [place(rom, dict(p, at=hex(int(p["at"], 16) + int(p["kind"][1:]) // 8 * i))) for i in range(p["count"])]
            continue
        v = _sum(rom, n.get("sum") or ())
        if "anim" in n:
            keys = anims.get(n["anim"]) or []
            _need(len(keys) >= max(1, n.get("steps", 1)), "%s: its animation is too short" % name)
            v += n.get("anim_times", 1) * sum(k[1] for k in keys[n.get("from", 0):n.get("steps")])
        if "first" in n:
            table = [place(rom, {"at": hex(int(n["of"], 16) + 2 * i), "kind": "s16"}) for i in range(n["count"])]
            _need(n["first"] in table, "%s: its table at %s has no %d" % (name, n["of"], n["first"]))
            v += table.index(n["first"])
        if "over" in n:
            by = place(rom, n["over"])
            _need(by, "%s: divided by 0" % name)
            v /= by
        v **= n.get("power", 1)
        times = n.get("times", 1)
        v *= _sum(rom, times) if isinstance(times, list) else times
        out[name] = v
    return out


def script(text, entry, values, options=None):
    """Our Lua with its numbers on top, in the units enemy scripts use."""
    o = dict(OPTIONS, **(options or {}))
    lines = ["-- Numbers from the original game. Change them as you like."]
    for name, v in values.items():
        unit = entry["numbers"][name]["unit"]
        by, words, opt = UNITS[unit]
        by *= (o[opt] if opt else 1) ** (2 if unit == "px/tick/tick" else 1)   # (twice as fast: the same arcs need four times the pull)
        v = "{%s}" % ", ".join("%.5g" % (x * by) for x in v) if isinstance(v, list) else "%.5g" % (v * by)
        lines.append(("local %s = %s" % (name, v)).ljust(40) + (" -- " + words if words else ""))
    lines += ['local %s = "%s"' % kv for kv in entry.get("words", {}).items()]
    return "\n".join(lines) + "\n\n" + text


# ------------------------------------------------------------------------------------------------ the enemy
def strength(book, boss, stats, how="hod"):
    """{"hp", "attack", "defense", "resist", "points"}: as HoD's enemies of the same rank ("hod"), or HP and attack as in its own game ("own": the
    percents don't hang on them). A book without a "guard": no defence, and what it is weak to and resists by "takes" alone."""
    curves, own, out = book["curves"]["boss" if boss else "ordinary"], {}, {}
    for k in ("hp", "attack"):
        v = stats.get(k)
        _need(isinstance(v, (int, float)) and v >= 0, "its %s is not known" % k)
        own[k] = v
    curve = lambda k, v: curves[k][0] * v ** curves[k][1] if v > 0 else 0  # noqa: E731
    out["attack"] = int(round(curve("attack", own["attack"])))
    held = guard(book, stats, out["attack"])
    hp = own["hp"]
    if book.get("guard", {}).get("law") == "square" and not boss:      # (there a defence is worth as much as more HP; what our "defense" takes is taken off again)
        out["hp"] = curve("hp", hp * stats["defence"] / own["attack"]) * _through(_fits(out["attack"]), held["defense"])
    else:
        out["hp"] = curve("hp", hp)
    if how == "own":
        out.update(hp=hp, attack=own["attack"])
    out.update(hp=int(round(max(1, out["hp"]))), attack=int(round(out["attack"])), **held)
    if "points" in curves:
        out["points"] = _near(curve("points", stats.get("exp") or 0), 10)
    return out


def _near(v, step=1):
    return int(math.floor(v / step + 0.5)) * step


def _through(blow, defence):
    """The part of a blow HoD lets through a defence (82227B70). Order of Ecclesia's law is the same (0x0205BDBC)."""
    left = blow - defence / 2
    return max(1.0, left * (256 - defence) / 256 if left >= 1 else 1.0) / blow


def _fits(attack):
    """The blow of a player with the weapons of the chapters whose own enemies strike this hard (HoD's weapon pools 10 to 0)."""
    return max(5.5, 0.105 * attack * attack)


SPELLS = ("fire", "ice", "lightning", "holy", "dark")


def guard(book, stats, attack):
    """{"defense", "resist"} as the library has them; attack: its attack here. The book's "guard":
      {"law": "ecclesia", "by": 8, "most": 5, "blow": 0.8, "spell": 0.65}: `defence` counts against slash and strike only, `magic_defence` against the other
         five; HoD has one defence for all blows, so an eighth of it (at most "most") goes there and the rest into the resistances. A fitting player's blow there is
         about "blow" (a spell "spell") times the enemy's own attack.
      {"law": "square", "most": 5}: Circle of the Moon, damage = attack x attack / defence / 10: it counts like HP (strength() takes it into the HP), a part shows as defence.
      none: only the book's "takes" (percent: weak, resist, absorb).
    The resistances are percent less damage; of the last three (curse, stone, poison) -100 is "always takes hold", 0 "never": chances, no damage."""
    from . import customenemies as ce
    g, names, takes = book.get("guard"), [n.lower() for n in ce.ELEMENTS], book["takes"]
    has = {k: stats.get(k) or () for k in ("weak", "resist", "absorb")}
    for k in () if g is None else ("attack", "defence") + (("magic_defence",) if g["law"] == "ecclesia" else ()):
        _need(isinstance(stats.get(k), (int, float)) and stats[k] >= 0, "its %s is not known" % k.replace("_", " "))
    if g is None or g["law"] == "square":
        d = 0 if g is None else min(g["most"], max(0, _near(6 * (stats["defence"] / (4.3 * stats["attack"] ** 0.75) - 0.5))))
        out = [0] * len(names)
        for k, them in has.items():
            for n in them:
                if n in names[:8]:
                    _need(k in takes, "its game's book doesn't say how much \"%s\" is" % k)
                    out[names.index(n)] = takes[k]
        return {"defense": d, "resist": out}
    _need(g["law"] == "ecclesia", "its game's book has a law of defence we don't know: %s" % g["law"])
    _need(not has["absorb"], "it absorbs an element, which its game's book doesn't tell about")
    weak, less, d = has["weak"], has["resist"], min(g["most"], _near(stats["defence"] / g["by"]))
    here, out = _through(_fits(attack), d), []
    for n in names[:8]:
        own = "slash" if n == "pierce" else n                    # (its game counts rapiers, lances, arrows and knives as slash)
        spell = n in SPELLS
        held = stats["magic_defence" if spell else "defence"]
        blow = max(1.0, stats["attack"] * g["spell" if spell else "blow"])
        left = blow * (1 - takes["resist"] / 100 if own in less else 1) * (1 - takes["weak"] / 100 if own in weak else 1)
        there = max(1.0, left if own in weak else (left - held / 2) * (256 - held) / 256) / blow
        r = _near(100 * (1 - there / here), 5)
        out.append(max(-100, r) if own in weak and own not in less else min(90, max(0, r)))
    return {"defense": d, "resist": out + [-100 if n in weak else 0 for n in names[8:]]}      # (always or never, as there)


def shot_power(curves, data, attack, how):
    """A shot's attack, times its enemy's: by the same curve, so a shot half as strong there is a bit more than half here."""
    own = data["stats"]["attack"]
    if not own:
        _need(not attack, "%s: its shot hurts but the enemy has no attack of its own" % data["name"])
        return 1
    return (attack / own) ** (curves["boss" if data["boss"] else "ordinary"]["attack"][1] if how == "hod" else 1)


def _ahead(at):
    """Where a shot starts, as own shots say it: pixels ahead of the enemy and below it (the reader's is from the picture, which looks left)."""
    return [int(round(-at[0])), int(round(at[1]))] if at else [0, 0]


def kinds(book, entry, what, elements=None):
    """The elements of an attack as HoD names them, [] for a plain hit. what: "touch", "stroke" or one of its shots. The enemy's own "elements" in the book
    ({what: [names]}) go first; of a shot else those the reader found, by the book's table of the names HoD lacks ("elements": {there: [here]})."""
    from . import customenemies as ce
    own, names = entry.get("elements", {}), [n.lower() for n in ce.ELEMENTS]
    if what == "stroke" and what not in own:                 # (in these games a blow is of its body's kind unless its code says otherwise)
        what = "touch"
    if what in own:
        out = own[what]
    else:
        table = book.get("elements", {})
        lost = [n for n in elements or () if table.get(n, [n]) is None]
        _need(not lost, "%s of a shot says nothing in its game: the book has to say what \"%s\" is" % (", ".join(lost), what))
        out = [here for n in elements or () for here in table.get(n, [n])]
    out = list(dict.fromkeys(out))
    _need(set(out) <= set(names), "\"%s\": HoD has no element %s" % (what, ", ".join(sorted(set(out) - set(names)))))
    return sorted(out, key=names.index)


def shot_name(n):
    """What a script calls it: own shots have no "_" in their names."""
    return n.replace("_", " ")


def _box(pivot, b):
    return [pivot[0] + b[0], pivot[1] + b[1], pivot[0] + b[2], pivot[1] + b[3]]


def _body_between(anims, frames, i):
    """The body of the pictures before and after picture i, when each animation that shows it has the same one on both sides; else None."""
    found = []
    for a in anims:
        shown = [k[0] for k in a["keys"]]
        for at in [n for n, f in enumerate(shown) if f == i]:
            found += [frames[shown[n]]["body"] if 0 <= n < len(shown) else None for n in (at - 1, at + 1)]
    return found[0] if found and all(b == found[0] for b in found) else None


def picture(entry, shot):
    """The animation a shot of the book shows: that of its name, or the one it names itself ("as")."""
    return entry.get("known", {}).get(shot, {}).get("as", shot)


def vine(i, t):
    """Where link i of a swaying vine is at the part t of its time (0 to 1), from its root: (to the side, down). The same stands in stone_rose.lua."""
    return 2 * i * math.cos(2 * math.pi * (2 * t + i / 16)) - i, -4 * i - 2 * i * math.sin(2 * math.pi * t)


def rom_block(data, entry, lent=()):
    """The files and sheets it draws from: its own, those all enemies share (lent), and what the book's "borrows" ({our name of the sheet: another
    enemy of the picture table}) brings from another one, for a picture that shows both of them (a part's "src")."""
    from .scratch import ownrom
    t = ownrom.table(data["rom"]["table"])
    out = ownrom.enemy_rom(t, ownrom.table_enemy(t, data["rom"]["enemy"]), lent)
    for name, other in entry.get("borrows", {}).items():
        more = ownrom.enemy_rom(t, ownrom.table_enemy(t, other))
        have = {f["name"] for f in out["resources"]["files"]}
        out["resources"]["files"] += [f for f in more["resources"]["files"] if f["name"] not in have]
        out["sources"][name] = more["sources"]["body"]
    if entry.get("sign"):
        from . import enemyimport_sign
        more, files = enemyimport_sign.sources(entry["sign"], t["shared"]["sources"])
        have = {f["name"] for f in out["resources"]["files"]}
        every = {f["name"]: f for f in t["code"]["files"] + t["shared"]["files"]}
        out["resources"]["files"] += [every[n] for n in sorted(files | {"raw/rom/range_0x0_512", "raw/rom/ftc/arm9.bin"}) if n not in have]
        out["sources"].update(more)
    return out


def arc(up, ahead, falls, lasts):
    """[[ticks, turn], ...] of a thing that looks left and points along its fall, in 128ths of a turn."""
    out = []
    for t in range(1, lasts + 1):
        turn = round(-math.atan2(falls * t - ahead * math.tan(math.radians(up)), ahead) * 64 / math.pi) * 512 % 65536
        if out and out[-1][1] == turn:
            out[-1][0] += 1
        else:
            out.append([1, turn])
    return out


def together(one, other, lasts=None):
    """[[ticks, what one shows, what the other shows], ...] of two rows of [ticks, what] that run at the same time, cut where either changes. lasts: both go
    round for so many ticks; else each is there once, None after its end, until the longer one is over."""
    def at(row, t):
        t = t % sum(k[0] for k in row) if lasts else t
        for ticks, what in row:
            if t < ticks:
                return what, ticks - t
            t -= ticks
        return None, None
    out, t, end = [], 0, lasts or max(sum(k[0] for k in row) for row in (one, other))
    while t < end:
        (a, more), (b, less) = at(one, t), at(other, t)
        ticks = min(v for v in (more, less, end - t) if v)
        out.append([ticks, a, b])
        t += ticks
    return out


def pictured(data, entry, rom):
    """data with animations our book puts together itself from the enemy's own sheets, where the reader saw a single picture of one that
    its code draws in parts, turned or growing ("pictures": {the animation's number: {...}}; one the reader has keeps its name):
      "steps": [[ticks, [part, ...]], ...]    a part: {"frame", "src" ("body"), "palette" (0), "at" ([0, 0]), "flip" (true: the picture looks the other way), "turn" (0; 65536 is once round, clockwise), "size" ([to the side, up and down]; not with "turn") or "m" (the same as [wide, 0, 0, high], 4096 is as it is), "alpha" (31: solid), "light" (31: as it is, 0: black), "cut" ([from, to]: only these columns of it, from its point)}, or in place of "frame" "plain": {"colour": [r, g, b], "corners": [[x, y], ...]}: a flat piece of one colour, where the original has no picture; the front one first;
                                              behind the parts a box of its own, or null: this step hurts nobody; behind that, where it hurts besides
      "again": [so many, times]               the last so many steps over again, so many times more (one that grows once and then glows on)
      "box": [left, top, right, bottom]       where it can be hit, from its point
      "once": true                            it plays once and stays at its last picture (else it goes round)
      "spins": [first, each, times]           each step turned further, in degrees (clockwise in a picture that looks left): the first so far, each by so much more, all of them so many times (1)
    or, for one that points along its fall: "part" and "box", with "arc": {"up": degrees it starts upwards, "ahead": pixels a tick, "falls": pixels a tick each tick, "lasts": ticks}
    or, with a thing in its hand: "of_number": the number of the animation it is taken from (it may be this one: then it always has it), "part": the thing, "at": [x, y, turn in degrees]
    for all steps, or a list of these, one for each step (null: it has let go); behind it, or with "front": true before it (but for parts with "behind": true). Ticks and boxes stay as they are.
      "part" may be a list as well, one for each step (null: nothing there), for a thing that changes with its owner; "at" may then be left out
      "beside": [[ticks, part or null], ...] in place of "part": a thing with a beat of its own, over and over; a step is cut in two where it changes, and all of
      it is as long as both need to be at their beginnings together again. "ticks": [...]: the steps last so long instead
    or the pictures of another animation the other way round, boxes too: "flipped": its number
    or, for a cloud: "of": its part (left out: the animation's own pictures, over and over), "box": at size 1 ("still": it doesn't grow with it), and
    as numbers of the book "size": [at first, more each tick], "hurts": ticks, "solid": ticks (left out: "hurts"), from then on it fades away,
    "shown": ticks; "every": ticks from picture to picture
    or, for a vine that sways in the wind: "links": how many, "link": the part each is, "end": the part at its tip, "behind": [parts that stand still],
    "lasts": ticks until it repeats, "every", "box", "tip": what hurts round its tip
    or, for one of its "parts" (a blade its code turns all around): "turned": so many animations from this number on, all with the picture "part", each with its box for that turn:
    "ends": [how far from its point the middles of the blade's two boxes are, half their size]; its box is around both, drawn in where its corners would be empty
    or, for a long band that bends (a flame its game lays along its way): "band": so many animations from this number on, called "name"_1, _2 ..., each with one slice of the
    pictures of the animation "of", from their left end to the right one, for a part each: "long": how long the whole band is when it is stretched the most, "over": how far
    a slice reaches over its place at each end (so no gap opens where it bends), "box". In place of "of": "frame": one picture of its sheet, the right way up as it is there;
    with "mirrored": true turned round to the other side, and the first slice is then the right end (the game never mirrors a part); with
    "hangs": true its picture hangs down, and its top is the left end; "slices": [first, last]: only these, and the first has this number
    or, for a long body whose poses are worked out: "posed": the animation's name in enemyimport_dragon.py, "link", "box"
    Beside "pictures", "dies": [[ticks, [part, ...]], ...]: its death put together the same way, where the reader has only another one's (a companion's); "dies_sound": the sound of it.
    "dies_with": [[ticks, part, or [part, ...], or null], ...]: what else is seen behind it while it dies, from the first moment on; it may last longer than the rest.
    Beside "pictures", "halo": what its code always draws behind it: "frames": its pictures in turn, "every": ticks each, "at", "alpha", and "in": {the animation's number: how}:
    "stays", "goes" (it grows, turns and fades away: "grows", "turns" (degrees) and "thins" (of 31) a tick) or "comes" (the same backwards, there as the animation ends). "holds": {number: ticks}:
    the last picture of one that plays once is seen so long. "shrinks": how much smaller each tick as it dies ("turns" the other way round).
    "dying_arms": arms its code draws behind it, which curl up and shrink as it dies: "frames": the pictures of one hanging down, in turn there and back, "every": ticks each, "palette",
    "joints": how many an arm has, "long": pixels each, "from": [left one, right one, below its point], "curls": degrees each joint bends on a tick, "lasts": ticks, "drawn": ticks from picture to picture.
    "looks_right": the numbers of its animations whose pictures look to the right in its sheet; they are turned round first (boxes stay: those were read as it looked to the left).
    Beside "pictures", "sign": the sign a caster draws in the air, laid over animations that are there (enemyimport_sign.py).
    "see_through": {the animation's number: how solid its pictures are, of 31}, for one its game always draws like that.
    A part's "src" may be a sheet all enemies of the game share. "death_from": [x, y]: its death was read from the place of its head, this far from its point."""
    if not (entry.get("pictures") or entry.get("halo") or entry.get("looks_right") or entry.get("sign") or entry.get("see_through")) or data.get("pictured"):
        return data
    from .scratch import ownedit, ownrom
    data = dict(data, pictured=True, **{k: list(data.get(k) or ()) for k in ("frames", "anims")})
    t = ownrom.table(data["rom"]["table"])
    common = (t.get("shared") or {}).get("sources") or {}
    lent = sorted(n for n in common if '"src": "%s"' % n in json.dumps([entry.get("pictures", {}), entry.get("dies_with")]))      # (a sheet all enemies share, wherever a part of these is from it)
    opened = ownrom.open_sources({"rom": rom_block(data, entry, lent)}, rom.files)
    if entry.get("death_from") and data.get("death"):
        x, y = entry["death_from"]
        data["death"] = dict(data["death"], keys=[[[dict(p, at=[p["at"][0] + x, p["at"][1] + y]) for p in parts], ticks] for parts, ticks in data["death"]["keys"]])

    def part(p, **more):
        if "size" in p:                              # (stretched: [to the side, up and down])
            more["m"] = [round(p["size"][0] * (-4096 if p.get("flip") else 4096)), 0, 0, round(p["size"][1] * 4096)]
        return dict({"src": p.get("src", "body"), "frame": p.get("frame", 0), "palette": p.get("palette", 0), "at": list(p.get("at", (0, 0))), "flip": [bool(p.get("flip")), False], "turn": p.get("turn", 0)}, **{k: p[k] for k in ("m", "alpha", "light", "cut", "piece", "plain") if k in p}, **more)

    made = {}

    if entry.get("dies"):
        data["death"] = {"keys": [[[part(p) for p in parts], ticks] for ticks, parts in entry["dies"]], "sources": {}}
        data["missing"] = [t for t in data.get("missing") or () if not t.startswith("death: ")]
        data["sounds"] = [dict(s, when="death") if s.get("name") == entry.get("dies_sound") else s for s in data.get("sounds") or ()]

    if entry.get("dies_with") and data.get("death"):
        for n, step in enumerate(entry["dies_with"]):
            _need(step[1] is None or isinstance(step[1], dict) or isinstance(step[1], list) and all(isinstance(p, dict) for p in step[1]),
                  "%s: step %d of \"dies_with\" is neither a part, nor a list of parts, nor null" % (data.get("name"), n))
        data["death"] = dict(data["death"], keys=[[(parts or []) + [part(p) for p in (q if isinstance(q, list) else [q] if q else [])], ticks] for ticks, parts, q in together(
            [[ticks, parts] for parts, ticks in data["death"]["keys"]], entry["dies_with"])])

    def add(parts, box, attack=None):
        ref, same = {"parts": parts}, json.dumps([parts, box, attack])
        if same not in made:                         # (a glow that goes on for half a minute is a few pictures, not hundreds)
            made[same] = len(data["frames"])
            data["frames"].append({"rom": ref, "palette": 0, "pivot": [int(v) for v in ownrom.draw(opened, ref, 0)[1]], "body": box, "attack": attack})
        return made[same]

    def own_parts(f):                                # (a frame of the reader's: one picture, or parts already)
        rom = f["rom"]
        if "parts" in rom:
            return [dict(q) for q in rom["parts"]]
        at = [0, 0]
        if f.get("pivot"):                           # (some stand off their picture's own point: the Tin Man as he turns)
            at = [int(a - b) for a, b in zip(ownrom.draw(opened, rom, f["palette"])[1], f["pivot"])]
        one, src = dict(rom, palette=f["palette"], at=at, flip=[False, False], turn=0), opened.get(rom["src"])
        rows = src.part_palettes(rom["frame"]) if getattr(src, "by_part", False) and "frame" in rom and not rom.get("with") else ()
        return [dict(one, piece=i) for i in range(len(rows))] if len(set(rows)) > 1 else [one]      # (pieces with colours of their own stay apart: as one picture they would share 15)

    for number in entry.get("looks_right", ()):
        i = next(i for i, a in enumerate(data["anims"]) if a["number"] == number)
        shown = [(data["frames"][frame], ticks) for frame, ticks in data["anims"][i]["keys"]]
        data["anims"][i] = dict(data["anims"][i], keys=[[add(mirrored(own_parts(f)), f["body"], f["attack"]), ticks] for f, ticks in shown])

    for number, alpha in entry.get("see_through", {}).items():
        i = next(i for i, a in enumerate(data["anims"]) if a["number"] == int(number))
        shown = [(data["frames"][frame], ticks) for frame, ticks in data["anims"][i]["keys"]]
        data["anims"][i] = dict(data["anims"][i], keys=[[add([dict(p, alpha=min(alpha, p.get("alpha", 31))) for p in own_parts(f)], f["body"], f["attack"]), ticks] for f, ticks in shown])

    for number, of in entry.get("pictures", {}).items():
        keys = []
        if "of_number" in of or "flipped" in of:
            old = next((a for a in data["anims"] if a["number"] == of.get("of_number", of.get("flipped"))), None)
            _need(old, "%s: animation %s is made of one it doesn't have" % (data["name"], number))
            each = of["part"] if isinstance(of.get("part"), list) else [of.get("part")] * len(old["keys"])
            at = of.get("at") or [[0, 0, 0] if "part" in of or "beside" in of else None] * len(old["keys"])
            at = at if at[0] is None or isinstance(at[0], list) else [at] * len(old["keys"])
            _need(len(at) == len(old["keys"]), "%s: animation %s: \"at\" has %d places for %d steps" % (data["name"], number, len(at), len(old["keys"])))
            _need(len(each) == len(of.get("ticks", each)) == len(old["keys"]), "%s: animation %s: \"part\" and \"ticks\" need one for each of its %d steps" % (data["name"], number, len(old["keys"])))
            steps = [[ticks, (i, place, q)] for (i, _), ticks, place, q in zip(old["keys"], of.get("ticks") or [k[1] for k in old["keys"]], at, each)]
            said = None                              # (which step of the old one begins at each of ours, for its sounds; None: it only goes on)
            if "beside" in of:
                laps = math.lcm(sum(k[0] for k in steps), sum(k[0] for k in of["beside"])) if old["loop"] else sum(k[0] for k in steps)
                begin, whole = {sum(k[0] for k in steps[:n]): n for n in range(len(steps))}, sum(k[0] for k in steps)
                steps = [[ticks, (i, place, q)] for ticks, (i, place, _), q in together(steps, of["beside"], laps)]
                said = [begin.get(sum(k[0] for k in steps[:n]) % whole) for n in range(len(steps))]
                _need(len(steps) <= ownedit.MAX_KEYS, "%s: animation %s has %d steps with what is beside it, at most %d can be saved" % (data["name"], number, len(steps), ownedit.MAX_KEYS))
            for ticks, (i, place, q) in steps:
                f = data["frames"][i]
                parts, boxes = own_parts(f), [f["body"], f["attack"]]
                if "flipped" in of:
                    _need(not any("m" in q or q["turn"] for q in parts), "%s: animation %s: a turned or stretched picture can't be flipped" % (data["name"], number))
                    parts = [dict(q, at=[-q["at"][0], q["at"][1]], flip=[not q["flip"][0], q["flip"][1]]) for q in parts]
                    boxes = [b and [-b[2], b[1], -b[0], b[3]] for b in boxes]
                if place and q:
                    q = q if isinstance(q, list) else [q]
                    more = [part(one, at=[a + b for a, b in zip(one.get("at", (0, 0)), place)], turn=(one.get("turn", 0) + round(place[2] * 65536 / 360)) % 65536) for one in q]
                    ahead = [bool(of.get("front")) and not one.get("behind") for one in q]
                    parts = [one for one, b in zip(more, ahead) if b] + parts + [one for one, b in zip(more, ahead) if not b]
                keys.append([add(parts, *boxes), ticks])
            data["anims"] = [a for a in data["anims"] if a["number"] != int(number)] + [{"number": int(number), "name": next((a.get("name") for a in data["anims"] if a["number"] == int(number)), None), "keys": keys, "loop": old["loop"], **({"steps": said} if said else {})}]
            continue
        if "arc" in of:
            of = dict(of, steps=[[ticks, [dict(of["part"], turn=turn)]] for ticks, turn in arc(**of["arc"])])
        elif "spins" in of:
            first, each, times = (of["spins"] + [1])[:3]
            of = dict(of, steps=[[ticks, [dict(q, turn=round((first + each * i) * 65536 / 360) % 65536) for q in parts], *box] for i, (ticks, parts, *box) in enumerate(of["steps"] * times)])
        for i in range(of.get("turned", 0)):         # (the picture as it is: the game turns it, but not a box)
            (away, half), a = of["ends"], 2 * math.pi * i / of["turned"]
            w, h = (round(away * abs(v) + half - 4 * abs(math.sin(2 * a))) for v in (math.sin(a), math.cos(a)))
            data["anims"].append({"number": int(number) + i, "name": None, "keys": [[add([part(of["part"])], [-w, -h, w, h]), 60]], "loop": True})
        if "turned" in of:
            continue
        if "band" in of:
            each, back = of["long"] / of["band"], of.get("mirrored", False)
            if "frame" in of:
                whole = [({"src": "body", "frame": of["frame"], "palette": of.get("palette", 0)}, 60)]
            else:
                whole = [(data["frames"][frame]["rom"], ticks) for frame, ticks in next(a["keys"] for a in data["anims"] if a.get("name") == of["of"])]
                _need(all(len(p.get("parts", ())) == 1 for p, _ in whole), "%s: a band is made of pictures of one part each" % data["name"])
                whole = [({k: p["parts"][0][k] for k in ("src", "frame", "palette")}, ticks) for p, ticks in whole]              # (as its sheet has it, not turned round)
            first, last = of.get("slices", (1, of["band"]))
            for i in range(first - 1, last):
                keys = []
                for p, ticks in whole:
                    wide = ownrom.draw(opened, p, p["palette"])[0].shape[0 if of.get("hangs") else 1]
                    big = part(p, m=[round(4096 * of["long"] / wide) * (-1 if back else 1), 0, 0, 4096 if "frame" in of else -4096])      # (a band of an animation is laid the other way up)
                    if of.get("hangs"):
                        big["m"] = [0, big["m"][0], -4096, 0]
                    img, pivot = ownrom.draw(opened, {"parts": [big]}, 0)
                    at, half = round(each * ((of["band"] - i if back else i + 1) - 0.5)) - pivot[0], math.ceil(each / 2) + of["over"]
                    keys.append([add([dict(big, cut=[at - half, at + half], at=[-at, pivot[1] - img.shape[0] // 2])], of["box"]), ticks])
                data["anims"].append({"number": int(number) + i + 1 - first, "name": "%s_%d" % (of["name"], i + 1), "keys": keys, "loop": True})
            continue
        if "posed" in of:
            from . import enemyimport_dragon
            of = dict(of, steps=enemyimport_dragon.steps(of["posed"], of))
        for ticks, parts, *box in of.get("steps", ()):
            keys.append([add([part(p) for p in parts], box[0] if box else of["box"], *box[1:]), ticks])
        if "again" in of:
            last, times = of["again"]
            _need(0 < last <= len(keys) and times > 0, "%s: animation %s: \"again\" wants the last %s of %d steps, %s times" % (data["name"], number, last, len(keys), times))
            keys += [list(k) for k in keys[-last:] * times]
            _need(len(keys) <= ownedit.MAX_KEYS, "%s: animation %s has %d steps with \"again\", at most %d can be saved" % (data["name"], number, len(keys), ownedit.MAX_KEYS))
        for at in range(0, of["lasts"], of["every"]) if "links" in of else ():
            places = [vine(i, (at + of["every"] / 2) / of["lasts"]) for i in range(of["links"])]
            (x, y), links = places[-1], []
            for i, (a, b) in enumerate(places):          # (each link points to the tip)
                to = math.atan2(x - a, b - y) if i < of["links"] - 1 else links[-1]["turn"] * math.pi / 32768
                links.append(part(of["link"], at=[round(a), round(b)], turn=round(to * 32768 / math.pi) % 65536))
            tip = part(of["end"], at=[round(x), round(y)])
            keys.append([add([tip] + links[::-1] + [part(p) for p in of["behind"]], of["box"], [round(v + (x, y)[k % 2]) for k, v in enumerate(of["tip"])]), of["every"]])
        i = next((i for i, a in enumerate(data["anims"]) if a["number"] == int(number)), None)
        if "size" in of:
            n = numbers(rom, {"numbers": dict({"size_%d" % i: v for i, v in enumerate(of["size"])}, hurts=of["hurts"], solid=of.get("solid", of["hurts"]), shown=of["shown"]), "overlay": entry.get("overlay")}, {})
            own = [k[0] for k in data["anims"][i]["keys"] for _ in range(k[1])] if "of" not in of else None
            at, last = 0, int(n["shown"])
            while at < last:
                hurts = at < n["hurts"]
                ticks = int(min(of["every"], (n["hurts"] if hurts else last) - at))
                size = n["size_0"] + n["size_1"] * (at + ticks / 2)
                fades = {"alpha": max(1, round(31 * (last - at - ticks / 2) / (last - n["solid"])))} if at >= n["solid"] else {}
                shown = of.get("of") or dict(data["frames"][own[at % len(own)]]["rom"], palette=data["frames"][own[at % len(own)]]["palette"])
                keys.append([add([part(shown, m=[round(size * 4096), 0, 0, round(size * 4096)], **fades)], [round(v * (1 if of.get("still") else size)) for v in of["box"]] if hurts else None), ticks])
                at += ticks
        if i is None:
            data["anims"].append({"number": int(number), "name": None, "keys": keys, "loop": not ("size" in of or of.get("once"))})
        else:
            data["anims"][i] = dict(data["anims"][i], keys=keys, loop=not ("size" in of or of.get("once")))
    if entry.get("sign"):
        from . import enemyimport_sign
        for number, (begins, ticks, *until) in entry["sign"]["in"].items():
            i = next((i for i, a in enumerate(data["anims"]) if a["number"] == int(number)), None)
            _need(i is not None, "%s: \"sign\": it has no animation %s" % (data["name"], number))
            old = data["anims"][i]
            whole = sum(k[1] for k in old["keys"])
            _need(old["loop"] or ticks, "%s: \"sign\": animation %s doesn't go round" % (data["name"], number))
            lasts = max(ticks, 0 if old["loop"] else whole) or math.lcm(whole, enemyimport_sign.LAP)
            steps = [[t, k] for k, (_, t) in enumerate(old["keys"])] * (-(-lasts // whole) if old["loop"] else 1)
            steps[-1][0] += max(0, lasts - whole) if not old["loop"] else 0
            of = dict(entry["sign"], **({"until": until[0]} if until else {}))
            shown = enemyimport_sign.steps(of, begins if ticks else begins + enemyimport_sign.LAP, lasts)
            starts = {sum(k[1] for k in old["keys"][:n]): n for n in range(len(old["keys"]))}
            keys, said, t = [], [], 0
            for more, k, seen in together(steps, shown):
                if k is None or t >= lasts:
                    break
                f, (front, back) = data["frames"][old["keys"][k][0]], seen or ([], [])
                front, back = [part(q) for q in front], [part(q) for q in back]
                keys.append([add(front + own_parts(f) + back if of.get("behind") else front + back + own_parts(f), f["body"], f["attack"]), more])
                n = starts.get(t % whole) if old["loop"] or t < whole else None
                said.append(n if n is None or not old.get("steps") else old["steps"][n])
                t += more
            _need(len(keys) <= ownedit.MAX_KEYS, "%s: animation %s has %d steps with its sign, at most %d can be saved" % (data["name"], number, len(keys), ownedit.MAX_KEYS))
            data["anims"][i] = dict(old, keys=keys, steps=said, loop=not ticks)
    if entry.get("halo"):
        with_halo(data, entry["halo"], part, add, own_parts)
    if entry.get("dying_arms") and data.get("death"):
        arms = entry["dying_arms"]
        sheets = [ownrom.draw(opened, {"src": "body", "frame": n}, arms["palette"]) for n in arms["frames"]]
        with_dying_arms(data, arms, part, [(img.shape[1], img.shape[0], *pivot) for img, pivot in sheets])
    return data


def with_dying_arms(data, arms, part, sizes):
    """Lays arms that curl up behind the pictures of an enemy's death, see pictured. sizes: (width, height, pivot x, pivot y) of each of their pictures."""
    turns = arms["frames"] + arms["frames"][-2:0:-1]
    old, now, keys = data["death"]["keys"], 0, []
    ticks = [parts for parts, n in old for _ in range(n)]
    began = [t for t, _ in enumerate(ticks) if t == 0 or ticks[t] is not ticks[t - 1] or (t < arms["lasts"] and t % arms["drawn"] == 0) or t == arms["lasts"]]
    for t, end in zip(began, began[1:] + [len(ticks)]):
        now = t // arms["drawn"] * arms["drawn"]
        long, laid = arms["long"] * (1 - now * arms["long"] // arms["lasts"] / arms["long"]), []
        frame = turns[now // arms["every"] % len(turns)]
        wide, high, px, py = sizes[arms["frames"].index(frame)]
        each = high / arms["joints"]
        for side, root in zip((1, -1), arms["from"]) if long > 0 and t < arms["lasts"] else ():
            x, y, way = root, arms["from"][2], 90.0
            for n in range(arms["joints"]):
                way += side * arms["curls"] * now if n else 0
                c, s = math.cos(math.radians(way)), math.sin(math.radians(way))
                rows = [max(0, round(n * each) - 1), min(high, round((n + 1) * each) + 1)]
                shape = [side * -s, c * long / each, side * c, s * long / each]                # (across the arm, along it; the left one is the mirror picture of the right one)
                middle = wide / 2 - px, (n + 0.5) * each - py
                at = [round(v + long / 2 * w - shape[i] * middle[0] - shape[i + 1] * middle[1]) for v, w, i in ((x, c, 0), (y, s, 2))]
                laid.append(part({"frame": frame, "palette": arms["palette"], "at": at}, m=[round(v * 4096) for v in shape], rows=rows))
                x, y = x + long * c, y + long * s
        keys.append([ticks[t] + laid[::-1], end - t])
    data["death"] = dict(data["death"], keys=keys)


def with_halo(data, halo, part, add, own_parts):
    """Puts a halo behind the pictures of an enemy, see pictured. part, add, own_parts: its."""
    lap = len(halo["frames"]) * halo["every"]

    def seen(t, size=1.0, turn=0.0, alpha=None):
        c, s = size * math.cos(math.radians(turn)), size * math.sin(math.radians(turn))
        more = {} if size == 1 and not turn else {"m": [round(v * 4096) for v in (c, -s, s, c)]}
        return part({"frame": halo["frames"][t % lap // halo["every"]], "at": halo["at"], "alpha": halo["alpha"] if alpha is None else alpha}, **more)

    def joined(ticks):                               # ([what, ...] of one tick each -> [[what, ticks], ...])
        out = []
        for one in ticks:
            if out and out[-1][0] == one:
                out[-1][1] += 1
            else:
                out.append([one, 1])
        return out

    moved = {}                                       # (a sound belongs to a step of an animation, and there are more steps now: where each has gone)
    for number, how in halo["in"].items():
        i = next(i for i, a in enumerate(data["anims"]) if a["number"] == int(number))
        old = data["anims"][i]
        shown = [(step, frame) for step, (frame, ticks) in enumerate(old["keys"]) for _ in range(ticks)]
        shown += shown[-1:] * (halo.get("holds", {}).get(number, 0) - len(shown))
        if old["loop"]:                              # (over and over, until both begin anew together)
            shown *= math.lcm(len(shown), lap) // len(shown)
        ticks = []
        for t, one in enumerate(shown):
            gone = {"stays": 0, "goes": t, "comes": len(shown) - 1 - t}[how]
            alpha = halo["alpha"] - gone * halo.get("thins", 0)
            ticks.append((one, seen(t, 1 + gone * halo.get("grows", 0), gone * halo.get("turns", 0), alpha) if alpha > 0 else None))
        keys = []
        for ((step, frame), glow), n in joined(ticks):
            moved.setdefault((int(number), step), len(keys))
            f = data["frames"][frame]
            keys.append([add(own_parts(f) + [glow], f["body"], f["attack"]) if glow else frame, n])
        data["anims"][i] = dict(old, keys=keys)
    data["sounds"] = [dict(s, at=[[number, moved.get((number, step), step)] for number, step in s["at"]]) if s.get("at") and s.get("when") != "death" else s for s in data.get("sounds") or ()]
    if halo.get("shrinks") and data.get("death"):
        ticks = [parts for parts, n in data["death"]["keys"] for _ in range(n)]
        for t in range(min(len(ticks), int(1 / halo["shrinks"]))):
            ticks[t] = ticks[t] + [seen(t, 1 - t * halo["shrinks"], -t * halo["turns"])]
        data["death"] = dict(data["death"], keys=[[parts, n] for parts, n in joined(ticks)])


def complete(data, entry, rom):
    """data with the shots our book draws itself from a sheet all enemies of the game share ("drawn": {name: {...}}), as if the reader had
    given them: a picture that grows and then sinks again, like a pillar of fire. Its values are numbers of the book:
      "src", "frame", "palette": the sheet and its picture; "actor": what it is in the original (for the comparison)
      "wide", "high": [size at first, more each tick]; "grows": ticks; "gone": the tick it would be flat again; "shown": ticks it is seen
      "box": [half as wide, as high] in pixels at size 1, while it grows; "attack": its power
    or one that shows the enemy's own pictures, where the original has no shot at all (a piece of a long body that stays behind):
      "of": the number of its animation, the reader's or one of "pictures"; "shown" and "attack" as above. It hurts where that animation has its box.
      "ways": n: so many shots, each turned further ("of" is one of "pictures" then; see all_ways).
    And with the sounds the reader's own scenes never bring about ("also_heard": [{"name", "number": the game's, "at", "often", "when": as the reader has them}])."""
    data = pictured(data, entry, rom)
    if entry.get("also_heard") and not data.get("also_heard"):
        for s in entry["also_heard"]:
            _need(rom.voice(s["number"]) == s["name"] and not NOT_ITS_OWN.match(s["name"]), "%s: \"%s\" is no sound of its own under that number in this ROM" % (data["name"], s["name"]))
        data = dict(data, also_heard=True, sounds=list(data.get("sounds") or ()) + [dict({"when": None, "by": None}, **s) for s in entry["also_heard"]])
    if not entry.get("drawn") or any(s["name"] in entry["drawn"] for s in data.get("shots") or ()):
        return data
    from .scratch import ownrom
    data = dict(data, **{k: list(data.get(k) or ()) for k in ("frames", "anims", "shots")})
    opened = {}
    for name, of in entry["drawn"].items():
        if "of" in of:
            keys = next((a["keys"] for a in data["anims"] if a["number"] == of["of"]), None)
            _need(keys, "%s: its shot \"%s\" shows animation %s, which it doesn't have" % (data["name"], name, of["of"]))
            _need(of["of"] not in entry["anims"].values(), "%s: its shot \"%s\" needs an animation of its own, not one the enemy shows itself" % (data["name"], name))
            _need(all(data["frames"][k[0]]["body"] for k in keys), "%s: its shot \"%s\" shows a picture without a box, so it would hurt nobody" % (data["name"], name))
            n = numbers(rom, {"numbers": {k: of[k] for k in ("shown", "attack")}, "overlay": entry.get("overlay")}, {})
            data["shots"].append({"name": name, "anim": of["of"], "attack": n["attack"], "element": None, "gravity": 0, "life": int(n["shown"]), "at": [0, 0], "walls": "pass", "hit": "pass"})
            continue
        src = of["src"]
        common = ownrom.table(data["rom"]["table"])["shared"]["sources"]
        if src not in opened:
            opened[src] = ownrom.open_sources({"rom": {"game": ownrom.table(data["rom"]["table"])["game"], "sources": {src: common[src]}}}, rom.files)
        specs = {"%s_%d" % (k, i): v for k in ("wide", "high", "grows", "gone", "shown", "box", "attack") for i, v in enumerate(of[k] if isinstance(of[k], list) else [of[k]])}
        n = numbers(rom, {"numbers": specs, "overlay": entry.get("overlay")}, {})
        keys, t, last = [], 0, int(n["shown_0"])
        while t < last:
            grows = t < n["grows_0"]
            ticks = int(min(2 if grows else 3, (n["grows_0"] if grows else last) - t))
            up = min(t + ticks, n["grows_0"])                       # (as big as at the end of the time it is shown)
            w, h = n["wide_0"] + n["wide_1"] * up, n["high_0"] + n["high_1"] * up
            if not grows:
                h *= (n["gone_0"] - t) / (n["gone_0"] - n["grows_0"])
            part = {"src": src, "frame": of["frame"], "palette": of["palette"], "at": [0, 0], "flip": [False, False], "turn": 0, "m": [round(w * 4096), 0, 0, round(h * 4096)]}
            pivot = ownrom.draw(opened[src], {"parts": [part]}, 0)[1]
            box = [-round(n["box_0"] * w), -round(n["box_1"] * h), round(n["box_0"] * w), 0] if grows else None
            keys.append([len(data["frames"]), ticks])
            data["frames"].append({"rom": {"parts": [part]}, "palette": 0, "pivot": [int(v) for v in pivot], "body": box, "attack": None})
            t += ticks
        number = int(of["actor"], 16)
        data["anims"].append({"number": number, "name": name, "keys": keys, "loop": False})
        data["shots"].append({"name": name, "anim": number, "attack": n["attack_0"], "element": None, "gravity": 0, "life": last, "at": [0, 0], "walls": "pass", "hit": "pass"})
    return data


def _anims(data, entry):
    """Its animations with the names the script uses; the first is what it starts with, and gives the collision box."""
    from . import enemylua
    called = {number: name for name, number in entry["anims"].items()}
    called.update({s["anim"]: s["name"] for s in data.get("shots") or ()})
    out = [{"name": called.get(a["number"], a.get("name") or "anim%d" % a["number"]), "keys": [list(k) for k in a["keys"]], "loop": a["loop"]} for a in data["anims"]]
    names = []
    for a in out:                    # (the reader calls every picture its code sets by itself "held": held, held2 ...)
        n, k = a["name"], 1
        while a["name"] in names:
            k += 1
            a["name"] = "%s%d" % (n, k)
        names.append(a["name"])
    for n in list(entry["anims"]) + [picture(entry, n) for n in entry["shots"]]:
        _need(n in names, "%s: its animation \"%s\" was not read" % (data["name"], n))
    _need(enemylua.anim_names(names) == names, "%s: a script can't use its animations' names as they are: %s" % (data["name"], ", ".join(names)))
    out.insert(0, out.pop(names.index(next(iter(entry["anims"])))))
    for name, steps in entry.get("made", {}).items():            # (put together from steps of others: [animation, step, ticks or None: its own])
        got = {a["name"]: a["keys"] for a in out}
        out.append({"name": name, "keys": [[got[of][n][0], ticks or got[of][n][1]] for of, n, ticks in steps], "loop": True})
    holds = dict({"waits": entry["waits"]} if entry.get("waits") else {}, **entry.get("holds", {}))      # ("waits": [animation, step]: how it stands until a player comes)
    for name, (of, step) in holds.items():                       # (one picture of an animation, standing still)
        out.append({"name": name, "keys": [[next(a for a in out if a["name"] == of)["keys"][step if name != "waits" else min(step, len(next(a for a in out if a["name"] == of)["keys"]) - 1)][0], 60]], "loop": True})
    return out


def flight(rom, entry, name, anims, options):
    """How a shot of the book ("flies") goes on after it was sent out: own shots' "slower", "harmless" and "chase", in their units."""
    def num(n):
        by, _, opt = UNITS[n["unit"]]
        return round(numbers(rom, {"numbers": {name: n}, "overlay": entry.get("overlay")}, anims)[name] * by * (options[opt] if opt else 1) ** (2 if n["unit"] == "px/tick/tick" else 1), 3)

    def one(n):          # (a list: one after the other)
        return round(sum(num(x) for x in n), 3) if isinstance(n, list) else num(n)
    return {k: {q: one(n) for q, n in v.items()} if k == "chase" else one(v) for k, v in entry.get("flies", {}).get(name, {}).items()}


def _lua(data, rom, entry, anims, options):
    text = script_text(data["game"], entry)
    text = text.replace("\nlocal WAITS = ", "\nlocal FLIES = %s\nlocal WAITS = " % ("true" if data.get("flies") else "false"), 1)
    if "SOUNDS[" in text:
        text = _noises_lua(noises(data, entry, anims)) + "\n" + text
    return script(text, entry, numbers(rom, entry, uncut(data, entry, anims)), options)


def part_rows(data, rom, entry, anims, how="hod"):
    """Its more bodies (the book's "parts": {the name its script uses: {"count", "picture": the number of its (first) animation, "hp": a number of the book, as
    strong here as a whole enemy with that HP, "hurts", "hittable"}}), as an own section has them."""
    curve, names, out = {k: v for k, v in behaviours(data["game"]).items() if k != "guard"}, [a["name"] for a in anims], []
    called = {number: name for name, number in entry["anims"].items()}
    for name, p in entry.get("parts", {}).items():
        hp = numbers(rom, {"numbers": {"hp": p["hp"]}, "overlay": entry.get("overlay")}, {})["hp"]
        turned = entry["pictures"][str(p["picture"])].get("turned", 1)
        out.append(dict({"name": name, "count": p["count"], "anim": names.index(called.get(p["picture"], "anim%d" % p["picture"])), "hp": strength(curve, False, {"hp": hp, "attack": 0}, how)["hp"]},
                        **({"turned": turned} if turned > 1 else {}), **{k: p[k] for k in ("hurts", "hittable") if k in p}))
    return out


def _entry(data):
    e = behaviours(data["game"])["enemies"].get(data["key"])
    _need(e, "%s: its behaviour isn't written yet" % data["name"])
    return e


def make_script(data, rom, options=None):
    """The behaviour alone, for the check against the original (enemyimport_compare.py)."""
    entry = _entry(data)
    data = complete(data, entry, rom)
    anims = _anims(data, entry)
    return {"entry": dict(entry, limits=_limits(data, entry, anims)), "sounds": list(dict.fromkeys(entry["sounds"] + _heard(data, entry, anims))), "lua": _lua(data, rom, entry, anims, dict(OPTIONS, **(options or {}))), "anims": [a["name"] for a in anims], "parts": part_rows(data, rom, entry, anims),
            "lengths": {i: sum(k[1] for k in a["keys"]) for i, a in enumerate(anims)}}


def every_box(data, entry):
    """The data with all boxes of the shots the book names in "every_box" (the game hurts with each box of a shot's picture). Of the others only the first one is
    kept, as it always was; what the reader found for them is in the data's "more_boxes": {number of the animation: [the further boxes of each step]}."""
    numbers = {s["anim"] for s in data.get("shots") or () if s["name"] in entry.get("every_box", ())}
    _need(len(numbers) == len(entry.get("every_box", ())), "%s: \"every_box\" names a shot it hasn't" % data["name"])
    if not numbers:
        return data
    out = dict(data, frames=list(data["frames"]), anims=[dict(a) for a in data["anims"]])
    found = {int(n): boxes for n, boxes in data.get("more_boxes", {}).items()}              # (a reading this PC kept has its numbers as text: enemy_store)
    for a in out["anims"]:
        if a["number"] in numbers:
            more = found.get(a["number"])
            _need(more and len(more) == len(a["keys"]), "%s: the further boxes of animation %s aren't known: read it again" % (data["name"], a["number"]))
            keys = []
            for (frame, ticks), boxes in zip(a["keys"], more):
                if boxes:
                    out["frames"].append(dict(data["frames"][frame], more=[list(b) for b in boxes]))
                    frame = len(out["frames"]) - 1
                keys.append([frame, ticks])
            a["keys"] = keys
    return out


def make(data, rom, options=None, friends=None):
    """data: cotm_enemies.read's value. -> {"name", "hp", "attack", "own", "ai", "sounds"?, "left_out"}; the caller gives it its id, name in the game and version."""
    from .scratch import ownrom
    o = dict(OPTIONS, **(options or {}))
    book = behaviours(data["game"])
    entry = _entry(data)
    data = complete(every_box(data, entry), entry, rom)
    for k in ("stands", "touch", "faces"):
        _need(data.get(k) is not None, "%s: %s is not known (%s)" % (data["name"], k, "; ".join(data.get("missing") or []) or "no reason given"))
    _need(data["faces"] == "left", "%s: its pictures look to the right, which enemies made from scratch can't say yet" % data["name"])

    told = [t for t in data.get("missing") or [] if t.startswith("shot ")]      # (what a shot of its needs is there, or it is refused below)
    # (it has no animation of its own for dying, but what the game shows then was read: nothing is left out)
    frames, left = [], [t for t in left_out(data) if t not in told and not (data.get("death") and t.startswith("die: ")) and not (entry.get("drawn") and t.startswith("shots: "))
                       and not (entry.get("parts") and t.startswith(("pictures its game draws beside", "boxes: some of those parts")))] + entry.get("left_out", []) + ([TURNS] if entry.get("turns_to_you") else [])
    for i, f in enumerate(data["frames"]):
        boxes = [f["body"], f["attack"]]
        if boxes[1] and not boxes[0]:
            boxes[0] = _body_between(data["anims"], data["frames"], i)
            if boxes[0]:
                left.append("a moment in its attack in which it can't be hit")
        _need(boxes[0] or not boxes[1], "%s: frame %d has a weapon box but no body box" % (data["name"], i))
        frames.append({"rom": dict(f["rom"]), "palette": f["palette"], "pivot": list(f["pivot"]), "boxes": [_box(f["pivot"], b) for b in boxes + f.get("more", []) if b]})
    shots = {s["name"]: s for s in data.get("shots") or ()}
    anims = _anims(data, entry)
    die = dies(data, anims, frames, entry.get("mirrored", False), entry.get("death_without", ()), entry.get("death_within"))
    from .scratch import ownedit
    for a in anims:                                          # (the library would refuse it only when it is saved)
        _need(len(a["keys"]) <= ownedit.MAX_KEYS, "%s: its animation \"%s\" has %d steps, at most %d fit" % (data["name"], a["name"], len(a["keys"]), ownedit.MAX_KEYS))
    names = [a["name"] for a in anims]

    own_shots = []
    for n in entry["shots"]:
        s, of = shots.get(n), entry.get("known", {}).get(n, {}).get("of")
        if of and of in shots:                               # (the same shot in another animation: it lasts as long as that, unless it says "as")
            a = next(a for a in anims if a["name"] == picture(entry, n))
            s = dict(shots[of], name=n, **({k: v for k, v in entry["known"][n].items() if k in ("life", "hit", "struck")} if "as" in entry["known"][n] else {"life": sum(k[1] for k in a["keys"])}))
            if "as" not in entry["known"][n] or "life" in entry["known"][n]:
                s.pop("leaves", None)
        _need(s, "%s: its shot \"%s\" was not read" % (data["name"], n))
        flies = flight(rom, entry, n, uncut(data, entry, anims), o)
        if flies:
            s = dict(s, gravity=0)                           # (the reader's is a guess at a flight that isn't a fall)
        for k, v in [kv for kv in entry.get("known", {}).get(n, {}).items() if kv[0] not in ("of", "as")]:   # (what we read in its code ourselves, only where the reader has nothing; of a blow we say ourselves what it comes to here, as one that only shortens a chain of balls)
            _need(k == "struck" or s.get(k) in (None, v), "%s: its shot \"%s\": %s is %r for the reader and %r in our book" % (data["name"], n, k, s.get(k), v))
            s = dict(s, **{k: v})
        by = entry.get("leaves", {}).get(n)
        if by:                                               # (it flies on until it is off the screen, says our book, at the speed of this number of its script)
            fast = abs(numbers(rom, {"numbers": {by: entry["numbers"][by]}, "overlay": entry.get("overlay")}, uncut(data, entry, anims))[by])
            s = dict(s, life=min(enemy_watch.MOST, math.ceil((enemy_watch.HOD_SCREEN[0] + enemy_watch.BEYOND) / fast)), leaves=True)
        if s.get("leaves"):                                  # (a slower one needs longer)
            s = dict(s, life=s["life"] / o["speed"])
        for k in ("life", "walls", "hit", "gravity"):
            _need(s.get(k) is not None, "%s: its shot \"%s\": %s is not known" % (data["name"], n, k))
        _need(s.get("attack") is not None, "%s: its shot \"%s\": its attack is not known" % (data["name"], n))
        own_shots.append({"name": shot_name(n), "anim": names.index(picture(entry, n)), "at": _ahead(s.get("at")), "life": round(min(30.0, max(0.1, s["life"] / TICKS)), 3), "walls": s["walls"], "hit": s["hit"],
                          "gravity": round(s["gravity"] * TICKS * TICKS * o["speed"] ** 2, 3), "power": round(shot_power(book["curves"], data, s["attack"], o["strength"]), 3), **flies})
        kind = kinds(book, entry, n, s.get("elements"))
        for k in ("struck", "ends_with_enemy"):               # (whether a weapon wipes it out, when that is not as "hit" says; whether it is gone when its enemy falls)
            if s.get(k) is not None:
                own_shots[-1][k] = s[k]
        if kind != ["slash"]:                                # (what OpenHoD gives a shot that says nothing)
            own_shots[-1]["element"] = kind

    entry = _without_lost(data, entry)
    lua = _lua(data, rom, entry, anims, o)
    t = ownrom.table(data["rom"]["table"])
    common = (t.get("shared") or {}).get("sources") or {}
    lent = [n for n in common if n in (data["death"]["sources"] if die else ()) or any(n == d.get("src") for d in entry.get("drawn", {}).values())
            or any(p["src"] == n for f in frames for p in f["rom"].get("parts") or ())]   # (their files come along)
    own = {"v": 2, "rom": rom_block(data, entry, lent), "frames": frames, "anims": anims,
           "move": {"think": "ai", "gravity": True, "box": list(entry.get("stands") or data["stands"])}, "touch": bool(entry.get("touch", data["touch"]))}
    if any(f["attack"] for f in data["frames"]):
        own["attack_box"] = True
    if own_shots:
        own["shots"] = own_shots
    for k, what in (("touch_element", "touch"), ("attack_element", "stroke")):
        kind = kinds(book, entry, what)
        if kind and (what == "touch" or own.get("attack_box") or "me:attack_box(" in lua):
            own[k] = kind
    limits = _limits(data, entry, anims)
    if limits:
        own["limits"] = limits
    if entry.get("lets_go"):
        own["lets_go"] = lets_go(entry, friends)
    if entry.get("parts"):
        own["parts"] = part_rows(data, rom, entry, anims, o["strength"])
    if data["boss"]:
        own["boss"] = True
    if die:
        own["rom"]["sources"].update(data["death"]["sources"])
        own["death_anim"] = die
    sounds = _sounds(data, entry, own, t, left, _heard(data, entry, anims) if "SOUNDS[" in lua else None, rom)
    if entry.get("held"):                                    # (shots of the book that stay at their last picture until they are gone)
        own = held(own, [entry["shots"].index(n) for n in entry["held"]])
    mine = dict(strength(book, data["boss"], data["stats"], o["strength"]), **(entry.get("strength", {}) if o["strength"] == "hod" else {}))
    out = dict({k: v for k, v in mine.items() if k in ("hp", "attack") or (any(v) if k == "resist" else v or k == "points")}, name=data["name"], own=own, ai={"mode": "replace", "level": "lua", "lua": lua}, left_out=left)
    return dict(out, sounds=sounds) if sounds else out


def held(own, wanted):
    """own with the last picture of these shots' animations (their numbers in own's "shots") held until the shot is gone. A shot's picture always goes
    round, so one that lives longer than its animation shows its first pictures again, with their boxes; in its own game it stays at the last.
    The shot's life stays, and so does every number of its script: this comes after them."""
    anims = [dict(a) for a in own["anims"]]
    for k in {own["shots"][n]["anim"] for n in wanted}:
        lives = max(s["life"] for s in own["shots"] if s["anim"] == k)
        *before, (frame, _) = anims[k]["keys"]
        most = math.ceil(lives * TICKS) + 6                  # (a few more: it starts over a tick early, and is gone a frame late)
        anims[k]["keys"] = [*before, [frame, max(anims[k]["keys"][-1][1], most - sum(n for _, n in before))]]
    return dict(own, anims=anims)


def lets_go(entry, friends=None):
    """Whom it lets go with a life of their own (the book's "lets_go": {the name its script uses: {"enemy": a key of a book, or one of HoD's own as
    "game:enemy/...", "at": [ahead, below], "at_once", "ends_with_parent",
    "actor": the address of what it is in the original, for the comparison}}), as an own section has it. friends: {key: the UUID it has in this library}; one that
    isn't there gets a UUID made from its key, for tests."""
    import uuid
    return [dict({k: v for k, v in d.items() if k != "actor"}, name=n, enemy=d["enemy"] if d["enemy"].startswith("game:") else (friends or {}).get(d["enemy"]) or str(uuid.uuid5(uuid.NAMESPACE_URL, "openhod:" + d["enemy"])))
            for n, d in entry["lets_go"].items()]


def friends_of(key):
    """The keys of the enemies that have to be imported with this one, as it lets them go."""
    return list(dict.fromkeys(d["enemy"] for d in behaviours(key.split(":")[0])["enemies"][key].get("lets_go", {}).values() if not d["enemy"].startswith("game:")))


def mirrored(parts):
    """The parts of a picture as they look from the other side."""
    return [dict(p, at=[-p["at"][0], p["at"][1]], flip=[not p["flip"][0], p["flip"][1]], turn=-p["turn"] % 65536, **({"m": [-p["m"][0], -p["m"][1], p["m"][2], p["m"][3]]} if p.get("m") else {})) for p in parts]


def dies(data, anims, frames, turned=False, without=(), within=None):
    """The original's death (the reader's "death") as an animation of its own, "die", put where the reader's animation of that name is, else at
    the end; its pictures are added to frames. No box: it can't be hit any more and hurts nobody. -> its number, None without one.
    turned: the book's "mirrored", for one whose pictures look to the right.
    without: the book's "death_without", pictures of its own sheet that don't belong to our body (a tail that ours leaves behind as shots, a
    thing that stands in the room), and of shared sheets as "effect:291" (what it drops). Where nothing else is shown the picture before stays; at the start and the end those ticks are left out."""
    # within: the book's "death_within", pixels: pieces farther from it than that were shed before the last blow (the Black Crow's feathers in the air)
    d = data.get("death")
    if not d or data["boss"]:
        return None
    keys, have, shown = [], {}, []
    for parts, ticks in d["keys"]:
        left = [p for p in parts if (p["frame"] if p["src"] == "body" else "%s:%d" % (p["src"], p["frame"])) not in without and (within is None or max(map(abs, p["at"])) <= within)]
        if left or not (without or within):
            shown.append([left, ticks, 0])
        elif shown:
            shown[-1][2] += ticks                    # (kept only when something comes after it)
    if not shown:
        return None
    for n, (parts, ticks, empty) in enumerate(shown):
        ticks += empty if n < len(shown) - 1 else 0
        parts = mirrored(parts) if turned else parts
        k = json.dumps(parts, sort_keys=True)
        if k not in have:
            have[k] = len(frames)
            frames.append({"rom": {"parts": parts}, "palette": 0, "boxes": []})
        keys.append([have[k], ticks])
    new = {"name": "die", "keys": keys, "loop": False}
    at = next((n for n, a in enumerate(anims) if a["name"] == "die"), None)
    if at:
        anims[at] = new
        return at
    anims.append(new)
    return len(anims) - 1


def _death_sounds(data, entry, table, rom=None):
    """What the original plays as it dies (the reader's "death"), each sound once: [its source and "at", the ticks after the last blow]. Not the
    blow itself. The book's "death_sounds" {name: [ticks]} says it for one that died in an unusual place when it was read."""
    from .scratch import ownrom
    names, at = {s["number"]: s.get("name") for s in data.get("sounds") or ()}, {}
    for tick, number in (data.get("death") or {}).get("sounds") or ():
        at.setdefault(number, []).append(tick)
    out = []
    for number, ticks in at.items():
        name = names.get(number) or (rom.voice(number) if hasattr(rom, "voice") else None)      # (some are heard only in the death it was read from)
        if not name or NOT_ITS_OWN.match(name):
            continue
        try:
            spec = _spec(table, {"number": number, "name": name})
        except ownrom.RomError:
            continue
        out.append(dict(spec, at=entry.get("death_sounds", {}).get(name, ticks)))
    return out


def _sounds(data, entry, own, table, left, used=None, rom=None):
    """The library's sounds of the enemy, each read from the player's ROM; those of being hit and of dying go into own."""
    from .scratch import ownrom
    out, last = [], None
    for s in data.get("sounds") or ():
        name = s.get("name") or s.get("when") or "sound %d" % s["number"]
        if NOT_ITS_OWN.match(name):
            continue
        if any(x["name"] == name for x in out):
            if s.get("when") == "death":                     # (heard while it lives, too: it is its last cry all the same)
                last = last or name
            continue
        try:
            spec = _spec(table, s)
        except ownrom.RomError:                              # (a piece of music)
            _need(name not in entry["sounds"], "%s: its sound \"%s\" can't be read" % (data["name"], name))
            if "its own sounds" not in left:
                left.append("its own sounds")
            continue
        own["rom"] = ownrom.with_sound_files(own["rom"], table, spec)
        out.append({"name": name, "rom": spec})
        when = s.get("when") or ("hurt" if HURT.search(name) and not s.get("by") and name not in entry["sounds"] else None)      # (one its script plays by itself is no cry: the Automatons' steps are called *_DM)
        if when in ("hurt", "death"):
            own.setdefault("sound_on", {}).setdefault(when, name)
        for shot in own.get("shots") or ():
            if s.get("by") and shot["name"] in [shot_name(n) for n in [s["by"]] + entry.get("others", {}).get(s["by"], [])] and name not in entry.get("unheard", ()):      # (one it makes where it ends, which own shots can't yet)
                shot.setdefault("sound", name)
    if last and "death" not in own.get("sound_on", {}):      # (HoD plays one: one that is only heard then goes first)
        own.setdefault("sound_on", {})["death"] = last
    dying = _death_sounds(data, entry, table, rom)
    if len(dying) == 1 and len(dying[0]["at"]) == 1:         # (one that has its sound keeps it)
        dying = [] if "death" in own.get("sound_on", {}) else [{k: v for k, v in dying[0].items() if k != "at"}]
    elif dying:                                              # (HoD plays one sound at a death: all of them are made one)
        dying = [{"format": "mix", "of": dying}]
    for spec in dying:
        name = next(n for n in ["dies"] + ["dies %d" % k for k in range(2, 99)] if all(x["name"].lower() != n for x in out))
        own["rom"] = ownrom.with_sound_files(own["rom"], table, spec)
        out.append({"name": name, "rom": spec})
        own.setdefault("sound_on", {})["death"] = name
    for n in entry["sounds"]:
        _need(any(x["name"] == n for x in out), "%s: its sound \"%s\" was not read" % (data["name"], n))
    if used is not None:                                     # (only what is ever heard comes along)
        used = set(used) | set(entry["sounds"]) | set(own.get("sound_on", {}).values()) | {s.get("sound") for s in own.get("shots") or ()}
        out = [x for x in out if x["name"] in used]
    return out


def left_out(data):
    """[text] of what the original has and the import doesn't bring yet, for the player to see. Never dropped without a word."""
    from . import customenemies as ce
    st, out = data["stats"], []
    names = [x.lower() for x in ce.ELEMENTS]
    for n in [n for k in ("weak", "resist", "absorb") for n in st.get(k) or () if n not in names]:
        out.append("how it takes %s, which HoD doesn't have" % n)
    for n in [n for k in ("resist", "absorb") for n in st.get(k) or () if n in names[8:]]:
        out.append("that %s hurts it less: in HoD that is a state, not a kind of damage" % n)
    if st.get("drops"):
        out.append("what it drops")
    said = {"death: ": "how it dies", "frames: ": "pictures its game draws beside its body", "anims: ": "pictures we never saw it use", "anim ": "the exact hit boxes of a few pictures"}   # (the reader's notes, for players)
    for t in data.get("missing") or []:
        t = next((v for k, v in said.items() if t.startswith(k)), t)
        if not t.startswith("places: ") and t not in out:                                      # (where it lives in its game: nobody misses that)
            out.append(t)
    return out


# ------------------------------------------------------------------------------------------------ from the Enemy Maker's window
def seen():
    """{key: when and in what} of the enemies that were tried in the game and passed (enemy_import/seen.json; not in the books, which stay as they are)."""
    with open(os.path.join(FOLDER, "seen.json"), encoding="utf-8") as f:
        return json.load(f)["seen"]


def ready(table):
    """{id in the ROM picker's table: key} of the enemies players can import: their behaviour is written and was seen in the game (seen()).
    One that only comes along with another ("companion": true) is not among them. HOD_IMPORT_ALL=1: the others too, for tests. Empty for a game without a book."""
    if not os.path.isfile(os.path.join(FOLDER, table, "behaviours.json")):
        return {}
    return {e.get("table") or key.split(":")[1]: key for key, e in behaviours(table)["enemies"].items() if not e.get("companion") and (key in seen() or os.environ.get("HOD_IMPORT_ALL") == "1")}


def tagged(table, key):
    """The games whose version this enemy is: its own, and those where it is the same by comparison ("also" in the book)."""
    return "/".join(TAGS[g] for g in [table] + behaviours(table)["enemies"][key].get("also", []))


def into_library(table, enemy, options=None, progress=None, market=None):
    """An enemy of the ROM picker's table (its ROM is taken on this PC) as a new enemy of the library. -> (the saved enemy, [what
    was left out]). progress(done, steps) while the ROM is read (up to a minute the first time); what it raises stops the import.
    Those it lets go come along: one imported before is taken as it is, else it is imported too."""
    from .scratch import ownrom
    t = ownrom.table(table)
    return _into_library(t, enemy, ready(t["id"]).get(enemy), options, progress, market)


def _into_library(t, enemy, key, options, progress, market):
    from . import enemy_store, enemylib, romart
    from .scratch import ownrom
    _need(key, "%s: its behaviour isn't written yet; Use brings its looks" % ownrom.table_enemy(t, enemy).get("name"))
    if t.get("kind") == "nds-rom":                           # (many files: the reader opens what it needs of those kept here)
        rom = importlib.import_module("." + enemy_store.READERS[t["id"]][0], __package__).Rom(ownrom.table_reader(t))
    else:
        files = ownrom.table_enemy(t, enemy).get("files") or ()
        _need(len(files) == 1 and "offset" in files[0].get("get", {}), "%s: which file is the ROM?" % t["id"])
        rom = ownrom.table_reader(t).read_file(romart.range_key(files[0]["get"]["offset"], files[0]["get"]["size"]))
    book, friends = behaviours(t["id"])["enemies"], {}
    data = enemy_store.read(rom, key, progress)
    for k in friends_of(key):
        theirs = book[k].get("table") or k.split(":")[1]
        # (several of the book can have one enemy's pictures, as the Owl and the Owl Knight's: then the name tells them apart)
        named = sum((book[j].get("table") or j.split(":")[1]) == theirs for j in book) > 1 and "%s (%s)" % (enemy_store.read(rom, k, progress)["name"], tagged(t["id"], k))
        have = next((x for x in enemylib.list_all() if (x.get("own") or {}).get("rom", {}).get("table") == t["id"] and x["own"]["rom"].get("enemy") == theirs
                     and x.get("ai", {}).get("lua") and (not named or re.fullmatch(re.escape(named) + r"( \d+)?", x.get("name") or ""))), None)
        friends[k] = (have or _into_library(t, theirs, k, options, progress, market)[0])["uuid"]
    e = make(data, rom, options, friends)
    left, new = e.pop("left_out"), enemylib.new("own", "own", None, market)
    taken = {x.get("name") for x in enemylib.list_all()}
    called = "%s (%s)" % (e["name"], tagged(t["id"], key))   # (the same creature of two games: two enemies, side by side)
    name, n = called, 2
    while name in taken:
        name, n = "%s %d" % (called, n), n + 1
    own = dict(e.pop("own"), **{k: new["own"][k] for k in ("name", "stem") if k in new["own"]})
    return enemylib.save(dict(new, **dict(e, name=name, own=own))), left


# ------------------------------------------------------------------------------------------------ by command
@contextlib.contextmanager
def _opened(rom_path, game):
    """(the game's reader, its Rom, where `make` finds numbers) of a ROM file; a DS game's may be in a .zip."""
    from . import dumps, enemy_store
    _need(game in enemy_store.READERS, "no reader for %s" % game)
    ce = importlib.import_module("." + enemy_store.READERS[game][0], __package__)
    if game in ("ooe", "por"):
        with contextlib.closing(dumps.open_dump(rom_path, "nds-rom")) as d:
            rom = ce.Rom(d)
            yield ce, rom, rom
    else:
        with open(rom_path, "rb") as f:
            rom = ce.Rom(f.read())
        yield ce, rom, rom.data


def import_to(rom_path, keys, folder, options=None):
    """Imports enemies into a library folder of its own (never the user's) and writes each as a .hodenemy there. -> [(key, id, path,
    what was left out)]. The files hold no picture and no sound of the game: who uses one needs the ROM. keys: of one game; none: all of Circle of the Moon."""
    from . import enemylib, scriptenemies
    keys = list(keys or behaviours("cotm")["enemies"])
    games = {k.split(":")[0] for k in keys}
    _need(len(games) == 1, "enemies of one game at a time, not of %s" % " and ".join(sorted(games)))
    os.makedirs(os.path.join(folder, "library"), exist_ok=True)
    out, real = [], enemylib.LIB
    enemylib.LIB = os.path.join(folder, "library")
    try:
        with _opened(rom_path, games.pop()) as (ce, rom, places):
            friends = {}
            for key in list(dict.fromkeys(k for of in keys for k in friends_of(of) + [of])):       # (whom it lets go: before it, and packed too)
                e = make(ce.read(rom, key), places, options, friends)
                left, eid = e.pop("left_out"), _id(key)
                kept = enemylib.save(dict(e, id=eid, version=0, kind="own", base="own", own=dict(e["own"], name=enemylib.clone_name(eid), stem=eid)))
                friends[key] = kept["uuid"]
                scriptenemies.describe(kept)     # (refuses a script with a mistake; "ai_error" also stands there when this PC's game is too old for it)
                out.append((key, eid, enemylib.export_pack(eid, folder), left))
    finally:
        enemylib.LIB = real
    return out


def _id(key):
    """An enemy's 5 letters, the same each time (a library's own for this command only; the Enemy Maker gives its own)."""
    import hashlib
    n, out = int(hashlib.sha256(key.encode()).hexdigest()[:12], 16), ""
    for _ in range(5):
        n, r = divmod(n, 26)
        out += chr(97 + r)
    return out


def main(argv):
    """python -m hodlib.enemyimport ROM FOLDER [KEY ...]"""
    if len(argv) < 2:
        print(main.__doc__)
        return 2
    for key, eid, path, left in import_to(argv[0], argv[2:], argv[1]):
        print("%s: %s (id %s)\n  not brought: %s" % (key, path, eid, "; ".join(left) or "nothing"))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
