"""Character host templates (docs/research/CHARACTER_HOST_DESIGN.md §3.3, piece H2; spec v0.23 A).

A template is the data that turns a plain clone of an official player module into a character host: the module and
its sha, the per-seat patch sites with their stock bytes, the controller fields, the movement fields, the
script-state slots, the `native_off` groups, the native states the engine hooks, and the catalogue entries
(`base = "host:<template>"`). Templates live in tools/charhost/templates/<name>.json, ship with HoD Tools and are
read-only: mods can't add templates or entries (v0.19 "where the catalogue lives").

Every address is an rva from the template module's image base, so one entry serves every seat's clone (each seat's
clone is the module moved by whole 64 KB steps: xexclone.official_clone). Numbers may be written as ints or as
"0x..." strings. Function fingerprints are the engine's own `code_sig` (tools/enemyai/hodai_engine.cpp, the same as
enemyclone.TURN's signatures): FNV-1a 64 over the function's words as stored (big-endian), every lis/addis (opcode 15)
with its immediate masked, so a fingerprint taken in the template module also holds in any rebased clone.

  .venv/Scripts/python.exe -I tools/charhost/template.py [--module <dllSimon.dll>] [name...]
validates the templates (schema), and with a module file (default: the development checkout's DLC 15 copy, when
there) checks every stock byte, vtable word and fingerprint against its unpacked image.
"""
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")
SCHEMA = "hod-charhost-template/1"
SEATS = (12, 13, 14, 15)          # (charseats.SEATS; a host can sit in any character seat, design §2)
SEATLESS_ID = 32                   # (OpenHoD "char-modules": a template image's id function answers this placeholder,
#                                    the def's id placeholder (modpackage.SEATLESS_DEF_ID, E-5); the fork answers vt
#                                    143/144 per player with the run id: OPENHOD_CHAR_MODULES.md T-3)
SEATLESS_SKIP = ("string", "string_prefix")   # (a template image's per-character names: the fork answers vt 152 / 274
#                                    / 276 per player from the character's tag, so the image keeps the stock strings)
K_MIN = 8                          # (CH-3: at least 8 script-state slots per template)
NAME_RE = re.compile(r"^[a-z][a-z0-9]{0,15}\Z")
FIELD_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}\Z")
GROUP_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}\Z")
TYPES = {"u8": 1, "u16": 2, "u32": 4, "i32": 4, "f32": 4}
ACCESS = ("read", "owner_write")
TAGS = ("code", "data", "game", "inferred")
OBJECT_KINDS = ("entity", "pointer")
KINDS = ("state_replace", "command", "slot", "table", "state")
# The read-only fields every template must give or name as absent (spec v0.23 D).
SPEC_READ = ("state", "next_state", "motion", "frame", "grounded", "crouching", "in_water", "air_jumps_used",
             "hurt_ticks", "seat")
SPEC_MOVE = ("walk_speed", "jump_velocity", "gravity_scale", "air_jumps_max")
TOP = ("schema", "template", "base", "title", "sources", "module", "def", "objects", "fields", "absent", "move",
       "states", "native_off", "patches", "hooks", "events", "checks")
OPTIONAL = ("equipment", "base_id_sites", "groups", "commands")   # (top-level keys a template may give: its equipment rows, design
#                                         12g; the exe call sites where a host answers the module's character id; the
#                                         mechanic groups another host can take, CHARACTER_MIX_MECHANICS_DESIGN.md 4.1;
#                                         the typed commands its own init sets up, CAST_ROUTER_PLAN.md 8.2)
EXE_CODE = (0x82000000, 0x82800000)   # (the game exe's code addresses: base_id_sites' return addresses lie in it)
MAX_ID_SITES = 16                     # (charhost_tmpl.h Template::id_sites)
WEAPON_ITEM_BASE = 0x33            # (a weapon's item id = 0x33 + its global weapon index: itemslots' weapon kind)
WEAPON_ROW = ("WEPN", 3, 150, 0x38, 0x54)   # (weaponset rows: magic, version, size, mask +0x38, sprite ids +0x54 +
#                                            4 x (character id - 1), one u32 per id 1-16)
EQUIP_TABLE_RE = re.compile(r"^(data/player/(guardset|subweaponset|soulset|weaponset|beast4set|learningset|glyphset|"
                            r"darkmagicset|spiritset)|"
                            r"dlc:(\d\d)/data/item/(guardset|subweaponset|soulset|weaponset|beast4set|learningset|"
                            r"glyphset)_dlc\3)\.dat\Z")
#                           (beast4set: Maria's beasts, base rows only today; learningset: Charlotte's spells;
#                            glyphset: Shanoa's glyphs; spiritset: Yoko's spells, base rows only; each a mask field
#                            like the others, itemslots)
MAX_EQUIP_BITS = 16
# Mechanic groups ("groups", docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.1)
CAP_BITS = (0x1, 0x2, 0x4, 0x10, 0x20, 0x40, 0x80, 0x100, 0x200)   # (the ctrl+528 bits the exe asks for: its section 1)
OWN_STATES = range(37, 53)         # (state ids that mean something else in each module; 1-36 and 53 are shared)
TRIGGERS = ("press", "magnet", "guardian", "command", "none")
PLACES = ("ground", "crouch", "air", "any")   # (a press trigger's targets by the state it starts from; any: all of them)
MAX_GROUPS = 16
COMMAND_KINDS = {"weapon_skill": 9, "martial_art": 10}   # (ctrl entry 268's kinds)
NO_ART_HITS = ("axearmor",)        # (frames an art never hits on: the exe's attack code 8244A450 asks entry 144 for id 16, which
#                                    this module's own call sites answer, and takes its powers from 8244EE18: 0 but for motion 73)
MAX_INPUT = 7                      # (a typed command's tokens: tools/hodproxy/behaviour/bh_charcommand.h kMaxInput with its 0)
MAX_SKILLS = 32                    # (weapon skills: a bit each in charhost_groups.h Group::skills)
MAX_REMAPS = 4                     # (tools/hodproxy/charhost_groups.h GroupState::remap)
MAX_GROUP_BORROWS = 8              # (the design's 4.2.1: kMaxCharBorrows goes from 4 to 8 with the engine part)
EQUIP_WORDS = 14                   # (a character's equipment words 0-13)
AT_RE = re.compile(r"^@(\d{1,2})\Z")   # ("@37": the host slot that got the donor's state 37)
ART_FOLDER_RE = re.compile(r"^(dlc:\d\d/)?data/opd/weapon/(wp|ar)/\Z")   # (a weapon's art: wp/ for every non-Alucard
#                                                                         weapon, ar/ Alucard's own: exe 8246CA28)
ART_NAME_RE = re.compile(r"^[pfc]_wp[0-9a-f]{2}\.(opd|csr|col)\Z")
ART_GAME_RE = re.compile(r"^([pc]_[a-z]{2,3}[0-9a-f]{2}\.(opd|col)|f_[a-z]{2,3}[0-9a-f]{2}(_[0-9a-f]{2})?\.csr|"
                         r"[PC]_AR(SW|SH)[0-9A-F]{2}\.(OPD|COL)|T_AR(SW|SH)[0-9A-F]{2}\.CSR)\Z")
#                         (Alucard's ar/ files are upper case: P_ARSW00.OPD, T_ARSW01.CSR, C_ARSW01.COL)
#                         (a game file a weapon's art copies: p_wp0b.opd, Shanoa's p_rap0b.opd; a page may be one of
#                          several, f_<stem>_NN.csr: Julius's p_wpa9.opd names f_wpa9_00-02.csr)
IMM16_OPS = {10: "cmplwi", 11: "cmpwi", 14: "li/addi"}   # (imm16 patches: D-form words whose low half is the value)
IMM16_VALUES = ("seat", "package_weapon_index")   # (an imm16 patch's value: the seat, or the host character's own
#                                                 weapon row index, read from its installed package at each build)
WEAPON_ART_VALUE = "package_weapon_art"   # (a weapon_art patch's value: the sprite id of the host's own weapon art in its
#                                          installed package, playerhost.host_values; None keeps the stock path)
WORD_NO_OPS = {16: "bc", 18: "b", 19: "bclr/bcctr"}   # (a word patch never writes or replaces a branch: the recompiler
#                                                      splits the code at branch targets, so it stays one instruction
#                                                      for another with the same control flow)
MAX_ART_FILES = 16
MAX_FREE_MOTIONS = 64              # (a motions table's "free": the ids named motions take, spec v0.23 H5-13)
FNV_BASIS = 0xCBF29CE484222325
FNV_PRIME = 1099511628211


class TemplateError(ValueError):
    pass


def num(v):
    """An int from an int or a "0x..." / decimal string; None for anything else (bools too)."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, str):
        try:
            return int(v, 16) if v[:2].lower() == "0x" else int(v, 10)
        except ValueError:
            return None
    return None


def code_sig(image, rva, words):
    """The engine's code_sig over `words` words at `rva` of a flat image (bytes)."""
    h = FNV_BASIS
    for i in range(words):
        w = struct.unpack_from(">I", image, rva + 4 * i)[0]
        if (w >> 26) == 15:
            w &= 0xFFFF0000
        for b in (24, 16, 8, 0):
            h = ((h ^ ((w >> b) & 0xFF)) * FNV_PRIME) & 0xFFFFFFFFFFFFFFFF
    return h


def seat_value(pattern, seat):
    return pattern.replace("{seat}", str(seat))


# ---------------------------------------------------------------- schema

class _V:
    def __init__(self):
        self.errors = []

    def err(self, where, msg):
        self.errors.append("%s: %s" % (where, msg))

    def int_in(self, where, v, lo, hi):
        n = num(v)
        if n is None or not lo <= n <= hi:
            self.err(where, "%r is not a number in %s..%s" % (v, hex(lo) if hi > 4096 else lo, hex(hi) if hi > 4096 else hi))
            return None
        return n

    def keys(self, where, d, need, may=()):
        if not isinstance(d, dict):
            self.err(where, "not an object")
            return False
        miss = [k for k in need if k not in d]
        extra = [k for k in d if k not in need and k not in may]
        if miss:
            self.err(where, "missing %s" % ", ".join(miss))
        if extra:
            self.err(where, "unknown keys %s" % ", ".join(sorted(extra)))
        return not miss


def _check_id_sites(v, sites):
    """base_id_sites: the exe call sites of the ctrl's character id (vt+576) that ask "is this the template's own
    character" (an exe branch for that id alone: Axe Armor's body-frame attack). A host's id there answers the
    module's character_id, its seat everywhere else (the HoD proxy's char_id thunk, by the call's return address).
    Each: {"lr": the return address after the bctrl, "function": the exe function holding it, "what": why}."""
    if not isinstance(sites, list) or not 1 <= len(sites) <= MAX_ID_SITES:
        v.err("base_id_sites", "a list of 1-%d call sites" % MAX_ID_SITES)
        return
    seen = set()
    for i, s in enumerate(sites):
        w = "base_id_sites[%d]" % i
        if not v.keys(w, s, ("lr", "function", "what")):
            continue
        lr = v.int_in(w + " lr", s["lr"], *EXE_CODE)
        fn = v.int_in(w + " function", s["function"], *EXE_CODE)
        for k in ("lr", "function"):
            if not isinstance(s[k], str) or not re.match(r"^0x[0-9A-F]{8}\Z", s[k]):
                v.err(w + " " + k, "an exe address, 0x + 8 upper-case hex digits")
        if lr is not None and lr % 4:
            v.err(w + " lr", "not word-aligned")
        if None not in (lr, fn) and not fn < lr:
            v.err(w, "the return address must lie after its function's start")
        if lr in seen:
            v.err(w + " lr", "named twice")
        seen.add(lr)
        if not isinstance(s["what"], str) or not s["what"]:
            v.err(w + " what", "what the exe does there for the template's own id")


def _at(s):
    """The donor state "@37" names, or None."""
    m = AT_RE.match(s) if isinstance(s, str) else None
    return int(m.group(1)) if m else None


def _check_commands(v, t):
    """"commands": the typed commands the module's own init sets up (ctrl+332 inputs, +336 states, +344 kind, +348 arts):
    [{"state", "kind", "art" (a martial art's index), "input": [tokens, the last press first]}]. A token: 1 / 2 / 4 / 8 the
    directions, 0x20 X, 0x40 Y. A command group takes its input from here."""
    rows, seen = t["commands"], set()
    if not isinstance(rows, list) or not rows:
        v.err("commands", "a list of {state, kind, art, input}")
        return
    for i, c in enumerate(rows):
        w = "commands %d" % i
        if not v.keys(w, c, ("state", "kind", "input"), ("art",)):
            continue
        n = v.int_in(w + " state", c["state"], OWN_STATES[0], OWN_STATES[-1])
        if n in seen:
            v.err(w + " state", "already in the list")
        seen.add(n)
        if c["kind"] not in COMMAND_KINDS:
            v.err(w + " kind", "one of %s" % ", ".join(COMMAND_KINDS))
        elif (c["kind"] == "martial_art") != ("art" in c):
            v.err(w + " art", "a martial art's index, and nobody else's")
        if "art" in c:
            v.int_in(w + " art", c["art"], 0, 254)
        ts = [num(x) for x in c["input"]] if isinstance(c["input"], list) else []
        if not 1 <= len(ts) <= MAX_INPUT or any(x is None or not 0 < x < 0x80 for x in ts) or not ts[0] & 0x60 or any(
                x & 0x70 for x in ts[1:]):
            v.err(w + " input", "at most %d tokens, the attack button first" % MAX_INPUT)


def _check_command_trigger(v, w, tr):
    """A command group's own part: a weapon-skill group's "skills", {"<skill>": [the motions it plays, in order]}, and
    "shot_at" (seconds) when the shot leaves from the state's update; an art's needs nothing more."""
    if "skills" in tr:
        sk = tr["skills"]
        if not isinstance(sk, dict) or not sk or any(
                not re.match(r"^(0|[1-9]\d?)\Z", str(k)) or int(k) >= MAX_SKILLS or not isinstance(x, list) or not x or
                any(type(m) is not int or not 0 <= m < 512 for m in x) for k, x in sk.items()):
            v.err(w + " skills", "{\"<skill 0-%d>\": [motions]}" % (MAX_SKILLS - 1))
    if "shot_at" in tr and not ("skills" in tr and type(tr["shot_at"]) is float and 0 < tr["shot_at"] < 10):
        v.err(w + " shot_at", "seconds, such as 0.25, of a weapon-skill group")


def _check_trigger(v, w, tr, own):
    """A group's "trigger": how the donor's own code starts it (the design's 4.1, "Trigger kinds"). `own`: the group's
    donor states, the only targets."""
    def target(where, x):
        if _at(x) not in own:
            v.err(where, "\"@<state>\", one of the group's own states")

    kind = tr.get("kind") if isinstance(tr, dict) else None
    if kind not in TRIGGERS:
        v.err(w, "kind: one of %s" % ", ".join(TRIGGERS))
        return
    def states(where, x):
        if not (isinstance(x, list) and x and all(type(n) is int and 1 <= n <= 53 for n in x) and x == sorted(set(x))):
            v.err(where, "native states 1-53, rising, each once")
        elif any(n in OWN_STATES and n not in own for n in x):
            v.err(where, "a state %d-%d that isn't the group's own" % (OWN_STATES[0], OWN_STATES[-1]))

    need = {"press": ("kind", "button", "from"), "magnet": ("kind", "button", "to", "from", "radius", "component"),
            "guardian": ("kind", "button", "from", "souls"), "command": ("kind",), "none": ("kind",)}[kind]
    may = {"press": PLACES + ("cost_item", "ready_unchecked", "entry_yes"), "command": ("skills", "shot_at"),
           "none": ("button",)}.get(kind, ())
    if not v.keys(w, tr, need, may):
        return
    if "button" in tr:
        b = num(tr["button"])
        if b is None or not 0 < b < 0x10000 or b & (b - 1):
            v.err(w + " button", "one input bit")
    if kind == "command":
        _check_command_trigger(v, w, tr)
    elif kind == "press":
        to = [p for p in PLACES if p in tr]
        if not to or ("any" in to and len(to) > 1):
            v.err(w, "targets by place: ground, crouch, air (or any alone)")
        for p in to:
            target("%s %s" % (w, p), tr[p])
        fr = tr["from"]
        if not isinstance(fr, dict) or sorted(fr) != sorted(to):
            v.err(w + " from", "the states it starts from, for each of %s" % ", ".join(to))
        else:
            for p in to:
                states("%s from %s" % (w, p), fr[p])
            flat = [n for x in fr.values() if isinstance(x, list) for n in x if type(n) is int]
            if len(flat) != len(set(flat)):
                v.err(w + " from", "a state in two places")
        ci = tr.get("cost_item")
        if ci is not None and not (isinstance(ci, list) and len(ci) == 2 and
                                   all(type(x) is int and 0 <= x < 128 for x in ci)):
            v.err(w + " cost_item", "[item type, index]")
        ru = tr.get("ready_unchecked", [])
        if not isinstance(ru, list) or any(p not in to for p in ru):
            v.err(w + " ready_unchecked", "places of this trigger (no ctrl+596 check there)")
        if "entry_yes" in tr:
            v.int_in(w + " entry_yes", tr["entry_yes"], 0, 287)
    elif kind == "magnet":
        target(w + " to", tr["to"])
        states(w + " from", tr["from"])
        v.int_in(w + " radius", tr["radius"], 1, 255)
        v.int_in(w + " component", tr["component"], 1, 14)
    elif kind == "guardian":
        states(w + " from", tr["from"])
        souls = tr["souls"] if isinstance(tr["souls"], list) else []
        if not souls:
            v.err(w + " souls", "a list of souls with a pose")
        for i, s in enumerate(souls):
            ws = "%s souls %d" % (w, i)
            if v.keys(ws, s, ("soul", "place", "to", "reset")):
                v.int_in(ws + " soul", s["soul"], 0, 255)
                target(ws + " to", s["to"])
                if s["place"] not in ("ground", "air"):
                    v.err(ws + " place", "ground or air")
                if not isinstance(s["reset"], bool) and s["reset"] != "attack":
                    v.err(ws + " reset", "true or false (the running state's reset is called first), or \"attack\" (only when "
                                         "an attack is asked for but not begun)")


def play_indexes(p):
    """The item indexes one row of "plays" is for, of 0-255."""
    return {i for i in range(256) if (i in p["only"] if "only" in p else i not in p.get("not", []))}


def _check_plays(v, w, plays, states):
    """A cast group's "plays": which motion each item index plays in its two states, [{"state", "motion", "only" or "not":
    [indexes], "shot_at": seconds}]. shot_at: the shot leaves that long after the start, from the state's update, so an
    animation that ends before it costs the shot; without it the shot leaves at the start."""
    if not isinstance(plays, list) or not plays:
        v.err(w, "a list of {state, motion, only / not, shot_at}")
        return
    said = {}
    for p in plays:
        if not v.keys(w, p, ("state", "motion"), ("only", "not", "shot_at")):
            return
        if type(p["state"]) is not int or type(p["motion"]) is not int:
            v.err(w, "state and motion: numbers")
            return
        lists = [p[k] for k in ("only", "not") if k in p]
        if len(lists) > 1 or any(not isinstance(x, list) or not x or any(type(n) is not int or not 0 <= n < 256 for n in x) or
                                 x != sorted(set(x)) for x in lists) or not play_indexes(p):
            v.err(w, "only or not: item indexes 0-255, rising, each once")
            return
        if "shot_at" in p and not (type(p["shot_at"]) is float and 0 < p["shot_at"] < 10):
            v.err(w + " shot_at", "seconds, such as 0.25")
        said.setdefault(p["state"], []).append(p)
    for s in states:
        rows = said.pop(s["state"], [])
        if sorted(p["motion"] for p in rows) != sorted(s["motions"]):
            v.err("%s state %d" % (w, s["state"]), "one row for each of its motions %s" % s["motions"])
        seen = set()
        for p in rows:
            if seen & play_indexes(p):
                v.err("%s state %d" % (w, s["state"]), "an index with two motions")
            seen |= play_indexes(p)
    if said:
        v.err(w, "state %s is not the group's" % sorted(said, key=str)[0])


def _check_groups(v, t):
    """"groups": the mechanic groups a host of another template can take (CHARACTER_MIX_MECHANICS_DESIGN.md 4.1). What
    needs other files (the borrow data, the module's code, other templates' groups): test_groups.py."""
    gs = t["groups"]
    if not isinstance(gs, list) or not 1 <= len(gs) <= MAX_GROUPS:
        v.err("groups", "a list of 1-%d groups" % MAX_GROUPS)
        return
    good, owner = {}, {}
    cmd = {c["state"]: c for c in t.get("commands") or () if isinstance(c, dict) and type(c.get("state")) is int}
    slots = t["states"].get("slots") if isinstance(t["states"], dict) else None
    for i, g in enumerate(gs):
        if not isinstance(g, dict) or not GROUP_RE.match(str(g.get("group", ""))):
            v.err("groups %d" % i, "an object with a group name")
            continue
        w = "group " + g["group"]
        if g["group"] in good:
            v.err(w, "listed twice")
            continue
        good[g["group"]] = g
        if not v.keys(w, g, ("group", "title", "states", "tag"),
                      ("caps", "trigger", "casts", "rows", "with", "conflicts", "check", "note")):
            g["states"] = g.get("states") if isinstance(g.get("states"), list) else []
        if not isinstance(g.get("title"), str) or not g.get("title"):
            v.err(w + " title", "the name shown for it")
        if g.get("tag") not in TAGS:
            v.err(w + " tag", "one of %s" % ", ".join(TAGS))
        for s in g["states"] if isinstance(g["states"], list) else [None]:
            if not isinstance(s, dict) or not v.keys(w + " states", s, ("state", "motions"), ("remap",)):
                v.err(w + " states", "a list of {state, motions, remap}")
                continue
            n = v.int_in(w + " state", s["state"], 1, 53)
            if n in owner:
                v.err("%s state %s" % (w, n), "already in group %s" % owner[n])
            typed = isinstance(g.get("trigger"), dict) and g["trigger"].get("kind") == "command"
            if typed and (n not in cmd or len(g["states"]) != 1):
                v.err(w + " trigger", "a command group has one state, one of the template's \"commands\"")
            elif typed and ("skills" in g["trigger"]) != (cmd[n].get("kind") == "weapon_skill"):
                v.err(w + " trigger", "skills: a weapon-skill command's, and no other's")
            elif typed and "skills" in g["trigger"] and isinstance(g["trigger"]["skills"], dict) and isinstance(
                    s["motions"], list) and {str(x) for x in s["motions"]} != {
                        str(x) for k in g["trigger"]["skills"].values() for x in (k if isinstance(k, list) else [k])}:
                v.err(w + " motions", "the motions of its skills together")
            if n in (slots if isinstance(slots, list) else ()) and not typed:   # (Simon's and Maria's own command state is
                #                                                                    a script slot of theirs: built all the same)
                v.err("%s state %s" % (w, n), "a script slot of its own template")
            owner.setdefault(n, g["group"])
            m = s["motions"]
            if not isinstance(m, list) or any(type(x) is not int or not 0 <= x < 512 for x in m) or len(set(m)) != len(m):
                v.err("%s state %s motions" % (w, n), "motion ids, each once")
        if "caps" in g:
            c = v.int_in(w + " caps", g["caps"], 1, 0xFFFF)
            if c and c & ~sum(CAP_BITS):
                v.err(w + " caps", "0x%X is not a known ctrl+528 bit" % (c & ~sum(CAP_BITS)))
        if ("trigger" in g) == ("casts" in g):
            v.err(w, "either trigger or casts")
        for k, what in (("with", "groups of this template its remaps lead into"), ("conflicts", "group names")):
            x = g.get(k, [])
            if not isinstance(x, list) or any(not isinstance(y, str) or not GROUP_RE.match(y) or y == g["group"] for y in x):
                v.err("%s %s" % (w, k), what)
        r = g.get("rows", [])
        if not isinstance(r, list) or any(type(x) is not int or not 0 <= x < EQUIP_WORDS for x in r):
            v.err(w + " rows", "equipment words 0-%d" % (EQUIP_WORDS - 1))
    if v.errors:
        return
    for name, g in good.items():   # (what one group's data says about others' states)
        w = "group " + name
        own = {s["state"] for s in g["states"]}
        for x in g.get("with", []):
            if x not in good:
                v.err(w + " with", "%r is not a group of this template" % x)
        reach = own | {s["state"] for x in g.get("with", []) if x in good for s in good[x]["states"]}
        used = set()
        for s in g["states"]:
            rm = s.get("remap", {})
            ws = "%s state %d remap" % (w, s["state"])
            if not isinstance(rm, dict) or len(rm) > MAX_REMAPS:
                v.err(ws, "{\"<donor state>\": \"@<donor state>\"}, at most %d" % MAX_REMAPS)
                continue
            for a, b in rm.items():
                if num(a) not in OWN_STATES or str(num(a)) != a:
                    v.err(ws, "%r: a donor state %d-%d (the others are the same in every module)" % (
                        a, OWN_STATES[0], OWN_STATES[-1]))
                if _at(b) not in reach:
                    v.err(ws, "%r is not a state of this group or one in \"with\"" % (b,))
                used.add(_at(b))
        for x in g.get("with", []):
            if x in good and not used & {s["state"] for s in good[x]["states"]}:
                v.err(w + " with", "no remap leads into %s" % x)
        if "trigger" in g:
            _check_trigger(v, w + " trigger", g["trigger"], own)
            if not g["states"] and not (isinstance(g["trigger"], dict) and g["trigger"].get("kind") == "none" and
                                        g.get("caps")):
                v.err(w, "a group without states only sets caps (trigger none)")
        else:
            c = g["casts"]
            if v.keys(w + " casts", c, ("class", "ground", "air", "plays"), ("air_rule", "not_on")):
                v.int_in(w + " casts class", c["class"], 2, 8)
                if {c["ground"], c["air"]} != own or c["ground"] == c["air"]:
                    v.err(w + " casts", "ground and air: the group's two states")
                ar = c.get("air_rule")
                if ar is not None and not (isinstance(ar, dict) and len(ar) == 1 and set(ar) <= {"only", "not"} and
                                           all(isinstance(x, list) and x and all(type(n) is int and 0 <= n < 256 for n in x)
                                               for x in ar.values())):
                    v.err(w + " casts air_rule", "{\"only\": [indexes]} or {\"not\": [indexes]}")
                no = c.get("not_on", ["x"])
                if not (isinstance(no, list) and no and all(isinstance(x, str) and NAME_RE.match(x) for x in no) and
                        no == sorted(set(no)) and t["template"] not in no):
                    v.err(w + " casts not_on", "other templates' names, rising, each once")
                _check_plays(v, w + " casts plays", c["plays"], g["states"])


def _func(v, where, d, code):
    """A function reference {"rva", "words", "sig"} inside the module's code range."""
    if not v.keys(where, d, ("rva", "words", "sig")):
        return None
    rva = v.int_in(where + " rva", d["rva"], 0, 0xFFFFFFF)
    words = v.int_in(where + " words", d["words"], 1, 0x4000)
    if num(d["sig"]) is None or not isinstance(d["sig"], str) or not re.match(r"^0x[0-9A-F]{16}\Z", d["sig"]):
        v.err(where + " sig", "a 64-bit hex string 0x + 16 upper-case digits")
    if rva is not None and words is not None and code and not (code[0] <= rva and rva + 4 * words <= code[1]):
        v.err(where, "0x%X..0x%X is outside the module's code" % (rva, rva + 4 * words))
    if rva is not None and rva % 4:
        v.err(where, "rva 0x%X is not word-aligned" % rva)
    return rva


def validate(t):
    """Every schema problem of template `t` (a dict) as a list of strings; empty when it is valid."""
    v = _V()
    if not v.keys("template", t, TOP, OPTIONAL):
        return v.errors
    if t["schema"] != SCHEMA:
        v.err("schema", "must be %r" % SCHEMA)
    name = t["template"]
    if not isinstance(name, str) or not NAME_RE.match(name):
        v.err("template", "a lower-case name of 1-16 letters and digits")
        name = "?"
    if t["base"] != "host:%s" % name:
        v.err("base", "must be host:%s" % name)

    # module
    m = t["module"] if isinstance(t["module"], dict) else {}
    if not isinstance(t["module"], dict):
        v.err("module", "not an object")
    code = None
    image_size = None
    vt_n = num(m.get("vtable_entries")) or 0
    if m and v.keys("module", m, ("file", "package", "path", "sha256", "image_sha256", "image_base", "image_size",
                            "code_rva", "code_size", "character_id", "vtable_rva", "vtable_entries", "missing")):
        for k in ("sha256", "image_sha256"):
            if not isinstance(m[k], str) or not re.match(r"^[0-9a-f]{64}\Z", m[k]):
                v.err("module " + k, "a sha-256 in lower-case hex")
        base = v.int_in("module image_base", m["image_base"], 0x80000000, 0x9FFF0000)
        if base is not None and base % 0x10000:
            v.err("module image_base", "not a multiple of 0x10000")
        image_size = v.int_in("module image_size", m["image_size"], 0x10000, 0x200000)
        c0 = v.int_in("module code_rva", m["code_rva"], 0, 0x200000)
        cs = v.int_in("module code_size", m["code_size"], 4, 0x200000)
        if None not in (c0, cs, image_size):
            if c0 + cs > image_size:
                v.err("module", "the code range runs past the image")
            code = (c0, c0 + cs)
        v.int_in("module package", m["package"], 0, 99)
        v.int_in("module character_id", m["character_id"], 0, 255)
        v.int_in("module vtable_rva", m["vtable_rva"], 0, 0x200000)
        v.int_in("module vtable_entries", m["vtable_entries"], 145, 1024)
        if not isinstance(m["path"], str) or not re.match(r"^(dlc:\d{1,2}/)?data/player(_dll)?/[A-Za-z0-9_]+\.dll\Z",
                                                          m["path"]):
            v.err("module path", "dlc:<n>/data/player/<name>.dll or data/player(_dll)/<name>.dll (the base game's "
                                 "modules are in data/player_dll)")
        if not isinstance(m["missing"], str) or not m["missing"]:
            v.err("module missing", "the incompatibility reason shown when the module isn't installed")

    def in_image(where, rva, size=1):
        if rva is None:
            v.err(where, "not a number (an int or a \"0x...\" string)")
        elif image_size is not None and not (0 <= rva and rva + size <= image_size):
            v.err(where, "0x%X (+%d) is outside the image" % (rva, size))

    # def record
    d = t["def"]
    if v.keys("def", d, ("path", "sha256", "size", "fields"), ("cut", "record")):
        if not isinstance(d["sha256"], str) or not re.match(r"^[0-9a-f]{64}\Z", d["sha256"]):
            v.err("def sha256", "a sha-256 in lower-case hex")
        dsize = v.int_in("def size", d["size"], 8, 4096) or 0
        if "record" in d:   # (the kept record is a later one: moved up behind the count word, offsets of the moved bytes)
            rec = v.int_in("def record", d["record"], 8, max(dsize - 4, 8))
            if "cut" not in d:
                v.err("def record", "goes with cut (the kept record's end in the moved bytes)")
            dsize = dsize - (rec - 4) if rec else dsize
        if "cut" in d:   # (a file of several records: the clone keeps record 0, the bytes before cut, with count 1)
            cut = v.int_in("def cut", d["cut"], 8, max(dsize, 8))
            dsize = cut or dsize
            rc = (d["fields"] or {}).get("record_count") if isinstance(d["fields"], dict) else None
            if not (isinstance(rc, dict) and num(rc.get("offset")) == 0 and rc.get("type") == "u32"
                    and rc.get("clone", "keep") == "keep"):
                v.err("def cut", "a cut def names its record_count (+0x00, u32, keep): the clone writes 1 there")
        spans = []
        for fname, f in (d["fields"] or {}).items() if isinstance(d["fields"], dict) else []:
            w = "def field " + fname
            if not FIELD_RE.match(fname) or not v.keys(w, f, ("offset", "type", "stock"), ("clone", "tag", "note")):
                continue
            o = v.int_in(w + " offset", f["offset"], 0, 4095)
            ty = f["type"]
            mt = re.match(r"^ascii:(\d{1,2})\Z", ty) if isinstance(ty, str) else None
            n = TYPES.get(ty) if not mt else int(mt.group(1))
            if not n or ty in ("i32", "f32"):
                v.err(w + " type", "u8, u16, u32 or ascii:N (recipes' def-clone types)")
                continue
            if o is not None:
                if o + n > dsize:
                    v.err(w, "runs past the record")
                spans.append((o, o + n, fname))
            if mt:
                if not isinstance(f["stock"], str) or len(f["stock"]) >= n:
                    v.err(w + " stock", "a string shorter than its field")
            elif num(f["stock"]) is None or not 0 <= num(f["stock"]) < 1 << (8 * n):
                v.err(w + " stock", "a number that fits %s" % ty)
            if "clone" in f and f["clone"] not in ("seat", "mod", "keep") and not (
                    isinstance(f["clone"], str) and "{seat}" in f["clone"]):
                v.err(w + " clone", "seat, mod, keep or a per-seat pattern with {seat}")
            if mt and isinstance(f.get("clone"), str) and "{seat}" in f["clone"]:
                for s in SEATS:
                    if len(seat_value(f["clone"], s)) >= n:
                        v.err(w + " clone", "seat %d's value doesn't fit %d bytes with its NUL" % (s, n))
        spans.sort()
        for a, b in zip(spans, spans[1:]):
            if b[0] < a[1]:
                v.err("def fields", "%s and %s overlap" % (a[2], b[2]))

    if "equipment" in t:
        _check_equipment(v, t)
    if "base_id_sites" in t:
        _check_id_sites(v, t["base_id_sites"])
    if "commands" in t:
        _check_commands(v, t)
    if "groups" in t:
        _check_groups(v, t)

    # objects
    objs = t["objects"]
    if isinstance(objs, dict) and v.keys("objects", objs, ("entity",), [k for k in objs if k != "entity"]):
        for oname, o in objs.items():
            w = "object " + oname
            if not FIELD_RE.match(oname) or not v.keys(w, o, ("kind", "note"), ("from", "at")):
                continue
            if o["kind"] not in OBJECT_KINDS:
                v.err(w + " kind", "entity or pointer")
            elif o["kind"] == "pointer":
                if o.get("from") not in objs or o.get("from") == oname:
                    v.err(w + " from", "another object's name")
                v.int_in(w + " at", o.get("at"), 0, 0xFFFF)
        # no cycles
        for oname in objs:
            seen, cur = set(), oname
            while isinstance(objs.get(cur), dict) and objs[cur].get("kind") == "pointer" and cur not in seen:
                seen.add(cur)
                cur = objs[cur].get("from")
            if cur in seen:
                v.err("object " + oname, "its pointer chain loops")
    elif not isinstance(objs, dict):
        v.err("objects", "not an object")
        objs = {}

    # fields
    fields = t["fields"] if isinstance(t["fields"], dict) else {}
    if not isinstance(t["fields"], dict):
        v.err("fields", "not an object")
    for fname, f in fields.items():
        w = "field " + fname
        if not FIELD_RE.match(fname):
            v.err(w, "name: lower-case letters, digits and _")
            continue
        if not isinstance(f, dict):
            v.err(w, "not an object")
            continue
        if "derived" in f:
            if v.keys(w, f, ("derived", "access", "tag"), ("note", "check")):
                dv = f["derived"]
                if not v.keys(w + " derived", dv, ("field",), ("in", "is")):
                    continue
                if dv["field"] not in fields or "derived" in fields.get(dv["field"], {}):
                    if dv["field"] != "seat_id":
                        v.err(w + " derived", "names a stored field")
                if ("in" in dv) == ("is" in dv):
                    v.err(w + " derived", "exactly one of in (a list of values) or is (seat_id's seat test)")
                if f["access"] != "read":
                    v.err(w, "a derived field is read-only")
        elif v.keys(w, f, ("object", "offset", "type", "access", "tag"), ("range", "default", "note", "check")):
            if f["object"] not in objs:
                v.err(w + " object", "unknown object %r" % f["object"])
            v.int_in(w + " offset", f["offset"], 0, 0xFFFF)
            if f["type"] not in TYPES:
                v.err(w + " type", "one of %s" % ", ".join(TYPES))
            if f["access"] == "owner_write":
                r = f.get("range")
                if not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                                    for x in r) and r[0] < r[1]):
                    v.err(w + " range", "an owner-writable field needs [lo, hi]")
                elif "default" in f and not r[0] <= f["default"] <= r[1]:
                    v.err(w + " default", "outside its range")
        else:
            continue
        if f.get("access") not in ACCESS:
            v.err(w + " access", "read or owner_write")
        if f.get("tag") not in TAGS:
            v.err(w + " tag", "one of %s" % ", ".join(TAGS))
        if f.get("tag") == "inferred" and not f.get("check"):
            v.err(w, "an inferred field names its owed check")
    absent = t["absent"] if isinstance(t["absent"], dict) else {}
    for k in SPEC_READ:
        if k not in fields and k not in absent:
            v.err("fields", "spec v0.23 D's read-only %s is neither a field nor in absent" % k)
        if k in fields and fields[k].get("access") != "read":
            v.err("field " + k, "read-only in spec v0.23 D")
    for k, why in absent.items():
        if k in fields:
            v.err("absent " + k, "is also a field")
        if not isinstance(why, str) or not why:
            v.err("absent " + k, "give the reason")

    # move
    mv = t["move"] if isinstance(t["move"], dict) else {}
    for k in SPEC_MOVE:
        if k not in mv:
            v.err("move", "spec v0.23 D's move.%s is missing" % k)
    for k, e in mv.items():
        w = "move " + k
        if k not in SPEC_MOVE:
            v.err(w, "not a spec v0.23 D movement field")
            continue
        if not isinstance(e, dict) or e.get("kind") not in ("scale", "air_jump_counter"):
            v.err(w, "kind scale or air_jump_counter")
            continue
        if e["kind"] == "scale":
            if v.keys(w, e, ("kind", "field", "range", "apply", "tag"), ("note", "check")):
                f = fields.get(e["field"])
                if not f or f.get("access") != "owner_write" or "default" not in f:
                    v.err(w + " field", "an owner-writable field with a default")
                r = e["range"]
                if not (isinstance(r, list) and len(r) == 2 and 0 < r[0] <= 1 <= r[1]):
                    v.err(w + " range", "[lo, hi] with 0 < lo <= 1 <= hi (1 is the native value)")
                elif f and isinstance(f.get("range"), list) and "default" in f:
                    lo, hi = sorted((f["default"] * r[0], f["default"] * r[1]))
                    if lo < f["range"][0] - 1e-6 or hi > f["range"][1] + 1e-6:
                        v.err(w, "its scaled range leaves field %s's range" % e["field"])
                if e["apply"] not in ("spawn_and_write", "before_update"):
                    v.err(w + " apply", "spawn_and_write or before_update")
        else:
            if v.keys(w, e, ("kind", "range", "native", "used_field", "take_off_states", "air_jump_state",
                             "reset_states", "tag"), ("note", "check")):
                r = e["range"]
                if not (isinstance(r, list) and len(r) == 2 and all(isinstance(x, int) for x in r) and 0 <= r[0] <= e["native"] <= r[1] <= 8):
                    v.err(w + " range", "[lo, hi] integers around native, at most 8")
                if fields.get(e["used_field"], {}).get("access") != "read":
                    v.err(w + " used_field", "a read-only field (the engine writes it, scripts don't)")
                nat = (t["states"].get("native") or {}) if isinstance(t["states"], dict) else {}
                ids = [e["air_jump_state"]] + list(e["take_off_states"] if isinstance(e["take_off_states"], list) else [None]) \
                    + list(e["reset_states"] if isinstance(e["reset_states"], list) else [None])
                if any(str(x) not in nat for x in ids):
                    v.err(w, "its states must be native states in states.native (the engine hooks their enters)")
        if e.get("tag") not in TAGS:
            v.err(w + " tag", "one of %s" % ", ".join(TAGS))
        if e.get("tag") == "inferred" and not e.get("check"):
            v.err(w, "an inferred entry names its owed check")

    # states
    st = t["states"]
    native_ids = set()
    slots = []
    count = 0
    if v.keys("states", st, ("count", "valid", "idle", "fall", "death", "hurt", "landing", "native_attack", "slots",
                             "slot_object", "exit_by_engine", "native"), ("note",)):
        count = v.int_in("states count", st["count"], 2, 256) or 0
        vr = st["valid"]
        if not (isinstance(vr, list) and len(vr) == 2 and num(vr[0]) == 1 and num(vr[1]) == count - 1):
            v.err("states valid", "[1, count - 1] (setState refuses 0 and count)")
        nat = st["native"] if isinstance(st["native"], dict) else {}
        for sid, row in nat.items():
            i = num(sid) if re.match(r"^[1-9][0-9]*\Z", str(sid)) else None
            w = "states native " + str(sid)
            if i is None or not 1 <= i < count:
                v.err(w, "not a valid state id")
                continue
            native_ids.add(i)
            if v.keys(w, row, ("name", "enter", "update", "exit"), ("tag", "note")):
                for part in ("enter", "update", "exit"):
                    _func(v, w + " " + part, row[part], code)
        for k in ("idle", "fall", "death"):
            if num(st[k]) not in native_ids:
                v.err("states " + k, "a native state listed in states.native")
        for k in ("hurt", "landing", "native_attack"):
            if not isinstance(st[k], list) or not st[k] or any(num(x) not in native_ids for x in st[k]):
                v.err("states " + k, "a list of native states listed in states.native")
        slots = st["slots"] if isinstance(st["slots"], list) else []
        if len(slots) < K_MIN:
            v.err("states slots", "at least %d slots (CH-3)" % K_MIN)
        if len(set(slots)) != len(slots):
            v.err("states slots", "a slot is listed twice")
        for s in slots:
            if not isinstance(s, int) or isinstance(s, bool) or not 1 <= s < count:
                v.err("states slots", "%r is not a valid state id" % (s,))
        so = st["slot_object"]
        if v.keys("states slot_object", so, ("states", "size", "vtable_rva", "alloc_word_rva", "free_word_rva",
                                             "words", "make_after", "note")):
            made = so["states"] if isinstance(so["states"], list) else []
            for s in made:
                if s not in slots:
                    v.err("states slot_object states", "%r is not a slot" % (s,))
                if s in native_ids:
                    v.err("states slot_object states", "%r has a native state object" % (s,))
            for s in slots:
                if s not in made and s not in native_ids:
                    v.err("states slots", "slot %r has neither a native state object nor an engine-made one" % s)
            v.int_in("states slot_object size", so["size"], 20, 256)
            in_image("states slot_object vtable_rva", num(so["vtable_rva"]), 20)
            in_image("states slot_object alloc_word_rva", num(so["alloc_word_rva"]), 4)
            in_image("states slot_object free_word_rva", num(so["free_word_rva"]), 4)
            if isinstance(so["words"], dict):
                for off, what in so["words"].items():
                    o = num(off)
                    if o is None or o % 4 or not 4 <= o < (num(so["size"]) or 0):
                        v.err("states slot_object words", "offset %r is not a word inside the object" % off)
                    if what not in ("ctrl", "body", "input", "zero"):
                        v.err("states slot_object words", "%r: ctrl, body, input or zero" % what)
            else:
                v.err("states slot_object words", "not an object")
        if st["exit_by_engine"] is not True:
            v.err("states exit_by_engine", "true: a normal state change never calls exit (H1 §4.1)")

    # native_off
    groups = set()
    for i, g in enumerate(t["native_off"] if isinstance(t["native_off"], list) else []):
        w = "native_off %d" % i
        if not isinstance(g, dict) or not GROUP_RE.match(str(g.get("group", ""))):
            v.err(w, "an object with a group name")
            continue
        w = "native_off " + g["group"]
        if g["group"] in groups:
            v.err(w, "listed twice")
        groups.add(g["group"])
        if "suppress_pressed" in g:
            if v.keys(w, g, ("group", "suppress_pressed", "buttons", "tag"), ("note", "check", "also_stops",
                                                                              "required")):
                b = v.int_in(w + " suppress_pressed", g["suppress_pressed"], 1, 0xFFFF)
                if not isinstance(g["buttons"], list) or not g["buttons"]:
                    v.err(w + " buttons", "a list of button names")
                if any(num(x) not in native_ids for x in g.get("also_stops", [])):
                    v.err(w + " also_stops", "native states")
        elif "redirect_state" in g:
            if v.keys(w, g, ("group", "redirect_state", "hook", "tag"), ("note", "check", "required")):
                r = g["redirect_state"]
                if not (isinstance(r, dict) and num(r.get("from")) in native_ids and num(r.get("to")) in native_ids):
                    v.err(w + " redirect_state", "{from, to}: native states")
        elif "clear_bits" in g:   # (the engine clears bits of a field once, e.g. Soma's guardian capability after init)
            if v.keys(w, g, ("group", "clear_bits", "tag"), ("note", "check", "required", "free_in_openhod")):
                cb = g["clear_bits"]
                if v.keys(w + " clear_bits", cb, ("object", "offset", "type", "bits", "when")):
                    if cb["object"] not in (objs if isinstance(objs, dict) else {}):
                        v.err(w + " clear_bits object", "unknown object %r" % (cb["object"],))
                    v.int_in(w + " clear_bits offset", cb["offset"], 0, 0xFFFF)
                    if cb["type"] not in ("u8", "u16", "u32"):
                        v.err(w + " clear_bits type", "u8, u16 or u32")
                    else:
                        v.int_in(w + " clear_bits bits", cb["bits"], 1, (1 << (8 * TYPES[cb["type"]])) - 1)
                    if cb["when"] != "after_init":
                        v.err(w + " clear_bits when", "after_init (when the engine makes the slot objects)")
        else:
            v.err(w, "suppress_pressed, redirect_state or clear_bits")
        if "required" in g and (not isinstance(g["required"], str) or not g["required"]):
            v.err(w + " required", "the reason the group is always off (a mod can't turn it back on)")
        if "free_in_openhod" in g and (g["free_in_openhod"] is not True or "required" not in g):   # (OpenHoD: a group like any other)
            v.err(w + " free_in_openhod", "true, on a required group")
        if g.get("tag") not in TAGS:
            v.err(w + " tag", "one of %s" % ", ".join(TAGS))

    # patches
    pnames, pspans = set(), []
    for i, p in enumerate(t["patches"] if isinstance(t["patches"], list) else []):
        w = "patch %s" % (p.get("name", i) if isinstance(p, dict) else i)
        if not isinstance(p, dict):
            v.err(w, "not an object")
            continue
        if not FIELD_RE.match(str(p.get("name", ""))) or p["name"] in pnames:
            v.err(w, "a unique patch name")
        pnames.add(p.get("name"))
        kind = p.get("kind")
        r0 = num(p.get("rva"))
        spans = []   # (rva, size, lies in the code)
        if kind in ("id_function", "id_stub"):
            spans.append((r0, 8, True))
        elif kind == "string":
            spans.append((r0, num(p.get("room")) or 1, False))
        if kind == "id_stub" and isinstance(p.get("entries"), list) and num(m.get("vtable_rva")) is not None:
            spans += [(num(m["vtable_rva"]) + 4 * e, 4, False) for e in p["entries"] if isinstance(e, int)]
        if kind == "string_prefix" and isinstance(p.get("rvas"), list) and isinstance(p.get("stock"), str):
            spans += [(num(r), len(p["stock"]), False) for r in p["rvas"]]
        if kind == "vtable_word" and isinstance(p.get("entry"), int) and num(m.get("vtable_rva")) is not None:
            spans.append((num(m["vtable_rva"]) + 4 * p["entry"], 4, False))
        if kind in ("imm16", "word") and isinstance(p.get("rvas"), list):
            spans += [(num(r), 4, True) for r in p["rvas"]]
        if kind == "weapon_art":
            spans.append((r0, num(p.get("room")) or 1, False))
            if isinstance(p.get("drive"), dict):
                spans.append((num(p["drive"].get("rva")), 4, True))
        for r, size, want_code in spans:
            if r is None:
                continue
            for a, b, n, _imm in pspans:
                if r < b and a < r + size:
                    v.err(w, "overlaps patch %s" % n)
            pspans.append((r, r + size, p.get("name"), kind in ("imm16", "word") or (kind == "weapon_art" and want_code)))
            in_code = bool(code) and r < code[1] and code[0] < r + size
            if want_code != in_code and code:
                v.err(w + " rva", "0x%X: an id function, stub, imm16 or word patch lies in the code, a string or vtable word "
                                 "outside it" % r)

        def id_words(where, hx, want_id=None):
            """hx: 8 bytes as hex that must be li r3,<id>; blr (with id want_id when given)."""
            if not isinstance(hx, str) or not re.match(r"^[0-9a-f]{16}\Z", hx):
                v.err(where, "8 bytes as hex (li r3,<id>; blr)")
            elif int(hx[:8], 16) & 0xFFFF0000 != 0x38600000 or hx[8:] != "4e800020":
                v.err(where, "not li r3,<id>; blr")
            elif want_id is not None and int(hx[4:8], 16) != want_id:
                v.err(where, "answers another id than module.character_id")

        def entries_ok(where, es):
            if not (isinstance(es, list) and es and all(isinstance(e, int) and not isinstance(e, bool)
                                                        and 0 <= e < vt_n for e in es)):
                v.err(where, "a list of vtable entries below module.vtable_entries (%d)" % vt_n)

        if kind == "id_function":
            if v.keys(w, p, ("name", "kind", "rva", "entries", "stock", "tag"), ("note",)):
                in_image(w + " rva", num(p["rva"]), 8)
                entries_ok(w + " entries", p["entries"])
                id_words(w + " stock", p["stock"], num(m.get("character_id")))
        elif kind == "id_stub":
            # (the module's id function is shared by other users, Soma's: the seat's id goes into a private stub in an
            # unused gap, and the id entries are pointed at it; the shared function stays as it is)
            if v.keys(w, p, ("name", "kind", "rva", "stock", "entries", "shared_rva", "shared_stock", "tag"), ("note",)):
                in_image(w + " rva", num(p["rva"]), 8)
                if r0 is not None and r0 % 4:
                    v.err(w + " rva", "not word-aligned")
                if p["stock"] != "0" * 16:
                    v.err(w + " stock", "the gap's 8 stock bytes are zero (an unused gap)")
                entries_ok(w + " entries", p["entries"])
                sr = num(p["shared_rva"])
                if code and (sr is None or sr % 4 or not code[0] <= sr < code[1] - 4):
                    v.err(w + " shared_rva", "the shared id function, inside the code")
                elif sr is not None and r0 is not None and sr < r0 + 8 and r0 < sr + 8:
                    v.err(w + " shared_rva", "the stub may not overlap the shared function")
                id_words(w + " shared_stock", p["shared_stock"], num(m.get("character_id")))
        elif kind == "string":
            if v.keys(w, p, ("name", "kind", "rva", "stock", "room", "value", "tag"),
                      ("note", "check", "used_by", "placeholder")):
                ph = p.get("placeholder")
                if ph is not None and (not isinstance(ph, str) or "{seat}" in ph or not ph.startswith("data/") or
                                       not all(32 < ord(c) < 127 for c in ph)):
                    v.err(w + " placeholder", "the file name a mod carries the file under (data/..., no {seat})")
                rva, room = num(p["rva"]), num(p["room"])
                in_image(w + " rva", rva, room or 1)
                if not isinstance(p["stock"], str) or not isinstance(p["value"], str) or room is None:
                    v.err(w, "stock and value strings and a room")
                    continue
                if len(p["stock"]) + 1 > room:
                    v.err(w, "the stock string and its NUL don't fit the room")
                if "{seat}" not in p["value"]:
                    v.err(w + " value", "a per-seat pattern with {seat}")
                for s in SEATS:
                    val = seat_value(p["value"], s)
                    if len(val) + 1 > room:
                        v.err(w + " value", "seat %d's %r and its NUL don't fit %d bytes" % (s, val, room))
                    if not all(32 < ord(c) < 127 for c in val):
                        v.err(w + " value", "printable ASCII without spaces")
        elif kind == "string_prefix":
            # (many strings sharing one prefix, Soma's voice cue names: each one's prefix is renamed in place, to the
            # same length, so every string and every pointer to it stays where it is)
            if v.keys(w, p, ("name", "kind", "stock", "value", "table_rva", "table_count", "rvas", "tag"),
                      ("note", "check", "used_by")):
                if not isinstance(p["stock"], str) or not isinstance(p["value"], str) or not p["stock"]:
                    v.err(w, "stock and value prefixes")
                    continue
                if "{seat}" not in p["value"]:
                    v.err(w + " value", "a per-seat pattern with {seat}")
                for s in SEATS:
                    val = seat_value(p["value"], s)
                    if len(val) != len(p["stock"]):
                        v.err(w + " value", "seat %d's prefix %r is not as long as %r" % (s, val, p["stock"]))
                    if not all(32 < ord(c) < 127 for c in val):
                        v.err(w + " value", "printable ASCII without spaces")
                tc = v.int_in(w + " table_count", p["table_count"], 1, 4096)
                tr = num(p["table_rva"])
                in_image(w + " table_rva", tr, 4 * (tc or 1))
                rs = p["rvas"]
                if not isinstance(rs, list) or not rs or any(num(r) is None for r in rs) or \
                        len({num(r) for r in rs}) != len(rs):
                    v.err(w + " rvas", "a list of the strings' rvas, each once")
                else:
                    for r in rs:
                        in_image(w + " rvas", num(r), len(p["stock"]))
        elif kind == "vtable_word":
            # (one vtable entry pointed at another constant answer already in the module's code, Soma's entry 147:
            # stock 0 = a base-game character, files from the game; 1 = the player's package drive goes in front of
            # the body sprite and voice bank paths. Both words are absolute: image base + rva)
            if v.keys(w, p, ("name", "kind", "entry", "stock_rva", "stock_code", "new_rva", "new_code", "used_by",
                             "tag"), ("note", "check")):
                entries_ok(w + " entry", [p["entry"]])
                for k in ("stock", "new"):
                    r = num(p[k + "_rva"])
                    if code and (r is None or r % 4 or not code[0] <= r <= code[1] - 8):
                        v.err(w + " %s_rva" % k, "a 2-word function inside the code, word-aligned")
                    id_words(w + " %s_code" % k, p[k + "_code"])
                if num(p["stock_rva"]) is not None and num(p["stock_rva"]) == num(p["new_rva"]):
                    v.err(w + " new_rva", "the same as stock_rva")
                if not isinstance(p["used_by"], str) or not p["used_by"]:
                    v.err(w + " used_by", "what reads the entry")
        elif kind == "imm16":
            # (instructions whose 16-bit immediate names something per host: Shanoa's six cmplwi r11,0xF compare the
            # weapon index with her own Confodere's; the host's own weapon row has another index. Each word's
            # opcode and registers stay, only the immediate takes the value; fingerprints are taken over the stock
            # immediate, check_image)
            if v.keys(w, p, ("name", "kind", "rvas", "stock", "value", "used_by", "tag"), ("note", "check")):
                rs = p["rvas"]
                if not isinstance(rs, list) or not rs or any(num(r) is None for r in rs) or                         len({num(r) for r in rs}) != len(rs) or len(rs) > 32:
                    v.err(w + " rvas", "a list of 1 to 32 instruction rvas, each once")
                else:
                    for r in rs:
                        if num(r) % 4:
                            v.err(w + " rvas", "0x%X is not word-aligned" % num(r))
                st = p["stock"]
                if not isinstance(st, str) or not re.match(r"^[0-9a-f]{8}\Z", st):
                    v.err(w + " stock", "the instruction word as 8 hex digits")
                elif int(st, 16) >> 26 not in IMM16_OPS:
                    v.err(w + " stock", "a %s word (opcode %s)" % ("/".join(IMM16_OPS.values()),
                                                                   ", ".join(map(str, IMM16_OPS))))
                if p["value"] not in IMM16_VALUES:
                    v.err(w + " value", "one of %s" % ", ".join(IMM16_VALUES))
                if not isinstance(p["used_by"], str) or not p["used_by"]:
                    v.err(w + " used_by", "what reads the immediate")
        elif kind == "word":
            # (instructions replaced whole by one fixed instruction, the same for every seat: Getsu's three shot
            # requests load the weapon index from ctrl+312, and his wave's shot DLL is found by (10, 144), so the host's
            # request names 144 itself, li r4,0x90; fingerprints are taken over the stock word, check_image)
            if v.keys(w, p, ("name", "kind", "rvas", "stock", "new", "used_by", "tag"), ("note", "check")):
                rs = p["rvas"]
                if not isinstance(rs, list) or not rs or any(num(r) is None for r in rs) or \
                        len({num(r) for r in rs}) != len(rs) or len(rs) > 32:
                    v.err(w + " rvas", "a list of 1 to 32 instruction rvas, each once")
                else:
                    for r in rs:
                        if num(r) % 4:
                            v.err(w + " rvas", "0x%X is not word-aligned" % num(r))
                for k in ("stock", "new"):
                    x = p[k]
                    if not isinstance(x, str) or not re.match(r"^[0-9a-f]{8}\Z", x):
                        v.err(w + " " + k, "the instruction word as 8 hex digits")
                    elif int(x, 16) >> 26 in WORD_NO_OPS:
                        v.err(w + " " + k, "a branch (%s) is never replaced or written" % WORD_NO_OPS[int(x, 16) >> 26])
                if p["stock"] == p["new"]:
                    v.err(w + " new", "the same as stock")
                if not isinstance(p["used_by"], str) or not p["used_by"]:
                    v.err(w + " used_by", "what runs the instruction")
        elif kind == "weapon_art":
            # (a module's own weapon-art path, Julius's entry 152 with r5 != 0: the exe loads it once per player for its
            # whip components (chain links, Magnes swing) from the base data, since the module stores *r4 = 0. A host
            # whose package carries its own weapon art gets that file's path, and the drive word stores 1 instead, so
            # the exe puts the package's device in front, as for the body sprite. The value is the package's sprite id
            # (WEAPON_ART_VALUE, playerhost.host_values); unknown, both keep their stock bytes)
            if v.keys(w, p, ("name", "kind", "rva", "stock", "room", "value", "drive", "needs", "used_by", "tag"),
                      ("note", "check")):
                rva, room = num(p["rva"]), num(p["room"])
                in_image(w + " rva", rva, room or 1)
                if not isinstance(p["stock"], str) or not isinstance(p["value"], str) or room is None:
                    v.err(w, "stock and value strings and a room")
                else:
                    if len(p["stock"]) + 1 > room:
                        v.err(w, "the stock string and its NUL don't fit the room")
                    if p["value"].count("{sprite}") != 1 or "{seat}" in p["value"]:
                        v.err(w + " value", "a path with one {sprite} (the sprite id, 2 hex digits)")
                    else:
                        val = weapon_art_path(p, 0xAB)
                        if len(val) + 1 > room or not val.startswith("data/") or \
                                not all(32 < ord(c) < 127 for c in val):
                            v.err(w + " value", "a data/... path of printable ASCII that fits the room with its NUL")
                d = p["drive"]
                if v.keys(w + " drive", d, ("rva", "stock", "new")):   # (the instruction that stores the drive byte)
                    if num(d["rva"]) is None or num(d["rva"]) % 4:
                        v.err(w + " drive rva", "a word-aligned instruction rva")
                    else:
                        in_image(w + " drive rva", num(d["rva"]), 4)
                    for k in ("stock", "new"):
                        x = d[k]
                        if not isinstance(x, str) or not re.match(r"^[0-9a-f]{8}\Z", x):
                            v.err(w + " drive " + k, "the instruction word as 8 hex digits")
                        elif int(x, 16) >> 26 in WORD_NO_OPS:
                            v.err(w + " drive " + k, "a branch is never replaced or written")
                    if d["stock"] == d["new"]:
                        v.err(w + " drive new", "the same as stock")
                nd = p["needs"]
                if not isinstance(nd, dict) or set(nd) != {"anims", "frames"}:
                    v.err(w + " needs", "{anims, frames}: the least the package's .opd must have (what the exe's "
                                        "components draw from the stock art)")
                else:
                    v.int_in(w + " needs anims", nd["anims"], 1, 255)
                    v.int_in(w + " needs frames", nd["frames"], 1, 4096)
                if not isinstance(p["used_by"], str) or not p["used_by"]:
                    v.err(w + " used_by", "what reads the path")
        else:
            v.err(w, "kind id_function, id_stub, string, string_prefix, vtable_word, imm16, word or weapon_art")
    if sum(1 for p in (t["patches"] if isinstance(t["patches"], list) else [])
           if isinstance(p, dict) and p.get("kind") in ("id_function", "id_stub")) != 1:
        v.err("patches", "exactly one id_function or id_stub (the seat's id)")
    if sum(1 for p in (t["patches"] if isinstance(t["patches"], list) else [])
           if isinstance(p, dict) and p.get("kind") == "weapon_art") > 1:
        v.err("patches", "at most one weapon_art (one value per build)")

    # hooks (catalogue entries)
    hook_names = set()
    for i, h in enumerate(t["hooks"] if isinstance(t["hooks"], list) else []):
        if not isinstance(h, dict) or not FIELD_RE.match(str(h.get("name", ""))):
            v.err("hook %d" % i, "an object with a name")
            continue
        w = "hook " + h["name"]
        if h["name"] in hook_names:
            v.err(w, "listed twice")
        hook_names.add(h["name"])
        k = h.get("kind")
        if not isinstance(h.get("answerable"), bool):
            v.err(w + " answerable", "true or false (v0.19: every entry records it)")
        elif h["answerable"] and k in ("table", "state"):
            v.err(w + " answerable", "a %s entry is never answered (motions data writes tables; state hooks run beside)" % k)
        if k in ("command", "slot") and num(h.get("entry")) is not None and not 0 <= num(h["entry"]) < vt_n:
            v.err(w + " entry", "past the vtable's %d entries" % vt_n)
        if k in ("command", "slot") and (num(h.get("vtable_rva")) is None or num(h.get("vtable_rva")) != num(m.get("vtable_rva"))):
            v.err(w + " vtable_rva", "must be module.vtable_rva (the player vtable its entry indexes)")
        common = ("name", "kind", "tag", "side_effects", "answerable")
        opt = ("note", "check", "context_current", "owner_only")
        if k == "state_replace":
            if v.keys(w, h, common + ("state", "serves", "vtable_rva", "functions", "direct_calls"), opt):
                if num(h["state"]) not in native_ids:
                    v.err(w + " state", "a native state")
                if isinstance(h["serves"], list) and len(set(map(str, h["serves"]))) != len(h["serves"]):
                    v.err(w + " serves", "a state listed twice")
                if not isinstance(h["serves"], list) or any(s not in slots and s != num(h["state"]) for s in h["serves"]):
                    v.err(w + " serves", "the state and/or script-state slots")
                if h["direct_calls"] != 0:
                    v.err(w + " direct_calls", "0: SetFunction can only replace functions the code reaches indirectly")
                fs = h["functions"]
                if v.keys(w + " functions", fs, ("enter", "update", "exit")):
                    row = (st.get("native") or {}).get(str(num(h["state"]))) if isinstance(st, dict) else None
                    for part in ("enter", "update", "exit"):
                        _func(v, "%s %s" % (w, part), fs[part], code)
                        if isinstance(row, dict) and row.get(part) != fs[part]:
                            v.err(w + " " + part, "differs from states.native's")
                if h.get("context_current") is not True:
                    v.err(w, "context_current true (a function entry is a call boundary, spec v0.23 C)")
                so_ = st.get("slot_object") if isinstance(st, dict) else None
                if (isinstance(so_, dict) and isinstance(h["serves"], list) and any(s in so_.get("states", []) for s in h["serves"])
                        and num(so_.get("vtable_rva")) != num(h["vtable_rva"])):
                    v.err(w + " vtable_rva", "the engine-made slot objects take another vtable (states.slot_object)")
                in_image(w + " vtable_rva", num(h["vtable_rva"]), 12)
        elif k == "command":
            if v.keys(w, h, common + ("vtable_rva", "entry", "function", "shape", "native"), opt):
                v.int_in(w + " entry", h["entry"], 0, 1023)
                _func(v, w + " function", h["function"], code)
        elif k == "slot":
            if v.keys(w, h, common + ("vtable_rva", "entry", "stock_rva", "answers"), opt):
                v.int_in(w + " entry", h["entry"], 0, 1023)
                if not isinstance(h["answers"], dict) or not h["answers"]:
                    v.err(w + " answers", "{name: rva of an existing function}")
                else:
                    for an, ar in h["answers"].items():
                        if not isinstance(ar, dict):
                            v.err(w + " answers " + an, "a function reference")
                        else:
                            _func(v, "%s answer %s" % (w, an), ar, code)
                r = num(h["stock_rva"])
                if code and (r is None or not code[0] <= r < code[1]):
                    v.err(w + " stock_rva", "inside the code")
        elif k == "table":
            if v.keys(w, h, common + ("rva", "entry_size", "count", "player_copy", "copied_by_entry", "writable"),
                      opt + ("free",)):
                es = v.int_in(w + " entry_size", h["entry_size"], 1, 64)
                cn = v.int_in(w + " count", h["count"], 1, 4096)
                fr = h.get("free")
                if fr is not None and (h["name"] != "motions" or es != 8 or h["writable"] is not True):
                    v.err(w + " free", "only the motions table (8-byte entries, writable) lists free ids")
                elif fr is not None and (not isinstance(fr, list) or not 1 <= len(fr) <= MAX_FREE_MOTIONS or
                                         len(set(map(str, fr))) != len(fr) or
                                         any(not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < (cn or 0)
                                             for i in fr)):
                    v.err(w + " free", "1 to %d distinct motion ids below count" % MAX_FREE_MOTIONS)
                if es and cn:
                    in_image(w, num(h["rva"]), es * cn)
                    r0 = num(h["rva"])
                    if r0 is not None:
                        if code and r0 < code[1] and code[0] < r0 + es * cn:
                            v.err(w, "a table lies in the code")
                        for a, b, n, _imm in pspans:
                            if r0 < b and a < r0 + es * cn:
                                v.err(w, "overlaps patch %s" % n)
                if not isinstance(h["writable"], bool):
                    v.err(w + " writable", "true or false")
                if h["player_copy"] is not None:
                    v.int_in(w + " player_copy", h["player_copy"], 0, 0xFFFF)
                if h["copied_by_entry"] is not None and not (isinstance(h["copied_by_entry"], int)
                                                             and not isinstance(h["copied_by_entry"], bool)
                                                             and 0 <= h["copied_by_entry"] < vt_n):
                    v.err(w + " copied_by_entry", "a ctrl vtable entry below %d, or null" % vt_n)
                if h["writable"] is True and (h["player_copy"] is None or h["copied_by_entry"] is None):
                    v.err(w, "a writable table names its per-player copy and the entry that makes it")
        elif k == "state":
            if v.keys(w, h, common + ("states", "enter"), opt):
                ids = h["states"] if isinstance(h["states"], list) else []
                if not ids or any(num(x) not in native_ids for x in ids):
                    v.err(w + " states", "native states")
                if isinstance(st, dict) and isinstance(st.get("native"), dict):
                    enters = {json.dumps(st["native"].get(str(x), {}).get("enter"), sort_keys=True) for x in ids}
                    if len(enters) != 1:
                        v.err(w, "the states don't share one enter function (a state hook is per function)")
                    elif enters != {json.dumps(h["enter"], sort_keys=True)}:
                        v.err(w + " enter", "differs from states.native's")
                _func(v, w + " enter", h["enter"], code)
        else:
            v.err(w + " kind", "one of %s" % ", ".join(KINDS))
            continue
        if h.get("tag") not in TAGS:
            v.err(w + " tag", "one of %s" % ", ".join(TAGS))
        if not isinstance(h.get("side_effects"), list):
            v.err(w + " side_effects", "a list (empty for none)")
    for g in (t["native_off"] if isinstance(t["native_off"], list) else []):
        if isinstance(g, dict) and "hook" in g and g["hook"] not in hook_names:
            v.err("native_off " + str(g.get("group")), "hook %r isn't in hooks" % g["hook"])

    # events
    ev = t["events"]
    if isinstance(ev, dict):
        for k in ("character_spawn", "land", "hurt_react"):
            if k not in ev:
                v.err("events", "%s is missing (spec v0.23 E)" % k)
        for k, e in ev.items():
            if not isinstance(e, dict) or not isinstance(e.get("supported"), bool):
                v.err("event " + k, "an object with supported true/false")
            elif any(x not in hook_names for x in e.get("hooks", [])):
                v.err("event " + k, "a hook in %r isn't in hooks" % (e.get("hooks"),))
            elif not e["supported"] and not e.get("why"):
                v.err("event " + k, "an unsupported event gives why")
    else:
        v.err("events", "not an object")

    # no patch inside a fingerprinted function (a seat clone's own fingerprints would then fail)
    if not v.errors:
        for where, f in _funcs(t):
            a = num(f["rva"])
            for p0, p1, n, imm in pspans:
                if not imm and p0 < a + 4 * f["words"] and a < p1:   # (an imm16 word is fingerprinted as stock)
                    v.err("patch " + str(n), "lies inside the fingerprinted %s" % where)

    # owed checks: every check named anywhere is listed
    checks = t["checks"] if isinstance(t["checks"], dict) else {}
    named = set()

    def walk(o):
        if isinstance(o, dict):
            for kk, vv in o.items():
                if kk == "check" and isinstance(vv, str):
                    named.add(vv)
                else:
                    walk(vv)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk({k: t[k] for k in TOP + ("groups",) if k != "checks" and k in t})
    for c in sorted(named - set(checks)):
        v.err("checks", "%s is named but not described" % c)
    for c, desc in checks.items():
        if not isinstance(desc, dict) or not desc.get("do") or not desc.get("expect") or not desc.get("needs"):
            v.err("check " + c, "{needs, do, expect}")
    return v.errors


# ---------------------------------------------------------------- loading and uses

def names():
    """The shipped templates' names."""
    return sorted(f[:-5] for f in os.listdir(TEMPLATES) if f.endswith(".json"))


def load(name, folder=TEMPLATES):
    """The template `name` (validated). Raises TemplateError with every problem."""
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise TemplateError("%r is not a template name" % (name,))
    path = os.path.join(folder, name + ".json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            t = json.load(f)
    except FileNotFoundError:
        raise TemplateError("no character host template %r" % name)
    except (OSError, ValueError) as e:
        raise TemplateError("%s: %s" % (os.path.basename(path), e))
    errs = validate(t)
    if not errs and t["template"] != name:
        errs = ["template: %r in %s.json" % (t["template"], name)]
    if errs:
        raise TemplateError("%s.json: %s" % (name, "; ".join(errs)))
    return t


def slot_ids(t):
    """The script-state slots in declaration order (spec v0.23 C: the n-th hod.state of a mod takes slot n)."""
    return list(t["states"]["slots"])


def seat_base(seat):
    """Seat `seat`'s module image base (hodlib.playermodule.seat_constants: where its clone is moved to)."""
    return _playermodule().seat_constants(seat)["image_base"]


def host_values(t):
    """The per-build values the template's imm16 patches need besides the seat (IMM16_VALUES), sorted: Shanoa's
    "package_weapon_index". The host build takes them from the character's installed package (playerhost) and they go
    into its cache key (build.host_key). A weapon_art patch needs WEAPON_ART_VALUE (Julius's whip art)."""
    return sorted({p["value"] for p in t["patches"] if p["kind"] == "imm16" and p["value"] != "seat"} |
                  ({WEAPON_ART_VALUE} if weapon_art_patch(t) else set()))


def weapon_art_patch(t):
    """The template's weapon_art patch (at most one), or None."""
    ps = [p for p in t["patches"] if p["kind"] == "weapon_art"]
    return ps[0] if ps else None


def weapon_art_path(p, sprite):
    """A weapon_art patch's path for sprite id `sprite` (0-0xFE): its value with {sprite} as 2 hex digits."""
    return p["value"].replace("{sprite}", "%02x" % sprite)


def _imm16(p, v):
    """An imm16 patch's new word for value v (None: the stock word, the value not known)."""
    stock = int(p["stock"], 16)
    if v is None:
        return stock
    signed = stock >> 26 != 10   # (cmplwi takes 0..0xFFFF; cmpwi and li/addi a signed 16-bit value)
    if isinstance(v, bool) or not isinstance(v, int) or not ((-0x8000 if signed else 0) <= v <= (0x7FFF if signed else
                                                                                                0xFFFF)):
        raise TemplateError("patch %s: %r doesn't fit its %s immediate" % (p["name"], v, IMM16_OPS[stock >> 26]))
    return (stock & 0xFFFF0000) | (v & 0xFFFF)


def seat_patches(t, seat, image_base=None, values=None, seatless=False):
    """The fixed-length byte patches the host build makes in seat `seat`'s clone (design §2): a list of
    {"name", "rva", "stock" (bytes), "new" (bytes)}, the same length each; strings fill their whole room (NUL-padded).
    `image_base`: where the image the patches go into lies (default: the seat's base, seat_base), for an id_stub's
    vtable words (their stock word points at the shared id function, the new one at the stub, both absolute).
    `values`: {name: int} for imm16 patches whose value isn't the seat (host_values); one not given keeps its stock
    immediate.
    `seatless`: a template image's patches on OpenHoD "char-modules" (OPENHOD_CHAR_MODULES.md T-3): `seat` is ignored,
    the id answers SEATLESS_ID, the per-character strings (SEATLESS_SKIP) keep their stock bytes, and image_base is
    required; the character-free patches (package_files, word, imm16 / weapon_art values) are as a seat's."""
    if seatless:
        if image_base is None:
            raise TemplateError("a template image's patches need its image base")
        seat = SEATLESS_ID
    elif seat not in SEATS:
        raise TemplateError("seat %r is not a character seat (12-15)" % (seat,))
    out = []
    for p in t["patches"]:
        if seatless and p["kind"] in SEATLESS_SKIP:
            continue
        rva = num(p.get("rva"))
        if p["kind"] == "imm16":
            v = seat if p["value"] == "seat" else (values or {}).get(p["value"])
            for r in p["rvas"]:
                out.append({"name": "%s_0x%X" % (p["name"], num(r)), "rva": num(r), "stock": bytes.fromhex(p["stock"]),
                            "new": struct.pack(">I", _imm16(p, v))})
            continue
        if p["kind"] == "word":
            for r in p["rvas"]:
                out.append({"name": "%s_0x%X" % (p["name"], num(r)), "rva": num(r), "stock": bytes.fromhex(p["stock"]),
                            "new": bytes.fromhex(p["new"])})
            continue
        if p["kind"] == "weapon_art":
            v = (values or {}).get(WEAPON_ART_VALUE)
            if v is None:   # (no own art in the package: the stock path and drive byte, the template character's art)
                continue
            if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 0xFE:
                raise TemplateError("patch %s: %r is not a sprite id (0-0xFE)" % (p["name"], v))
            room = num(p["room"])
            d = p["drive"]
            out.append({"name": p["name"], "rva": rva, "stock": p["stock"].encode("ascii").ljust(room, b"\0"),
                        "new": weapon_art_path(p, v).encode("ascii").ljust(room, b"\0")})
            out.append({"name": "%s_drive" % p["name"], "rva": num(d["rva"]), "stock": bytes.fromhex(d["stock"]),
                        "new": bytes.fromhex(d["new"])})
            continue
        if p["kind"] == "id_function":
            out.append({"name": p["name"], "rva": rva, "stock": bytes.fromhex(p["stock"]),
                        "new": struct.pack(">II", 0x38600000 | seat, 0x4E800020)})
        elif p["kind"] == "id_stub":
            base = seat_base(seat) if image_base is None else image_base
            out.append({"name": p["name"], "rva": rva, "stock": bytes.fromhex(p["stock"]),
                        "new": struct.pack(">II", 0x38600000 | seat, 0x4E800020)})
            vt = num(t["module"]["vtable_rva"])
            for e in p["entries"]:
                out.append({"name": "%s_entry_%d" % (p["name"], e), "rva": vt + 4 * e,
                            "stock": struct.pack(">I", base + num(p["shared_rva"])),
                            "new": struct.pack(">I", base + rva)})
        elif p["kind"] == "vtable_word":
            base = seat_base(seat) if image_base is None else image_base
            out.append({"name": p["name"], "rva": num(t["module"]["vtable_rva"]) + 4 * p["entry"],
                        "stock": struct.pack(">I", base + num(p["stock_rva"])),
                        "new": struct.pack(">I", base + num(p["new_rva"]))})
        elif p["kind"] == "string_prefix":
            for r in p["rvas"]:
                out.append({"name": "%s_0x%X" % (p["name"], num(r)), "rva": num(r),
                            "stock": p["stock"].encode("ascii"), "new": seat_value(p["value"], seat).encode("ascii")})
        else:
            room = num(p["room"])
            out.append({"name": p["name"], "rva": rva, "stock": p["stock"].encode("ascii").ljust(room, b"\0"),
                        "new": seat_value(p["value"], seat).encode("ascii").ljust(room, b"\0")})
    return out


def seat_names(t, seat):
    """{patch name: the per-seat string} for seat `seat` (what the mod's seat_names files must be called)."""
    return {p["name"]: seat_value(p["value"], seat) for p in t["patches"] if p["kind"] == "string"}


def seat_prefixes(t, seat):
    """{patch name: the per-seat prefix} of the template's string_prefix patches for seat `seat` (Soma's voice cues:
    the mod's voice bank names its cues with it, VX_C13_ATK01...)."""
    return {p["name"]: seat_value(p["value"], seat) for p in t["patches"] if p["kind"] == "string_prefix"}


def id_address_rva(t):
    """The rva the seat's id function lies at in a host clone: the id_function's own, or the id_stub's private stub."""
    return num(next(p for p in t["patches"] if p["kind"] in ("id_function", "id_stub"))["rva"])


HEX_RE = re.compile(r"^0x[0-9A-Fa-f]+\Z")


def _resolve(t, d, key=None):
    """A copy of d with every "0x..." string turned into an int (for the engine's catalogue text), except the 64-bit
    signatures (`sig`), which stay hex text."""
    if isinstance(d, dict):
        return {k: _resolve(t, x, k) for k, x in d.items()}
    if isinstance(d, list):
        return [_resolve(t, x, key) for x in d]
    if isinstance(d, str) and key != "sig" and HEX_RE.match(d):
        return int(d, 16)
    return d


def catalogue(t):
    """The template's catalogue entries for the engine: {"base": "host:<template>", "module": rvas' image base and
    sha, "hooks": [...], "fields": {...}, "move": {...}, "states": {...}, "native_off": [...]}, numbers as ints
    (signatures stay hex strings: 64-bit)."""
    return {"base": t["base"], "image_base": num(t["module"]["image_base"]), "image_sha256": t["module"]["image_sha256"],
            "objects": _resolve(t, t["objects"]), "hooks": _resolve(t, t["hooks"]), "fields": _resolve(t, t["fields"]),
            "move": _resolve(t, t["move"]), "states": _resolve(t, t["states"]),
            "native_off": _resolve(t, t["native_off"]), "events": t["events"]}


def commands(t):
    """The template's own typed commands, numbers as ints ([] when it has none)."""
    return _resolve(t, t.get("commands", []))


def live_commands(t):
    """Those a host character of this template still has: not the ones whose state is a script slot (charhost.h
    command_slot)."""
    return [c for c in commands(t) if c["state"] not in slot_ids(t)]


def groups(t):
    """The template's mechanic groups, {name: group}, numbers as ints and "@37" as 37 ({} when it has none). A command
    group's trigger gets its state's row of "commands" ("command": "weapon_skill" or "martial_art", "input", "art") and its
    "skills" with int keys."""
    out, cmd = {}, {c["state"]: c for c in commands(t)}
    for g in t.get("groups", []):
        g = _resolve(t, g)
        for s in g["states"]:
            s["remap"] = {int(a): _at(b) for a, b in s.get("remap", {}).items()}
        tr = g.get("trigger", {})
        for d in [tr] + tr.get("souls", []):
            d.update({k: _at(d[k]) for k in PLACES + ("to",) if k in d})
        if tr.get("kind") == "command":
            c = cmd[g["states"][0]["state"]]
            tr.update(command=c["kind"], input=c["input"], **({"art": c["art"]} if "art" in c else {}))
            if "skills" in tr:
                tr["skills"] = {int(k): x for k, x in tr["skills"].items()}
        out[g["group"]] = g
    return out


def same_input(a, b):
    """Two groups' martial arts are typed the same (a weapon skill with an art's input is no clash: the art comes first)."""
    a, b = a.get("trigger", {}), b.get("trigger", {})
    return a.get("command") == b.get("command") == "martial_art" and a["input"] == b["input"]


def _picked(host, picks):
    """[(donor name, group name, group)] of `picks`, or TemplateError with the reason they can't be on one character."""
    got = []
    for d, name in picks:
        g = groups(d).get(name)
        if g is None:
            raise TemplateError("%s has no group %r" % (d["template"], name))
        if d["template"] == host["template"]:
            raise TemplateError("%s is %s's own" % (name, d["template"]))
        if host["template"] in g.get("casts", {}).get("not_on", []):
            raise TemplateError("%s casts %s without another character's" % (host["template"], name))
        if g.get("trigger", {}).get("command") == "martial_art" and host["template"] in NO_ART_HITS:
            raise TemplateError("%s hits nothing on %s" % (name, host["template"]))
        for c in live_commands(host):
            if g.get("trigger", {}).get("command") == c["kind"] == "martial_art" and c["input"] == g["trigger"]["input"]:
                raise TemplateError("%s is typed like a martial art of %s's own" % (name, host["template"]))
        if (d["template"], name) in [(a, b) for a, b, _ in got]:
            raise TemplateError("%s of %s is picked twice" % (name, d["template"]))
        for d2, n2, g2 in got:
            if n2 in g.get("conflicts", []) or name in g2.get("conflicts", []):
                raise TemplateError("%s and %s can't be on the same character" % (n2, name))
            if same_input(g, g2):
                raise TemplateError("%s and %s are typed the same" % (n2, name))
            b = g.get("trigger", {}).get("button")
            if b and b == g2.get("trigger", {}).get("button"):
                raise TemplateError("%s and %s share button 0x%X" % (n2, name, b))
        got.append((d["template"], name, g))
    return got


def _remap(s, d, at):
    return {a: at[d, b] for a, b in s["remap"].items() if (d, b) in at}


def place_groups(host, picks, scripts=0):
    """The borrowed states a host character needs for `picks` [(donor template, group name)] behind its `scripts` script
    states: [{"from", "state", "slot" (the host's script slot), "remap": {donor state: host slot}}]. Raises TemplateError
    with the reason the picks can't be on one character of this host. A remap into a group that isn't picked is left
    out. A cast group needs no slot and is not in the list: its states run on the cast router's own objects
    (docs/research/charhost/CAST_ROUTER_PLAN.md 3.2), see place_casts. The host's own mechanics (its buttons, its native
    guardians) are not looked at: that is the Builder's part (the design's 4.3)."""
    need = [(d, s) for d, _, g in _picked(host, picks) if "casts" not in g for s in g["states"]]
    free = slot_ids(host)[scripts:]
    if len(need) > MAX_GROUP_BORROWS:
        raise TemplateError("%d borrowed states, at most %d" % (len(need), MAX_GROUP_BORROWS))
    if len(need) > len(free):
        raise TemplateError("%d borrowed states, %s has %d free script slots" % (len(need), host["template"], len(free)))
    at = {(d, s["state"]): free[i] for i, (d, s) in enumerate(need)}
    return [{"from": d, "state": s["state"], "slot": at[d, s["state"]], "remap": _remap(s, d, at)} for d, s in need]


def place_casts(host, picks, scripts=0):
    """The cast groups of `picks` (as place_groups, which it calls first): [{"from", "group", "class", "remap": {donor
    state: host slot}}]. The remap is what the donor's two cast states ask for outside their own group (Shanoa's glyphs:
    her Magnes), into the slots place_groups gives; a group that isn't picked is left out."""
    at = {(p["from"], p["state"]): p["slot"] for p in place_groups(host, picks, scripts)}
    return [{"from": d, "group": n, "class": g["casts"]["class"],
             "remap": {a: x for s in g["states"] for a, x in _remap(s, d, at).items()}}
            for d, n, g in _picked(host, picks) if "casts" in g]


# ---------------------------------------------------------------- checks against a module image

def _funcs(t):
    """Every function reference in the template: (where, {"rva", "words", "sig"})."""
    out = []
    for sid, row in t["states"]["native"].items():
        for part in ("enter", "update", "exit"):
            out.append(("state %s %s" % (sid, part), row[part]))
    for h in t["hooks"]:
        if h["kind"] == "state_replace":
            out += [("hook %s %s" % (h["name"], p), h["functions"][p]) for p in ("enter", "update", "exit")]
        elif h["kind"] == "command":
            out.append(("hook %s" % h["name"], h["function"]))
        elif h["kind"] == "slot":
            out += [("hook %s answer %s" % (h["name"], a), r) for a, r in h["answers"].items()]
        elif h["kind"] == "state":
            out.append(("hook %s enter" % h["name"], h["enter"]))
    return out


def check_image(t, image, image_base=None, seat=None, values=None, seatless=False):
    """Problems of `image` (a flat image: the template module's own, or a seat clone's at `image_base`) against the
    template: vtable words, stock bytes (or seat `seat`'s patched bytes, with `values` as seat_patches), def-independent
    data, fingerprints (taken with every imm16 word at its stock value). `seatless`: a template image's patched bytes
    (seat_patches(seatless=True); its per-character strings stock). Returns a list of strings (empty: all hold)."""
    m = t["module"]
    base = num(m["image_base"]) if image_base is None else image_base
    errs = []
    if len(image) != num(m["image_size"]):
        return ["the image is 0x%X bytes, the template's 0x%X" % (len(image), num(m["image_size"]))]

    def word(rva):
        return struct.unpack_from(">I", image, rva)[0]

    vt = num(m["vtable_rva"])
    fimage = image
    imm = [(num(r), bytes.fromhex(p["stock"])) for p in t["patches"] if p["kind"] in ("imm16", "word")
           for r in p["rvas"]]
    imm += [(num(p["drive"]["rva"]), bytes.fromhex(p["drive"]["stock"])) for p in t["patches"]
            if p["kind"] == "weapon_art"]
    if imm:   # (an imm16 or word patch changes only the words the template names: the functions around them are as
        #       stock)
        fimage = bytearray(image)
        for r, st in imm:
            fimage[r:r + 4] = st
    for where, f in _funcs(t):
        got = code_sig(fimage, num(f["rva"]), num(f["words"]))
        if got != num(f["sig"]):
            errs.append("%s: fingerprint 0x%016X, the template's %s" % (where, got, f["sig"]))
    for h in t["hooks"]:
        w = "hook " + h["name"]
        if h["kind"] == "state_replace":
            hv = num(h["vtable_rva"])
            for i, part in enumerate(("enter", "update", "exit")):
                if word(hv + 4 * i) != base + num(h["functions"][part]["rva"]):
                    errs.append("%s: state vtable word %d is 0x%08X" % (w, i, word(hv + 4 * i)))
        elif h["kind"] in ("command", "slot"):
            hv = num(h["vtable_rva"])
            want = num(h["function"]["rva"]) if h["kind"] == "command" else num(h["stock_rva"])
            if word(hv + 4 * num(h["entry"])) != base + want:
                errs.append("%s: vtable entry %s is 0x%08X, not 0x%08X" % (w, h["entry"], word(hv + 4 * num(h["entry"])),
                                                                         base + want))
        elif h["kind"] == "table":
            if h.get("copied_by_entry") is not None:
                pass   # (the copy function's own fingerprint isn't kept; the table's place is checked below)
            for i in h.get("free") or []:   # (a free motion id: no animation in the stock table, word 0 = 0xFF)
                if word(num(h["rva"]) + 8 * i) != 0xFF:
                    errs.append("%s: free motion %d has an animation (word 0 0x%08X)" % (w, i, word(num(h["rva"]) + 8 * i)))
    for p in seat_patches(t, seat, base, values, seatless) if seat or seatless else []:
        if image[p["rva"]:p["rva"] + len(p["new"])] != p["new"]:
            errs.append("patch %s: not %s bytes" % (p["name"], "the template image's" if seatless else
                                                    "seat %d's" % seat))
    if seatless:   # (its per-character strings: stock)
        for p in seat_patches(t, SEATS[0], base):
            if p["name"] in {q["name"] for q in t["patches"] if q["kind"] == "string"} or any(
                    q["kind"] == "string_prefix" and p["name"].startswith(q["name"] + "_0x") for q in t["patches"]):
                if image[p["rva"]:p["rva"] + len(p["stock"])] != p["stock"]:
                    errs.append("patch %s: the stock bytes differ" % p["name"])
    if not seat and not seatless:
        for p in seat_patches(t, SEATS[0], base):
            if image[p["rva"]:p["rva"] + len(p["stock"])] != p["stock"]:
                errs.append("patch %s: the stock bytes differ" % p["name"])
    for p in t["patches"]:   # (a weapon_art patch without its value keeps the stock path and drive byte, seat or not)
        if p["kind"] == "weapon_art" and ((not seat and not seatless) or (values or {}).get(WEAPON_ART_VALUE) is None):
            st = p["stock"].encode("ascii").ljust(num(p["room"]), b"\0")
            r, d = num(p["rva"]), num(p["drive"]["rva"])
            if image[r:r + len(st)] != st or image[d:d + 4] != bytes.fromhex(p["drive"]["stock"]):
                errs.append("patch %s: the stock bytes differ" % p["name"])
    for p in t["patches"]:
        if p["kind"] == "vtable_word":   # (both targets keep their constant answer, stock or patched)
            for k in ("stock", "new"):
                r = num(p[k + "_rva"])
                if image[r:r + 8] != bytes.fromhex(p[k + "_code"]):
                    errs.append("patch %s: the %s target at rva %s is %s, not %s"
                                % (p["name"], k, p[k + "_rva"], image[r:r + 8].hex(), p[k + "_code"]))
    pm = _playermodule()
    for p in t["patches"]:
        if p["kind"] not in ("id_function", "id_stub"):
            continue
        ent = {vt + 4 * e for e in p["entries"]}
        if p["kind"] == "id_function":
            for e in p["entries"]:
                if word(vt + 4 * e) != base + num(p["rva"]):
                    errs.append("patch %s: vtable entry %d is 0x%08X" % (p["name"], e, word(vt + 4 * e)))
            # (the guard of playermodule.patch_id: an id function anything else refers to is shared, and writing the
            # seat's id over it would change every other user: such a template needs an id_stub)
            other = pm.shared_id_refs(image, base, base + num(p["rva"]), vt)
            if other:
                errs.append("patch %s: the id function at rva %s is shared (%d references outside the player vtable, e.g. rva 0x%X): "
                            "patching it would change them all (the template needs an id_stub)"
                            % (p["name"], p["rva"], len(other), other[0]))
        else:
            sr = num(p["shared_rva"])
            if image[sr:sr + 8] != bytes.fromhex(p["shared_stock"]):
                errs.append("patch %s: the shared id function at rva %s changed (%s)"
                            % (p["name"], p["shared_rva"], image[sr:sr + 8].hex()))
            other = [r for r in pm.image_refs(image, base, base + num(p["rva"])) if r not in ent]
            if other:
                errs.append("patch %s: something else refers to the stub's gap at rva %s (rva 0x%X)"
                            % (p["name"], p["rva"], other[0]))
    so = t["states"]["slot_object"]
    sv = num(so["vtable_rva"])
    if word(sv) < base or word(sv) >= base + len(image):
        errs.append("slot_object vtable_rva: word 0 0x%08X isn't in the image" % word(sv))
    return errs


def _check_equipment(v, t):
    """The equipment block (design 12g): the template character's starting weapon row, which a host character's
    package copies for its seat, and the tables whose rows the template character's bit opens."""
    e = t["equipment"]
    if not v.keys("equipment", e, ("weapon", "text_groups", "bits"), ("note",)):
        return
    w = e["weapon"]
    if v.keys("equipment weapon", w, ("from", "sha256", "row", "index", "item", "mask", "sprites", "def_fields",
                                      "text"), ("art", "seat_sprites")):
        m = EQUIP_TABLE_RE.match(w["from"]) if isinstance(w["from"], str) else None
        if not m or "weaponset" not in w["from"]:
            v.err("equipment weapon from", "data/player/weaponset.dat or dlc:NN/data/item/weaponset_dlcNN.dat")
        if not isinstance(w["sha256"], str) or not re.match(r"^[0-9a-f]{64}\Z", w["sha256"]):
            v.err("equipment weapon sha256", "a sha-256 in lower-case hex")
        v.int_in("equipment weapon row", w["row"], 0, 65535)
        index = v.int_in("equipment weapon index", w["index"], 0, 499)
        item = v.int_in("equipment weapon item", w["item"], 0, 0xFFFF)
        if None not in (index, item) and item != WEAPON_ITEM_BASE + index:
            v.err("equipment weapon item", "is 0x%X + its index" % WEAPON_ITEM_BASE)
        v.int_in("equipment weapon mask", w["mask"], 1, 0xFFFFFFFF)
        v.int_in("equipment weapon sprites", w["sprites"], 0, 0xFFFFFFFF)
        if "seat_sprites" in w:   # (the ids the seat's row gets when the template character's own would name a game
            #                         file: Alucard's sword is sprite 0 of his ar/ art, and wp/p_wp00.opd is the game's)
            v.int_in("equipment weapon seat_sprites", w["seat_sprites"], 0, 0xFFFFFFFF)
        fields = (t.get("def") or {}).get("fields") if isinstance(t.get("def"), dict) else None
        df = w["def_fields"]
        if not isinstance(df, list) or not 1 <= len(df) <= 4:
            v.err("equipment weapon def_fields", "a list of 1 to 4 def field names")
        else:
            for name in df:
                f = fields.get(name) if isinstance(fields, dict) and isinstance(name, str) else None
                if not isinstance(f, dict) or f.get("type") != "u32" or f.get("clone") != "mod":
                    v.err("equipment weapon def_fields", "%r is no u32 def field a mod sets" % (name,))
                elif item is not None and num(f.get("stock")) != item:
                    v.err("equipment weapon def_fields", "%s's stock value isn't the weapon's item 0x%X" % (name, item))
        tx = w["text"]
        if tx is not None and not (isinstance(tx, list) and len(tx) == 2 and all(
                isinstance(g, list) and len(g) == 2 and all(isinstance(x, int) and not isinstance(x, bool) and
                                                            0 <= x <= 0xFFFF for x in g) for g in tx)
                and [tx[0][0], tx[1][0]] == [0, 1]):
            v.err("equipment weapon text", "null (the mod names it) or [[0, index], [1, index]]: the weapon's name and "
                                           "description in the base game's text")
        if "art" in w:
            _check_art(v, w["art"], w.get("seat_sprites", w["sprites"]))
    v.int_in("equipment text_groups", e["text_groups"], 2, 64)
    bits = e["bits"]
    if not isinstance(bits, list) or len(bits) > MAX_EQUIP_BITS:
        v.err("equipment bits", "a list of up to %d tables" % MAX_EQUIP_BITS)
        return
    seen = set()
    for k, b in enumerate(bits):
        where = "equipment bits[%d]" % k
        if not v.keys(where, b, ("table", "magic", "version", "size", "offset", "test", "rows", "sha256"),
                      ("sprites", "skip")):
            continue
        if "skip" in b:   # (rows the seat must not open, design §12l: not counted in rows)
            s = b["skip"]
            if (not isinstance(s, list) or not 1 <= len(s) <= 64 or len(set(map(str, s))) != len(s) or
                    any(not isinstance(k, int) or isinstance(k, bool) or not 0 <= k <= 65535 for k in s)):
                v.err(where + " skip", "a list of 1-64 distinct row numbers 0-65535 (rows left closed; not counted "
                                       "in rows)")
        if "sprites" in b and (b["sprites"] is not True or "/weaponset" not in str(b["table"]) or
                               [b["magic"], b["version"], b["size"], num(b["offset"])] != list(WEAPON_ROW[:4])):
            v.err(where + " sprites", "true, on a weapon table only (its rows also get the template character's sprite "
                                      "ids in the seat's slot)")
        if not isinstance(b["table"], str) or not EQUIP_TABLE_RE.match(b["table"]) or b["table"] in seen:
            v.err(where + " table", "a base data/player/<set>.dat or an official DLC's <set>_dlcNN.dat, once")
        if isinstance(b["table"], str):
            seen.add(b["table"])
        if not isinstance(b["magic"], str) or len(b["magic"]) != 4 or not b["magic"].isascii():
            v.err(where + " magic", "4 ASCII characters")
        v.int_in(where + " version", b["version"], 0, 0xFFFFFFFF)
        size = v.int_in(where + " size", b["size"], 4, 4096)
        if size is not None:
            v.int_in(where + " offset", b["offset"], 0, size - 4)
        v.int_in(where + " test", b["test"], 1, 0xFFFFFFFF)
        v.int_in(where + " rows", b["rows"], 1, 65535)
        if not isinstance(b["sha256"], str) or not re.match(r"^[0-9a-f]{64}\Z", b["sha256"]):
            v.err(where + " sha256", "a sha-256 in lower-case hex")


def _art_names(art):
    """{published name: game file name} of a weapon's art: each game file under its own name, except those "publish"
    puts under another (Shanoa's {"p_wp0b.opd": "p_rap0b.opd"}: the exe asks a host seat for p_wp<id>.opd)."""
    pub = art.get("publish") or {}
    renamed = set(pub.values())
    out = {n: n for n in art["files"] if n not in renamed}
    out.update(pub)
    return out


def _check_art(v, art, sprites):
    """The weapon's art files (design 12g): {"folder": "[dlc:NN/]data/opd/weapon/wp/", "files": {name: sha256},
    "publish": {published name: game file name} (optional)}, the game files a host character's package copies
    (resrecipes' host-weapon-art: the game loads a DLC weapon row's sprite only from the package that owns the row),
    each under its own name or the one "publish" gives it. Every sprite id of the row (sprites' bytes other than 0xFF)
    is published as p_wp<id>.opd (the name the exe asks a host seat for), with the page and palette that .opd names
    without a folder: f_wp<id>.csr and c_wp<id>.col, or for a published copy of p_<stem>.opd, f_<stem>.csr and
    c_<stem>.col. A paged .opd's pages, f_<stem>_00.csr, _01, ... (Julius's f_wpa9_00-02.csr), stand for f_<stem>.csr
    (at least one of them listed)."""
    if not v.keys("equipment weapon art", art, ("folder", "files"), ("publish",)):
        return
    if not isinstance(art["folder"], str) or not ART_FOLDER_RE.match(art["folder"]):
        v.err("equipment weapon art folder", "data/opd/weapon/wp/ or dlc:NN/data/opd/weapon/wp/ (ar/: Alucard's)")
    fl = art["files"]
    if not isinstance(fl, dict) or not 1 <= len(fl) <= MAX_ART_FILES:
        v.err("equipment weapon art files", "{file name: sha256}, 1 to %d" % MAX_ART_FILES)
        return
    for name, sha in fl.items():
        if not ART_GAME_RE.match(name):
            v.err("equipment weapon art files", "%r is no p_/f_/c_<name><id>.opd/.csr/.col game file (lower case)"
                  % (name,))
        if not isinstance(sha, str) or not re.match(r"^[0-9a-f]{64}\Z", sha):
            v.err("equipment weapon art files", "%s: a sha-256 in lower-case hex" % name)
    pub = art.get("publish", {})
    if not isinstance(pub, dict) or not all(isinstance(k, str) and isinstance(x, str) for k, x in pub.items()):
        v.err("equipment weapon art publish", "{published name: game file name}")
        return
    for k, x in pub.items():
        if not ART_NAME_RE.match(k) or x not in fl or k == x or k[:2] != x[:2].lower() or k.rsplit(".", 1)[1] !=                 x.rsplit(".", 1)[1].lower():
            v.err("equipment weapon art publish", "%r -> %r: a p_/f_/c_wpNN name for a listed game file of the same "
                                                  "kind" % (k, x))
    if len(set(pub.values())) != len(pub):
        v.err("equipment weapon art publish", "a game file published twice")
    names = _art_names(art)
    clash = sorted(set(pub) & (set(fl) - set(pub.values())))
    if clash:
        v.err("equipment weapon art publish", "%s is also a game file published under its own name" % clash[0])
    s = num(sprites) if isinstance(sprites, (int, str)) and not isinstance(sprites, bool) else None
    if isinstance(s, int):
        for k in range(4):
            sid = (s >> (8 * k)) & 0xFF
            if sid == 0xFF:
                continue
            body = "p_wp%02x.opd" % sid
            src = names.get(body)
            stem = src[2:-4] if src else "wp%02x" % sid
            miss = [n for n in (body, "f_%s.csr" % stem, "c_%s.col" % stem) if n not in names]
            paged = [n for n in names if re.match(r"^f_%s_[0-9a-f]{2}\.csr\Z" % re.escape(stem), n)]
            if paged and "f_%s.csr" % stem in miss:   # (the .opd names its pages f_<stem>_00.csr, _01, ...)
                miss.remove("f_%s.csr" % stem)
            if src and src.startswith("P_AR"):   # (Alucard's ar/ art numbers its page and palette apart:
                #                                    P_ARSW00.OPD names T_ARSW01.CSR and C_ARSW01.COL; one of each)
                miss = [n for n, ok in (("a T_AR*.CSR page", any(re.match(r"^T_AR.*\.CSR\Z", n) for n in names)),
                                        ("a C_AR*.COL palette", any(re.match(r"^C_AR.*\.COL\Z", n) for n in names)))
                        if not ok]
            if miss:
                v.err("equipment weapon art files", "sprite id 0x%02X's %s not published" % (sid, ", ".join(miss)))


def weapon_art(t):
    """[(game path, published file name, sha256)] of the template's weapon art (its equipment weapon "art"): each game
    file under the name the package carries it by (_art_names), [] when it lists none."""
    w = (t.get("equipment") or {}).get("weapon") or {}
    art = w.get("art")
    if not art:
        return []
    return sorted((art["folder"] + game, name, art["files"][game]) for name, game in _art_names(art).items())


def equipment(t):
    """The template's equipment block with its numbers as ints, or None when it has none (design 12g):
    {"weapon": {from, sha256, row, index, item, mask, sprites, seat_sprites, slot, def_fields, text}, "text_groups",
    "bits": [...]}; "seat_sprites" is the sprite ids the seat's copy of the row gets (the template's "seat_sprites", else
    "sprites");
    "slot" is the template character's own sprite slot (module character_id); a bits entry with "sprites" is a weapon
    table whose opened rows also get that slot's sprite ids in the seat's slot; "skip" lists rows left closed (§12l)."""
    e = t.get("equipment")
    if e is None:
        return None
    w = dict(e["weapon"], **{k: num(e["weapon"][k]) for k in ("row", "index", "item", "mask", "sprites")})
    w["seat_sprites"] = num(e["weapon"].get("seat_sprites", e["weapon"]["sprites"]))
    w["slot"] = num(t["module"]["character_id"])
    bits = [dict(b, **{k: num(b[k]) for k in ("version", "size", "offset", "test", "rows")}) for b in e["bits"]]
    return {"weapon": w, "text_groups": num(e["text_groups"]), "bits": bits}


def free_motions(t):
    """The motion ids a template's named motions take, in order (its motions table's "free"; [] when it lists none)."""
    for h in t["hooks"]:
        if h["kind"] == "table" and h["name"] == "motions":
            return list(h.get("free") or [])
    return []


def seat_bit(seat):
    """A seat's equipment-permission bit (charseats' "bit"): 1 << (seat - 1)."""
    return 1 << (seat - 1)


def sprite_offset(char_id):
    """The weapon row offset of character `char_id`'s sprite ids (+0x54 + 4 x (id - 1))."""
    return WEAPON_ROW[4] + 4 * (char_id - 1)


def def_rows(t):
    """The def record's fields as recipes' def-clone rows: [(name, offset, type, stock value, clone rule)], by offset."""
    rows = []
    for name, f in t["def"]["fields"].items():
        stock = f["stock"] if f["type"].startswith("ascii:") else num(f["stock"])
        rows.append((name, num(f["offset"]), f["type"], stock, f.get("clone", "keep")))
    return sorted(rows, key=lambda r: r[1])


def check_def(t, data):
    """Problems of a def file's bytes against the template's def (its sha, size and every field's stock value)."""
    d = t["def"]
    errs = []
    if hashlib.sha256(data).hexdigest() != d["sha256"]:
        errs.append("the def file's sha256 differs from the template's")
    if len(data) != num(d["size"]):
        return errs + ["the def file is %d bytes, the template's %s" % (len(data), d["size"])]
    if d.get("record") is not None:   # (offsets are of the kept record moved up behind the count word)
        data = data[:4] + data[num(d["record"]):]
    for name, o, ty, stock, _ in def_rows(t):
        if ty.startswith("ascii:"):
            n = int(ty[6:])
            want = stock.encode("ascii").ljust(n, b"\0")
            got = data[o:o + n]
        else:
            n = TYPES[ty]
            want = stock.to_bytes(n, "big")
            got = data[o:o + n]
        if got != want:
            errs.append("def field %s at 0x%X: %s, the template's %s" % (name, o, got.hex(), want.hex()))
    return errs


def _playermodule():
    if os.path.dirname(HERE) not in sys.path:
        sys.path.insert(0, os.path.dirname(HERE))
    from hodlib import playermodule   # noqa: E402
    return playermodule


def unpack(module_bytes):
    """The flat image of a retail module (hodxex.exe through hodlib.xexclone)."""
    sys.path.insert(0, os.path.dirname(HERE))
    from hodlib import xexclone   # noqa: E402
    return xexclone.unpack_bytes(module_bytes, "the template module")


def check_module(t, module_bytes):
    """Problems of a retail module file against the template (its sha, then its unpacked image)."""
    got = hashlib.sha256(module_bytes).hexdigest()
    if got != t["module"]["sha256"]:
        return ["%s: sha256 %s..., the template's %s..." % (t["module"]["file"], got[:12], t["module"]["sha256"][:12])]
    image = unpack(module_bytes)
    if hashlib.sha256(image).hexdigest() != t["module"]["image_sha256"]:
        return ["the unpacked image's sha256 differs from the template's"]
    return check_image(t, image)


def default_module(t):
    """The development checkout's copy of the template's module, or None."""
    m = re.match(r"^dlc:(\d+)/(.*)\Z", t["module"]["path"])
    if os.path.dirname(HERE) not in sys.path:   # (called with this folder alone on the path: the harness's make_images.py)
        sys.path.append(os.path.dirname(HERE))
    from hodlib import gamefiles
    root = gamefiles.ASSETS
    if not os.path.isdir(root):
        return None
    if not m:   # (a base-game module, data/player_dll/...: the assets folder itself is the game's data)
        p = os.path.join(root, *t["module"]["path"].split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == t["module"]["sha256"]:
                    return p
        return None
    dlc = gamefiles.PACKAGES
    for d in sorted(os.listdir(dlc)) if os.path.isdir(dlc) else []:
        p = os.path.join(dlc, d, *m.group(2).split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() == t["module"]["sha256"]:
                    return p
    return None


def main(argv):
    module = None
    want = []
    it = iter(argv)
    for a in it:
        if a == "--module":
            module = next(it, None)
        else:
            want.append(a)
    bad = 0
    for n in want or names():
        try:
            t = load(n)
        except TemplateError as e:
            print("BAD  %s" % e)
            bad += 1
            continue
        print("ok   %s: schema (%d hooks, %d fields, %d script-state slots)"
              % (n, len(t["hooks"]), len(t["fields"]), len(t["states"]["slots"])))
        path = module or default_module(t)
        if not path:
            print("     (no module file to check the bytes against)")
            continue
        with open(path, "rb") as f:
            errs = check_module(t, f.read())
        for e in errs:
            print("BAD  %s: %s" % (n, e))
        bad += bool(errs)
        if not errs:
            print("ok   %s: every vtable word, stock byte and fingerprint holds in %s" % (n, os.path.basename(path)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
