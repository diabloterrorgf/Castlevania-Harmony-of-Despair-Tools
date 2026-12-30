"""Writes tools/hodproxy/behaviour/bh_enemy_templates.h and tools/enemyhost/catalogue.json from the enemy and shot
module templates (tools/enemyhost/templates/*.json; spec v0.30 "module templates and named field writes", A).

The JSON is the source: base-game facts about DLC enemy and shot module classes (a template's think, its fields and
the pointers and arrays they sit behind, its own field lines and its shot recipes). This script checks them, parses the
templates' own lines and recipes in the field-line grammar (spec v0.30 B, without the enemy id) so the proxy parses
nothing at boot for them, and writes:
  1. behaviour/bh_enemy_templates.h: plain tables, no code (namespace bhtmpl);
  2. tools/enemyhost/catalogue.json: names, types, counts, array sizes, kinds and recipes (no offsets), which the Mod
     Loader validates a mod's `fields` against.
Each template's 8 code words at its think come from the JSON (`think_words`); when the template's module is in the
development checkout (recomps/gamefiles/user/.../00000002/<package>/<path>, its sha256 as the JSON says) they
are read there and must match. The engine compares them with the clone's own words once, when its vtable copy is made,
with every lis/addis (opcode 15) immediate masked on both sides, as code_sig does (a clone is rebased).
usage: python -I tools/hodproxy/gen_enemy_templates.py [--check]   (--check: exit 1 when an output is out of date)
"""
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import gamefiles  # noqa: E402
TDIR = os.path.join(ROOT, "tools", "enemyhost", "templates")
OUT_H = os.path.join(HERE, "behaviour", "bh_enemy_templates.h")
OUT_J = os.path.join(ROOT, "tools", "enemyhost", "catalogue.json")
API = os.path.join(HERE, "behaviour", "bh_game_api.h")
DLC = gamefiles.PACKAGES

SCHEMA = "hod-enemy-template/1"
MOMENTS = ["setup", "activate", "died", "death_start", "death_beside", "after_think"]
SIDES = ["died", "death_beside"]   # (the moments that take :before / :after)
OPS = ["set", "or", "clear", "copy"]
TYPES = ["u8", "i8", "u16", "i16", "u32", "i32", "f32"]
SIZE = {"u8": 1, "i8": 1, "u16": 2, "i16": 2, "u32": 4, "i32": 4, "f32": 4}
RANGE = {"u8": (0, 0xFF), "i8": (-0x80, 0x7F), "u16": (0, 0xFFFF), "i16": (-0x8000, 0x7FFF),
         "u32": (0, 0xFFFFFFFF), "i32": (-0x80000000, 0x7FFFFFFF)}
MAX_TEMPLATES, MAX_FIELDS, MAX_LINES, MAX_ARRAY, MAX_RUN, MAX_NAME = 16, 64, 32, 64, 8, 31
NAME = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)?\Z")
WORD = re.compile(r"[a-z][a-z0-9_]*\Z")
# Shot names whose engine cases spec v0.30 D deletes: the catalogue fields (and the sign `dir`) take them over
SHOT_TAKEOVER = {"state", "wall_left", "wall_right", "dir"}


class Bad(Exception):
    pass


# (keep VT_SLOTS_MAX in step with features.h kBhShotVtMax: the room of one shot copy)
VT_SLOTS_DEFAULT = {"enemy": 309, "shot": 356}
VT_SLOTS_MAX = 384


def hexnum(v, where, lo=0, hi=0xFFFFFFFF):
    if not isinstance(v, str) or not re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        raise Bad("%s: %r is not a \"0x...\" number" % (where, v))
    n = int(v, 16)
    if not lo <= n <= hi:
        raise Bad("%s: %s is outside 0x%X..0x%X" % (where, v, lo, hi))
    return n


def engine_names():
    """The enemy and shot handle field names the engine answers itself (bh_game_api.h kEnemyFields / kShotFields)."""
    text = open(API, encoding="utf-8").read()
    out = {}
    for kind, table in (("enemy", "kEnemyFields"), ("shot", "kShotFields")):
        m = re.search(r"static const PlayerFieldName %s\[\] = \{(.*?)\};" % table, text, re.S)
        if not m:
            raise Bad("bh_game_api.h: %s not found" % table)
        out[kind] = set(re.findall(r'\{"([a-z_]+)",', m.group(1)))
    return out


def parse_type(t, where):
    m = re.fullmatch(r"(u8|i8|u16|i16|u32|i32|f32)(?:\[(\d)\])?", t) if isinstance(t, str) else None
    if not m:
        raise Bad("%s: type %r (u8 i8 u16 i16 u32 i32 f32, or T[n] with n 2-8)" % (where, t))
    n = int(m.group(2)) if m.group(2) else 1
    if m.group(2) and not 2 <= n <= MAX_RUN:
        raise Bad("%s: a run of %d (2-%d)" % (where, n, MAX_RUN))
    return m.group(1), n


def check_name(n, where):
    if not isinstance(n, str) or len(n) > MAX_NAME or not NAME.match(n):
        raise Bad("%s: name %r ([a-z][a-z0-9_]*, at most one . part, %d chars at most)" % (where, n, MAX_NAME))


def module_words(t, where):
    """The 8 code words at the template's think: the JSON's, checked against the module image when it is here."""
    words = [hexnum(w, where + " think_words") for w in t.get("think_words", [])]
    if len(words) != 8:
        raise Bad("%s: think_words: 8 words" % where)
    m = t.get("module") or {}
    p = os.path.join(DLC, str(m.get("package", "")), *str(m.get("path", "")).split("/"))
    if not m.get("package") or not m.get("path") or not os.path.isfile(p):
        return words, False
    raw = open(p, "rb").read()
    if hashlib.sha256(raw).hexdigest() != m.get("sha256"):
        raise Bad("%s: %s is not the module the template names (sha256)" % (where, m["path"]))
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from hodlib import xexclone   # noqa: E402
    image = xexclone.unpack_bytes(raw, m.get("file", "the module"))
    think = hexnum(t["think"], where + " think")
    got = [struct.unpack_from(">I", image, think + 4 * i)[0] for i in range(8)]
    if got != words:
        raise Bad("%s: the module's words at think %s are %s, not think_words" % (
            where, t["think"], " ".join("%08X" % w for w in got)))
    return words, True


class Template:
    def __init__(self, path, engine):
        self.file = os.path.basename(path)
        where = self.file
        try:
            t = json.load(open(path, encoding="utf-8"))
        except ValueError as e:
            raise Bad("%s: %s" % (where, e))
        if t.get("schema") != SCHEMA:
            raise Bad("%s: schema %r, not %s" % (where, t.get("schema"), SCHEMA))
        self.name = t.get("name")
        check_name(self.name, where)
        if "." in self.name or self.file != self.name + ".json":
            raise Bad("%s: name %r does not match the file name" % (where, self.name))
        self.kind = t.get("kind")
        if self.kind not in ("enemy", "shot", "base_enemy", "base_shot"):
            raise Bad("%s: kind %r (enemy, shot, base_enemy, base_shot)" % (where, self.kind))
        self.base = self.kind.startswith("base_")
        self.of = self.kind[5:] if self.base else self.kind   # (enemy / shot)
        if self.base and self.name != self.of:
            raise Bad("%s: a base catalogue is named %r" % (where, self.of))
        allowed = {"schema", "name", "kind", "sources", "fields"}
        if not self.base:
            allowed |= {"module", "think", "think_words", "hit_flag", "alloc", "end_now", "vt_slots", "pointers", "arrays",
                        "lines", "recipes", "signs", "sprite", "extra_layers"}
        extra = set(t) - allowed
        if extra:
            raise Bad("%s: unknown keys %s" % (where, ", ".join(sorted(extra))))
        self.think = self.hit_flag = self.alloc = self.end_now = self.vt_slots = 0
        self.words, self.read = [0] * 8, False
        if not self.base:
            self.think = hexnum(t.get("think"), where + " think", 0x10, 0x1FFFFC)
            self.words, self.read = module_words(t, where)
            self.hit_flag = hexnum(t["hit_flag"], where + " hit_flag", 0, 0xFFFF) if "hit_flag" in t else 0
            self.alloc = hexnum(t["alloc"], where + " alloc", 0, 0x1FFFFC) if "alloc" in t else 0
            # vt_slots: the module object's vtable length in slots. The proxy copies that many (the game calls past
            # 309 on a shot: its deleting destructor is slot 355 of 356; a short copy called the next copy's words, or
            # 0). Enemies: exactly 309 (the enemy copies' fixed layout); shots: 1..VT_SLOTS_MAX (the shot copy's room).
            vs = t.get("vt_slots", VT_SLOTS_DEFAULT[self.kind])
            if not isinstance(vs, int) or isinstance(vs, bool) or not (
                    vs == 309 if self.kind == "enemy" else 1 <= vs <= VT_SLOTS_MAX):
                raise Bad("%s: vt_slots: an enemy's vtable is 309 slots, a shot's 1-%d" % (where, VT_SLOTS_MAX))
            self.vt_slots = vs
            if "end_now" in t:
                if self.kind != "shot" or not isinstance(t["end_now"], int) or not 1 <= t["end_now"] < self.vt_slots:
                    raise Bad("%s: end_now: a shot template's vtable slot 1-%d" % (where, self.vt_slots - 1))
                self.end_now = t["end_now"]
        self.pointers = {}
        for pn, at in (t.get("pointers") or {}).items():
            if not isinstance(pn, str) or not WORD.match(pn) or len(pn) > MAX_NAME:
                raise Bad("%s: pointer name %r" % (where, pn))
            self.pointers[pn] = hexnum(at, "%s pointer %s" % (where, pn), 0, 0xFFFC)
        # sprite: the pointer (a name of `pointers`) to the sprite layer hod.enemy_sprite / hod.shot_sprite write;
        # extra_layers (shots): the object offset of a begin/end pair of 0x84-byte layers that hide_layers hides
        self.sprite, self.extra_layers = -1, 0
        if "sprite" in t:
            if t["sprite"] not in self.pointers:
                raise Bad("%s: sprite: a name of pointers" % where)
            self.sprite = self.pointers[t["sprite"]]
        if "extra_layers" in t:
            if self.kind != "shot":
                raise Bad("%s: extra_layers is for shot templates" % where)
            self.extra_layers = hexnum(t["extra_layers"], where + " extra_layers", 4, 0xFFF8)
        self.fields = []   # (name, type, count, pointer offset or -1, at, array count, stride)
        for fn, spec in (t.get("fields") or {}).items():
            w = "%s field %s" % (where, fn)
            check_name(fn, w)
            if not isinstance(spec, list) or len(spec) != 2:
                raise Bad("%s: [type, at]" % w)
            ty, n = parse_type(spec[0], w)
            at = spec[1]
            m = re.fullmatch(r"(?:([a-z][a-z0-9_]*)\+)?(0x[0-9A-Fa-f]{1,4})", at) if isinstance(at, str) else None
            if not m:
                raise Bad("%s: at %r (\"0x...\" or \"<pointer>+0x...\")" % (w, at))
            ptr = -1
            if m.group(1):
                if m.group(1) not in self.pointers:
                    raise Bad("%s: no pointer %s" % (w, m.group(1)))
                ptr = self.pointers[m.group(1)]
            self.fields.append((fn, ty, n, ptr, int(m.group(2), 16), 0, 0))
        for an, a in (t.get("arrays") or {}).items():
            w = "%s array %s" % (where, an)
            if not isinstance(an, str) or not WORD.match(an) or not isinstance(a, dict):
                raise Bad("%s: name or record" % w)
            if set(a) != {"pointer", "count", "stride", "fields"}:
                raise Bad("%s: keys pointer, count, stride, fields" % w)
            if a["pointer"] not in self.pointers:
                raise Bad("%s: no pointer %s" % (w, a["pointer"]))
            cnt = a["count"]
            if not isinstance(cnt, int) or not 1 <= cnt <= MAX_ARRAY or cnt > 256:
                raise Bad("%s: count 1-%d" % (w, MAX_ARRAY))
            stride = hexnum(a["stride"], w + " stride", 1, 0x1000)
            for fn, spec in a["fields"].items():
                full = "%s.%s" % (an, fn)
                check_name(full, w)
                if not WORD.match(fn) or not isinstance(spec, list) or len(spec) != 2:
                    raise Bad("%s field %s: [type, \"0x...\"]" % (w, fn))
                ty, n = parse_type(spec[0], w + " field " + fn)
                if n != 1:
                    raise Bad("%s field %s: array fields are scalars" % (w, fn))
                off = hexnum(spec[1], "%s field %s" % (w, fn), 0, 0xFFFF)
                if off + SIZE[ty] > stride:
                    raise Bad("%s field %s: past the stride" % (w, fn))
                self.fields.append((full, ty, 1, self.pointers[a["pointer"]], off, cnt, stride))
        names = [f[0] for f in self.fields]
        if len(set(names)) != len(names):
            raise Bad("%s: a field name given twice" % where)
        if len(self.fields) > MAX_FIELDS:
            raise Bad("%s: more than %d fields" % (where, MAX_FIELDS))
        for fn in names:
            if fn in engine[self.of] and not (self.of == "shot" and fn in SHOT_TAKEOVER):
                raise Bad("%s: field %s is an engine name of %ss" % (where, fn, self.of))
        self.raw_lines = t.get("lines") or []
        self.raw_recipes = t.get("recipes") or {}
        self.raw_signs = t.get("signs") or {}
        if self.kind == "enemy" and (self.raw_recipes or self.raw_signs or self.end_now):
            raise Bad("%s: recipes, signs and end_now are for shot templates" % where)
        if self.kind == "shot" and self.raw_lines:
            raise Bad("%s: a shot template has recipes, not lines" % where)


def parse_value(text, ty, where):
    if ty == "f32":
        try:
            v = float(text)
        except ValueError:
            raise Bad("%s: %r is not a number" % (where, text))
        if v != v or abs(v) > 3.4e38:
            raise Bad("%s: %r is out of range" % (where, text))
        return v
    if not re.fullmatch(r"-?(0x[0-9A-Fa-f]+|[0-9]+)", text):
        raise Bad("%s: %r is not an integer" % (where, text))
    v = int(text, 0) if not text.startswith("-") else -int(text[1:], 0)
    lo, hi = RANGE[ty]
    if not lo <= v <= hi:
        raise Bad("%s: %s does not fit %s" % (where, text, ty))
    return v


def resolve(name, table, where):
    """name (scalar, x[i], whole run, a[i].f, a[i..j].f) -> (field index, first, last, field record)."""
    m = re.fullmatch(r"([a-z][a-z0-9_]*)\[(\d+)(?:\.\.(\d+))?\]\.([a-z][a-z0-9_]*)", name)
    if m:
        key = "%s.%s" % (m.group(1), m.group(4))
        if key not in table or not table[key][1][5]:
            raise Bad("%s: no array field %s" % (where, key))
        i, f = table[key]
        a, b = int(m.group(2)), int(m.group(3) if m.group(3) is not None else m.group(2))
        if not a <= b < f[5]:
            raise Bad("%s: %s: index out of 0..%d" % (where, name, f[5] - 1))
        return i, a, b, f
    m = re.fullmatch(r"([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?)(?:\[(\d+)\])?", name)
    if not m or m.group(1) not in table:
        raise Bad("%s: no field %s" % (where, name))
    i, f = table[m.group(1)]
    if f[5]:
        raise Bad("%s: %s is an array field: name an element, %s" % (where, name, "a[i].f"))
    if m.group(2) is not None:
        k = int(m.group(2))
        if f[2] == 1 or k >= f[2]:
            raise Bad("%s: %s: no element %d" % (where, m.group(1), k))
        return i, k, k, f
    return i, 0, f[2] - 1, f


def parse_line(text, table, where, recipe):
    """One field line (without the enemy id; a recipe line also without the moment) -> a FieldLineGen record."""
    parts = text.split()
    moment, side = 0xFF, 0
    if not recipe:
        if not parts:
            raise Bad("%s: an empty line" % where)
        mo = parts.pop(0)
        mn, _, sfx = mo.partition(":")
        if mn not in MOMENTS:
            raise Bad("%s: moment %r (%s)" % (where, mn, ", ".join(MOMENTS)))
        moment = MOMENTS.index(mn)
        if _:
            if mn not in SIDES:
                raise Bad("%s: moment %s takes no :before/:after" % (where, mn))
            if sfx not in ("before", "after"):
                raise Bad("%s: suffix %r (:before or :after)" % (where, sfx))
            side = 1 if sfx == "before" else 2
    if len(parts) < 2:
        raise Bad("%s: <name> <op> [<value>]" % where)
    name, op, rest = parts[0], parts[1], parts[2:]
    if op not in OPS:
        raise Bad("%s: op %r (%s)" % (where, op, ", ".join(OPS)))
    fi, first, last, f = resolve(name, table, where)
    ty = f[1]
    src, vals = 0xFFFF, []
    if op == "copy":
        if not 1 <= len(rest) <= 2:
            raise Bad("%s: copy <name> [k]" % where)
        si, sf, sl, s = resolve(rest[0], table, where)
        if s[1] != ty or (sl - sf) != (last - first) or s[5] or f[5]:
            raise Bad("%s: copy %s from %s: not the same type and count" % (where, name, rest[0]))
        src = si
        if (sf, sl) != (0, s[2] - 1) or (first, last) != (0, f[2] - 1):
            raise Bad("%s: copy names whole fields" % where)
        if len(rest) == 2:
            if f[2] != 1:
                raise Bad("%s: copy ... k is for scalars" % where)
            if not recipe and moment in (0, 1):
                raise Bad("%s: copy ... k is refused at setup and activate (they run twice)" % where)
            vals = [parse_value(rest[1], ty, where) if ty == "f32" else parse_value(rest[1], "i32", where)]
    else:
        if len(rest) != 1:
            raise Bad("%s: %s takes one value" % (where, op))
        if op in ("or", "clear") and ty == "f32":
            raise Bad("%s: %s is for integer fields" % (where, op))
        v = rest[0]
        if v.startswith("["):
            if not v.endswith("]") or f[5] or (first, last) != (0, f[2] - 1) or f[2] == 1:
                raise Bad("%s: a list of values is for a whole run" % where)
            items = v[1:-1].split(",")
            if len(items) != f[2]:
                raise Bad("%s: %d values for a run of %d" % (where, len(items), f[2]))
            vals = [parse_value(x, ty, where) for x in items]
        else:
            vals = [parse_value(v, ty, where)]
    return {"moment": moment, "side": side, "field": fi, "first": first, "last": last, "op": OPS.index(op),
            "src": src, "vals": vals}


def load_all():
    engine = engine_names()
    files = sorted(f for f in os.listdir(TDIR) if f.endswith(".json"))
    ts = [Template(os.path.join(TDIR, f), engine) for f in files]
    bases = {t.of: t for t in ts if t.base}
    if set(bases) != {"enemy", "shot"}:
        raise Bad("templates: enemy.json and shot.json (the base catalogues) are both needed")
    tmpls = [t for t in ts if not t.base]
    if len(tmpls) > MAX_TEMPLATES:
        raise Bad("templates: more than %d" % MAX_TEMPLATES)
    for t in tmpls:
        for fn in (f[0] for f in t.fields):
            if fn in (f[0] for f in bases[t.of].fields):
                raise Bad("%s: field %s repeats the base %s catalogue's" % (t.file, fn, t.of))
    sha = hashlib.sha256()
    for f in files:
        sha.update(f.encode() + b"\0" + open(os.path.join(TDIR, f), "rb").read())
    return bases, tmpls, sha.hexdigest()


def c_str(s):
    return '"' + s + '"'


def c_num(v, ty):
    if ty == "f32":
        r = repr(float(v))
        return r if ("e" in r or "." in r or "inf" in r) else r + ".0"
    return "%d.0" % v


def build():
    bases, tmpls, digest = load_all()
    order = [bases["enemy"], bases["shot"]] + tmpls   # (rows 0 and 1: the base catalogues)
    fields, lines, recipes, signs, trows = [], [], [], [], []
    first_of = {}
    for t in order:
        first_of[t.name] = len(fields)
        fields += [(t.name,) + f for f in t.fields]
    for t in order:
        base = bases[t.of]
        table = {}
        for k, f in enumerate(base.fields):
            table[f[0]] = (first_of[base.name] + k, f)
        if not t.base:
            for k, f in enumerate(t.fields):
                table[f[0]] = (first_of[t.name] + k, f)
        first_line = len(lines)
        if len(t.raw_lines) > MAX_LINES:
            raise Bad("%s: more than %d lines" % (t.file, MAX_LINES))
        for k, text in enumerate(t.raw_lines):
            lines.append(parse_line(text, table, "%s line %d" % (t.file, k + 1), False))
        nlines = len(lines) - first_line
        rec = {"end": -1, "die": -1}
        for rn, r in t.raw_recipes.items():
            w = "%s recipe %s" % (t.file, rn)
            if rn not in rec or not isinstance(r, dict) or set(r) != {"repeat", "lines"}:
                raise Bad("%s: a recipe is \"end\" or \"die\": {repeat, lines}" % w)
            if r["repeat"] not in ("once", "each_think") or not r["lines"] or len(r["lines"]) > MAX_LINES:
                raise Bad("%s: repeat once or each_think, 1-%d lines" % (w, MAX_LINES))
            fl = len(lines)
            for k, text in enumerate(r["lines"]):
                lines.append(parse_line(text, table, "%s line %d" % (w, k + 1), True))
            rec[rn] = len(recipes)
            recipes.append((t.name, rn, fl, len(r["lines"]), r["repeat"] == "each_think"))
        for sn, fname in t.raw_signs.items():
            w = "%s sign %s" % (t.file, sn)
            if not isinstance(sn, str) or not WORD.match(sn) or sn in table:
                raise Bad("%s: a sign's name is a new name" % w)
            if fname not in table or table[fname][1][1] != "f32" or table[fname][1][2] != 1 or table[fname][1][5]:
                raise Bad("%s: reads the sign of a scalar f32 field" % w)
            signs.append((t.name, sn, table[fname][0]))
        trows.append((t, first_of[t.name], len(t.fields), first_line, nlines, rec["end"], rec["die"]))
    return order, fields, lines, recipes, signs, trows, digest


def render_h(order, fields, lines, recipes, signs, trows, digest):
    o = ["// bh_enemy_templates.h: generated by tools/hodproxy/gen_enemy_templates.py from tools/enemyhost/templates/*.json",
         "// (DO NOT EDIT; re-run the script after a template changes). Spec v0.30 \"module templates and named field writes\".",
         "// Templates sha256 %s" % digest,
         "#pragma once", "#include <cstdint>", "", "namespace bhtmpl {", "",
         "enum TmplKind : uint8_t { TK_BASE_ENEMY = 0, TK_BASE_SHOT, TK_ENEMY, TK_SHOT };",
         "enum FieldType : uint8_t { FT_U8 = 0, FT_I8, FT_U16, FT_I16, FT_U32, FT_I32, FT_F32 };",
         "static const uint8_t kTypeSize[] = {1, 1, 2, 2, 4, 4, 4};",
         "enum Moment : uint8_t { FM_SETUP = 0, FM_ACTIVATE, FM_DIED, FM_DEATH_START, FM_DEATH_BESIDE, FM_AFTER_THINK,",
         "                        FM_COUNT, FM_RECIPE = 0xFF };",
         "enum Side : uint8_t { FS_BOTH = 0, FS_BEFORE, FS_AFTER };",
         "enum FieldOp : uint8_t { FOP_SET = 0, FOP_OR, FOP_CLEAR, FOP_COPY };",
         "static const char* const kMomentNames[FM_COUNT] = {%s};" % ", ".join(c_str(m) for m in MOMENTS),
         "static const char* const kOpNames[] = {%s};" % ", ".join(c_str(x) for x in OPS),
         "static const int kMaxTemplates = %d, kMaxFieldsPerTemplate = %d, kMaxLines = %d, kMaxRun = %d;" % (
             MAX_TEMPLATES, MAX_FIELDS, MAX_LINES, MAX_RUN),
         "static const int kBaseEnemy = 0, kBaseShot = 1;   // (kTemplates rows 0 and 1: the base catalogues)",
         "",
         "// A field: `count` elements of `type` at object + at (pointer >= 0: at *(object + pointer) + at); an array field",
         "// (array_count > 0): element i at *(object + pointer) + i * stride + at, named <array>.<field> (lines: a[i].f).",
         "struct EnemyFieldGen {",
         "  const char* name;",
         "  uint8_t type, count;",
         "  int32_t pointer;",
         "  uint32_t at;",
         "  uint16_t array_count, stride;",
         "};",
         "// A parsed field line (a template's own `lines`, or a recipe's: moment FM_RECIPE): field and src index kFields;",
         "// first..last: the element range (a run, an element) or the array index range; vals: one per element of a",
         "// whole run, else one (copy: k when nvals is 1).",
         "struct FieldLineGen {",
         "  uint8_t moment, side;",
         "  uint16_t field;",
         "  uint8_t first, last, op;",
         "  uint16_t src;   // (0xFFFF: none)",
         "  uint8_t nvals;",
         "  double vals[8];",
         "};",
         "struct EnemyRecipeGen {",
         "  uint16_t first_line, nlines;",
         "  bool each_think;   // (else once: at the shot's next think only)",
         "};",
         "// A read-only name that reads the sign (1 or -1) of a scalar f32 field (spec v0.30 D: zombie_soul's `dir`)",
         "struct EnemySignGen {",
         "  uint8_t tmpl;",
         "  const char* name;",
         "  uint16_t field;",
         "};",
         "// A template: think (vtable s7 for an enemy, the s9 update for a shot) as an rva from the clone's image base,",
         "// words: the 8 code words there (compare with each lis/addis immediate masked: opcode 15, the low 16 bits);",
         "// hit_flag, alloc: 0 none; end_now: a shot's \"end now\" vtable slot, 0 none; vt_slots: the module object's",
         "// vtable length (slots; 0 for a base catalogue): the proxy's copy covers all of it; recipe_end / recipe_die:",
         "// kRecipes rows, -1 none; sprite: the object offset of the pointer to its sprite layer (-1 none);",
         "// extra_layers: (shots) the object offset of a begin/end pair of 0x84-byte layers (0 none).",
         "struct EnemyTemplateGen {",
         "  const char* name;",
         "  uint8_t kind;",
         "  uint32_t think, words[8], hit_flag, alloc;",
         "  uint16_t end_now, vt_slots;",
         "  uint16_t first_field, nfields, first_line, nlines;",
         "  int16_t recipe_end, recipe_die;",
         "  int32_t sprite;",
         "  uint32_t extra_layers;",
         "};",
         ""]
    tidx = {t.name: i for i, t in enumerate(order)}
    o.append("static const EnemyFieldGen kFields[] = {")
    for (tn, fn, ty, n, ptr, at, acnt, stride) in fields:
        o.append("    {%s, FT_%s, %d, %s, 0x%X, %d, 0x%X},   // %s" % (
            c_str(fn), ty.upper(), n, "-1" if ptr < 0 else "0x%X" % ptr, at, acnt, stride, tn))
    o.append("};")
    o.append("static const int kNumFields = %d;" % len(fields))
    o.append("static const FieldLineGen kLines[] = {")
    for ln in lines:
        vals = [c_num(v, fields[ln["field"]][2]) for v in ln["vals"]]
        mom = "FM_RECIPE" if ln["moment"] == 0xFF else "FM_" + MOMENTS[ln["moment"]].upper()
        o.append("    {%s, %s, %d, %d, %d, FOP_%s, %s, %d, {%s}},   // %s" % (
            mom, ["FS_BOTH", "FS_BEFORE", "FS_AFTER"][ln["side"]], ln["field"], ln["first"], ln["last"],
            OPS[ln["op"]].upper(), "0xFFFF" if ln["src"] == 0xFFFF else str(ln["src"]), len(ln["vals"]),
            ", ".join(vals), fields[ln["field"]][1]))
    if not lines:
        o.append("    {FM_RECIPE, FS_BOTH, 0, 0, 0, FOP_SET, 0xFFFF, 0, {}},   // (none)")
    o.append("};")
    o.append("static const int kNumLines = %d;" % len(lines))
    o.append("static const EnemyRecipeGen kRecipes[] = {")
    for (tn, rn, fl, n, each) in recipes:
        o.append("    {%d, %d, %s},   // %s %s" % (fl, n, "true" if each else "false", tn, rn))
    if not recipes:
        o.append("    {0, 0, false},   // (none)")
    o.append("};")
    o.append("static const int kNumRecipes = %d;" % len(recipes))
    o.append("static const EnemySignGen kSigns[] = {")
    for (tn, sn, fi) in signs:
        o.append("    {%d, %s, %d},   // %s" % (tidx[tn], c_str(sn), fi, tn))
    if not signs:
        o.append("    {0xFF, \"\", 0},   // (none)")
    o.append("};")
    o.append("static const int kNumSigns = %d;" % len(signs))
    o.append("static const EnemyTemplateGen kTemplates[] = {")
    kinds = {"base_enemy": "TK_BASE_ENEMY", "base_shot": "TK_BASE_SHOT", "enemy": "TK_ENEMY", "shot": "TK_SHOT"}
    for (t, ff, nf, fl, nl, re_, rd) in trows:
        o.append("    {%s, %s, 0x%X, {%s}, 0x%X, 0x%X, %d, %d, %d, %d, %d, %d, %d, %d, %s, 0x%X}," % (
            c_str(t.name), kinds[t.kind], t.think, ", ".join("0x%08X" % w for w in t.words), t.hit_flag, t.alloc,
            t.end_now, t.vt_slots, ff, nf, fl, nl, re_, rd, "-1" if t.sprite < 0 else "0x%X" % t.sprite, t.extra_layers))
    o.append("};")
    o.append("static const int kNumTemplates = %d;" % len(trows))
    o += ["", "}  // namespace bhtmpl", ""]
    return "\n".join(o)


def render_j(order, fields, lines, recipes, signs, trows, digest):
    def fdesc(t):
        out = {}
        for (fn, ty, n, ptr, at, acnt, stride) in t.fields:
            d = {"type": ty, "count": n}
            if acnt:
                d["array"] = acnt
            out[fn] = d
        return out
    cat = {"schema": "hod-enemy-catalogue/1", "generated": digest, "moments": MOMENTS, "sides": SIDES, "ops": OPS,
           "max_lines": MAX_LINES, "bases": {}, "templates": {}}
    for t in order:
        if t.base:
            cat["bases"][t.of] = fdesc(t)
    for t in order:
        if t.base:
            continue
        cat["templates"][t.name] = {
            "kind": t.kind, "fields": fdesc(t),
            "recipes": [r[1] for r in recipes if r[0] == t.name],
            "end_now": bool(t.end_now),
            "signs": [s[1] for s in signs if s[0] == t.name]}
    return json.dumps(cat, indent=1) + "\n"


def main(argv):
    try:
        parts = build()
    except Bad as e:
        print("gen_enemy_templates: %s" % e)
        return 2
    outs = [(OUT_H, render_h(*parts)), (OUT_J, render_j(*parts))]
    if "--check" in argv:
        bad = 0
        for path, text in outs:
            cur = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
            if cur != text:
                print("%s is out of date: run python -I tools/hodproxy/gen_enemy_templates.py" % os.path.basename(path))
                bad = 1
        if not bad:
            print("bh_enemy_templates.h and catalogue.json are up to date")
        return bad
    for path, text in outs:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    read = sum(1 for t in parts[0] if t.read)
    print("wrote %s and %s (%d templates, %d fields, %d lines; %d fingerprints read in their modules)" % (
        os.path.relpath(OUT_H, ROOT), os.path.relpath(OUT_J, ROOT), len(parts[5]) - 2, len(parts[1]), len(parts[2]), read))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
