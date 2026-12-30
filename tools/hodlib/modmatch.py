"""Which game mods must be the same on every PC of an online room, and a fingerprint of what must (user, 2026-12-23: "If the
mods are not characters, then it should restrict. People could be malicious and harass with data mods.").

What a mod's parts do decides, never its own "online" word. A part is free only when it can be shown to be:
  - a character of the mod, and what only that character uses: its items, their shots and its scripts, whatever damage they do;
  - what changes one of the game's own characters itself (user, 2026-12-24): its entry, its scripts, moves and slots. New items
    given to a game character aren't that: they must match;
  - what enemies drop, what chests hold and what the shop sells (user, 2026-12-24): each PC rolls and sells for its own player
    only (F7_ONLINE.md 5.1). An item of a mod in there is looked at itself;
  - pictures, sounds, music, texts and menus. A sprite file (.opd) also holds hit boxes and timing: it is free when those are
    the game's own.
Every other part, also one this module doesn't know, must match. A mod made of free parts only is never compared. Levels are
not looked at here: the stage fingerprints (stagefp.py) compare a level when it is played.

rules(manifest, files, ...) looks at one mod as its .hodmod has it (hodmod.json and its files): no number of this PC, no
path and no file a start makes goes into the fingerprint, so two PCs with the same mod and settings have the same one.

The fork reads kinds\\mod_match.txt at the start of an online session (src/online/mesh/modmatch.h); the host compares it with
a joining player's and refuses a difference by name. The file (UTF-8, LF):
  modmatch 1
  <mod UUID> <16 hex digits>TAB<title>TAB<version>TAB<options>      one line for each mod that must match, sorted by UUID
The fork reads the first two and shows the title. The rest goes to the other player's Mod Loader as it is, which can set the same
mods and options (options: a JSON object, "" for none or too many).
"""
import hashlib
import json
import re
import struct

from . import charseats, gamenames, identity, itemslots, luaast, wasmcheck

FORK_FILE = "mod_match.txt"
# What a script can do to the stage itself, for everybody. The engine lets a character's script hear the game's own events too, so one
# that names any of these, or reaches the calls by a name put together at run time, isn't only its character's. (A changed client
# needs no script: this is for mods, not a lock.)
WORLD_CALLS = frozenset(("spawn_enemy", "clear_stage", "end_survival", "skeletons_go_on", "next_chapter", "copy_blocks", "clear_blocks", "restore_blocks", "solid_box", "solid_box_shape"))   # (the last: WASM's)
SPRITE_SLOTS = range(0x54, 0x94, 4)   # (a weapon row's sprite of each character id)
# The game's own characters' bits in an item row's character mask (ids 1-11 and Axe Armor's 16).
GAME_CHARACTERS = sum(1 << (n - 1) for n in tuple(range(1, 12)) + (16,))
HEADER = "modmatch 1"
MAX_OPTIONS, MAX_TEXT = 400, 256 * 1024   # (bytes of one mod's options; of the whole file: src/online/mesh/modmatch.h kMaxText)
MAX_TITLE = 60   # (bytes: src/online/game/label.h kMaxLabel)

# What a mod says about itself, and what only its own page or this PC's Start uses.
ABOUT = frozenset("""format format_version id uuid version title summary author warning made_with published online builds needs
    needs_features depends conflicts_with load_after load_before requires conflicts touches backup loader charparts options
    resources text_keys sounds looks art""".split())
# (looks: made only when hit boxes, timing and moves are the character's own, looks._same_play. art: recipes; one that a part
# uses is looked at with that part. options: a part that reads them has the chosen values.)
SHOWN = {"item": ("name", "description", "icon", "menu_category", "shop"), "enemy": ("name", "description", "portrait", "voice"),
         "slot": ("text", "icon", "icon_art", "tested_index", "shop")}   # (shop: only its own player buys there)
# What only the own player gets (format 1 steps; format 2 "loot").
LOOT_RECIPES = frozenset(("chest-items", "enemy-drops"))
LOOT_KEYS = frozenset(("chests", "drops"))
# The files a mod may replace or add that change what is seen or heard only.
SEEN = (".dds", ".csr", ".col", ".txrc", ".xsb", ".xwb", ".xma", ".wmv", ".fnt", ".png")
SEEN_RECIPES = frozenset(("text-add", "font-glyphs", "debug-font-art", "card-icon-art", "item-icon-art", "sotn-card-icon", "rom-icon",
                          "opd-append"))   # (opd-append adds frames and animations and leaves the file's own: what uses them is
#                                           looked at itself)
# A behaviour block's keys that change nothing alone, or the menus only.
BLOCK_FREE = frozenset(("api", "families", "reload", "assets", "store_from", "menu_icons", "menu_labels"))
WITH_SCRIPTS = ("data", "bins", "rows", "motions", "pure", "spawn", "items")   # (what the block's scripts have)
# Mods that come with the tools whose scripts and parts were read and change the own screen or sound only, or stop online
# (practice-mode's script does nothing in an online game). Only as the tools' own file.
OWN_SCREEN_IDS = frozenset(("hitbox-overlay", "pad-message-box", "practice-mode", "sound-heap", "voice-language"))
# The same for scripts that change one character of the game and nothing else (format 1 has no way to say which one).
OWN_CHARACTER_IDS = frozenset(("charlotte-jump-kick", "charlotte-triple-jump", "yoko-dive-kick"))

ITEMS, ENEMIES, SHOTS, SCRIPTS, FILES, SPRITES, LEVELS, OTHER = (
    "items or weapons", "enemies", "enemy shots", "scripts",
    "game files", "sprites with other hit boxes or timing", "level parts", "other changes")


class _Mod:
    def __init__(self, m, files, chosen, same_play, states, named, has_file=None):
        self.m, self.files = m, files
        self.chosen = {str(k): v for k, v in (chosen or {}).items() if k != "behaviour-debug"}   # (the loader's own switch)
        self.same_play, self.states, self.named = same_play, states or {}, named
        self.parts = []   # [(what, canonical data)]
        self.has_file = has_file
        self.new_sprites = []   # (sprite files the game doesn't have: they count only when another part does)
        self.art = {a.get("id"): a for a in _dicts(m.get("art"))}
        self.inside = []   # (the art recipes data() is in)

    def data(self, v):
        """A value of the manifest with each file it names as its content, so that a renamed file is the same."""
        if isinstance(v, dict):
            a = v.get("art")
            if isinstance(a, str) and a in self.art and a not in self.inside:   # ({"art": id}, with "file" when it makes several)
                self.inside.append(a)
                made = self.data({k: x for k, x in self.art[a].items() if k != "id"})
                self.inside.pop()
                return dict({str(k): self.data(x) for k, x in v.items() if k != "art"}, art=made)
            return {str(k): self.data(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)):
            return [self.data(x) for x in v]
        if isinstance(v, str) and v.startswith("files/"):
            if v in self.files:
                return ["file", _sha(self.files[v])]
            f = v.rstrip("/") + "/"   # (a folder may be written without its slash)
            return ["folder"] + sorted([n[len(f):].lower(), _sha(b)] for n, b in self.files.items() if n.startswith(f))
        return v

    def add(self, what, v):
        self.parts.append((what, self.data(v)))

    def is_on(self, cond):
        """An "enabled_if" with the chosen options -> False (off), or the conditions a PC's own files decide."""
        left = []
        for c in [x.strip() for x in cond.split(",")] if isinstance(cond, str) else \
                ["%s=%s" % kv for kv in cond.items()] if isinstance(cond, dict) else [str(x) for x in cond or []]:
            k, _, want = c.partition("=")
            if k in self.chosen:
                if str(self.chosen[k]) != want:
                    return False
            elif k in self.states:
                if self.states[k] != want:
                    return False
                left.append(c)
            elif c:
                left.append(c)
        return left

    def scripts(self, vs, *more):
        """Scripts that must match, with all they can read."""
        self.add(SCRIPTS, {"scripts": vs, "options": self.chosen, "more": list(more)})

    def world(self, scripts):
        """Those of a character's scripts that can change the stage for everybody (WORLD_CALLS)."""
        return [s for s in scripts if lua_world(self.files.get(s.get("lua")) or b"") or
                s.get("wasm") and wasm_world(self.files.get(s["wasm"]) or b"")]

    def mine(self, v, as_):
        return isinstance(v, dict) and v.get("as") == as_ and _id(v.get("character")) in {_id(c.get("uuid")) for c in _dicts(self.m.get("characters"))}

    def lets_use(self, target, p):
        """Whether a "table-bits" step only lets a character use items: it sets a bit of the rows' character mask, a mod character's
        own, or in the base game's tables a game character's too (as "equips" with the game's items does in format 2)."""
        k = itemslots.BY_MAGIC.get(p.get("magic")) if isinstance(p, dict) else None
        if k is None or k.mask is None or p.get("offset") != k.mask or p.get("type") != "u32" or p.get("size") != k.size:
            return False
        c = p.get("copy")   # (the character's own sprite slot in a weapon row, from another's: nothing else may be written)
        if c is not None and not (isinstance(c, dict) and k.magic == "WEPN" and c.get("base") == SPRITE_SLOTS[0] and c.get("from") in SPRITE_SLOTS and
                                  self.mine(c.get("index"), "index")):
            return False
        bits = p.get("set")
        if isinstance(bits, dict):
            return self.mine(bits, "bit")
        return isinstance(bits, int) and (not bits & GAME_CHARACTERS or target.startswith("data/player/"))

    def own_rows(self, p, modes=("append",)):
        """Whether a "table-row" step only adds rows that a mod character alone may use: each row's mask is that one bit."""
        k = itemslots.BY_MAGIC.get(p.get("magic")) if isinstance(p, dict) else None
        if k is None or k.mask is None or p.get("mode") not in modes or p.get("size") != k.size:
            return False
        if not isinstance(p.get("first"), int) or p["first"] < k.official:   # (over one of the game's own items)
            return False
        rows = p.get("rows") if p.get("rows") else [p]
        return isinstance(rows, list) and all(isinstance(r, dict) and self._only_mine(r, k) for r in rows)

    def _only_mine(self, row, k):
        try:
            at = [x for x in row.get("set") or [] if k.mask - 4 < x[0] < k.mask + 4]
            if any(k.mask <= o < k.mask + 4 for o in row.get("text_ids") or []):   # (written after "set")
                return False
            return len(at) == 1 and list(at[0][:2]) == [k.mask, "u32"] and self.mine(at[0][2], "bit")
        except (TypeError, IndexError, KeyError):
            return False

    def sells(self, p):
        """Whether a "table-bits" step only changes the lobby shop's prices (a row's shop class is out of such a step's reach)."""
        k = itemslots.BY_MAGIC.get(p.get("magic")) if isinstance(p, dict) else None
        if k is None or k.name not in itemslots.SHOP or p.get("size") != k.size or p.get("copy") is not None:
            return False
        return [p.get("offset"), p.get("type")] == [itemslots.SHOP[k.name][1], "u32"]

    def package(self, p):
        """The files of a character's own package that aren't only its character's: the game reads a package's files in every stage, and
        its copy of a file may stand in for the game's own."""
        pre, num = "files/packages/%s/" % p.get("id"), p.get("built_package")
        made, added = (p.get(k) if isinstance(p.get(k), dict) else {} for k in ("make", "add"))
        for rel, how in [(n[len(pre):], None) for n in sorted(self.files) if n.startswith(pre)] + sorted(made.items()) + sorted(added.items()):
            if not self._package_file(rel.lower(), self.files.get(pre + rel) if how is None else None, how if isinstance(how, dict) else {}, num):
                self.add(ITEMS if rel.lower().startswith("data/item/") else FILES, {
                    "package": re.sub(r"(?<=\D)%02d(?=\D)" % num if isinstance(num, int) else "$^", "NN", rel.lower()), "file": pre + rel if how is None else None, "how": how})

    def _package_file(self, rel, data, recipe, num):
        if rel.endswith(SEEN) or rel.startswith("000info/") or re.fullmatch(r"data/player/[^/]+\.def", rel):
            return True
        g = re.fullmatch(r"data/item/([a-z0-9]+)_dlc(\d\d)\.dat", rel)
        if g:
            if int(g.group(2)) != num:
                return False
            if data is not None:
                return adds_only(g.group(1), data) and not rows_for_all(g.group(1), data)
            params = recipe.get("params") if isinstance(recipe.get("params"), dict) else {}
            if recipe.get("kind") != "table-row":
                return False
            if isinstance(params.get("from"), dict) and "host" in params["from"]:   # (the weapon rows of the character it is made on, for a mod character's seat)
                return not set(params) - {"from", "seat", "first", "sprites", "utility"} and params.get("seat") in charseats.SEATS and \
                    isinstance(params.get("first"), int) and params["first"] >= itemslots.KINDS["weapon"].official
            k = itemslots.BY_SET.get(g.group(1))
            return k is not None and params.get("magic") == k.magic and self.own_rows(params, (None, "new"))
        if self.has_file is None or not rel.startswith(("data/opd/", "data/menu/", "data/sound/", "data/text/")):
            return False
        if rel.endswith(".opd"):
            return not self.has_file(rel) or data is not None and bool(self.same_play) and self.same_play(rel, data)
        if rel.endswith("/"):   # (a folder of what a recipe makes: no sprite file it names may be one of the game's)
            return bool(recipe.get("kind")) and not any(self.has_file(rel + n) for n in _opds(recipe.get("params")))
        return False

    def overlays(self, vs):
        for o in _dicts(vs):
            on = self.is_on(o.get("enabled_if"))
            if on is False:
                continue
            target, build = str(o.get("target") or "").lower(), o.get("build") if isinstance(o.get("build"), dict) else None
            kind = build.get("kind") if build else None
            if kind in SEEN_RECIPES or target.endswith(SEEN):
                continue
            if kind in ("def-field", "def-clone"):   # (a character's own values)
                continue
            if kind in LOOT_RECIPES and not o.get("file"):
                continue
            if kind == "table-bits" and (self.lets_use(target, build.get("params")) or self.sells(build.get("params"))):
                continue
            if kind == "table-row" and self.own_rows(build.get("params")):
                continue
            if target.endswith(".opd"):
                if o.get("file") in self.files and not o.get("new") and self.same_play and \
                        self.same_play(o["target"], self.files[o["file"]]):
                    continue
                what = SPRITES
            else:
                what = ITEMS if kind in ("table-row", "table-bits") else FILES
            part = {"target": target, "file": o.get("file"), "build": build, "if": on,
                    "sha256": None if o.get("file") else o.get("sha256")}
            if what == SPRITES and o.get("new") is True and self.has_file and not self.has_file(target):
                self.new_sprites.append(part)   # (nothing of the game's reads it: the mod's own items, shots, enemies and scripts do)
                continue
            self.add(what, part)


def lua_world(data):
    """Whether a Lua script can reach a call of WORLD_CALLS: it names one of them, or uses the table of calls (the global hod) in any way
    but these: hod.<name>, rawget(hod, "<name>") (how a script asks for a call an older engine lacks), and only asking whether it is
    there (before "and", after "not", an "if" of its own, compared with nil). Read by the tools' own Lua parser; what it can't read counts."""
    def named(n, *names):
        return n.kind == "Name" and n.var.is_global and n.var.name in names
    try:
        with luaast.budget():
            nodes = list(luaast.walk(luaast.parse(data.decode("latin-1"))))
            fine = set()
            for n in nodes:
                if named(n, "_G", "_ENV", "getfenv") or n.kind == "Assign" and any(named(t, "rawget") for t in n.targets):
                    return True   # (the table reached another way; a rawget of the script's own could hand it out)
                got = None   # (the hod of a call's name, and the name)
                if n.kind == "Index" and n.key.kind == "Str":
                    got = n.obj, n.key.value
                elif n.kind == "Call" and named(n.fn, "rawget") and len(n.args) == 2 and n.args[1].kind == "Str":
                    got = n.args[0], n.args[1].value
                if got and named(got[0], "hod"):
                    if got[1] in WORLD_CALLS:
                        return True
                    fine.add(id(got[0]))
                elif n.kind == "Bin" and (n.op == "and" or n.op in ("==", "~=") and n.b.kind == "Nil") or n.kind == "Un" and n.op == "not":
                    fine.add(id(n.a))
                elif n.kind == "If":
                    fine.update(id(c) for c, _body in n.arms if c is not None)
            return any(named(n, "hod") and id(n) not in fine for n in nodes)
    except (luaast.LuaError, RecursionError):
        return True


def wasm_world(data):
    """The same of a WASM script: whether it imports one of them (it can call nothing it doesn't import)."""
    def num(i):
        v = s = 0
        while True:
            c = data[i]
            v |= (c & 127) << s
            i, s = i + 1, s + 7
            if c < 128:
                return v, i
            if s > 63:
                raise ValueError("a number")

    def name(i):
        n, i = num(i)
        if i + n > len(data):
            raise ValueError("a name")
        return data[i:i + n], i + n
    try:
        if data[:8] != b"\0asm\1\0\0\0":
            return True
        i, seen = 8, False
        while i < len(data):
            sec = data[i]
            size, i = num(i + 1)
            end = i + size
            if end > len(data):
                return True
            if sec == 2:
                if seen:
                    return True
                seen = True
                count, at = num(i)
                for _ in range(count):
                    _module, at = name(at)
                    field, at = name(at)
                    call = field.decode("latin-1")   # (one the tools don't know counts; the engine gives functions only)
                    if call in WORLD_CALLS or call not in wasmcheck.HOD_IMPORTS and call not in wasmcheck.OPENHOD_IMPORTS or data[at] != 0:
                        return True
                    at = num(at + 1)[1]
                if at != end:
                    return True
            i = end
        return False
    except (IndexError, ValueError):
        return True


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _opds(v):
    """The names of sprite files in a recipe's params, without their folders."""
    if isinstance(v, str):
        return [v.lower().rsplit("/", 1)[-1]] if v.lower().endswith(".opd") else []
    return [n for x in (v.values() if isinstance(v, dict) else v if isinstance(v, (list, tuple)) else ()) for n in _opds(x)]


def _dicts(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, (list, tuple)) else []


def _id(v):
    """A name to compare: a UUID in its one spelling (braces, spaces and capitals are allowed in a manifest), else in lower case."""
    return identity.parse(v) if isinstance(v, str) and identity.is_uuid(v) else str(v).lower()


def _refs(v):
    """The names in a value: strings, and the "uuid" of a {"uuid", "name"}."""
    if isinstance(v, str):
        return {_id(v)}
    if isinstance(v, dict):
        if isinstance(v.get("uuid"), str):
            return {_id(v["uuid"])}
        return set().union(*[_refs(x) for x in v.values()]) if v else set()
    if isinstance(v, (list, tuple)):
        return set().union(*[_refs(x) for x in v]) if v else set()
    return set()


def _own(c):
    return not str(c.get("id") or "").startswith("game:")


def _items_of(c):
    """The items a character's entry names."""
    eq = c.get("equips") if isinstance(c.get("equips"), dict) else {}
    gr = c.get("growth") if isinstance(c.get("growth"), dict) else {}
    kinds = {"kind:%s" % k for k in eq.get("kinds") or [] if isinstance(k, str)}   # (every item of the kind, a mod's too)
    return _refs(c.get("start")) | _refs(c.get("skill_list")) | _refs(gr.get("items")) | _refs(eq.get("items")) | kinds


def names_items(manifest):
    """The UUIDs of items, not the game's, that a format 2 mod gives to the game's own characters: another mod's item among them is no longer only its
    character's. (A game character that may use every item of a kind changes no other mod.)"""
    if not isinstance(manifest, dict) or manifest.get("format_version") != 2:
        return set()
    out = set().union(*[_items_of(c) for c in _dicts(manifest.get("characters")) if not _own(c)] or [set()])
    return {x for x in out if identity.is_uuid(x) and gamenames.by_uuid(x) is None}


def _format2(mod):
    m = mod.m
    chars = _dicts(m.get("characters"))
    own, changed = [c for c in chars if _own(c)], [c for c in chars if not _own(c)]
    mine = set().union(*[_items_of(c) for c in own] or [set()])
    others = set().union(*[_items_of(c) for c in changed] or [set()]) | mod.named
    free, free_shots, busy_shots = set(), set(), set()
    for it in _dicts(m.get("items")):
        names = {_id(it.get("id")), _id(it.get("uuid")), "kind:%s" % it.get("kind")}
        shot = {str(it["shot"])} if it.get("shot") else set()
        if names & mine and not names & others and it.get("kind") != "consumable":   # (a consumable has no user of its own)
            free |= {n for n in names if not n.startswith("kind:")}
            free_shots |= shot
            continue
        busy_shots |= shot
        mod.add(ITEMS, {k: v for k, v in it.items() if k not in SHOWN["item"]})
    for e in _dicts(m.get("enemies")):
        busy_shots |= {str(s) for s in e.get("shots") or []}
        mod.add(ENEMIES, {k: v for k, v in e.items() if k not in SHOWN["enemy"]})
    if m.get("enemies"):   # (any script of the mod may drive them)
        mod.add(ENEMIES, {"scripts": m.get("scripts"), "data": m.get("data"), "bins": m.get("bins"), "options": mod.chosen,
                          **({"sprites": m["sprites"]} if m.get("sprites") else {})})
    for s in _dicts(m.get("shots")):
        if str(s.get("id")) not in free_shots or str(s.get("id")) in busy_shots:
            mod.add(SHOTS, s)
    given = sorted(x for x in names_items(m) if x not in {_id(it.get("uuid")) for it in _dicts(m.get("items"))})
    if given:   # (another mod's items for a game character)
        mod.add(ITEMS, {"given": [[c.get("id"), sorted(_items_of(c) & set(given))] for c in changed if _items_of(c) & set(given)]})
    loot = m.get("loot") if isinstance(m.get("loot"), dict) else {}
    for k in sorted(set(loot) - LOOT_KEYS):
        mod.add(OTHER, ["loot", k, loot[k]])
    bound = {str(s) for c in chars for s in c.get("scripts") or []}
    every = _dicts(m.get("scripts"))
    loose = [s for s in every if str(s.get("id")) not in bound]
    loose += mod.world([s for s in every if s not in loose])
    if loose:
        mod.scripts(loose, m.get("data"), m.get("bins"), m.get("shots"), *([m["sprites"]] if m.get("sprites") else []))
    lv = m.get("levels") if isinstance(m.get("levels"), dict) else {}
    lv = {k: ([{a: b for a, b in x.items() if a not in ("name", "prompt_text")} for x in _dicts(v)] if isinstance(v, list) else v)
          for k, v in lv.items() if v and k != "music_zones"}
    if lv:
        mod.add(LEVELS, lv)
    mod.overlays(m.get("overlays"))
    # (sprites: only the scripts have them, so they count with those that must match)
    known = {"items", "characters", "enemies", "shots", "loot", "scripts", "data", "bins", "levels", "overlays", "sprites"}
    return known


def _format1(mod):
    m = mod.m
    own = {_id(c.get("uuid")): c for c in _dicts(m.get("characters"))}

    def closed(it):
        """Whether the row lets none of the game's characters use the item: its mask is made 0 (the loader adds the bits of
        the characters it names); a copied row keeps the other item's."""
        k = itemslots.KINDS.get(it.get("kind"))
        if k is None or k.mask is None:
            return False
        try:
            at = [list(x) for x in it.get("set") or [] if k.mask - 4 < int(x[0]) < k.mask + 4]
            fills = any(int(f[0]) < k.mask + 4 and int(f[0]) + int(f[1]) > k.mask for f in it.get("fill") or [])
        except (TypeError, ValueError, IndexError, KeyError):
            return False
        return not fills and (at == [[k.mask, "u32", 0]] or bool(it.get("blank")) and not at)

    def only_own(refs):
        refs = _dicts(refs)
        return bool(refs) and all(_id(r.get("character")) in own for r in refs)
    slots = _dicts(m.get("item_slots"))
    free = [it for it in slots if only_own(it.get("characters")) and closed(it) and not {_id(it.get("uuid"))} & mod.named]
    mod.overlays(m.get("overlays"))
    for it in slots:
        if not any(it is x for x in free):
            mod.add(ITEMS, {k: v for k, v in it.items() if k not in SHOWN["slot"]})
    theirs = {c.get("package") for c in own.values()}
    for p in _dicts(m.get("packages")):
        if p.get("id") in theirs:
            mod.package(p)
        else:
            mod.add(FILES, p)
    b = m.get("behaviour") if isinstance(m.get("behaviour"), dict) else {}
    chars = b.get("characters") if isinstance(b.get("characters"), dict) else {}
    # (a format 1 script hears everyone: it is the character's when the mod has one and its scripts name no other)
    bound = bool(own) and bool(chars) and only_own(list(chars.values())) and not any(b.get(k) for k in ("enemies", "shots", "motions"))
    if b.get("scripts") and (not bound or mod.world(_dicts(b["scripts"]))):
        mod.scripts(b["scripts"], {k: b.get(k) for k in ("characters",) + WITH_SCRIPTS if b.get(k)})
    for k, what in (("enemies", ENEMIES), ("shots", SHOTS), ("collision_shapes", LEVELS), ("gimmick_tags", LEVELS)):
        if b.get(k):
            mod.add(what, b[k])
    for k in sorted(set(b) - BLOCK_FREE - {"scripts", "characters", "enemies", "shots", "collision_shapes", "gimmick_tags"} - set(WITH_SCRIPTS)):
        mod.add(OTHER, [k, b[k]])
    for f in _dicts(m.get("features")):
        if f.get("id") not in ("pad-message-box", "card-icon", "behaviour", "menu-icons"):
            mod.add(OTHER, f)
    for g in _dicts(m.get("groups")):
        if mod.is_on(g.get("enabled_if")) is not False:
            mod.add(OTHER, g)
    if m.get("enemy_kit"):
        mod.add(ENEMIES, m["enemy_kit"])
    for k in ("stage_time", "survival_arena"):
        if m.get(k):
            mod.add(LEVELS, [k, m[k]])
    return {"overlays", "item_slots", "packages", "behaviour", "features", "groups", "enemy_kit", "stage_time", "survival_arena",
            "characters", "character_layout", "items"}


def rules(manifest, files, chosen=None, builtin=False, same_play=None, states=None, named=(), has_file=None):
    """{"must": bool, "why": [what], "fp": 16 hex digits or None, "characters": bool} of one mod.
    manifest: its hodmod.json; files: {path in the .hodmod: bytes}; chosen: {option: value}, the defaults too; builtin: it is the
    tools' own file; same_play(target, bytes): whether a sprite file plays like the game's own; states: {"dlc.NN": "installed",
    "res.<id>": "ready", ...}, what conditions of this PC are; named: names_items() of every mod that is on; has_file(target):
    whether the game's own data has a file of that name (a sprite file for a DLC can stand in for it, so it isn't new then)."""
    if builtin and manifest.get("id") in OWN_SCREEN_IDS:
        return {"must": False, "why": [], "fp": None, "characters": False}
    if builtin and manifest.get("id") in OWN_CHARACTER_IDS:
        return {"must": False, "why": [], "fp": None, "characters": True}
    mod = _Mod(manifest, files, chosen, same_play, states, {_id(x) for x in named}, has_file)
    known = _format2(mod) if manifest.get("format_version") == 2 else _format1(mod)
    for k in sorted(set(manifest) - ABOUT - known):
        if manifest[k] and not k.startswith("_"):   # (a note of the author's: nothing reads it)
            mod.add(OTHER, [k, manifest[k]])
    if mod.parts:
        for part in mod.new_sprites:
            mod.add(SPRITES, part)
    why = []
    for w, _v in mod.parts:
        if w not in why:
            why.append(w)
    fp = None
    if mod.parts:
        text = json.dumps(sorted([w, json.dumps(v, sort_keys=True, separators=(",", ":"))] for w, v in mod.parts), separators=(",", ":"))
        fp = hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        fp = fp if int(fp, 16) else "0000000000000001"
    return {"must": bool(mod.parts), "why": why, "fp": fp, "characters": bool(_dicts(manifest.get("characters")) or manifest.get("character_layout"))}


def adds_only(set_name, data):
    """Whether an item table of an installed pack only adds items: no row of it has an index of the game's own items."""
    k = itemslots.BY_SET.get(set_name.lower())
    if k is None or len(data) < 16 or data[:4] != k.magic.encode():
        return False
    count, first = struct.unpack_from(">II", data, 8)
    return 16 + count * k.size <= len(data) and first >= k.official


def rows_for_all(set_name, data):
    """Whether an item table of an installed pack (data/item/<set>_dlcNN.dat) has a row that one of the game's characters may use, or
    can't be read: False means that its items are only for characters of mods."""
    k = itemslots.BY_SET.get(set_name.lower())
    if k is None or k.mask is None or len(data) < 16 or data[:4] != k.magic.encode():
        return True
    count = struct.unpack_from(">I", data, 8)[0]
    if 16 + count * k.size > len(data):
        return True
    return any(struct.unpack_from(">I", data, 16 + i * k.size + k.mask)[0] & GAME_CHARACTERS for i in range(count))


def title(v):
    """A name on one line for the file, cut before a letter."""
    s = " ".join("".join(c if c.isprintable() else " " for c in str(v or "")).split())
    while len(s.encode("utf-8", "replace")) > MAX_TITLE:
        s = s[:-1]
    return s.strip().encode("utf-8", "replace").decode("utf-8")


def fork_text(rows):
    """kinds\\mod_match.txt's text for [{"uuid", "fp", "title", "version", "options"}]; "" when no mod must match (no file). The
    options go when the whole would be too long: they only help the other player's Mod Loader."""
    text = _text(rows, True)
    return text if len(text.encode("utf-8")) <= MAX_TEXT else _text(rows, False)


def _text(rows, with_options):
    out = {}
    for r in rows:
        opts = json.dumps({str(k): v for k, v in (r.get("options") or {}).items() if k != "behaviour-debug"}, sort_keys=True,
                          separators=(",", ":")) if with_options and r.get("options") else ""
        out[str(r["uuid"]).lower()] = "%s\t%s\t%s\t%s" % (r["fp"], title(r.get("title")), int(r.get("version") or 0),
                                                       opts if len(opts) <= MAX_OPTIONS else "")
    return "\n".join([HEADER] + ["%s %s" % kv for kv in sorted(out.items())]) + "\n" if out else ""


_LINE = re.compile(r"^([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}) ([0-9a-f]{16})\t([^\t]*)\t([0-9]{1,9})\t([^\t]*)\Z")


def read_text(text):
    """fork_text's rows again: {uuid: {"fp", "title", "version", "options"}}; None when it isn't one (another PC's is not
    trusted)."""
    if not text:
        return {}
    lines = text.split("\n")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_TEXT or lines[0] != HEADER or lines[-1]:
        return None
    out = {}
    for x in lines[1:-1]:
        g = _LINE.match(x)
        if not g or g.group(1) in out:
            return None
        try:
            opts = json.loads(g.group(5)) if g.group(5) else {}
        except ValueError:
            return None
        if not isinstance(opts, dict) or not all(isinstance(v, (str, int, float, bool)) for v in opts.values()):
            return None
        out[g.group(1)] = {"fp": g.group(2), "title": title(g.group(3)), "version": int(g.group(4)), "options": opts}
    return out


def diff(host, guest):
    """Two read_text results -> {"missing", "extra", "other"}: the titles the guest hasn't got on, has on too much, and has in
    another version or with other settings."""
    return {"missing": [host[u]["title"] or u for u in sorted(host) if u not in guest],
            "extra": [guest[u]["title"] or u for u in sorted(guest) if u not in host],
            "other": [host[u]["title"] or u for u in sorted(host) if u in guest and guest[u]["fp"] != host[u]["fp"]]}
