"""`hodtools modernize <mod.hodmod | mod folder> [-o <new folder>]`: a format 1 mod written again as format 2, the form
with no slot numbers (docs/research/OPENHOD_100_CHAR_MODS.md section 7). A tool for mod authors.

The mod is only read. The result is a new mod folder (default: <mod>-format2 in the current folder) with

  hodmod.json     format 2. What can be said in format 2 for sure is written there, with every UUID kept, so saves stay
                  valid. Everything else is listed in its "_todo", and the Mod Loader refuses the mod until that is gone.
  files/          the files it uses, and those an open point needs
  MODERNIZE.txt   the report: what was converted, what you decide, which script lines change, what was left out

It never guesses: what isn't certain is a question for you. Scripts are never changed, only listed. The game's own files
(found as `hodtools check` finds them) make more conversions possible; without them it works too and says what needs them.

Exit code: 0 everything is converted, 1 something is left for you, 2 the file can't be used.

How it is built: Job holds one conversion. Each part of the format 1 manifest is taken by a function here, in
modernize_items.py (items, their rows, icons and loot), modernize_chars.py (characters, art, sounds, the script block),
modernize_enemies.py (the mod's own enemies and shots), modernize_rest.py (what nobody took) or modernize_scripts.py (the script lines), which says for each JSON path what became of it: converted(), left_out() or
decide(). finish() turns every path nobody spoke for into a question, so nothing is lost without a word."""
import argparse
import copy
import io
import json
import os
import re
import shutil
import sys
import tempfile
import zipfile
import zlib

from . import gamenames, hodmod, hodmod2, identity, itemslots, ziputil

REPORT = "MODERNIZE.txt"
TODO = "_todo"
MAX_WAS = 1200         # (a piece of the old manifest in "_todo" is shortened past this many characters)
HEAD = ("format", "id", "version", "title", "summary", "author", "warning", "made_with", "published", "depends", "conflicts_with",
        "load_after", "load_before", "needs_features", "resources", "text_keys", "charparts")   # (the same in both formats)
# Format 1 keys with no work left to do in format 2: {key: why}.
DROPPED = {
    "needs": "the Mod Loader sees by itself what a format 2 mod uses",
    "builds": "format 2 runs on OpenHoD only, so there is no list of builds",
    "online": "format 2 has no such setting",
    "touches": "format 2 has no shared places that two mods could both take",
    "backup": "OpenHoD keeps a mod's items in a save by their UUID, so format 2 has no backup setting",
    "loader": "OpenHoD needs none of these settings",
    "items": "it named the mod's items for the Level Editor; each item carries its own name now",
}
TO_LEVELS = ("stage_time",)   # (format 1 keys that become the "levels" block: OPENHOD_FORMAT2_STAGE_KEYS.md; its
#                                behaviour block's collision_shapes, gimmick_tags and computed music-zones: modernize_chars)
NOT_YET = {   # (whole blocks format 2 can't say: {key: (what it is, what the author can do)})
    "groups": ("The changes to the game's code or memory (groups)", "Format 2 never has them. Many are built into OpenHoD by now; "
               "what is left has to be done by a script, or asked for as an OpenHoD feature."),
    "features": ("The HoD proxy's features (features)", "Format 2 has no features: OpenHoD has them built in, or a script does the work."),
    "survival_arena": ("The Survival arena (survival_arena)", "Format 2 has no key for it and needs none: in OpenHoD 1.0.0 Survival's chapter is chosen in the game."),
}


# The game's functions that mods changed for something OpenHoD has built in: {(module, guest function): what does it now}
SHANOA_GLYPHS = "her module asks OpenHoD whether a mod's weapon is a glyph in Shanoa's hands (the item's \"glyph\" key; a copy of one of " \
                "her weapon glyphs is one by itself)"
BUILT_IN = {("dllshanoa.dll", f): SHANOA_GLYPHS for f in ("0x83251310", "0x832513a8", "0x83251680", "0x832518d8", "0x83251ba0")}


class ModernizeError(ValueError):
    """The input or the output can't be used: the message says why."""


# ------------------------------------------------------------------ small helpers
def show(path):
    """A path (a tuple of keys and indexes) as the text an author reads: overlays[3].build.params"""
    out = ""
    for k in path:
        out += "[%d]" % k if isinstance(k, int) else "[%s]" % json.dumps(k) if re.search(r"[^A-Za-z0-9_-]", k) else \
            ("." if out else "") + k
    return out


def js(v):
    """JSON in one line, for a message."""
    return json.dumps(v, ensure_ascii=False)


def at(v, path):
    for k in path:
        v = v[k]
    return v


def shorten(v, most=MAX_WAS):
    """v itself, or a copy with long lists and texts cut when it is big."""
    if len(js(v)) <= most:
        return v
    for keep in (12, 4, 1):
        got = _cut(v, keep)
        if len(js(got)) <= most:
            break
    else:
        return js(got)[:most] + " ..."
    return got


def _cut(v, keep):
    if isinstance(v, list):
        return [_cut(x, keep) for x in v[:keep]] + (["... %d more" % (len(v) - keep)] if len(v) > keep else [])
    if isinstance(v, dict):
        out = {k: _cut(x, keep) for k, x in list(v.items())[:keep * 4]}
        return dict(out, **({"...": "%d more" % (len(v) - len(out))} if len(v) > len(out) else {}))
    return v[:80 * keep] + " ..." if isinstance(v, str) and len(v) > 80 * keep else v


def slug(text, fallback="part"):
    """A format 2 id made from a name."""
    s = gamenames.slug(text)[:40].strip("-")
    return s if hodmod2.ID_RE.match(s) and not hodmod2.NUMBER_RE.match(s) and not identity.is_uuid(s) else fallback


def legal_id(s):
    return isinstance(s, str) and bool(hodmod2.ID_RE.match(s)) and not hodmod2.NUMBER_RE.match(s) and not identity.is_uuid(s)


def unique(name, used):
    n, k = name, 1
    while n in used:
        k += 1
        n = "%s-%d" % (name[:36], k)
    used.add(n)
    return n


def plain_text(langs):
    """{language: text} as format 2 writes it: one string when every language has the same, and no language that
    repeats the English one."""
    out = {"en": langs["en"]}
    out.update((k, v) for k, v in langs.items() if k != "en" and v != langs["en"])
    return out["en"] if len(out) == 1 else out


def strings_in(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from strings_in(x)
    elif isinstance(v, list):
        for x in v:
            yield from strings_in(x)


# ------------------------------------------------------------------ the player's game
class Game:
    """The game's own files (hodmod.Stack.original), only read. rows: the item tables (shareditems.rowsource)."""

    def __init__(self, stack):
        from . import shareditems
        self.read = stack.original
        self.rows = shareditems.rowsource(self.read)

    def has(self, kind, index):
        return index in self.rows.get(kind, {})

    def row(self, kind, index):
        from . import shareditems
        return shareditems.source_row(self.rows, kind, index)


def find_game(loader_data=None, exe=None):
    """The Game of this PC, or None. Found as `hodtools check` finds it."""
    from . import modcheck
    try:
        _exe, gd, pk = modcheck._game(loader_data or os.path.join(modcheck._TOOLS, "modloader", "loader_data"), exe)
        game = Game(hodmod.Stack(gd, None, pk)) if gd else None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return game if game and all(len(game.rows[k]) >= n for k, n in itemslots.BASE_COUNT.items()) else None


# ------------------------------------------------------------------ one conversion
class Job:
    def __init__(self, manifest, files, game=None):
        self.raw, self.files, self.game = manifest, files, game
        self.parsed = hodmod.Patch(_zip(manifest, files)).m        # (raises PatchError: not a mod format 1 loads)
        self.out = {"format": "hodmod", "format_version": hodmod2.FORMAT_VERSION}
        self.new_files = {}      # ({path under files/: bytes}: files put in a folder of their own)
        self.said = {}           # ({JSON path: "converted" | "left" | "todo"})
        self.done, self.left, self.notes, self.open = [], [], [], []
        self.lines = []          # (modernize_scripts.Finding)
        self.item_ids, self.char_ids = {}, {}     # ({uuid: its format 2 id})
        self.items = []          # (modernize_items.Made: every item of the new mod)
        self.users = {}          # ({character id or game: name: [item ids it may use]})
        self.used_ids = {"items": set(), "characters": set(), "art": set(), "sounds": set(), "sprites": set(), "text_keys": set()}
        self.names = {}          # ({a name scripts use in hod.data("items"): what to write for it})
        self.mod_paths = {}      # ({a game path the format 1 mod made: what scripts write for it now})
        self.rows, self.like = {}, {}             # ({character: the equipment rows it shows more, the game: character it is like})
        self.drawings, self.runs = {}, []         # (modernize_items.gather_drawings, modernize_chars.gather_runs)
        self.texts_used = {}     # ({package: {(group, place)} of its texts that are written somewhere now})
        self.own_used, self.files_open = set(), set()    # (files a package carries that were taken; files an open point is about)
        self.kinds, self.slot_icons = {}, {}     # ({character: the kinds it may use}, {character: {slot: picture}})
        self.text_order = []     # (the "text_keys" made of a package's own texts, in the bank's order)
        self.slot_names = {}     # ({character: {slot: the header of its equipment list}})
        self.char_names = {}     # ({a name scripts use in hod.data("characters"): what to write for it})
        self.voice_cues, self.loose = {}, []     # ({a cue of a character's voice: its art id}, sprites no item has yet)
        self.data_names = {}     # ({a data file scripts ask for: the name it has now})
        self.motions = {}        # ({game: character: its "motions"})
        self.carried = set()     # (overlays that stay overlays: their places in the list)
        self.banks, self.characters = {}, []     # (modernize_chars._sound, convert_characters)
        self._groups = {}
        self.headless = set()   # (the characters whose head in the HUD the author must show: an open point each)

    # ---- what became of each piece
    def mark(self, how, *paths):
        for p in paths:
            self.said[tuple(p)] = how

    def converted(self, text, *paths):
        self.mark("converted", *paths)
        if text and text not in self.done:
            self.done.append(text)

    def left_out(self, text, *paths):
        self.mark("left", *paths)
        if paths and text not in self.left:
            self.left.append(text)

    def note(self, text):
        if text not in self.notes:
            self.notes.append(text)

    def decide(self, paths, why, choices, cant=False, was=None):
        """An open point. paths: the format 1 pieces it is about (the first one is named). choices: what the author can do,
        with the JSON to write. cant: format 2 has no words for it yet."""
        paths = [tuple(p) for p in paths]
        self.mark("todo", *paths)
        if was is None and paths:
            was = at(self.raw, paths[0]) if len(paths) == 1 else {show(p): at(self.raw, p) for p in paths}
        self.open.append({"paths": paths, "why": why, "choices": [choices] if isinstance(choices, str) else list(choices),
                          "cant": cant, "was": was})

    def group(self, key, path, why, choices, cant=False, what=None):
        """decide(), but every call with the same key makes one point: why is a text with %s for the list of `what`s."""
        g = self._groups.setdefault(key, {"paths": [], "what": [], "why": why, "choices": choices, "cant": cant})
        self.mark("todo", path)
        g["paths"].append(tuple(path))
        if what is not None and what not in g["what"]:
            g["what"].append(what)

    def flush_groups(self):
        for g in self._groups.values():
            names = g["what"]
            text = ", ".join(names[:12]) + (" and %d more" % (len(names) - 12) if len(names) > 12 else "")
            self.decide(g["paths"], g["why"].replace("%s", text), g["choices"], g["cant"])
        self._groups = {}

    # ---- names
    def item_name(self, v):
        """(what format 2 writes for an item that format 1 names by a reference or by its global id, None) or (None, why
        it can't be told)."""
        if isinstance(v, dict) and "item" in v:
            return self._ref_name(v)
        if not isinstance(v, int) or isinstance(v, bool):
            return None, "%s is no item" % js(v)
        return self.known(itemslots.index_of_id(v), "item %d (0x%X)" % (v, v))

    def _ref_name(self, v):
        key = v["item"]
        if identity.is_uuid(key):
            u = identity.parse(key)
            if u in self.item_ids:
                return self.item_ids[u], None
            g = gamenames.by_uuid(u)
            return (g.ref if g else dict({"uuid": u}, **({"name": v["name"]} if v.get("name") else {}))), None
        own = next((self.item_ids[i["uuid"]] for i in self.parsed["item_slots"] or [] if key in (
            i["id"], "%s/%s" % (self.parsed["id"], i["id"]))), None)
        return (own, None) if own else (None, "%s names an item of another mod by its old id, not by its UUID" % js(v))

    def known(self, kind_index, what):
        """The name of the item that had (kind, index) when the mod was made."""
        if kind_index is None:
            return None, "%s is no item of the game, and none of this mod's" % what
        own = [m.id for m in self.items if (m.kind, m.index) == kind_index]
        kind, index = kind_index
        game = next((g.ref for g in gamenames.names()[kind].values() if g.number == itemslots.KINDS[kind].base + index), None)
        if own and game:
            return None, "%s is both this mod's %s and the game's %s" % (what, own[0], game)
        if own or game:
            return own[0] if own else game, None
        return None, "%s is neither one of this mod's items nor one of the game's (perhaps another mod's: name that one by its " \
                     "UUID)" % what

    def character_name(self, n):
        """The game: name of one of the game's characters by its number, or the id of the mod's own character that had this
        seat; None for neither."""
        own = [self.char_ids[c["uuid"]] for c in self.parsed["characters"] or [] if c.get("seat") == n]
        if own:
            return own[0] if len(own) == 1 else None
        return next((g.ref for g in gamenames.names()["character"].values() if g.number == n), None)

    def use(self, who, item):
        got = self.users.setdefault(who, [])
        if item not in got:
            got.append(item)

    def file_in_own_folder(self, folder, names):
        """names: {file name: its path in the mod or its bytes}, put under files/<folder>/. -> the folder's path."""
        base = "files/%s/" % folder
        while any(n.startswith(base) and n[len(base):] not in names for n in list(self.files) + list(self.new_files)):
            base = base[:-1] + "-new/"
        for n, f in names.items():
            if self.files.get(base + n) is None:
                self.new_files[base + n] = self.files[f] if isinstance(f, str) else f
        return base

    # ---- the whole run
    def run(self):
        from . import modernize_chars, modernize_enemies, modernize_items, modernize_rest, modernize_scripts
        self.head()
        modernize_items.name_items(self)
        modernize_chars.name_characters(self)
        modernize_chars.gather_runs(self)
        modernize_items.convert_items(self)
        modernize_items.convert_tables(self)
        modernize_chars.convert_characters(self)
        modernize_items.convert_loot(self)
        modernize_chars.convert_behaviour(self)
        modernize_enemies.convert_enemies(self)
        modernize_items.finish_items(self)
        modernize_rest.finish(self)
        self.lines = modernize_scripts.look(self)
        self.finish()
        return self

    def head(self):
        m, p = self.raw, self.parsed
        for k in HEAD:
            if k in m and k != "format":
                self.out[k] = copy.deepcopy(m[k])
        self.out.update(uuid=p["uuid"], version=p["version"])
        self.mark("converted", ("uuid",), ("format_version",), *[(k,) for k in HEAD if k in m])
        self.converted("The mod's name, texts, version, UUID and links to other mods.")
        self.note("The version number is still %d. Raise it when you publish the format 2 mod." % p["version"])
        for k, why in DROPPED.items():
            if k in m:
                self.left_out("%s: %s." % (k, why), (k,))
        if "backup" in m and m.get("warning"):
            self.note("Read the mod's \"warning\" again: if it promises a backup of the saves, that is no longer true.")
        for k, new in (("requires", "depends"), ("conflicts", "conflicts_with")):
            if not m.get(k):
                self.mark("left", (k,)) if k in m else None
            elif m.get(new) is not None:
                self.left_out("%s: \"%s\" says it by UUID." % (k, new), (k,))
            else:
                self.decide([(k,)], "\"%s\" names other mods by their old ids (%s), and format 2 names a mod by its UUID." % (
                    k, ", ".join(map(str, m[k]))), ["Look up the UUID in that mod's hodmod.json and write \"%s\": "
                                                    "[{\"uuid\": \"<its uuid>\", \"name\": \"%s\"}]" % (new, m[k][0]),
                                                    "Or leave it out, if the mod works without it."])
        if m.get("options"):
            self.out["options"] = copy.deepcopy(m["options"])
            self.converted("The choices players can make (options).", ("options",))
        elif "options" in m:
            self.mark("left", ("options",))
        if m.get("stage_time"):   # (format 2: a switch, the limits stay in the chapters; OPENHOD_FORMAT2_STAGE_KEYS.md 2.1)
            self.out.setdefault("levels", {})["time_limit"] = True
            self.converted("The stage time limits of the chapters that need the mod (levels.time_limit).", ("stage_time",))
        elif "stage_time" in m:
            self.left_out("stage_time: it is empty.", ("stage_time",))
        for k, (what, do) in NOT_YET.items():
            if k in m:
                if m[k] in ([], {}, None):
                    self.left_out("%s: it is empty." % k, (k,))
                elif k == "groups" and self.built_in(m[k]):
                    continue
                else:
                    self.decide([(k,)], what + " can't be written in format 2.", do, cant=True)

    def built_in(self, groups):
        """Whether every code change of the mod is one OpenHoD has built in (BUILT_IN); the report says each."""
        found = []
        for n, g in enumerate(groups):
            for w in g.get("writes") or [{}]:
                t = w.get("target") or {}
                found.append((n, BUILT_IN.get((str(t.get("module")).lower(), str(t.get("guest_func")).lower()))))
        if not found or not all(why for _n, why in found):
            return False
        for n, why in dict.fromkeys(found):
            self.left_out("groups: OpenHoD has this built in: %s." % why, ("groups", n))
        return True

    # ---- the end
    def finish(self):
        self.flush_groups()
        unsaid = self.unsaid()
        self.left_out("The manifest's own notes (keys that begin with \"_\"): format 2 takes no such keys.", *[
            p for p in unsaid if isinstance(p[-1], str) and p[-1].startswith("_")])
        for p in [p for p in unsaid if p not in self.said]:
            self.decide([p], "This tool doesn't know \"%s\", so it wasn't converted." % show(p),
                        "Look it up in the mod format's description (docs/HODMOD_REFERENCE_FOR_AI.md) and write what it does in "
                        "format 2's words, or leave it out.")
        order = {k: i for i, k in enumerate(hodmod2.TOP_KEYS)}
        self.out = {k: v for k, v in sorted(self.out.items(), key=lambda kv: order[kv[0]]) if v not in ([], {}, None) or
                    k in HEAD}
        self.check()
        if self.open:
            self.out[TODO] = [{"from": show(o["paths"][0]) if o["paths"] else "", "decide": o["why"] + " " + " ".join(o["choices"]),
                               "was": shorten(o["was"])} for o in self.open]
        if self.lines:   # (a script with old numbers stops with an error in the game: the mod waits for that too)
            n = sum(len(f.places) for f in self.lines)
            self.out.setdefault(TODO, []).append({
                "from": "scripts", "was": "", "decide": "Change the %d script line%s that MODERNIZE.txt lists, or look at each and find it "
                "right as it is." % (n, "s" * (n != 1))})

    def unsaid(self):
        """The paths of the format 1 manifest nobody spoke for: the highest ones that are wholly unknown."""
        below = {}
        for p in self.said:
            for i in range(len(p)):
                below[p[:i]] = True
        out = []

        def walk(v, p):
            if p in self.said:
                return
            if p not in below:
                out.append(p)
                return
            for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
                walk(x, p + (k,))
        walk(self.raw, ())
        return out

    def check(self):
        """The new manifest as the Mod Loader reads it, without the open points. What it refuses is said, never hidden."""
        from . import behaviourmod, mod2check, modernize_items, sharedchars
        whole, stand_in = self.out, "files/head-in-the-hud.png"   # (a character that waits for its head: the rest is checked all the same)
        if self.headless:
            whole = dict(whole, characters=[dict(c, hud_icon=stand_in) if c.get("id") in self.headless else c for c in whole["characters"]])
        try:
            mod = hodmod2.parse(whole, tuple(self.files) + tuple(self.new_files) + (stand_in,) * bool(self.headless))
        except hodmod2.Mod2Error as e:
            self.decide([], "The converted manifest doesn't read yet: %s." % e, "Correct that place in hodmod.json first.", was="")
            return
        try:
            p = mod2check.shim(mod)
            if p["mod2_problem"]:
                raise ModernizeError(p["mod2_problem"])
            for c in mod.characters:
                sharedchars.check(c)
            if p["behaviour"]:
                behaviourmod.check_files(p["behaviour"], mod2check.lowered_files(mod, dict(self.files, **self.new_files)))
        except (ValueError, behaviourmod.BehaviourError) as e:
            self.decide([], "The converted mod reads, but it can't run yet: %s." % e, "Correct that place first.", was="")
        modernize_items.prove(self, mod)

    def kept_files(self):
        """{path: bytes} of the new folder: what the manifest names, and what an open point is about."""
        want = set(strings_in({k: v for k, v in self.out.items() if k != TODO})) | self.files_open
        for o in self.open:
            for p in o["paths"]:
                want |= set(strings_in(at(self.raw, p)))
        out = dict(self.new_files)
        for n, b in self.files.items():
            if n in want or any(w.endswith("/") and w.startswith("files/") and n.startswith(w) for w in want) or \
                    n.endswith(".map") and n[:-4] in want:
                out[n] = b
        return out

    def exit_code(self):
        return 1 if self.open or self.lines else 0


# ------------------------------------------------------------------ the report
def _wrap(text, first="", rest="", width=110):
    import textwrap
    return "\n".join(textwrap.wrap(text, width, initial_indent=first, subsequent_indent=rest, break_long_words=False,
                                   break_on_hyphens=False)) or first


def report(job, source, kept):
    from . import modernize_scripts
    mine = [o for o in job.open if not o["cant"]]
    cant = [o for o in job.open if o["cant"]]
    n_lines = sum(len(f.places) for f in job.lines)
    out = ["%s (%s), moved from format 1 to format 2" % (job.parsed["title"], os.path.basename(source)), ""]
    if job.exit_code() == 0:
        out.append("Everything is converted. Next: hodtools pack <this folder>, then try it in the game.")
    else:
        left = [t for n, t in ((len(mine), "%d point%s for you to decide" % (len(mine), "s" * (len(mine) != 1))),
                               (len(cant), "%d thing%s format 2 can't say yet" % (len(cant), "s" * (len(cant) != 1))),
                               (n_lines, "%d script line%s to change" % (n_lines, "s" * (n_lines != 1)))) if n]
        out.append(_wrap("Not finished: %s." % ", ".join(left)))
        out.append(_wrap("Each open point is also in \"_todo\" in hodmod.json, with what format 1 said there%s. Delete an entry once "
                         "you have dealt with it, and \"_todo\" itself when it is empty: the Mod Loader takes the mod only then." % (
                             " (the script lines are one entry together)" if job.lines else "")))
        out.append("When you are done: hodtools pack <this folder>, then hodtools check <the .hodmod>.")
    if job.game is None:
        out += ["", _wrap("The game's files were not found on this PC, so nothing could be compared with the game's own item tables and "
                          "stages. Run this again where the game is installed (or with --game <OpenHoD.exe>): some points below may "
                          "then answer themselves.")]

    def part(title, rows):
        if rows:
            out.extend(["", title, "-" * len(title)] + rows)
    part("Converted", [_wrap(t, "- ", "  ") for t in job.done])

    def points(lst, start):
        rows = []
        for k, o in enumerate(lst, start):
            where = ", ".join(show(p) for p in o["paths"][:4]) + (" and %d more place%s" % (
                len(o["paths"]) - 4, "s" * (len(o["paths"]) > 5)) if len(o["paths"]) > 4 else "")
            rows += [_wrap(where or "hodmod.json", "%d. " % k, "   "), _wrap(o["why"], "   ", "   ")]
            rows += [_wrap(c, "   * ", "     ") for c in o["choices"]]
            rows.append("")
        return rows[:-1]
    part("You decide", points(mine, 1))
    part("Can't be written in format 2 yet", points(cant, len(mine) + 1))
    part("Script lines to change", modernize_scripts.rows(job, _wrap))
    part("Read this too", [_wrap(t, "- ", "  ") for t in job.notes])
    part("Left out, not needed in format 2", [_wrap(t, "- ", "  ") for t in job.left])
    moved = set(job.new_files.values())
    gone = sorted(n for n, b in job.files.items() if n not in kept and b not in moved)
    part("Files of the old mod that nothing here uses (not copied)", ["- " + n for n in gone])
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------ reading and writing
def _zip(manifest, files):
    from . import modpack
    return modpack.make_zip(manifest, files)


def load(path):
    """(manifest, {path: bytes}) of a .hodmod or a mod folder."""
    from . import modpack
    if not os.path.exists(path):
        raise ModernizeError("there is no %s" % path)
    try:
        if os.path.isdir(path):
            return modpack.collect(path)
        if os.path.getsize(path) > hodmod.MAX_ZIP:   # (the Mod Loader's own limits, before anything is unpacked)
            raise ModernizeError("%s is over %d MB: no .hodmod is that big" % (path, hodmod.MAX_ZIP >> 20))
        with open(path, "rb") as f:
            z = ziputil.SafeZip(io.BytesIO(f.read()))
        if len(z.infolist()) > hodmod.MAX_ENTRIES or sum(i.file_size for i in z.infolist()) > hodmod.MAX_UNPACKED:
            raise ModernizeError("%s holds over %d files or %d MB: the Mod Loader takes no such mod" % (
                path, hodmod.MAX_ENTRIES, hodmod.MAX_UNPACKED >> 20))
        names = [i.filename for i in z.infolist() if not i.is_dir()]
        if "hodmod.json" not in names:
            raise ModernizeError("%s has no hodmod.json: it is no .hodmod" % path)
        return json.loads(z.read("hodmod.json").decode("utf-8")), {n: z.read(n) for n in names if n.startswith("files/")}
    except ModernizeError:
        raise
    except (OSError, ValueError, RuntimeError, NotImplementedError, zlib.error, zipfile.BadZipFile) as e:
        raise ModernizeError("%s can't be read: %s" % (path, e)) from None


def check_names(files):
    """Refuse file names that can't be written as they are: out of the new folder, on another drive, or two in one place."""
    try:
        for n in files:
            if "\\" in n or any(p in ("", ".", "..") for p in n.split("/")):
                raise ModernizeError("the mod has a file with a name that can't be used: %s" % n[:80])
            hodmod2._safe_name(n, n[:80])
        hodmod2._same_names(files)
    except hodmod2.Mod2Error as e:
        raise ModernizeError("the mod has a file that can't be written: %s" % e) from None


def convert(manifest, files, game=None):
    """The finished Job of a format 1 mod. Raises ModernizeError for one that can't be converted."""
    if not isinstance(manifest, dict) or manifest.get("format") != "hodmod":
        raise ModernizeError("this is no .hodmod manifest")
    if manifest.get("format_version") == 2:
        raise ModernizeError("this mod is format 2 already: there is nothing to convert")
    check_names(files)
    added = None
    if manifest.get("uuid") is None and isinstance(manifest.get("id"), str):
        # (made before mods had UUIDs: the ones the old rules gave it, so its saves still find it)
        try:
            added = identity.migrate_hodmod(manifest["id"], manifest.get("author") or "")
            manifest = dict(manifest, uuid=added)
            if isinstance(manifest.get("item_slots"), list):
                manifest["item_slots"] = [dict({"uuid": identity.migrate_item(added, i["kind"], i["id"])}, **i)
                                          for i in manifest["item_slots"]]
            if isinstance(manifest.get("packages"), list):
                manifest["packages"] = [dict({"uuid": identity.migrate_package(added, s["id"])}, **s) for s in manifest["packages"]]
        except (identity.IdentityError, KeyError, TypeError) as e:
            raise ModernizeError("the mod has no uuid, and none can be worked out from it: %s" % e) from None
    try:
        job = Job(manifest, files, game)
    except hodmod.PatchError as e:
        raise ModernizeError("the Mod Loader can't read this mod as it is, so it can't be converted: %s. Correct that first." % e) from None
    if added:
        job.note("The mod had no UUID. It now has the one the older tools worked out from its id and author (%s), so saves made "
                 "with it still find its items." % added)
    return job.run()


def check_place(source, out):
    """Refuses a folder that must not be written."""
    src, dst = (os.path.normcase(os.path.realpath(x)) for x in (source, out))
    if os.path.isdir(source):
        if src == dst or dst.startswith(src + os.sep):
            raise ModernizeError("the new folder can't be the mod itself or lie inside it: choose another with -o")
        if src.startswith(dst.rstrip(os.sep) + os.sep):
            raise ModernizeError("the new folder can't be one that holds the mod: choose another with -o")
    if os.path.lexists(out) and not (os.path.isdir(out) and not os.listdir(out)):
        raise ModernizeError("%s exists already: choose another folder with -o, or move it away first" % out)


def write(job, source, out):
    """Writes the new mod folder whole or not at all."""
    kept = job.kept_files()
    check_names(kept)
    text = report(job, source, kept)
    out = os.path.abspath(out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix=".modernize-", dir=os.path.dirname(out))
    try:
        for n, b in [("hodmod.json", (json.dumps(job.out, indent=1, ensure_ascii=False) + "\n").encode("utf-8")),
                     (REPORT, text.encode("utf-8"))] + sorted(kept.items()):
            p = os.path.join(tmp, *n.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b)
        if os.path.isdir(out):   # (empty: check_place)
            os.rmdir(out)
        os.rename(tmp, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools modernize", description="Writes a format 1 mod again as format 2, into a new folder, "
                                 "and says what you have to decide or change yourself. The mod itself is never changed.")
    ap.add_argument("mod", help="a .hodmod file or a mod folder (hodmod.json + files/)")
    ap.add_argument("-o", "--out", help="the new folder (default: <mod>-format2 in the current folder)")
    ap.add_argument("--game", help="the game's exe (default: the Mod Loader's)")
    ap.add_argument("--no-game", action="store_true", help="don't look at the game's files")
    a = ap.parse_args(argv)
    name = os.path.basename(os.path.abspath(a.mod))
    name = name[:-len(hodmod.EXT)] if name.lower().endswith(hodmod.EXT) else name
    out = a.out or os.path.join(os.getcwd(), name + "-format2")
    try:
        manifest, files = load(a.mod)
        check_place(a.mod, out)
        job = convert(manifest, files, None if a.no_game else find_game(exe=a.game))
        text = write(job, a.mod, out)
    except (ModernizeError, OSError) as e:
        print("modernize: %s" % e, file=sys.stderr)
        return 2
    sys.stdout.write(text.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"))
    print("\nWritten: %s" % os.path.abspath(out))
    return job.exit_code()


if __name__ == "__main__":
    sys.exit(main())
