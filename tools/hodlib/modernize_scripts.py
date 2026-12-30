"""Part of `hodtools modernize` (modernize.py): which lines of a mod's scripts have to change, and to what. Nothing is rewritten.

Format 2 runs scripts as `api` 2, where an item or a character is a value or a name and never a number
(docs/research/behaviour_api/SCRIPT_VALUES.md). Every Lua script is read with luaast.py and walked as a whole, so all the
lines are found in one go: the calls, events, filters and fields that changed (the list is apiboth.py's), item numbers that
are counted with, the paths of files the mod used to put in the game's folders, and voice cues named by a seat.

It reads what is written. A number kept in a data file, or a call through a name made at run time, can't be seen: the report
says so."""
import dataclasses
import re

from . import apiboth, gamenames, itemslots, luaast
from .modernize import unique

SEAT_CUE = re.compile(r"VXJ?_CH?1[2-5][1-6]?_([A-Za-z0-9_]+)\Z")
GAME_FILE = re.compile(r"data/(?:opd|sound)/", re.I)
BASES = {k.base: k for k in itemslots.KINDS.values() if k.base > 0x100}   # (a kind's first item id; weapons' 0x33 is too common a number)
BASES[8330] = None        # (the last item id of the game, as scripts test for it)
CONSTANTS = re.compile(r"(cast_kinds|item_kinds|menu_screens)\.")
EVENT_ARGS = {   # (what api 1 gave the handlers of the changed events, and the form of api 2)
    "cast": ("function(p, kind, index, level)", "function(p, e)", "e.item, e.kind, e.level"),
    "cast_preload": ("function(p, kind, index)", "function(p, e)", "e.item, e.kind"),
    "cast_fire": ("function(p, kind, index, level, x, y, dir)", "function(p, e)", "e.item, e.kind, e.level, e.x, e.y, e.dir"),
    "equip": ("function(p, slot, id)", "function(p, e)", "e.slot (a name such as \"head\"), e.item"),
    "item_use": ("function(p, kind, index, how)", "function(p, e)", "e.item, e.kind, e.how"),
    "pickup": ("function(p, kind, index, x, y, src)", "function(p, e)", "e.item, e.kind, e.x, e.y, e.src"),
    "subweapon_cost": ("function(p, id, cost)", "function(p, e)", "e.item, e.cost"),
    "mastery": ("function(p, kind, index, points)", "function(p, e)", "e.item, e.kind, e.points"),
    "menu": ("function(screen, character)", "function(e)", "e.screen (a name), e.character (may be nil)"),
}
ITEM_ARG = {"cast": 1, "cast_preload": 1, "cast_fire": 1, "item_use": 1, "pickup": 1, "mastery": 1, "equip": 1, "subweapon_cost": 1}


@dataclasses.dataclass
class Finding:
    advice: str
    places: list        # ([(file, line, text of the line)])


def look(job):
    """[Finding] over the scripts and data files of the new mod, in the order they come up."""
    found = {}
    lua = []
    for s in job.out.get("scripts") or []:
        path = s.get("lua") or s.get("wasm")
        if "wasm" in s:
            found.setdefault("This script is WebAssembly, which this tool can't read. Check its source by hand: items and characters come from the "
                             "imports item and character_value, and (kind, index) became (item, 0). Then build it again.", []).append((path, 0, ""))
            continue
        try:
            src = job.files[path].decode("utf-8")
            lua.append((s["id"], path, src, luaast.parse(src)))
        except (UnicodeDecodeError, luaast.LuaError, RecursionError) as e:
            found.setdefault("This script can't be read here (%s), so its lines aren't listed. Check it by hand." % e, []).append((path, 0, ""))
    for sid, path, src, tree in lua:
        _Script(job, sid, path, src, tree, found).run()
    _files(job, found)
    if lua:
        job.note("The list of script lines is made by reading, not by running: a number that comes from a data file, or a name put together while "
                 "the script runs, isn't seen. Try every move and menu of the mod once.")
    return [Finding(a, p) for a, p in found.items()]


def rows(job, wrap):
    if not job.lines:
        return []
    out = [wrap("In format 2 a script runs by new rules (api 2): an item or a character is a value or a name, never a number. A number where one "
                "belongs stops the script with an error. Scripts are not changed by this tool. One entry for each thing to change, with its lines:"), ""]
    names = [(n, v) for n, v in job.names.items()]
    if names:
        out += [wrap("What to write for the mod's items:")]
        out += ["  hod.data(\"items\")%s  ->  hod.item(\"%s\")" % (".%s" % n if re.fullmatch("[A-Za-z_][A-Za-z0-9_]*", n) else "[\"%s\"]" % n, v) for n, v in names] + [""]
    if job.char_names:
        out += [wrap("What to write for characters:")]
        out += ["  hod.data(\"characters\").%s  ->  hod.character(\"%s\")" % (n, v) for n, v in job.char_names.items()] + [""]
    for k, f in enumerate(job.lines, 1):
        out.append(wrap(f.advice, "%d) " % k, "   "))
        for path, line, text in f.places:
            out.append("     %s%s" % (path, ":%d: %s" % (line, text[:150]) if line else ""))
        out.append("")
    return out[:-1]


def _voice_bank(job, art):
    """The id in "sounds" of a voice's bank, put there when a script names its cues."""
    for s in job.out.setdefault("sounds", []):
        if s["art"] == art:
            return s["id"]
    sid = unique("voice", job.used_ids["sounds"])
    job.out["sounds"].append({"id": sid, "art": art})
    return sid


# ------------------------------------------------------------------ the data files
def _files(job, found):
    """Paths and cues inside the scripts' .json files."""
    paths = list((job.out.get("data") or {}).values()) + [c["motions"] for c in job.out.get("characters") or [] if c.get("motions")]
    for path in dict.fromkeys(p for p in paths if isinstance(p, str)):
        text = job.files.get(path, b"").decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            for s in re.findall(r'"((?:[^"\\]|\\.)*)"', line):
                a = _string_advice(job, s)
                if a and (path, n, line.strip()) not in found.setdefault(a, []):
                    found[a].append((path, n, line.strip()))
    for a in [a for a, p in found.items() if not p]:
        del found[a]


def _string_advice(job, s):
    low = s.lower().replace("\\/", "/")
    head = s.partition("%")[0]   # (a cue's name, or its beginning when a script puts the rest together)
    art = next((a for c, a in job.voice_cues.items() if len(head) > 5 and head.startswith("VX_") and (c == s or s != head and c.startswith(head) or
                                                                                                     head.endswith("_") and c.startswith(head))), None)
    if art and not SEAT_CUE.match(s):
        sid = _voice_bank(job, art)
        return "A cue of the character's own voice bank. The Mod Loader gives the cues in a voice new names, so this one isn't found there. The same bank "\
               "is in \"sounds\" too, where the cues keep their names. Load it at the top of the script: local v = hod.data(\"assets\").sounds[\"%s\"] "\
               "hod.sound_bank(v.xsb, v.xwb)" % sid
    if SEAT_CUE.match(s):
        line = SEAT_CUE.match(s).group(1)
        return "A voice cue with a seat's number in its name. A character has no seat now, so no cue of that name exists%s." % (
            ": the voice on Character Select plays by itself (a recording named select.wav in the voice folder, or \"select_voice\")" if line == "SELECT" else
            ". Put the line in a sound bank of the mod (\"sounds\") and play it by its own cue name")
    if not GAME_FILE.match(low):
        return None
    new = job.mod_paths.get(low)
    made = {r.target.lower() for r in job.runs}
    if new is None and "%" in low:   # (a path put together with string.format: a folder the mod fills)
        folder = low[:low.index("%")].rpartition("/")[0] + "/"
        if not any(t.rpartition(":")[2].lstrip("0123456789/").startswith(folder) or t.startswith(folder) for t in made):
            return None
    elif new is None and low not in made:
        return None   # (a file of the game's own: its path stays)
    return "The path of a file format 1 put in the game's folders. The Mod Loader names the mod's files itself now. " + (
        "Write %s." % new if new else "A sprite is found by its item, hod.data(\"assets\").sprites[\"<item id>\"].path, and a sound bank as "
        "hod.data(\"assets\").sounds[\"<id>\"].xsb and .xwb.") + (
        " (In a data file: take the path out and write that in the script.)")


# ------------------------------------------------------------------ one Lua script
def _open(n):
    while n.kind == "Paren":
        n = n.a
    return n


class _Script:
    def __init__(self, job, sid, path, src, tree, found):
        self.job, self.path, self.tree, self.found = job, path, tree, found
        self.text = re.sub("\r\n|\n\r|\r", "\n", src).split("\n")
        self.given, self.funcs = {}, {}     # ({Var: [value nodes or None]}, {Var: its one Func})
        self.item = next((m.id for m in job.items if m.kind != "weapon"), job.items[0].id if job.items else "<item id>")
        self.owner = next((c["id"] for c in job.out.get("characters") or [] if sid in (c.get("scripts") or [])), None)
        self.character = self.owner or next(iter(job.char_names.values()), None) or next(
            (c["id"] for c in job.out.get("characters") or []), "game:character/soma")
        self.owns = self.owner is not None and not self.owner.startswith(gamenames.PREFIX)

    def say(self, line, advice):
        place = (self.path, line, self.text[line - 1].strip() if 0 < line <= len(self.text) else "")
        got = self.found.setdefault(advice, [])
        if place not in got:
            got.append(place)

    # ---- what names stand for
    def collect(self):
        for n in luaast.walk(self.tree):
            if n.kind in ("Local", "Assign"):
                targets = n.vars if n.kind == "Local" else [t.var if t.kind == "Name" else None for t in n.targets]
                for i, v in enumerate(targets):
                    if v is not None:
                        self.given.setdefault(v, []).append(n.values[i] if i < len(n.values) else None)
            elif n.kind == "ForIn":
                for v in n.vars:
                    self.given.setdefault(v, []).append(None)
            elif n.kind == "Func":
                for v in n.params:
                    self.given.setdefault(v, []).append(None)
        for v, x in self.given.items():
            if len(x) == 1 and x[0] is not None and _open(x[0]).kind == "Func":
                self.funcs[v] = _open(x[0])

    def one(self, n):
        """The expression a name always stands for, or the expression itself."""
        for _ in range(8):
            n = _open(n)
            x = self.given.get(n.var) if n.kind == "Name" else None
            if not x or len(x) != 1 or x[0] is None:
                return n
            n = x[0]
        return n

    def hod(self, n, deep=0):
        """ "input.history" when n is hod.input.history, through a local too; else None."""
        n = self.one(n) if deep < 8 else n
        if n.kind == "Index" and _open(n.key).kind == "Str":
            o = _open(n.obj)
            if o.kind == "Name" and o.var.name == "hod" and o.var.is_global:
                return n.key.value
            a = self.hod(o, deep + 1) if deep < 16 else None
            return a + "." + n.key.value if a else None
        return None

    def call(self, n):
        """(name, arguments) when n calls something of hod, also as pcall(hod.x, ...)."""
        if n.kind != "Call":
            return None, ()
        name = self.hod(n.fn)
        if name is None and _open(n.fn).kind == "Name" and _open(n.fn).var.name in ("pcall", "xpcall") and n.args:
            skip = 2 if _open(n.fn).var.name == "xpcall" else 1
            return self.hod(n.args[0]), n.args[skip:]
        return name, n.args

    def str(self, n):
        n = self.one(n)
        return n.value if n.kind == "Str" else None

    def data(self, n, deep=0):
        """ "items" when n is hod.data("items"), through a local too."""
        n = self.one(n)
        if n.kind == "Bin" and n.op in ("or", "and") and deep < 8:   # (x = x or {}: it names itself)
            return self.data(n.a, deep + 1)
        name, args = self.call(n)
        return self.str(args[0]) if name == "data" and args else None

    def right(self, n):
        """Whether an argument is an item or a character as api 2 wants it."""
        n = self.one(n)
        name, _a = self.call(n)
        return name in ("item", "character", "saved_equip") or n.kind == "Nil"

    # ---- which values are item numbers
    def is_item(self, n):
        n = _open(n)
        if n.kind == "Name":
            return n.var in self.numbers
        if n.kind == "Bin":
            return n.op in ("or", "and", "+", "-") and (self.is_item(n.a) or self.is_item(n.b))
        if n.kind == "Index":
            key = self.str(n.key)
            return key in ("id", "index") and self.of_items(n.obj)
        name, args = self.call(n)
        if name == "saved_equip":
            return True
        return name == "get" and len(args) > 1 and self.field(args[1]) == "equip"

    def of_items(self, n):
        """Whether n is an entry of hod.data("items")."""
        n = self.one(n)
        return n.kind == "Index" and self.data(n.obj) == "items"

    def field(self, n):
        """ "equip" for "equip.8", "equip." .. slot and such: the first word of a field's name."""
        n = self.one(n)
        for _ in range(16):
            n = self.one(n.a) if n.kind == "Bin" and n.op == ".." else n
        return n.value.split(".")[0] if n.kind == "Str" else None

    def number(self, n):
        n = _open(n)
        if n.kind != "Num":
            return None
        try:
            return int(n.value, 0)
        except ValueError:
            return None

    def settle(self):
        """numbers: the variables that hold an item's number: from the engine, from hod.data("items"), or tested against one."""
        self.numbers = set()
        for n in luaast.walk(self.tree):
            name, args = self.call(n)
            if name == "on" and len(args) > 1 and self.str(args[0]) in ITEM_ARG:
                f = self.one(args[1])
                f = f if f.kind == "Func" else None
                at = {"equip": 2, "subweapon_cost": 1}.get(self.str(args[0]), 2)
                if f and len(f.params) > at:
                    self.numbers.add(f.params[at])
        for _ in range(12):
            before = len(self.numbers)
            for v, x in self.given.items():
                if any(e is not None and self.is_item(e) for e in x):
                    self.numbers.add(v)
            for n in luaast.walk(self.tree):
                if n.kind == "Call" and _open(n.fn).kind == "Name" and _open(n.fn).var in self.funcs:
                    for p, a in zip(self.funcs[_open(n.fn).var].params, n.args):
                        if self.is_item(a):
                            self.numbers.add(p)
                elif n.kind == "Bin" and n.op not in ("and", "or", ".."):
                    for a, b in ((n.a, n.b), (n.b, n.a)):
                        if self.number(a) in BASES and _open(b).kind == "Name":
                            self.numbers.add(_open(b).var)
            if len(self.numbers) == before:
                break

    # ---- the walk
    def run(self):
        self.collect()
        self.settle()
        for n in luaast.walk(self.tree):
            at = getattr(self, "_at_" + n.kind, None)
            if at:
                at(n)

    def _at_Str(self, n):
        a = _string_advice(self.job, n.value)
        if a:
            self.say(n.line, a)

    def _at_Index(self, n):
        key = self.str(n.key) if _open(n.key).kind == "Str" else None
        whole = self.hod(n) if _open(n.obj).kind != "Name" or _open(n.obj).var.name != "hod" else None
        if whole and CONSTANTS.match(whole):
            self.say(n.line, "The numbers of kinds and screens (hod.cast_kinds, hod.item_kinds, hod.menu_screens). Events and filters carry the names now: "
                     "e.kind == \"glyph\", e.screen == \"equip\", {kind = \"subweapon\"}.")
            return
        if _open(n.obj).kind == "Name" and _open(n.obj).var.name == "hod" and _open(n.obj).var.is_global:
            return   # (hod.equip is a call: _at_Call)
        where = self.data(n.obj)
        if where in ("items", "characters"):
            return self._entry(n, where, key)
        if key in apiboth.NUMBER_FIELDS and self.data(_open(n.obj)) is None and self.one(n.obj).kind != "Table" and self.hod(n.obj) is None:
            self._field(n.line, key)
        if self.is_item(n.key) or self.of_items(n.key):
            self._key(n)
        return

    def _entry(self, n, where, key):
        names = self.job.names if where == "items" else self.job.char_names
        new = names.get(key)
        call = "hod.item" if where == "items" else "hod.character"
        if new:
            self.say(n.line, "hod.data(\"%s\") has no numbers any more, and asking for it stops the script with an error. Put %s(\"<id>\") where an entry's id, "
                     "index or kind was used, as the list above says (in a call the bare name is enough: \"%s\")." % (where, call, new))
        else:
            self.say(n.line, "hod.data(\"%s\") stops the script with an error now. Write %s(\"<id>\"), or %s(name) for a name in a variable; it gives nil for a name "
                     "nothing has." % (where, call, call))

    def _key(self, n):
        self.say(n.line, "A table looked up by an item's number. Use the item itself as the key: t[hod.item(\"%s\")] = ... and t[e.item]." % self.item)

    def _field(self, line, key):
        if key == "equip":
            self.say(line, "What a player wears: hod.get(p, \"equip.8\") and p.equip.skill give an item or nil now, not a number. Compare it with "
                     "== hod.item(\"%s\")." % self.item)
        elif key == "seat":
            self.say(line, "There is no seat any more. Use p.character, which gives a character: p.character == hod.character(\"%s\")." % self.character)
        else:
            self.say(line, "p.character is a character now, not a number. Compare it with p.character == hod.character(\"%s\"), or hod.character(\"game:character/"
                     "soma\") and such for the game's own." % self.character)

    def _at_Bin(self, n):
        if n.op in ("and", "or", ".."):
            return
        for a, b in ((n.a, n.b), (n.b, n.a)):
            v = self.number(b)
            if v not in BASES and v and n.op in ("==", "~=") and self.is_item(a):
                g = next((g for k in itemslots.KINDS for g in gamenames.names()[k].values() if g.number == v), None)
                self.say(n.line, "An item compared with a number. Compare it with the item itself%s." % (
                    ": %s is %s as an item id, so hod.item(\"%s\")" % (_open(b).value, g.title, g.ref) if g else ": item == hod.item(\"<name>\")"))
                return
            if BASES.get(v):
                kind = BASES.get(v)
                self.say(n.line, "Counting with an item's number. An item has none now: ask for its kind (item.kind == \"%s\"), or compare with the item itself "
                         "(item == hod.item(\"game:%s/<name>\"); hodtools names <text> finds the names)." % ((kind.name if kind else "subweapon",) * 2))
                return
        if n.op in ("+", "-", "<", ">", "<=", ">=") and (self.is_item(n.a) or self.is_item(n.b)):
            self.say(n.line, "Counting with an item's number, or putting items in order by it. Items can only be compared with == now; keep a list of your own for an "
                     "order.")

    def _at_Table(self, n):
        hit = []
        for key, _v in n.items:
            v = self.number(key) if key is not None else None
            if v is not None and _open(key).value.lower().startswith("0x") and any(
                    g.number == v for k in itemslots.KINDS if k != "weapon" for g in gamenames.names()[k].values()):
                g = next(g for k in itemslots.KINDS for g in gamenames.names()[k].values() if g.number == v)
                hit.append((key.line, _open(key).value, g.ref))
        for line, _v, _r in hit:
            self.say(line, "A table with item numbers as its keys. Use the items: {[hod.item(\"%s\")] = ...}. The numbers here: %s." % (
                hit[0][2], ", ".join("%s is %s" % x[1:] for x in hit[:16])))

    def _at_Call(self, n):
        name, args = self.call(n)
        if name is None:
            for a in n.args:   # (a call of hod's handed to another function)
                h = self.hod(a) if _open(a).kind == "Index" else None
                if h in apiboth.CHANGED and h.partition(".")[0] not in ("store", "shared", "net", "debug"):
                    self.say(n.line, "hod.%s is handed to another function here. It takes items and characters as values or names now." % h)
            return
        f = getattr(self, "_c_" + name.replace(".", "_"), None)
        if f:
            f(n, list(args))
        elif name in apiboth.CHANGED:
            self._changed(n, name, list(args))

    def _table(self, args):
        t = self.one(args[0]) if args else None
        return {self.str(k): v for k, v in t.items if k is not None} if t is not None and t.kind == "Table" else {}

    # ---- calls
    def _c_data(self, n, args):
        what = self.str(args[0]) if args else None
        if what in ("items", "characters"):
            call = "hod.item" if what == "items" else "hod.character"
            self.say(n.line, "hod.data(\"%s\") stops the script with an error now. Take this line out and write %s(\"<id>\") where its entries were used: see the "
                     "list above." % (what, call))
        elif what in self.job.data_names:
            self.say(n.line, "hod.data(\"%s\") has another name now: write hod.data(\"%s\")." % (what, self.job.data_names[what]))

    def _c_get(self, n, args):
        key = self.field(args[1]) if len(args) > 1 else None
        if key in apiboth.NUMBER_FIELDS:
            self._field(n.line, key)

    def _c_set(self, n, args):
        self._c_get(n, args)

    def _c_equip(self, n, args):
        if len(args) < 3 or not self.right(args[2]):
            self.say(n.line, "hod.equip takes an item or its name (nil empties the slot), and the slot by number or name: hod.equip(p, \"special\", \"%s\")." % self.item)

    def _c_owned(self, n, args):
        if len(args) != 2 or not self.right(args[1]):
            self.say(n.line, "hod.owned takes an item or its name: hod.owned(p, \"%s\")." % self.item)

    def _c_saved_equip(self, n, args):
        self.say(n.line, "hod.saved_equip takes a player or a character and gives an item or nil: hod.saved_equip(hod.character(\"%s\"), \"special\")." % self.character)

    def _c_claim_skill(self, n, args):
        self._skill(n, args, "claim_skill", "hod.claim_skill{item = \"%s\", result = \"handled\"}")

    def _c_cast_skill(self, n, args):
        self._skill(n, args, "cast_skill", "hod.cast_skill{player = p, item = \"%s\", level = 0}")

    def _skill(self, n, args, name, form):
        t = self._table(args)
        kind = self.str(t["kind"]) if "kind" in t else None
        if "item" not in t and kind not in ("union", "weapon_skill"):
            self.say(n.line, "hod.%s names the item and no kind or index: %s." % (name, form % self.item))

    def _c_mastery(self, n, args):
        self._kind_index(n, args, "hod.mastery(p, \"%s\")", 2, 1)

    def _c_add_mastery(self, n, args):
        self._kind_index(n, args, "hod.add_mastery(p, \"%s\", 1)", 3, 1)

    def _c_skill_power(self, n, args):
        self._kind_index(n, args, "hod.skill_power(p, \"%s\", level)", 3, 1)

    def _c_modify_item(self, n, args):
        self._kind_index(n, args, "hod.modify_item(p, \"%s\", 1)", 3, 1)

    def _kind_index(self, n, args, form, count, at):
        if len(args) != count or not self.right(args[at]):
            self.say(n.line, "%s takes an item or its name in place of a kind and an index: %s." % (form.partition("(")[0], form % self.item))

    def _c_modifier(self, n, args):
        t = self._table(args)
        if "weapon" in t or "item" in t and not self.right(t["item"]):
            self.say(n.line, "hod.modifier takes \"item\" with an item or its name, also where it took \"weapon\": hod.modifier{stat = \"atk\", item = \"%s\", add = 5}." %
                     self.item)

    def _c_menu_text(self, n, args):
        if not args or not self.right(args[0]):
            art = next((m.id for m in self.job.items if m.kind == "martial"), "<martial art>")
            self.say(n.line, "hod.menu_text takes the martial art itself in place of \"martial.<number>\": hod.menu_text(\"%s\", \"345{attack}\")." % art)

    def _c_character(self, n, args):
        self.say(n.line, "hod.character(p) gives a character now, not a name. Compare it with hod.character(p) == hod.character(\"%s\"), or use .id for the name." %
                 self.character) if args and self.str(args[0]) is None else None

    def _c_enemy_shot(self, n, args):
        t = self._table(args[1:])
        if "category" in t or not t:
            self.say(n.line, "hod.enemy_shot takes {item = \"<item>\"} for an item's shot; {id = n} stays for the game's own enemy shots.")

    def _c_spawn_shot(self, n, args):
        if "item" not in self._table(args[1:]):
            self.say(n.line, "hod.spawn_shot takes the item whose shot it is: hod.spawn_shot(s, {item = \"%s\"})." % self.item)

    def _c_preload_shot(self, n, args):
        if len(args) != 1 or not self.right(args[0]):
            self.say(n.line, "hod.preload_shot takes the item whose shot it is: hod.preload_shot(\"%s\")." % self.item)

    def _c_item(self, n, args):
        pass

    _c_text = _c_stage_uuid = _c_item

    def _c_on(self, n, args):
        event = self.str(args[0]) if args else None
        t = self.one(args[2]) if len(args) > 2 else None
        given = {self.str(k): v for k, v in t.items if k is not None} if t is not None and t.kind == "Table" else {}
        f = self.one(given["filter"]) if "filter" in given else None
        keys = {self.str(k): v for k, v in f.items if k is not None} if f is not None and f.kind == "Table" else {}
        if event in EVENT_ARGS:
            old, new, fields = EVENT_ARGS[event]
            self.say(n.line, "The event \"%s\": its handler was %s and is %s now, with %s. (Change the function it names, too.)" % (event, old, new, fields))
        if "index" in keys or "kind" in keys and event in EVENT_ARGS and (self.str(keys["kind"]) is None):
            self.say(n.line, "A filter names the item, or the kind by its name: {filter = {item = \"%s\"}} or {filter = {kind = \"glyph\"}}." % self.item)
        if self.owns and "character" not in keys and event and event not in apiboth.NO_PLAYER and event not in ("frame", "menu", "display") and (
                event in apiboth.EVENTS or event in EVENT_ARGS):
            self.say(n.line, "This script belongs to %s, so in format 2 this handler hears only the players of that character (events with no player are heard as before, "
                     "and so are casts of the mod's own items). If it should hear everyone, add {filter = {character = \"any\"}}. Otherwise leave the line." % self.owner)

    def _changed(self, n, name, args):
        head = name.partition(".")[0]
        if head == "store":
            if any(self.is_item(a) for a in args):
                self.say(n.line, "An item's number is kept in the save's store. Keep the item itself: hod.store.set(\"best\", hod.item(\"%s\")). Numbers that older "
                         "versions stored mean nothing now; convert them once with hod.store.version." % self.item)
        elif head in ("shared", "net"):
            if any(self.is_item(a) for a in args):
                self.say(n.line, "An item's number is sent or shared. hod.shared keeps the item itself; hod.net sends only small numbers, so send the place in a list of "
                         "your own.")
        elif head == "debug" or CONSTANTS.match(name) or name == "api":
            return
        elif name in ("item_text", "item_name", "menu_footer"):
            if not args or not self.right(args[0]) or name != "menu_footer" and len(args) > 1 and self.one(args[1]).kind != "Str":
                self.say(n.line, "hod.%s takes the item or its name, and %s." % (name, "then the same as before: hod.menu_footer(\"%s\", level, mp)" % self.item if name ==
                         "menu_footer" else "a text instead of a text number: hod.%s(\"%s\", \"...\") or hod.text(\"<key>\") of the mod's \"text_keys\"" % (name, self.item)))
        elif name == "weapon_clip":
            if len(args) < 3 or not self.right(args[2]):
                self.say(n.line, "hod.weapon_clip takes the weapon or its name: hod.weapon_clip(p, clip, \"<weapon>\").")
        elif name == "menu_value":
            if len(args) > 2 and not self.right(args[2]):
                self.say(n.line, "hod.menu_value takes a player, a character or its name as the third argument, not a number.")
        else:
            self.say(n.line, "hod.%s takes or gives items and characters as values or names now, not numbers." % name)
