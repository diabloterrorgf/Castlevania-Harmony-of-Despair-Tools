"""Which Lua scripts mean the same in `api` 1 and `api` 2 of the behaviour engine (BUILDER_FORMAT2_PLAN.md section 1, choice A).

An OpenHoD build without the stamp "script-values" runs a format 2 mod's scripts as `api` 1. `api` 2 changes every call,
event and field that carries an item or character number (OPENHOD_SCRIPT_VALUES_PLAN.md section 3 and appendix A), so on such
a build only a script that uses none of them may run. This is an allowlist: what isn't known to be the same is refused
by name, and so is everything the check can't follow (a computed name, `hod` passed on, WebAssembly). It looks at the script
alone, never at who made it. On a build with the stamp nothing here is asked.

Nothing runs: luaast.py reads the scripts as the engine's Lua does, and this module works out what each variable and each field
name can hold, over all scripts of the mod at once and whatever the order they run in (_Mod.settle). The one thing that has to be
proven is that an engine handle (a player, an enemy, a shot) is never read by a computed name:
- A variable holds what is assigned to it. A field holds what any line assigns to a field of that name, in any table.
- A value whose origin isn't known (a call's answer, a parameter of a function that is passed on) may be a handle.
- So a handle, or what may be one, can't be put under a computed name (t[k] = p): reading t.left would not show it. A key that
  surely is no text is fine: a number, or a handle itself (st[p.index] = p, st[p] = p).
- t[k] of a table of the mod's own gives what any line puts under a number or a computed name, in any table, and, when k may be
  a text, what any field holds. A table of the engine's may hold handles anywhere.
- Metatables could turn any read or sum into something else: only the metamethods that can't are allowed."""
import functools

from . import luaast

# The calls and constants that mean the same in both. A name the engine gets later is on neither list until someone has looked
# at it: refused (test_apiboth.py fails until it is on one).
SAME = frozenset("""
    actors add_status after ai_view anchor attack_rule body_history body_override body_sprite bytes camera cancel
    ceiling_push cell cell_mask cell_runs cells clamp clear_blocks clear_enemy_shots clear_stage clear_stop collision_boxes
    skeletons_go_on pick_up_hint break_thing next_chapter
    copy_blocks cpu_ms cure_status damage_rule debug.assert debug.box debug.line debug.mark debug.measure debug.on debug.point
    debug.text debug_feed deferred dist drain_hp draw draw_quads elements.curse elements.dark elements.fire
    elements.holy elements.ice elements.lightning elements.pierce elements.poison elements.slash elements.stone
    elements.strike enemy_boss_start enemy_boxes enemy_fill enemy_info enemy_kill enemy_move enemy_path enemy_sprite end_survival
    every exists facing floor_push frame_rect grab grab_offset grounded guard_box has_status heal held hurt_rule
    hurt_self hurtbox input.history input.hold_for input.inject input.release input.suppress is_host is_replay key
    last_stop lerp log menu_draw menu_draw_clear menu_palette mirror mirrored mod_characters motion_map
    mp_sources.curse mp_sources.hearts mp_sources.hit mp_sources.item mp_sources.other music music_now
    mute_native_voice native_off nearest_enemy overlay.quads overlay.ready overlay.text overlay.text_width owns
    play_motion players rand rand_int ray_cell release reset_attack restore_blocks restore_mp room_at rooms rule_uses set_modifier
    set_state shot_end shot_keep shot_mode shot_move shot_place shot_sprite solid_box solid_clear soul_orb sound
    sound_bank sound_everywhere sound_playing spawn_enemy spawned spend_mp sprite sprite_ready stage stage_size state stop_sound
    stream streamed strike strike_touched switch switched texture things throw trace vars voice_language wall watch withdraw""".split())

CHANGED = frozenset("""
    add_mastery api cast_kinds.beast cast_kinds.dark_magic cast_kinds.glyph cast_kinds.martial_art cast_kinds.soul
    cast_kinds.spell cast_kinds.spirit cast_kinds.subweapon cast_kinds.union cast_kinds.weapon
    cast_kinds.weapon_skill cast_skill character claim_skill debug.dump debug.fields debug.hooks debug.net
    debug.record debug.stats debug.watch enemy_shot equip item_kinds.armor item_kinds.beast item_kinds.consumable
    item_kinds.darkmagic item_kinds.glyph item_kinds.hearts item_kinds.martial item_kinds.money item_kinds.soul
    item item_kinds.special item_kinds.spell item_kinds.spirit item_kinds.subweapon item_kinds.weapon item_name item_text
    mastery menu_footer menu_screens.equip menu_screens.martial menu_screens.menu-823E6340
    menu_screens.menu-823F4090 menu_screens.menu-82434480 menu_screens.menu-8243A600 menu_screens.select
    menu_screens.select-confirm menu_text menu_value modify_item net.on net.send owned preload_shot saved_equip
    shared.get shared.set skill_power spawn_shot stage_uuid store.clear store.flush store.get store.keys store.ready store.set
    store.set_version store.size store.status store.version store.writable text weapon_clip""".split())

EVENTS = frozenset("""
    after_update anim attack before_update boss_defeated boss_room character_off character_spawn death display draw_body
    dying frame gimmick grab_end grabbed hit hurt hurt_react hurtbox_touch input land mp_gain remove revive room_changed
    shot_think spawn stage_cleared stage_end stage_start state_enter state_exit switched think throw_hit throw_land thrown tick""".split())

EVENTS_CHANGED = frozenset("""
    cast cast_fire cast_preload equip item_use mastery menu pickup store subweapon_cost""".split())

# These too, with the arguments _partial looks at
PARTIAL = frozenset("data get modifier on set".split())

NUMBER_FIELDS = frozenset("character equip seat".split())   # (a handle's fields that api 2 changes; as keys of hod.get too)
NUMBER_DATA = frozenset("characters items".split())         # (hod.data: the Mod Loader's lists of numbers)
ON_OPTIONS = frozenset("filter order".split())              # (result and miss are for events of EVENTS_CHANGED only)
OBJECT_KINDS = frozenset("actor enemy player shot".split())
MODIFIER_KEYS = frozenset("add at_least at_most order player round scale seconds source stat".split())
HANDLE_FIELDS = frozenset("enemy owner player target".split())    # (the engine's own fields that hold a handle)

# The filter keys of each event (bh_api.h filter_key_ok); an event that isn't here takes none
BY_PLAYER = frozenset("""after_update anim attack before_update character_spawn display draw_body frame hurt_react input land
    state_enter state_exit tick""".split())
FILTERS = dict({e: ("character", "player") for e in BY_PLAYER}, hurt=("character",), spawn=("kind",), remove=("kind",),
               death=("kind",), think=("enemy",), dying=("enemy",), shot_think=("shot",))
# The events that are about no player. In a character's script each other one needs the character filter: api 1 sends it for every
# player, api 2 only for that character (OPENHOD_SCRIPT_VALUES_PLAN.md section 6).
NO_PLAYER = frozenset("boss_defeated boss_room dying gimmick shot_think stage_cleared stage_end stage_start switched think".split())

GLOBALS = frozenset("""assert error ipairs math next pairs pcall print rawequal rawlen select setmetatable string table tonumber
    tostring type utf8 xpcall _VERSION""".split())
LIBS = frozenset("math string table utf8".split())
BANNED = frozenset("""_ENV _G collectgarbage debug dofile getmetatable io load loadfile loadstring os package rawget rawset
    require""".split())
# The metamethods that can't make a read, a sum or a text into a handle (__index and __newindex: when they are the mod's own table)
METAS = frozenset("__call __close __eq __index __le __lt __metatable __mode __name __newindex __tostring".split())

# What a value can be, as bits. NONE: nil or a boolean. PLAIN: a text, or a table made by the mod or of its data. FOREIGN: a table of
# the engine's, which may hold handles. HANDLE: a handle (a light userdata: its index is a number or nil). ANY: not known, so maybe
# a handle.
NONE, NUMBER, PLAIN, CODE, ANY, FOREIGN, HANDLE = 1, 2, 4, 8, 16, 32, 64
MAYBE = ANY | HANDLE                     # (it may be a handle)
NO_TEXT = NUMBER | NONE | HANDLE         # (a key that is only these is no text)
_ANSWERS = dict.fromkeys("rand rand_int dist clamp lerp".split(), NUMBER)
_ANSWERS.update(dict.fromkeys("data vars".split(), PLAIN | NONE))
_ANSWERS.update(dict.fromkeys("stage music_now cells cell_mask".split(), PLAIN | FOREIGN | NONE))
_ANSWERS["nearest_enemy"] = HANDLE | NONE
HANDLE_LISTS = frozenset("actors players".split())   # (their answer: a list of handles)
# The events without an argument, or whose first one is a text or a number
NO_ARGUMENT = frozenset("boss_room stage_cleared stage_end stage_start switched".split())   # (every other event's first argument is a handle or nil)
_STRING = frozenset("byte char dump find format gmatch gsub len lower match pack packsize rep reverse sub unpack upper".split())
_ANSWERS.update(dict.fromkeys("clear_blocks copy_blocks exists grounded has_status is_host is_replay restore_blocks set_state switched".split(), NONE))
_LIB_ANSWERS = dict.fromkeys(("math." + x for x in "abs ceil cos exp floor fmod log max min random sin sqrt tan".split()), NUMBER)
_LIB_ANSWERS.update(dict.fromkeys(("string." + x for x in "char format lower rep reverse sub upper".split()), PLAIN))
_LIB_ANSWERS.update({"table.concat": PLAIN, "tostring": PLAIN, "type": PLAIN, "tonumber": NUMBER | NONE, "math.tointeger": NUMBER | NONE})
_LIB_NUMBERS = frozenset("math.huge math.maxinteger math.mininteger math.pi".split())
_COMPARE = frozenset("== ~= < > <= >=".split())
_MULTI = ("Call", "Method", "Vararg")
MAX_ROUNDS = 60   # (settle: far more than any script needs)


class _No(Exception):
    def __init__(self, node, text):
        super().__init__(text)
        self.line, self.text = node.line, text


def _open(node):
    """The expression without the brackets around it."""
    while node.kind == "Paren":
        node = node.a
    return node


def _pairs(targets, values):
    """[(target, its value's node, or None: one of several answers of the last value)]; a target past the values: not there."""
    out = []
    for n, t in enumerate(targets):
        if n < len(values) - 1 or n == len(values) - 1:
            out.append((t, values[n]))
        elif values and values[-1].kind in _MULTI:
            out.append((t, None))
    return out


class _Mod:
    """The scripts of one mod: they share their globals and hod.vars. scripts: [(id, source text)]; owners: {script id: names of the
    characters that list it}."""

    def __init__(self, scripts, owners):
        self.globals, self.owners = {}, owners
        self.trees = [(sid, luaast.parse(src, self.globals)) for sid, src in scripts]
        self.hod = self.globals.get("hod")
        self.given = {}      # ({Var: [value node, or None for an unknown one]})
        self.fields = {}     # ({field name: [value node or None]})
        self.uses = {}       # ({Var: how often it is read or written by name})
        self.elements = []   # ([value node or None]: what is put under a number or a computed name, in any table)
        self.returns = {}    # ({the one function a variable is: [the first value of each of its returns]})
        self.sure = set()    # (the locals that have their value from their own line on: never nil where they can be read)
        self.inside = set()  # (ids of the hod.on calls inside a function)
        self.kinds, self.field_kinds, self.return_kinds = {}, {}, {}
        self.element_kinds = self.named_kinds = 0   # (named_kinds: all of field_kinds together)
        # The characters that list every script that a character lists: a function may be called from any of them
        lists = [set(x) for x in owners.values()]
        self.common = sorted(set.intersection(*lists)) if lists else None
        self.options = set() # (ids of the Name nodes that are hod.on's options)
        self.handled = set() # (ids of the nodes whose parent has looked at them)

    # ------------------------------------------------------------ what each name is given
    def collect(self):
        self.metatables = False
        called, direct = {}, {}   # ({Var: its calls}, {Var: how often it is named as the function of a call, or as a handler})
        funcs, handlers = [], {}  # (handlers: {id of the Func written in hod.on})
        adds = adders = 0         # (calls of table.insert and table.move; how often they are named)
        for _sid, tree in self.trees:
            for n in luaast.walk(tree):
                k = n.kind
                if k in ("Local", "Assign"):
                    targets = n.vars if k == "Local" else n.targets
                    for t, v in _pairs(targets, n.values):
                        if k == "Local":
                            self.given.setdefault(t, []).append(v)
                            self.sure.add(t)
                        elif t.kind == "Name":
                            self.given.setdefault(t.var, []).append(v)
                        elif self.text(t.key) is not None:
                            self.fields.setdefault(self.text(t.key), []).append(v)
                        else:
                            self.elements.append(v)
                    for t in targets if k == "Assign" else ():   # (a global set to nothing is made too)
                        if t.kind == "Name":
                            self.given.setdefault(t.var, [])
                elif k == "Func":
                    funcs.append(n)
                elif k == "ForIn":
                    for i, v in enumerate(n.vars):
                        self.given.setdefault(v, []).append(self._step(n, i))
                elif k == "ForNum":
                    self.given.setdefault(n.var, []).append(NUMBER)
                elif k == "Table":
                    for i, (key, v) in enumerate(n.items):
                        if key is not None and self.text(key) is not None:
                            self.fields.setdefault(self.text(key), []).append(v)
                        else:   # (f() or ... at the end of a list gives all its values)
                            self.elements.append(None if key is None and v.kind in _MULTI and i == len(n.items) - 1 else v)
                elif k == "Name":
                    self.uses[n.var] = self.uses.get(n.var, 0) + 1
                    if n.var.is_global and n.var.name == "setmetatable":
                        self.metatables = True
                elif k == "Index":
                    adders += self.lib_name(n) in ("table.insert", "table.move")
                elif k == "Call":
                    fn, full = _open(n.fn), self.lib_name(n.fn)
                    if fn.kind == "Name":
                        called.setdefault(fn.var, []).append(n)
                        direct[fn.var] = direct.get(fn.var, 0) + 1
                    if full in ("table.insert", "table.move"):
                        adds += 1
                        one = full == "table.insert" and n.args and n.args[-1].kind not in _MULTI
                        self.elements.append(n.args[-1] if one else None)
                    if self.hod_name(fn) == "on" and len(n.args) > 1:
                        f, first = _open(n.args[1]), ANY if self.text(n.args[0]) in NO_ARGUMENT else HANDLE | NONE
                        if f.kind == "Func":
                            handlers[id(f)] = [first]
                        elif f.kind == "Name":
                            direct[f.var] = direct.get(f.var, 0) + 1
                            handlers.setdefault(f.var, []).append(first)
        if adds != adders:   # (one of them is passed on: it may put anything anywhere)
            self.elements.append(None)
        for f in funcs:
            self.returns[f] = _returns(f)
            for i, p in enumerate(f.params):
                self.given.setdefault(p, []).extend([handlers[id(f)][0] if i == 0 else None] if id(f) in handlers else [None])
        for v, values in self.given.items():
            f = values[0] if len(values) == 1 else None
            # A local that is one function and is only called, or named as a handler: its parameters are what those give
            if v.is_global or not isinstance(f, luaast.Node) or _open(f).kind != "Func":
                continue
            f = _open(f)
            if self.uses.get(v, 0) != direct.get(v, 0) + (v not in self.sure):
                continue
            for p in f.params:
                self.given[p].remove(None)
            for call in called.get(v, ()):
                for p, x in _pairs(f.params, call.args):
                    self.given[p].append(x)
            for first in handlers.get(v, ()):
                for i, p in enumerate(f.params):
                    self.given[p].append(first if i == 0 else None)
        self._insides()

    def _step(self, n, i):
        """What the variable number i of a for ... in holds."""
        step = _open(n.values[0])
        if i == 0 and self.lib(step, "ipairs"):
            return NUMBER
        if i == 1 and len(n.values) == 1 and self.lib(step, "ipairs", "pairs") and step.args:
            return luaast.Node("Element", n.line, obj=step.args[0], text=self.lib(step, "pairs"))
        return None

    def _insides(self):
        for _sid, tree in self.trees:
            stack = [(n, False) for n in tree]
            while stack:
                n, inside = stack.pop()
                if inside and n.kind == "Call" and self.hod_name(n.fn) == "on":
                    self.inside.add(id(n))
                inside = inside or n.kind == "Func"
                stack += [(x, inside) for x in luaast.children(n)]

    def text(self, node):
        """The text an expression always is: written there, or a variable that is given that one text and nothing else. Or None. (A
        field is only known by the texts collect can see, so a key has to be settled before: see known_keys.)"""
        node = _open(node)
        if node.kind == "Str":
            return node.value
        if node.kind == "Name":
            v = self.texts.get(node.var)
            return v
        return None

    def known_keys(self):
        """{Var: its one text}, before anything else asks text()."""
        self.texts, given = {}, {}
        for _sid, tree in self.trees:
            for n in luaast.walk(tree):
                if n.kind == "Local":
                    for v, x in _pairs(n.vars, n.values):
                        given.setdefault(v, []).append(x)
                elif n.kind == "Assign":
                    for t, x in _pairs(n.targets, n.values):
                        if t.kind == "Name":
                            given.setdefault(t.var, []).append(x)
                    for t in n.targets[len(n.values):]:
                        if t.kind == "Name":
                            given.setdefault(t.var, []).append(None)
                elif n.kind == "Func":
                    for v in n.params:
                        given.setdefault(v, []).append(None)
                elif n.kind == "ForIn":
                    for v in n.vars:
                        given.setdefault(v, []).append(None)
                elif n.kind == "ForNum":
                    given.setdefault(n.var, []).append(None)
        for v, x in given.items():
            if len(x) == 1 and x[0] is not None and _open(x[0]).kind == "Str":
                self.texts[v] = _open(x[0]).value

    # ------------------------------------------------------------ what each value can be
    def settle(self):
        """kinds and field_kinds: start with nothing and add what the values can be until nothing is new. What isn't added in the
        end can't be, in whatever order the lines run."""
        for _ in range(MAX_ROUNDS):
            new = False
            for where, kinds in ((self.given, self.kinds), (self.fields, self.field_kinds), (self.returns, self.return_kinds)):
                for name, values in where.items():
                    old = kinds.get(name, 0)
                    got = old
                    for v in values:
                        got |= ANY if v is None else v if isinstance(v, int) else self.of(v)
                    if got != old:
                        kinds[name], new = got, True
                        if kinds is self.field_kinds:
                            self.named_kinds |= got
            for v in self.elements:
                got = self.element_kinds | (ANY if v is None else self.of(v))
                if got != self.element_kinds:
                    self.element_kinds, new = got, True
            if not new:
                return
        raise luaast.LuaError(1, "gives its names values in a way the check can't follow")

    def lib(self, node, *names):
        """Whether node is a call of one of Lua's own functions (no script can replace them: see name)."""
        node = _open(node)
        return node.kind == "Call" and self.lib_name(node.fn) in names

    def lib_name(self, node):
        """ "tostring", "math.floor": which of Lua's own names the expression is, or None."""
        node = _open(node)
        if node.kind == "Name" and node.var.is_global and node.var.name in GLOBALS:
            return node.var.name
        if node.kind == "Index" and node.key.kind == "Str":
            a = self.lib_name(node.obj)
            return a + "." + node.key.value if a in LIBS else None
        return None

    def hod_name(self, node):
        """ "get", "input.history": which name of hod the expression is, or None."""
        node = _open(node)
        if node.kind == "Index" and node.key.kind == "Str":
            o = _open(node.obj)
            if self.is_hod(o):
                return node.key.value
            a = self.hod_name(o)
            return a + "." + node.key.value if a else None
        return None

    def is_hod(self, node):
        return node.kind == "Name" and node.var is self.hod and self.hod is not None

    def of(self, n):
        """What the expression can be (bits)."""
        k = n.kind
        if k == "Paren":
            return self.of(n.a)
        if k in ("Nil", "True", "False"):
            return NONE
        if k == "Num":
            return NUMBER
        if k in ("Str", "Table"):
            return PLAIN
        if k == "Func":
            return CODE
        if k == "Name":
            if n.var.is_global and n.var.name in GLOBALS:
                return PLAIN if n.var.name in LIBS or n.var.name == "_VERSION" else CODE
            return NONE | self.kinds.get(n.var, 0)
        if k == "Un":
            return NONE if n.op == "not" else NUMBER
        if k == "Bin":
            if n.op == "or":
                return self.of(n.a) | self.of(n.b)
            if n.op == "and":   # (a, when it is nil or false)
                return self.of(n.b) | (NONE if self.of(n.a) & (NONE | MAYBE) else 0)
            return NONE if n.op in _COMPARE else PLAIN if n.op == ".." else NUMBER
        if k == "Index":
            full = self.lib_name(n)
            if full is not None:
                return NUMBER if full in _LIB_NUMBERS else CODE | PLAIN
            if self.hod_name(n) is not None:
                return CODE | NUMBER
            f = self.text(n.key)
            if f is None:
                return self._element(n.obj, self.of(n.key) & ~NO_TEXT)
            if f in HANDLE_FIELDS or f in NUMBER_FIELDS:
                return ANY
            obj = self.of(n.obj)
            if f == "index" and not obj & ~(HANDLE | NONE):
                return NUMBER | NONE
            got = PLAIN | NONE | self.field_kinds.get(f, 0) | (CODE if f in _STRING else 0)
            # (a table of the engine's under a computed name may be read by any name)
            return got | FOREIGN if obj & (MAYBE | FOREIGN) or self.element_kinds & FOREIGN else got
        if k == "Element":
            return self._element(n.obj, n.text)
        if k == "Call":
            full = self.lib_name(n.fn)
            if full in ("setmetatable", "assert") and n.args and (len(n.args) > 1 or _open(n.args[0]).kind != "Vararg"):
                return self.of(n.args[0])
            if full is not None:
                return _LIB_ANSWERS.get(full, ANY)
            fn = _open(n.fn)
            made = self.given.get(fn.var) if fn.kind == "Name" else None
            if made is not None and len(made) == 1 and isinstance(made[0], luaast.Node) and _open(made[0]).kind == "Func":
                return NONE | self.return_kinds.get(_open(made[0]), 0)
            return _ANSWERS.get(self.hod_name(n.fn), ANY)
        return ANY

    def _element(self, obj, text):
        """What obj[k] can be, for a k that isn't known; text: k may be a text."""
        obj = _open(obj)
        if obj.kind == "Bin" and obj.op == "or":
            return self._element(obj.a, text) | self._element(obj.b, text)
        if obj.kind == "Call" and self.hod_name(obj.fn) in HANDLE_LISTS:
            return HANDLE | NONE
        if self.of(obj) & (MAYBE | FOREIGN):
            return ANY
        # (NUMBER | PLAIN: the mod's data; CODE: ("x")["rep"])
        return NONE | NUMBER | PLAIN | self.element_kinds | (self.named_kinds | CODE if text else 0)

    # ------------------------------------------------------------ what a script may do
    def check(self, sid, tree):
        for n in luaast.walk(tree):
            at = getattr(self, "_at_" + n.kind, None)
            if at is not None:
                at(n, sid)

    def _at_Func(self, n, sid):
        for p in n.params:
            self._own_name(n, p)

    def _at_ForNum(self, n, sid):
        self._own_name(n, n.var)

    def _at_ForIn(self, n, sid):
        for v in n.vars:
            self._own_name(n, v)

    def _at_Local(self, n, sid):
        for v in n.vars:
            self._own_name(n, v)

    def _own_name(self, n, var):
        if var.name in ("hod", "_ENV"):
            raise _No(n, "has a %s of its own" % var.name)

    def _at_Name(self, n, sid):
        v = n.var
        if id(n) in self.handled:
            return
        if v.name == "_ENV" or v.is_global and v.name in BANNED:
            raise _No(n, "uses %s, which the check can't follow" % v.name)
        if self.is_hod(n):
            raise _No(n, "passes hod on or reads a computed name of it")
        if v.is_global and v.name in LIBS:
            raise _No(n, "passes %s on or reads a computed name of it" % v.name)
        if v.is_global and v.name not in GLOBALS and v not in self.given:
            raise _No(n, "uses %s, which no line of it makes" % v.name)

    def _at_Assign(self, n, sid):
        for t in n.targets:
            if t.kind == "Name":
                if self.is_hod(t):
                    raise _No(t, "has a hod of its own")
                if t.var.is_global and (t.var.name in GLOBALS or t.var.name in BANNED):
                    raise _No(t, "puts something of its own into Lua's %s" % t.var.name)
                continue
            if self.is_hod(_open(t.obj)) or self.hod_name(t.obj) is not None:
                raise _No(t, "puts a name of its own into hod")
            if self.lib_name(t.obj) is not None:
                raise _No(t, "puts a name of its own into Lua's %s" % self.lib_name(t.obj))
        for t, v in _pairs(n.targets, n.values):
            if t.kind == "Index":
                self._store(t, t.key, v)

    def _at_Table(self, n, sid):
        for key, v in n.items:
            if key is not None:
                self._store(key, key, v, True)

    def _store(self, at, key, value, fresh=False):
        """A line puts value (None: one of several answers) under key; fresh: in a table constructor."""
        name = self.text(key)
        kind = ANY if value is None else self.of(value)
        if name is None:
            if not self.of(key) & ~NO_TEXT:
                return
            if kind & MAYBE:
                raise _No(at, "puts a value under a computed name, and the check can't tell that it isn't a player or an enemy: "
                              "use a number or a written name as the key (p.index or p itself, when p is surely a player: the first "
                              "parameter of a handler, or of a local function that is only called with one)")
            if kind & CODE and self.metatables:
                raise _No(at, "puts a function under a computed name, and the mod uses setmetatable: the check can't follow both")
            return
        if name in NUMBER_FIELDS:
            if not (fresh and name == "character"):
                self._number_field(at, name)
        elif name.startswith("__"):
            if name not in METAS:
                raise _No(at, "uses the metamethod %s, which the check can't follow" % name)
            if name in ("__index", "__newindex") and kind & (CODE | MAYBE | FOREIGN):
                raise _No(at, "gives %s something else than a table of its own, which the check can't follow" % name)

    def _number_field(self, at, name):
        raise _No(at, "uses the field %s, %s" % (name, "which is a number in api 1 and a value in api 2" if name == "character"
                                                 else "which api 2 changes"))

    def _at_Index(self, n, sid):
        full = self.hod_name(n)
        if full is not None:
            return self._hod(n, full)
        if self.is_hod(_open(n.obj)):
            raise _No(n, "passes hod on or reads a computed name of it")
        if self.lib_name(n) is not None:
            self._skip(n.obj)
            return None
        name = self.text(n.key)
        if name in NUMBER_FIELDS:
            self._number_field(n, name)
        if name is None and self.of(n.key) & ~NO_TEXT and self.of(n.obj) & MAYBE:
            raise _No(n, "reads %s[...] with a computed name, and the check can't tell that it is a table of its own" % _words(n.obj))
        return None

    def _at_Method(self, n, sid):
        if n.name in NUMBER_FIELDS:
            self._number_field(n, n.name)

    def _skip(self, node):
        """The name at the start of node was looked at."""
        while node.kind in ("Paren", "Index"):
            self.handled.add(id(node))
            node = node.a if node.kind == "Paren" else node.obj
        self.handled.add(id(node))

    def _hod(self, n, full):
        """n is hod.<full> (or a part of a longer one, which was looked at)."""
        if id(n) in self.handled:
            return
        self._skip(n.obj)
        if any(x.startswith(full + ".") for x in SAME | CHANGED):
            raise _No(n, "passes hod.%s on or reads a computed name of it" % full)
        if full in PARTIAL:
            raise _No(n, "uses hod.%s without calling it" % full)
        self._same(n, full)

    def _same(self, n, full):
        if full in CHANGED:
            raise _No(n, "uses hod.%s, which isn't the same in api 2" % full)
        if full not in SAME:
            raise _No(n, "uses hod.%s, which isn't a name both have" % full)

    def _at_Call(self, n, sid):
        full = self.hod_name(n.fn)
        if full in PARTIAL:
            self._skip(n.fn)
            return self._partial(n, full, sid)
        fn = _open(n.fn)
        if fn.kind == "Name" and fn.var.is_global and fn.var.name == "rawget" and n.args and self.is_hod(_open(n.args[0])):
            name = _open(n.args[1]) if len(n.args) == 2 else None
            if name is None or name.kind != "Str":
                raise _No(n, "reads a name of hod the check can't read")
            self._same(n, name.value)
            self._skip(fn)
            self._skip(n.args[0])
        return None

    def _partial(self, n, full, sid):
        args = n.args
        if full == "modifier":
            t = _open(args[0]) if len(args) == 1 else None
            if t is None or t.kind != "Table":
                raise _No(n, "calls hod.modifier with something else than a table written there")
            for key, _v in self._items(t, "a hod.modifier"):
                if key not in MODIFIER_KEYS:
                    raise _No(t, "has a hod.modifier with %s, which %s" % (key, "carries a number" if key in ("item", "weapon")
                                                                           else "isn't known"))
            return
        k = 1 if full in ("get", "set") else 0
        text = self.text(args[k]) if len(args) > k else None
        if text is None:
            raise _No(n, "calls hod.%s with a name the check can't read" % full)
        if k and text.split(".")[0] in NUMBER_FIELDS:
            raise _No(n, "uses the field %s, which api 2 changes" % text)
        if full == "data" and text in NUMBER_DATA:
            raise _No(n, "reads hod.data(\"%s\"), which api 2 doesn't have" % text)
        if full == "on":
            self._on(n, text, sid)

    def _items(self, t, what):
        """[(key text, value)] of a table constructor whose keys are all written names."""
        out = []
        for key, v in t.items:
            name = self.text(key) if key is not None else None
            if name is None:
                raise _No(t, "has %s with a key the check can't read" % what)
            out.append((name, v))
        return out

    def _on(self, n, event, sid):
        if event not in EVENTS:
            raise _No(n, "hears the event %s, which %s" % (event, "api 2 changes" if event in EVENTS_CHANGED else "isn't known"))
        if len(n.args) < 3 and n.args[-1].kind in _MULTI or len(n.args) > 3:
            raise _No(n, "calls hod.on with options that aren't a table written in the script (brackets around a call, (make()), say "
                         "that it gives one answer)")
        given = {}
        if len(n.args) == 3:
            for key, v in self._items(self._options(n, _open(n.args[2])), "hod.on options"):
                if key not in ON_OPTIONS:
                    raise _No(n, "calls hod.on with the option %s, which isn't known for this event" % key)
                if key in given:
                    raise _No(n, "calls hod.on with the option %s twice" % key)
                given[key] = v
        names = None
        if "filter" in given and _open(given["filter"]).kind != "Nil":
            t = _open(given["filter"])
            if t.kind != "Table":
                raise _No(n, "calls hod.on with a filter that isn't written there as {...}")
            names = self._filter(t, event)
        mine, inside = self.owners.get(sid), id(n) in self.inside and self.common is not None
        if mine is None and not inside or event in NO_PLAYER:
            return
        if inside:   # (a function of any script can be called from another one, and whose handler it is then isn't decided for api 2)
            own, mine = mine, self.common
            if not names or (names.get("kind") in (None, "player") if event in ("spawn", "remove", "death") else
                             names.get("character") not in mine):
                if own is None:
                    raise _No(n, "hears the event %s inside a function of a script that no character lists. A character's script can call "
                                 "it, and whether api 2 then sends it for that character only isn't decided yet. Call hod.on outside of "
                                 "every function%s" % (event, ", or add the character filter" if "character" in FILTERS.get(event, ()) else ""))
                if set(own) != set(mine):
                    raise _No(n, "hears the event %s inside a function, which a script of another character can call: whose handler it is "
                                 "then isn't decided yet for api 2. Call hod.on outside of every function" % event)
        if event in ("spawn", "remove", "death"):
            if names and names.get("kind") not in (None, "player"):
                return
            raise _No(n, "hears the event %s for players in a character's script: api 2 sends it only for that character, and the event "
                         "has no character filter (filter = {kind = \"enemy\"} is the same in both; for the character's own HP use "
                         "after_update with filter = {character = ...})" % event)
        if "character" not in FILTERS.get(event, ()):
            raise _No(n, "hears the event %s in a character's script: api 1 sends it for every player and api 2 only for that character, "
                         "and the event has no character filter" % event)
        if not names or "character" not in names:
            raise _No(n, "hears the event %s in a character's script without the character filter: api 1 sends it for every player and "
                         "api 2 only for that character. Add filter = {character = \"%s\"}" % (event, mine[0] if mine else "..."))
        if names["character"] not in mine:
            raise _No(n, "hears the event %s for the character %s, which doesn't list this script" % (event, names["character"]))

    def _options(self, n, t):
        """The constructor hod.on's third argument is: written there, or in the own line of a local that is only used as hod.on's
        options."""
        if t.kind == "Nil":
            return luaast.Node("Table", t.line, items=[])
        if t.kind == "Name" and not t.var.is_global:
            v = self.given.get(t.var) or []
            table = _open(v[0]) if len(v) == 1 and isinstance(v[0], luaast.Node) and t.var in self.sure else None
            if table is not None and table.kind == "Table" and self.uses.get(t.var) == self.as_options.get(t.var):
                return table
        if t.kind != "Table":
            raise _No(n, "calls hod.on with options that aren't a table written in the script, or that another line uses too")
        return t

    def _filter(self, t, event):
        """{key: its text or None} of a filter."""
        out = {}
        for key, v in self._items(t, "a filter"):
            if key not in FILTERS.get(event, ()):
                raise _No(t, "has a filter with %s, %s" % (key, "which carries a number" if key in ("index", "item", "weapon") else
                                                           "which the event %s doesn't read" % event))
            if key in out:
                raise _No(t, "has a filter with %s twice" % key)
            x = _open(v)   # (a name that is still nil when hod.on runs is no filter at all)
            out[key] = self.text(x) if x.kind == "Str" or x.kind == "Name" and x.var in self.sure else None
            if key != "player" and out[key] is None:
                raise _No(t, "has a filter whose %s is not one fixed name (a text written there, or a local that gets its text in its "
                             "own local line and never again)" % key)
            if key == "kind" and out[key] not in OBJECT_KINDS:
                raise _No(t, "has a filter with the kind %s, which isn't known" % out[key])
        return out

    def count_options(self):
        """as_options: {Var: how often it is hod.on's third argument}."""
        self.as_options = {}
        for _sid, tree in self.trees:
            for n in luaast.walk(tree):
                if n.kind == "Call" and self.hod_name(n.fn) == "on" and len(n.args) == 3:
                    a = _open(n.args[2])
                    if a.kind == "Name":
                        self.as_options[a.var] = self.as_options.get(a.var, 0) + 1


def _returns(f):
    """The first value of each return of a function, but not of those inside it."""
    out, stack = [], list(f.body)
    while stack:
        n = stack.pop()
        if n.kind == "Return":
            out += n.values[:1]
        if n.kind != "Func":
            stack += luaast.children(n)
    return out


def _words(n):
    """The expression in a few words, for a message."""
    n = _open(n)
    if n.kind == "Name":
        return n.var.name
    if n.kind == "Index":
        return "%s%s" % (_words(n.obj), "." + n.key.value if n.key.kind == "Str" else "[...]")
    if n.kind == "Call":
        return _words(n.fn) + "(...)"
    if n.kind == "Method":
        return "%s:%s(...)" % (_words(n.obj), n.name)
    return "(...)"


def check(scripts, owners=None):
    """scripts: [(script id, "lua" or "wasm", bytes)], all of one mod; owners: {script id: ids of the mod's characters that list it}, of
    the scripts that characters list (an empty list: a character of the game does) -> the first reason why they may not mean the same in
    both, as "main:12 uses hod.equip, which isn't the same in api 2", or None."""
    return _check(tuple((i, k, bytes(b)) for i, k, b in scripts),
                  tuple(sorted((k, tuple(v)) for k, v in (owners or {}).items())))


@functools.lru_cache(maxsize=256)
def _check(scripts, owners):
    read = []
    for sid, kind, data in scripts:
        if kind != "lua":
            return "%s is WebAssembly, which the check can't read" % sid
        try:
            read.append((sid, data.decode("utf-8")))
        except UnicodeDecodeError:
            return "%s is not UTF-8 text" % sid
    sid = ""
    try:
        for sid, src in read:   # (each alone first: an error names its script)
            luaast.parse(src)
        mod = _Mod(read, dict(owners))
        mod.known_keys()
        mod.collect()
        mod.count_options()
        mod.settle()
        for sid, tree in mod.trees:
            mod.check(sid, tree)
    except _No as e:
        return "%s:%d %s" % (sid, e.line, e.text)
    except luaast.LuaError as e:
        return "%s:%d can't be read here (%s)" % (sid, e.line, e.text)
    except RecursionError:
        return "%s is nested too deeply for the check" % (sid or "a script")
    return None
