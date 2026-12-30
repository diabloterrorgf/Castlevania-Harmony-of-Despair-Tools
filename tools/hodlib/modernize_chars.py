"""Part of `hodtools modernize` (modernize.py): the characters of a format 1 mod, the art and sounds its recipes make, and its
script block.

A Run is one output of a converter recipe ("rom-sprite", "host-voice-bank", ...), wherever the mod names it: an overlay or a
file of one of its packages. A format 2 mod names a recipe once, in "art", and says what uses it. So each use here claims its
runs (claim()), and modernize_rest.py asks about those nobody claimed."""
import copy
import dataclasses
import hashlib
import json
import re

from . import behaviourmod, gamenames, hodmod2, identity, itemslots, kinds, mod2files, modernize_items, nathan_menu_art, recipes, resrecipes, romart, sharedchars
from .modernize import at, js, legal_id, plain_text, show, slug, strings_in, unique

SPRITE_KINDS = ("rom-sprite", "host-body-art", "rom-weapon")     # (a run of these makes one sprite and its files, or can be cut down to one)
VOICE_FILE = re.compile(r"data/sound/(VXJ?)_CH\d*\.(xsb|xwb)\Z", re.I)
STATS = {v: k for k, v in sharedchars.STAT_FIELDS.items()}
TEXT_FIELDS = (("title", "name_text", 0x08), ("bio", "title_text", 0x0C), ("name", "bio_text", 0x10))   # (format 2's key,
#                                   the record's field, its offset: the fields' names in the templates are one off)
SLOT_AT = sharedchars.SLOT_AT
NO_KEY = {   # (a host character's keys format 2 has no word for: what they do)
    "voice_bank": "the sound bank its scripts name as its voice",
    "menu_palettes": "its colours in the menus",
    "menu_column": "which character's columns its equipment menu shows",
}
NO_BLOCK = {   # (the same for the script block)
    "store_from": "The saved values it takes over from another mod (store_from)",
    "pure": "The values its scripts give to the engine's own rules (pure)",
    "spawn": "The enemies its scripts may make while the game runs (spawn)",
}


@dataclasses.dataclass
class Run:
    path: tuple              # (its place in the format 1 manifest)
    kind: str
    params: dict             # (as written; an old kind's are its generic kind's)
    out: str                 # (the output it names: a file, or a folder of them)
    target: str              # (where format 1 put it: a game path, or a path in the package)
    package: int = None      # (the package it is in; None: an overlay)
    new: bool = True         # (False: it changes one of the game's own files)
    claimed: bool = False

    @property
    def key(self):
        return self.kind, json.dumps(self.params, sort_keys=True)


# ------------------------------------------------------------------ gathering
def name_characters(job):
    """Each character's format 2 id: the name scripts know it by, else one made from its name."""
    names = {}
    for n, r in ((job.parsed["behaviour"] or {}).get("characters") or {}).items():
        if identity.is_uuid(r["character"]):
            names.setdefault(identity.parse(r["character"]), []).append(n)
    for c in job.parsed["characters"] or []:
        mine = [n for n in names.get(c["uuid"], []) if legal_id(n)]
        job.char_ids[c["uuid"]] = unique(mine[0] if mine else slug(c["name"], "character"), job.used_ids["characters"])


def gather_runs(job):
    modernize_items.gather_drawings(job)

    def add(path, kind, params, out, target, **kw):
        if kind in resrecipes.CANNED and kind not in resrecipes.CANNED_ICON:   # (an old kind that runs a generic one)
            params, kind = resrecipes.canned(kind), "rom-sound" if kind in resrecipes.CANNED_SOUND else "rom-sprite"
        if kind in resrecipes.CANNED_WEAPON:   # (the same for a weapon's sprite: its number is the Mod Loader's in format 2)
            params, kind = resrecipes._canned_raw(kind), "rom-weapon"
        params = {k: v for k, v in (params or {}).items() if k != "seat"}
        job.runs.append(Run(path, kind, params, out or "", target, **kw))
    for i, o in enumerate(job.raw.get("overlays") or []):
        b = o.get("build") or {}
        if b.get("kind") in resrecipes.KINDS and ("overlays", i) not in {d["path"] for d in job.drawings.values()}:
            add(("overlays", i), b["kind"], b.get("params"), b.get("output"), o["target"], new=bool(o.get("new")))
    for i, s in enumerate(job.raw.get("packages") or []):
        for rel, r in (s.get("make") or {}).items():
            if r["kind"] in resrecipes.KINDS:
                add(("packages", i, "make", rel), r["kind"], r.get("params"), r.get("take"), rel, package=i)


def claim(job, runs, text=None):
    for r in runs:
        r.claimed = True
    job.converted(text, *[r.path for r in runs])


# ------------------------------------------------------------------ art recipes
def add_art(job, kind, params, hint, output=None):
    """The id of an "art" recipe, made once. output: the file (or files) taken of those it makes. Raises ValueError when format 2
    can't hold or run it."""
    entry = dict({"kind": kind, "params": copy.deepcopy(params)}, **({"output": output} if output else {}))
    bad = hodmod2.number_fields({"art": [dict(entry, id="x")]})
    if bad:
        raise ValueError("%s: %s" % (bad[0][0].replace("art[0].", "", 1), bad[0][1]))
    from .sharedpack import SEATED_KINDS
    resrecipes.parse(kind, dict(params, **({"seat": sharedchars.SEAT} if kind in SEATED_KINDS else {}), **(
        {"sprite_id": 1} if kind == "rom-weapon" else {})))
    lst = job.out.setdefault("art", [])
    for a in lst:
        if {k: v for k, v in a.items() if k != "id"} == entry:
            return a["id"]
    aid = unique(slug(hint, "art"), job.used_ids["art"])
    lst.append(dict({"id": aid}, **entry))
    return aid


def _opd_names(run):
    """The sprites (.opd) a run makes, small letters; None when this tool can't tell."""
    if run.kind != "rom-sprite":
        return None
    return [s["opd"].lower() for s in run.params.get("sprites", [])]


def only_sprites(params, opds):
    """rom-sprite params cut down to some of their sprites, with only the sources those use."""
    p = {k: v for k, v in params.items() if k not in ("pictures", "settings", "fallback")}
    p["sprites"] = [s for s in params["sprites"] if s["opd"].lower() in opds]
    named = set(strings_in([{k: v for k, v in s.items() if k != "opd"} for s in p["sprites"]]))
    p["sources"] = {k: v for k, v in params.get("sources", {}).items() if k in named}
    fb = params.get("fallback")
    if fb and any(s["opd"].lower() in opds for s in fb.get("sprites", [])):
        p["fallback"] = dict(fb, sprites=[s for s in fb["sprites"] if s["opd"].lower() in opds], pictures=[])
    return p


def sprite_art(job, run, opds, hint):
    """{"art": id} of a recipe that makes just these sprites of a run, or raises ValueError with the reason."""
    if run.kind == "rom-sprite":
        return {"art": add_art(job, run.kind, only_sprites(run.params, opds), hint)}
    if run.kind in SPRITE_KINDS:
        return {"art": add_art(job, run.kind, run.params, hint)}
    if not opds:
        raise ValueError("this tool can't tell which of the sprites \"%s\" makes it is" % run.kind)
    return {"art": add_art(job, run.kind, run.params, hint, opds[0] if len(opds) == 1 else list(opds))}


def maker(job, names):
    """The run whose recipe makes all these files, also when format 1 didn't name them; None without one."""
    for r in job.runs:
        try:
            p = resrecipes.parse(r.kind, r.params)
            if r.kind not in resrecipes.GENERIC_KINDS and all(resrecipes.output(r.kind, p, n) for n in names):
                return r
        except (resrecipes.RecipeError, ValueError, KeyError, TypeError):
            continue
    return None


def made_files(run, opds):
    """The names (small letters) of the files that belong to these sprites of a rom-sprite run."""
    try:
        return {n.lower() for n in romart.outputs(romart.parse(only_sprites(run.params, opds)))}
    except (ValueError, KeyError, TypeError):
        return set(opds)


def beside(job, run, opds):
    """The runs that make the pages and palettes of these sprites: the same recipe, and for a package the same folder."""
    if run.kind == "rom-sprite":
        names = made_files(run, opds)
        return [r for r in job.runs if r.key == run.key and r.out.lower().rpartition("/")[2] in names]
    folder = run.target.rpartition("/")[0] + "/"
    return [r for r in job.runs if r.key == run.key and r.package == run.package and (r.target + "/").startswith(folder)]


def weapon_sprites(job, m, ids, folder, path):
    """The art of a weapon whose row names sprite ids: the mod's own files p_wp<id>.opd. folder: where the game looks."""
    stem = "p_wp%02x.opd" if folder.endswith("/wp/") else "p_arsw%02x.opd"
    want = [stem % n for n in ids]
    runs = {w: r for w in want for r in job.runs if r.target.lower().rpartition("/")[2] == w or r.out.lower() == w}
    own = {w: n for w in want for n in job.files if n.lower().endswith("/" + w)}
    why = None
    if all(w in own for w in want):
        first = own[want[0]].rpartition("/")[0] + "/"
        m.out["art"] = job.file_in_own_folder("%s-art" % m.id, {n[len(first):]: n for n in job.files if n.startswith(first) and
                                                                "/" not in n[len(first):]})
        job.converted("The weapon %s draws the sprite files the mod carries." % m.id)
        return
    if want and not runs:
        r = maker(job, want)
        if r is not None:
            runs = {w: dataclasses.replace(r, out=w, target=folder + w) for w in want}
    if want and all(w in runs for w in want):
        keys = {runs[w].key for w in want}
        try:
            if len(keys) != 1:
                raise ValueError("its sprites come from %d different recipes" % len(keys))
            run = runs[want[0]]
            opds = [runs[w].out.lower() for w in want]
            m.out["art"] = sprite_art(job, run, opds, m.id)
            claim(job, [r for r in beside(job, run, opds)], "The weapon %s draws the sprite its recipe makes (%s)." % (m.id, ", ".join(want)))
            return
        except ValueError as e:
            why = str(e)
        m.art_said = True
        rest = [r for r in job.runs if r.key in keys and r.path not in job.said]
        for r in rest:
            r.claimed = True
        job.decide([path] + [r.path for r in rest], "The weapon %s draws the sprite%s %s, which the mod makes itself, and format 2 can't take %s over: %s." % (
            m.id, "s" * (len(want) > 1), ", ".join(want), "them" if len(want) > 1 else "it", why), ["Carry the finished sprite files, if they are yours to share: \"art\": \"files/%s/\"" % m.id,
                                          "Or leave \"art\" out: it then looks like %s." % m.out.get("copy_of", "nothing")], cant=True,
                   was=dict({show(path): at(job.raw, path)}, **({"recipe": _run_was(rest)} if rest else {})))
        return
    m.art_said = True
    job.decide([path], "The weapon %s draws the sprites number %s (%s), and the mod doesn't make or carry files of these names." % (
        m.id, ", ".join(str(n) for n in ids), ", ".join(want)),
        ["If they are one of the game's weapons, name it: \"art\": \"game:weapon/<name>\" (hodtools names <text> finds it).",
         "If they were left out on purpose, so that nothing is drawn in the hand, use a weapon of the game that has no art%s." % (
             ": \"art\": \"%s\"" % modernize_items.no_art_weapon(job) if modernize_items.no_art_weapon(job) else ""),
         "As it is now, the item looks like %s." % m.out.get("copy_of", "nothing")])


# ------------------------------------------------------------------ characters
def convert_characters(job):
    for i, s in enumerate(job.parsed["packages"]):
        for j, c in enumerate(job.parsed["characters"] or []):
            if c["package"] == s["id"]:
                _character(job, i, s, j, c)
        _package(job, i, s)
    for m in job.items:          # (weapons of "item_slots" whose row names sprites of the mod's own)
        if m.facts.get("sprites") and "art" not in m.out and not m.art_said:
            alucard = any("ar/p_arsw%02x.opd" % n in r.target.lower() for n in m.facts["sprites"] for r in job.runs)   # (his weapons'
            #                                                              art has a folder and names of its own)
            weapon_sprites(job, m, m.facts["sprites"], "data/opd/weapon/%s/" % ("ar" if alucard else "wp"), m.where)


def _bank_texts(s):
    """{lang: {group: [text or {"game": ...}]}} of a package's text banks."""
    out = {}
    for rel, r in s["make"].items():
        if r["kind"] == "text-bank":
            got = out.setdefault(r["params"]["lang"], {})
            for g, v in r["params"]["strings"]:
                got.setdefault(g, []).append(v.get("text", v) if isinstance(v, dict) else v)
    return out


def _num(v):
    return int(v, 16) if isinstance(v, str) else v


def _character(job, i, s, j, c):
    me, cp, dp = job.char_ids[c["uuid"]], ("characters", j), ("packages", i, "make", c["def"])
    raw, params = at(job.raw, dp)["params"], s["make"][c["def"]]["params"]
    host = params.get("host")
    if not host:
        job.decide([cp, dp], "The character %s has a compiled module of its own, or a record made by hand. Format 2 makes a character only "
                   "on the moves of one of the game's characters (\"host\")." % me,
                   "Make it on a host: \"characters\": [{\"id\": \"%s\", \"uuid\": \"%s\", \"name\": \"...\", \"host\": \"simon\", \"scripts\": [...]}]. Keep "
                   "this UUID, so saves stay." % (me, c["uuid"]))
        return
    t = sharedchars._by_name(host)
    texts, used = _bank_texts(s), job.texts_used.setdefault(i, set())

    def text(g, k):
        got = {lang: v[g][k] for lang, v in texts.items() if len(v.get(g, ())) > k}
        if "en" not in got or any(not isinstance(v, str) for v in got.values()):
            return None
        used.add((g, k))
        return got
    for rel, r in s["make"].items():
        if r["kind"] == "table-row" and r["params"].get("host"):
            wp = ("packages", i, "make", rel)
            made = modernize_items.host_weapons(job, wp, r["params"], text, me)
            if r["params"].get("sprites") is not None:
                v = r["params"]["sprites"]
                ids = [b for b in (v >> 8 * k & 0xFF for k in range(4)) if b != 0xFF]
                if ids:
                    weapon_sprites(job, made[0], ids, "data/opd/weapon/wp/", wp)
                else:
                    modernize_items._no_art(job, made[0], wp)
    game = next(g.ref for g in gamenames.names()["character"].values() if g.number == t["module"]["character_id"])
    out = {"id": me, "uuid": c["uuid"], "name": c["name"] or me, "host": game.partition("/")[2]}
    if c.get("hidden"):
        out["hidden"] = True
    _record(job, out, c, t, raw, params, text, dp, s)
    _looks(job, i, s, out, c, host)
    rc = at(job.raw, cp)
    if "weapon_sprites" in rc:
        like = gamenames.by_uuid(rc["weapon_sprites"]["like"])
        if like and like.ref == game:
            job.left_out("weapon_sprites of %s: a character always takes weapon art as its host does." % me, cp + ("weapon_sprites",))
        else:
            job.decide([cp + ("weapon_sprites",)], "%s takes weapon art as %s does, and in format 2 always as its host." % (
                me, like.ref if like else "another character"), "Leave it out, and look at how the game's weapons are drawn in its hand.")
    eq = rc.get("equips")
    if eq is not None:
        _equips(job, me, eq, cp + ("equips",))
    job.mark("converted", *[cp + (k,) for k in ("uuid", "name", "package", "def", "hidden") if k in rc])
    job.left_out("The characters' seats: a character has no number in format 2.", *[cp + (k,) for k in ("seat", "pin") if k in rc])
    job.characters.append((c["uuid"], out))
    job.converted("The character %s, made on %s, with its UUID, stats, start items, skills and equipment rows." % (me, game))


def _equips(job, me, eq, path):
    like = gamenames.by_uuid(eq["like"]) if "like" in eq else None
    if like:
        job.like[me] = like.ref
        job.mark("converted", path + ("like",))
    for n, u in enumerate(eq.get("items") or []):
        job.use(me, job.item_name({"item": u})[0])
        job.mark("converted", path + ("items", n))
    if "items" in eq and not eq["items"]:
        job.mark("converted", path + ("items",))
    if "kinds" in eq:
        job.kinds[me] = list(eq["kinds"])
        job.mark("converted", path + ("kinds",))
    if not eq:
        job.mark("converted", path)


def _record(job, out, c, t, raw, params, text, dp, s):
    """The character's record: stats, texts, start items, skills, equipment rows."""
    me, num, fields = out["id"], behaviourmod.charhost_template().num, t["def"]["fields"]
    pp = dp + ("params",)
    put = {}      # ({offset: (value as written, size, path)})
    for name, v in (raw.get("fields") or {}).items():
        f = fields[name]
        put[num(f["offset"])] = (v, recipes._def_type(f["type"], "")[1], pp + ("fields", name))
    for n, (off, ty, v) in enumerate(raw.get("set") or []):
        put[_num(off)] = (v, recipes._def_type(ty, "")[1], pp + ("set", n))
    by_offset = {num(f["offset"]): n for n, f in fields.items()}
    job.mark("converted", dp + ("kind",), *[pp + (k,) for k in ("from", "text_ids") if k in raw], *[
        pp + (k,) for k in ("fields", "set", "bits") if k in raw and not raw[k]])
    job.mark("left", *[pp + (k,) for k in ("seat",) if k in raw])

    def take(off):
        v = put.pop(off, None)
        if v:
            job.mark("converted", v[2])
        return v[0] if v else None
    stats = {}
    for field, key in STATS.items():
        v = take(num(fields[field]["offset"])) if field in fields else None
        if v is not None:
            stats[key] = _num(v)
    if stats:
        out["stats"] = {k: stats[k] for k in hodmod2.STATS if k in stats}
    # ---- name, title, biography
    ids = {_num(x) for x in raw.get("text_ids") or []}
    for key, field, off in TEXT_FIELDS:
        v = take(off)
        n = _num(v) if v is not None else num(fields[field]["stock"]) if field in fields else sharedchars.NO_TEXT
        own = off in ids or v is not None and n >> 24 == s["built_package"] * 4
        got = text(n >> 16 & 0xFF, n & 0xFFFF) if own and n != sharedchars.NO_TEXT else None
        if got is None and n == sharedchars.NO_TEXT:   # (Axe Armor's record names no text: the bank's own groups are the best there is)
            got = text({"title": 6, "bio": 7, "name": 8}[key], 0)
        if got and all(got.values()):
            out[key] = plain_text(got)
        elif got and key == "bio":
            out[key] = plain_text(dict(got, en=got["en"]))
        elif key == "name":
            job.decide([dp], "The short name of %s isn't among the texts of its package. The name of its \"characters\" entry stands there now." % me,
                       "Look at \"name\" of the character: that is what the game shows.")
    if out.get("title") == out["name"]:
        del out["title"]   # (left out, the game shows the name there)
    # ---- what it starts with
    start = {}
    for n, slot in enumerate(hodmod2.SLOTS):
        off = SLOT_AT + 4 * n
        if off not in put:
            continue
        v, _size, path = put[off]
        take(off)
        if not isinstance(v, dict) and _num(v) == 0:
            start[slot] = None
            continue
        name, why = job.item_name(v if isinstance(v, dict) else _num(v))
        if name is None:
            job.decide([path], "What %s starts with in %s can't be named: %s." % (me, slot, why), "Write \"start\": {\"%s\": \"<item>\"}" % slot)
            continue
        kind, decl = _kind_of(job, name)
        ok = slot in hodmod2.DECLARED_SLOT[decl] if decl else kind is None or kind in hodmod2.SLOT_KINDS[slot]
        if ok:
            start[slot] = name
        else:
            job.decide([path], "%s starts with %s in %s, and format 2 takes only %s there." % (
                me, js(name), slot, " or ".join(hodmod2.SLOT_KINDS[slot])), "Put it in the slot it belongs in, or leave it out.")
    if start:
        out["start"] = start
    _skills(job, out, t, put, take, num, me, pp)
    # ---- equipment rows
    f = fields.get("permission_bits")
    if f:
        stock = bits = num(f["stock"])
        v = take(num(f["offset"]))
        bits = bits if v is None else _num(v)
        for n, (off, _ty, orb, clr) in enumerate(raw.get("bits") or []):
            if _num(off) == num(f["offset"]):
                bits = (bits | _num(orb)) & ~_num(clr)
                job.mark("converted", pp + ("bits", n))
        if bits >> len(hodmod2.SLOTS):
            job.decide([pp], "The equipment rows of %s have a bit format 2 has no name for (0x%X)." % (me, bits), "Leave it out.")
        bits &= (1 << len(hodmod2.SLOTS)) - 1
        if stock & ~bits:
            out["fixed_slots"] = [s for n, s in enumerate(hodmod2.SLOTS) if not bits >> n & 1]
        elif bits & ~stock:
            job.rows.setdefault(me, []).extend(s for n, s in enumerate(hodmod2.SLOTS) if (bits & ~stock) >> n & 1)
    for n, b in enumerate(raw.get("bits") or []):
        if pp + ("bits", n) not in job.said:
            job.decide([pp + ("bits", n)], "The record of %s changes bits at +0x%X, which format 2 has no name for." % (me, _num(b[0])),
                       "Leave it out, or do it with a script.")
    for off, (v, _size, path) in sorted(put.items()):
        job.decide([path], "The record of %s sets %s to %s, which format 2 has no name for." % (
            me, "the field \"%s\"" % by_offset[off] if off in by_offset else "+0x%X" % off, js(v)), "Leave it out, or do it with a script.")


def _kind_of(job, name):
    """(kind, its own "slot" declaration) of an item named as format 2 names it; (None, None) for another mod's."""
    if isinstance(name, str) and name.startswith(gamenames.PREFIX):
        return name[5:].partition("/")[0], None
    m = next((m for m in job.items if m.id == name), None)
    return (m.kind, m.out.get("slot")) if m else (None, None)


def _skills(job, out, t, put, take, num, me, pp):
    """The record's list: how many items, which, and what having them gives."""
    from charhost import charbuild
    f = t["def"]["fields"]
    if "collection_mode" not in f:
        return
    base = num(f["collection_0"]["offset"]) if "collection_0" in f else num(f["collection_count"]["offset"]) + 3
    count_at, mode_at = num(f["collection_count"]["offset"]), num(f["collection_mode"]["offset"])
    room = range(base, base + 4 * 64, 4)
    if not any(o in put for o in (count_at, mode_at, *room)):
        return
    stock_count, stock_mode = num(f["collection_count"]["stock"]), num(f["collection_mode"]["stock"])
    v = take(count_at)
    count = stock_count if v is None else _num(v)
    v = take(mode_at)
    mode = stock_mode if v is None else _num(v)
    items, bad, beyond = [], False, False
    for k, off in enumerate(room):
        had = off in put
        path = put[off][2] if had else None
        v = take(off)
        if k >= count:
            beyond = beyond or had
            continue
        if v is None:
            stock = f.get("collection_%d" % k)
            v = num(stock["stock"]) if stock else 0
        name, why = job.item_name(v if isinstance(v, dict) else _num(v))
        if name is None:
            bad = True
            job.decide([path or pp], "Skill %d in the list of %s can't be named: %s." % (k + 1, me, why),
                       "Add it to \"skill_list\" of the character by its name.")
        elif name not in items:
            items.append(name)
    if beyond:
        job.note("The skill list of %s had values after its last entry (%d), which the game never reads. They are left out." % (me, count))
    by = {v: k for k, v in charbuild.GROWTH.items()}.get(mode)
    kinds = [_kind_of(job, n)[0] for n in items]
    auto = "mastery" if all(k in charbuild.GROWTH_KINDS for k in kinds) else "owned"
    if by is None:
        job.decide([pp], "The skill list of %s has the rule number %d, which format 2 has no name for." % (me, mode),
                   "Write \"growth\": {\"by\": \"none\", \"owned\" or \"mastery\", \"items\": [...]}")
        by = auto
    if items and by == auto and all(k in hodmod2.SLOT_KINDS["skill"] for k in kinds):
        out["skill_list"] = items
    elif by != "mastery" or all(k in hodmod2.GROWTH_KINDS or k is None for k in kinds):
        out["growth"] = {"by": by, "items": items}
    elif not bad:
        job.decide([pp], "%s grows by the mastery of items that have none (%s)." % (me, ", ".join(js(n) for n, k in zip(
            items, kinds) if k not in hodmod2.GROWTH_KINDS)), "Write \"growth\": {\"by\": \"owned\", \"items\": [...]}, or list only sub-weapons, glyphs, "
            "spirits and beasts.")


def _looks(job, i, s, out, c, host):
    """body, voice, menu_art."""
    me = out["id"]
    mine = [r for r in job.runs if r.package == i]
    prefix = "files/packages/%s/" % s["id"]
    own = {n[len(prefix):]: n for n in job.files if n.startswith(prefix)}
    # ---- body
    bodies = [r for r in mine if r.target.lower().startswith("data/opd/player/") and r.target.lower().endswith(".opd")]
    files = [n for n in own if n.lower().startswith("data/opd/player/") and n.lower().endswith(".opd")]
    if len(bodies) == 1 and not files:
        r = bodies[0]
        opd = [r.out.lower().rpartition("/")[2]]
        try:
            out["body"] = sprite_art(job, r, opd, "body" if "body" not in job.used_ids["art"] else me + "-body")
            claim(job, beside(job, r, opd) + [r], "The body art of %s, by the same recipe." % me)
        except ValueError as e:
            rest = [x for x in mine if x.key == r.key]
            job.decide([x.path for x in rest], "The body of %s can't be made in format 2 yet: %s. Without it the character looks like its host." % (me, e),
                       ["Carry the finished sprite files, if they are yours to share: \"body\": \"files/%s/body/\" (one .opd with its .csr pages and .col "
                        "palette)." % me, "Or keep the format 1 mod until this recipe can be split."], cant=True, was=_run_was(rest))
            for x in rest:
                x.claimed = True
    elif len(files) == 1 and not bodies:
        folder = files[0].rpartition("/")[0] + "/"
        out["body"] = job.file_in_own_folder(me + "/body", {n[len(folder):]: f for n, f in own.items() if n.startswith(folder)})
        job.own_used |= {n for n in own.values() if n.startswith(prefix + folder)}
        job.converted("The body art of %s, from the files the mod carries." % me)
    elif bodies or files:
        choices, told = [], []
        for r in bodies:
            opd = [r.out.lower().rpartition("/")[2]]
            try:
                choices.append("Use the sprite its recipe makes: \"body\": %s (that recipe is in \"art\" already)" % js(sprite_art(job, r, opd, me + "-body")))
            except ValueError:
                pass
            told += beside(job, r, opd) + [r]
        for r in told:
            r.claimed = True
        choices.append("Or carry the whole body, if it is yours to share: one .opd with its .csr pages and .col palette in one folder, \"body\": \"files/%s/body/\"" % me)
        job.decide(list(dict.fromkeys(r.path for r in told)) or [("packages", i)], "The package of %s has %d body sprites (%s), and format 2 takes one, with its "
                   "pictures from the same place." % (me, len(bodies) + len(files), ", ".join([n.rpartition("/")[2] + ", which the mod carries" for n in files] + [
                       r.target.rpartition("/")[2] + ", made by a recipe" for r in bodies])), choices, was=dict({"carried": sorted(files)}, **(
                           {"recipe": _run_was(told)} if told else {})))
    else:
        job.note("%s has no body art of its own, so it looks like its host." % me)
    # ---- voice
    voice = [r for r in mine if VOICE_FILE.match(r.target)]
    files = {n: f for n, f in own.items() if VOICE_FILE.match(n)}
    if voice:
        r = next((x for x in voice if x.target.lower().endswith(".xsb") and not x.target.lower().startswith("data/sound/vxj")), voice[0])
        try:
            if len({x.key for x in voice}) != 1:
                raise ValueError("its files come from more than one recipe")
            if r.kind == "host-voice-bank":
                out["voice"] = {"art": add_art(job, r.kind, r.params, "voice")}
            elif r.kind == "rom-sound":
                bank = one_bank(r.params, r.out.rpartition(".")[0])[0]
                out["voice"] = {"art": add_art(job, r.kind, bank, "voice")}
                job.voice_cues.update((x["name"], out["voice"]["art"]) for x in bank["banks"][0]["cues"])
            else:
                raise ValueError("the recipe \"%s\" makes no voice bank format 2 knows" % r.kind)
            claim(job, voice, "The voice of %s, by the same recipe." % me)
        except ValueError as e:
            job.decide([x.path for x in voice], "The voice of %s can't be converted: %s." % (me, e), "Record its lines as .wav files named by the line, "
                       "\"voice\": \"files/%s/voice/\" (hurt.wav, attack.wav, select.wav), or write \"voice\": false for a silent one." % me,
                       was=_run_was(voice))
            for x in voice:
                x.claimed = True
    elif files:
        out["voice"] = job.file_in_own_folder(me + "/voice", {re.sub(r"_CH\d+", "_CH", n.rpartition("/")[2], flags=re.I): f for n, f in files.items()})
        job.own_used |= set(files.values())
        job.converted("The voice of %s, from the sound banks the mod carries." % me)
    elif sharedchars._mute(_Host(host)):
        pass
    else:
        out["voice"] = False
        job.note("%s brought no voice bank, so in format 1 it makes no sound when it attacks or is hurt. \"voice\": false keeps that. Take that line out, and "
                 "it has its host's voice." % me)
    # ---- menu pictures
    menu = [r for r in mine if r.target.lower().startswith("data/menu/")]
    files = {n: f for n, f in own.items() if n.lower().startswith("data/menu/")}
    if menu:
        r = menu[0]
        p = r.params
        png = (p.get("files") or {}).get(resrecipes.MENU_PORTRAIT if r.kind == "nathan-menu-art" else resrecipes.MENU_ART)
        like = "game:character/simon" if r.kind == "nathan-menu-art" else _laid_out_like(p)
        if len({x.key for x in menu}) == 1 and png and like:
            if like != "game:character/simon":
                out["menu_like"] = like
            folder = png.rpartition("/")[0] + "/"
            alone = [n for n in job.files if n.startswith(folder) and n.lower().endswith((".png", ".dds"))] == [png] and folder != "files/"
            out["menu_art"] = folder if alone else job.file_in_own_folder(me + "/menu", {png.rpartition("/")[2]: png})
            hud = (p.get("files") or {}).get(resrecipes.HUD_ART)
            boxes = p.get("crops")
            if r.kind == "nathan-menu-art":   # (it cut every picture with Nathan's boxes: they are right for his portrait only)
                his = hashlib.sha256(job.files.get(png) or b"").hexdigest() == nathan_menu_art.PORTRAIT_SHA256
                boxes = nathan_menu_art.CROPS if his else None
            claim(job, menu, "The portrait of %s, from which the Mod Loader makes the menu pictures." % me)
            if boxes:
                out["hud_icon"] = hud or {"portrait": list(boxes["face"])}
                out["menu_boxes"] = {k: list(boxes[k]) for k in hodmod2.MENU_BOXES}
            else:
                _ask_head(job, me, [x.path for x in menu], "Format 1 cut the portrait of %s where Nathan's head is in his" % me, _run_was(menu))
        else:
            job.headless.add(me)
            job.decide([x.path for x in menu], "The menu pictures of %s are laid out like another character's, and format 2 lays a portrait out only "
                       "one way." % me, ["Use the portrait as it is and look at the result: \"menu_art\": \"files/<folder with one .png>/\"",
                                     "Or make the four pictures yourself: chara_SEL.dds, ui_chara.dds, ui_face.dds and g_face.dds in one folder.",
                                     "With the portrait (or no picture at all) the character also needs its head in the HUD: " + hodmod2.HUD_ICON_HOW],
                       was=_run_was(menu))
            for x in menu:
                x.claimed = True
    elif files:
        out["menu_art"] = job.file_in_own_folder(me + "/menu", {re.sub(r"\d\d(\.dds)\Z", r"\1", n.rpartition("/")[2], flags=re.I): f for n, f in files.items()})
        job.own_used |= set(files.values())
        job.converted("The menu pictures of %s, from the files the mod carries." % me)
        if not any(n.lower() == (out["menu_art"] + "g_face.dds").lower() for n in list(job.files) + list(job.new_files)):
            _ask_head(job, me, [("packages", i)], "The menu pictures of %s have none for the HUD (g_face.dds)" % me, sorted(files))
    else:
        _ask_head(job, me, [("packages", i)], "%s brought no menu pictures" % me, {"menu pictures": None})
    # ---- a copy of the host's own weapon art: a copied weapon has it anyway
    for r in mine:
        if r.kind == "host-weapon-art" and not r.claimed:
            r.claimed = True
            job.left_out("The copy of the host's weapon art: a copy of a game weapon has its art by itself.", r.path)


def _laid_out_like(p):
    """The game: character whose menu pictures a character-menu-art recipe's are laid out like, None for none known."""
    for g in gamenames.names()["character"].values():
        at = sharedchars.menu_layout(hodmod2.Ref("game", "character", g.name, g.uuid, g.number))
        if g.name != "axe-armor" and (p.get("reference"), p.get("slot")) == (at["reference"], at["slot"]):
            return g.ref
    return None


def _ask_head(job, me, paths, why, was):
    """The open point for a character whose head in the HUD nothing in the mod tells: the author shows it, no guess."""
    job.headless.add(me)
    job.decide(paths, "%s, and in format 2 every character defines its own head in the HUD." % why, "Give the character %s the key "
               "\"hud_icon\": %s" % (me, hodmod2.HUD_ICON_HOW), was=was)


class _Host:
    """What sharedchars._mute asks of a character."""

    def __init__(self, template):
        number = sharedchars._by_name(template)["module"]["character_id"]
        g = next(g for g in gamenames.names()["character"].values() if g.number == number)
        self.host = hodmod2.Ref("game", "character", g.name, g.uuid, g.number)


def _run_was(runs):
    r = runs[0]
    return {"kind": r.kind, "params": r.params, "files": sorted({x.target for x in runs})}


def one_bank(params, name):
    """(rom-sound params cut down to one bank, the bank's name format 2 can read)."""
    b = next((b for b in params["banks"] if name.lower() in (b["name"].lower(), (b.get("twin") or {}).get("name", "").lower())), None)
    if b is None:
        raise ValueError("its recipe has no bank %s" % name)
    new = b["name"] if b["name"].startswith("VX_") else "VX_" + re.sub(r"^[A-Za-z]{2}_", "", b["name"])
    sounds = {c["sound"] for c in b["cues"]}
    return dict(params, banks=[dict(b, name=new)], sounds={k: v for k, v in params["sounds"].items() if k in sounds}), new


def _package(job, i, s):
    """The rest of a package: what only numbered files need, and what nobody took."""
    raw, p = job.raw["packages"][i], ("packages", i)
    job.left_out("The mod's own package (its id, number and title): the Mod Loader puts every format 2 mod in one package of its own.",
                 *[p + (k,) for k in ("id", "uuid", "title", "built_package", "max_package", "seat_names") if k in raw])
    for k in ("make", "add"):
        if k in raw and not raw[k]:
            job.mark("left", p + (k,))
    texts, used = _bank_texts(s), job.texts_used.get(i, set())
    banks = [p + ("make", rel) for rel, r in s["make"].items() if r["kind"] == "text-bank"]
    left = [(g, k, v) for g, lst in (texts.get("en") or next(iter(texts.values()), {})).items() for k, v in enumerate(lst) if (g, k) not in used and v]
    if left and job.raw.get("behaviour", {}).get("scripts") and all(isinstance(v, str) for _g, _k, v in left):
        _name_texts(job, texts, left)
        job.converted("The texts, written where they are used, in every language that differs from English.", *banks)
    elif left:
        job.decide(banks, "%d text%s of the mod's own text files %s used by no item or character here: %s." % (
            len(left), "s" * (len(left) != 1), "are" if len(left) != 1 else "is",
            "; ".join(js(v if isinstance(v, str) else "a text of the game") for _g, _k, v in left[:4]) + (" ..." if len(left) > 4 else "")),
            ["If a script shows them, give each a name, \"text_keys\": {\"my-text\": {\"en\": \"...\", \"ja\": \"...\"}}, and write hod.text(\"my-text\") there.",
             "Otherwise leave them out."], was=[v for _g, _k, v in left])
    elif banks:
        job.converted("The texts, written where they are used, in every language that differs from English.", *banks)
    for rel, r in s["make"].items():
        path = p + ("make", rel)
        if path in job.said or any(q[:len(path)] == path for q in job.said) or r["kind"] in resrecipes.KINDS:
            continue
        job.decide([path], "The package makes %s with the recipe \"%s\", which belongs to nothing this tool could convert." % (rel, r["kind"]),
                   "If it holds items, write each as an entry of \"items\" (\"copy_of\": \"game:<kind>/<name>\"). Otherwise leave it out.")
    if raw.get("add"):
        job.decide([p + ("add",)], "The package adds files taken from another game (%s), and format 2 has no words for that yet." % ", ".join(list(raw["add"])[:4]),
                   "Keep the format 1 mod for them.", cant=True)
    if raw.get("player_module") is not None:
        job.decide([p + ("player_module",)], "The package brings a compiled player module, which format 2 never has.",
                   "Make the character on a host and its moves in a script.", cant=True)
    prefix = "files/packages/%s/" % s["id"]
    rest = sorted(n for n in job.files if n.startswith(prefix) and n not in job.own_used)
    if rest:
        job.group(("own", i), p, "The package carries files format 2 has no place for: %s.", "Keep the format 1 mod for them, or leave them out.",
                  cant=True, what=", ".join(n[len(prefix):] for n in rest[:8]) + (" and %d more" % (len(rest) - 8) if len(rest) > 8 else ""))
        for n in rest:
            job.new_files[n] = job.files[n]


def _name_texts(job, texts, left):
    """The mod's own texts no item or character uses, as "text_keys" for its scripts; one an item has already isn't written twice."""
    have = {js(m.out.get(k)) for m in job.items for k in ("name", "description")}
    named = job.out.setdefault("text_keys", {})
    first = len(named)
    job.used_ids["text_keys"].update(named)   # (the author's own keep their names and texts)
    for g, k, _v in left:
        langs = {lang: (by.get(g) or [])[k] for lang, by in texts.items() if k < len(by.get(g) or []) and by[g][k]}
        text = plain_text(langs) if "en" in langs else langs
        if js(text) in have:
            continue
        key = unique(slug(langs.get("en", "text").partition("\n")[0], "text")[:40].strip("-"), job.used_ids["text_keys"])
        named[key] = text
        job.text_order.append(key)
    if len(named) > first:
        job.note("%d texts of the mod's own that no item or character uses are in \"text_keys\" now, named by their first line: %s ... A script "
                 "shows one with hod.text(\"<name>\"). Take out those nothing shows." % (len(named) - first, ", ".join(list(named)[first:first + 3])))


# ------------------------------------------------------------------ the script block
def convert_behaviour(job):
    raw, b = job.raw.get("behaviour"), ("behaviour",)
    if raw is None:
        return
    job.mark("left", b + ("api",), b + ("families",))
    if "reload" in raw:
        job.left_out("behaviour.reload: format 2 has no such setting.", b + ("reload",))
    if raw.get("scripts"):
        job.out["scripts"] = [{k: s[k] for k in ("id", "lua", "wasm") if k in s} for s in raw["scripts"]]
        job.converted("The scripts, as they are. Format 2 runs them by new rules: see \"Script lines to change\".", *[
            b + ("scripts", n, k) for n, s in enumerate(raw["scripts"]) for k in ("id", "lua", "wasm") if k in s])
        job.left_out("\"compile\" of a script: format 2 has no such setting.", *[b + ("scripts", n, "compile") for n, s in enumerate(
            raw["scripts"]) if "compile" in s])
    else:
        job.mark("left", b + ("scripts",))
    _items_block(job, raw, b)
    _host_entries(job, raw, b)
    _data(job, raw, b)
    _bins(job, raw, b)
    _motions(job, raw, b)
    _assets(job, raw, b)
    _menu_icons(job, raw, b)
    _menu_labels(job, raw, b)
    _levels(job, raw, b)
    for n, r in enumerate(raw.get("rows") or []):
        own = isinstance(r.get("item"), (dict, str)) and job.item_name(r["item"] if isinstance(r["item"], dict) else {"item": r["item"]})[0]
        if own and not str(own).startswith(gamenames.PREFIX) and r.get("default") == "native" and not any(
                m.id == own and m.kind == "weapon" for m in job.items):
            job.decide([b + ("rows", n)], "%s works by itself in format 1 (\"default\": \"native\"), beside the scripts. In format 2 a skill of a mod with "
                       "scripts that no script claims does nothing, unless it is a copy of a game skill, which fires that one's shot." % own,
                       ["Say it in a script: hod.claim_skill{item = \"%s\", result = \"native\"}" % own, "Leave it, if it is such a copy."])
        elif own and not str(own).startswith(gamenames.PREFIX):
            job.left_out("behaviour.rows: the Mod Loader tells the script engine about the mod's own items by itself.", b + ("rows", n))
        else:
            kind, index = next((k.name for k in itemslots.KINDS.values() if k.cast and k.cast == r.get("kind")), None), r.get("index")
            name = job.known((kind, index), "")[0] if kind else None
            if name and not name.startswith(gamenames.PREFIX):
                job.left_out("behaviour.rows: the Mod Loader tells the script engine about the mod's own items by itself.", b + ("rows", n))
            else:
                job.decide([b + ("rows", n)], "The mod claims a skill row of the game%s for its scripts." % (" (%s)" % name if name else ""),
                           "Claim it in the script: hod.claim_skill{item = \"%s\", result = \"handled\"}" % (name or "game:<kind>/<name>"))
    if "rows" in raw and not raw["rows"]:
        job.mark("left", b + ("rows",))
    for k, what in NO_BLOCK.items():
        if k in raw:
            if raw[k]:
                job.decide([b + (k,)], "%s can't be written in format 2 yet." % what, "Keep the format 1 mod for it, or do without.", cant=True)
            else:
                job.mark("left", b + (k,))


def _levels(job, raw, b):
    """behaviour.collision_shapes and gimmick_tags -> "levels" (OPENHOD_FORMAT2_STAGE_KEYS.md 2.3, 2.4): no default_code,
    an alias by its game:cell/ name, a prompt_text number by its game:text/ name."""
    shapes, coded = [], []
    for n, e in enumerate(raw.get("collision_shapes") or []):
        p = b + ("collision_shapes", n)
        if "height" in e:
            job.decide([p], "The collision shape %s is made by a pure function (height), and format 2 has no pure functions yet." % e.get("id"),
                       "Draw its body as a picture: \"mask\": 16 strings of 16 # and . (the shape's id stays the same)", cant=True)
            continue
        shapes.append(kinds.shape_to_levels(e))
        job.mark("converted", p)
        if e.get("default_code") is not None:
            coded.append("%s (0x%02X)" % (e.get("id"), e["default_code"]))
    if coded:
        job.note("The collision shapes %s lose their default_code: format 2 has none. Levels name a shape by the mod's UUID and "
                 "the shape's id; a level made before shapes had ids (its cells 0x11-0x16 with no table) runs only with "
                 "Enhanced Level Editor Features' six blocks." % ", ".join(coded))
    if shapes:
        job.out.setdefault("levels", {})["collision_shapes"] = shapes
        job.converted("The collision shapes it adds for levels (levels.collision_shapes).")
    elif "collision_shapes" in raw and not raw["collision_shapes"]:
        job.mark("left", b + ("collision_shapes",))
    tags = []
    for n, t in enumerate(raw.get("gimmick_tags") or []):
        p = b + ("gimmick_tags", n)
        e, left = kinds.tag_to_levels(t)
        tags.append(e)
        if left is None:
            job.mark("converted", p)
        else:
            job.mark("converted", *[p + (k,) for k in t if k != "prompt_text"])
            job.decide([p + ("prompt_text",)], "The prompt of the mirror tag %s is the game's text 0x%08X (group %d, line %d), which has no "
                       "game:text/ name yet." % (t.get("tag"), left, left >> 16, left & 0xFFFF),
                       "Write the text itself: \"prompt_text\": \"Open\" (or {\"en\": ..., \"de\": ...}) in that tag of levels.gimmick_tags")
    if tags:
        job.out.setdefault("levels", {})["gimmick_tags"] = tags
        job.converted("The tags it adds to the game's stage objects (levels.gimmick_tags).")
    elif "gimmick_tags" in raw and not raw["gimmick_tags"]:
        job.mark("left", b + ("gimmick_tags",))


def _items_block(job, raw, b):
    for n, v in (raw.get("items") or {}).items():
        if itemslots.is_official(v):
            job.names[n] = next(g.ref for g in gamenames.names()[v["kind"]].values() if g.number == itemslots.KINDS[v["kind"]].base + v["official"])
        else:
            name = job.item_name(v)[0]
            job.names[n] = name if isinstance(name, str) else name["uuid"] if name else v["item"]
        job.mark("converted", b + ("items", n))
    if raw.get("items"):
        job.converted("The names scripts find items by (behaviour.items): an item's \"id\" is its name in scripts now.")


def _host_entries(job, raw, b):
    chars = dict(job.characters)
    for n, r in (raw.get("characters") or {}).items():
        p = b + ("characters", n)
        u = identity.parse(r["character"]) if identity.is_uuid(r["character"]) else None
        if "host" not in r:
            name = job.char_ids.get(u) or (gamenames.by_uuid(u).ref if u and gamenames.by_uuid(u) else None)
            job.char_names[n] = name or u or n
            job.left_out("The names scripts find characters by (behaviour.characters): a character's \"id\" is its name in scripts now.", p)
            continue
        job.char_names[n] = job.char_ids.get(u, n)
        out = chars.get(u)
        if out is None:
            job.decide([p], "The scripts of %s belong to a character this tool couldn't convert." % n, "Write them in that character's entry: \"scripts\": %s" % js(
                r["scripts"]))
            continue
        job.mark("converted", p + ("character",), p + ("host",), p + ("scripts",), *[p + (k,) for k in ("name",) if k in r])
        out["scripts"] = list(r["scripts"])
        if r.get("motions") is not None:
            f = (raw.get("data") or {}).get(r["motions"])
            if isinstance(f, str):
                out["motions"] = f
                job.converted("The motions of %s." % n, p + ("motions",))
            else:
                job.decide([p + ("motions",)], "The motions of %s come from a file the mod makes on the player's PC, and format 2 takes a file of the mod." % n,
                           "Put the motions in a file: \"motions\": \"files/motions.json\"", cant=True)
        for k in ("move", "native_off", "states", "held", "hurt"):
            if k in r:
                if r[k]:
                    out[k] = copy.deepcopy(r[k])
                job.mark("converted", p + (k,))
        for k in ("borrow", "mechanics"):
            if k in r:
                if r[k]:
                    out[k] = [dict(x, **{"from": _Host(x["from"]).host.name}) for x in r[k]]
                job.mark("converted", p + (k,))
        if r.get("commands"):
            _commands(job, raw, r, out, p + ("commands",))
        elif "commands" in r:
            job.mark("left", p + ("commands",))
        sv = r.get("select_voice")
        if sv is not None:
            bank = next((x for x in ((raw.get("assets") or {}).get("sounds") or []) if x["id"] == sv["bank"]), None)
            got = _sound(job, bank["bank"], bank["id"]) if bank else None
            stem = bank["bank"].rpartition("/")[2].rpartition(".")[0] if bank else ""
            if got and sv["cue"] == stem + "_SELECT":
                out["select_voice"] = {"art": got[1]}
                job.converted("The voice of %s on Character Select." % out["id"], p + ("select_voice",))
            elif got:
                out["select_voice"] = dict({"art": got[1]}, **{k: sv[k] for k in ("cue", "cue_ja") if sv.get(k)})
                job.converted("The voice of %s on Character Select, a line of the scripts' sound bank." % out["id"], p + ("select_voice",))
            else:
                has = out.get("voice") and any(x.endswith("_SELECT") for x in job.voice_cues)
                job.decide([p + ("select_voice",)], "The line %s plays on Character Select (%s) can't be taken over." % (out["id"], sv["cue"]),
                           ["Leave it out: the voice it has already holds a line for Character Select (a cue named ..._SELECT)."] * bool(has) + [
                           "Put a recording named select.wav in its voice folder, or write \"select_voice\": {\"art\": \"<recipe>\"} of a recipe whose bank VX_<name> "
                           "has a cue VX_<name>_SELECT."])
        for k, what in NO_KEY.items():
            if k in r:
                if r[k]:
                    job.decide([p + (k,)], "\"%s\" of %s (%s) can't be written in format 2 yet." % (k, out["id"], what),
                               "Keep the format 1 mod if it can't do without; otherwise leave it out.", cant=True)
                else:
                    job.mark("left", p + (k,))


def _commands(job, raw, r, out, p):
    """A host character's "commands" file: what each of the host's typed commands asks for, by names."""
    f = (raw.get("data") or {}).get(r["commands"])
    try:
        known = hodmod2.command_names(behaviourmod.host_template(r["host"]))
        got = {}
        for e in json.loads(job.files[f].decode("utf-8-sig")).get("martial_query") or []:
            if e["type"] == 9:
                ask = hodmod2.WEAPON_SKILL
            elif e["art"] < 0:
                ask = None
            else:
                ask, why = job.known(("martial", int(e["art"])), "martial art %d" % e["art"])
                if ask is None:
                    raise ValueError(why)
            if e["command"] >= len(known):
                raise ValueError("%s has no typed command number %d" % (r["host"], e["command"]))
            got[known[int(e["command"])]] = ask
    except (KeyError, TypeError, ValueError, UnicodeDecodeError) as e:
        job.decide([p], "\"commands\" of %s (what its typed commands ask for) can't be converted: %s." % (out["id"], e),
                   "Write it by names: \"commands\": {\"%s\": \"<a martial art of the mod>\"}" % hodmod2.WEAPON_SKILL)
        return
    if got:
        out["commands"] = got
    job.converted("What the typed commands of %s ask for." % out["id"], p)


def _data(job, raw, b):
    texts = [v for n, v in job.files.items() if n.endswith((".lua", ".wasm"))]
    out = {}
    for n, v in (raw.get("data") or {}).items():
        p = b + ("data", n)
        if isinstance(v, dict) and v.get("computed") == mod2files.OPTIONS_DATA:
            job.mark("converted", p)
            if n != mod2files.OPTIONS_DATA:
                job.data_names[n] = mod2files.OPTIONS_DATA
                job.note("Scripts find the player's choices as hod.data(\"options\") now, no longer as \"%s\"." % n)
            continue
        if isinstance(v, dict) and v.get("computed") == "music-zones":   # (hodmod.BEHAVIOUR_COMPUTED: levels.music_zones)
            job.out.setdefault("levels", {})["music_zones"] = True
            job.converted("The music zones of the chapters that need the mod (levels.music_zones).", p)
            readers = [x["lua" if "lua" in x else "wasm"] for x in raw.get("scripts") or [] if
                       any(q in job.files.get(x.get("lua") or x.get("wasm") or "", b"") for q in (b'"%s"' % n.encode(), b"'%s'" % n.encode()))]
            job.decide([p], "A script read the music zones from the data file \"%s\"%s; format 2 gives scripts no zones." % (
                n, " (%s)" % ", ".join(readers) if readers else ""),
                "OpenHoD runs the zones itself: delete the script if that is all it does, and its entry in \"scripts\".")
            continue
        if isinstance(v, dict) and "build" in v:
            out[_data_name(job, raw, n)] = copy.deepcopy(v)
            job.converted("The data files a recipe makes for the scripts on the player's PC.", p)
            continue
        if isinstance(v, dict) and v.get("computed") == "package-text" and job.text_order:
            job.decide([p], "The data file \"%s\" gave the scripts the number of the mod's text bank. Format 2 has no such number: the texts are in "
                       "\"text_keys\" now, in the order they had in the bank (%s, %s, ...)." % (n, job.text_order[0], job.text_order[min(1, len(
                           job.text_order) - 1)]),
                       "In the script, write hod.text(\"<name>\") where a number was worked out from hod.data(\"%s\"), and take that line out." % n)
            continue
        if not isinstance(v, str):
            job.decide([p], "The data file \"%s\" is worked out by the Mod Loader (%s), and format 2 has no word for that." % (n, v.get("computed")),
                "Write what the script needs into a file of the mod, \"data\": {\"%s\": \"files/%s.json\"}, or have the script do without it." % (n, n), cant=True)
            continue
        job.mark("converted", p)
        said = any(q in t for t in texts for q in (b'"%s"' % n.encode(), b"'%s'" % n.encode())) or any(x["lua" if "lua" in x else "wasm"].endswith(".wasm")
                                                                                                        for x in raw.get("scripts") or [])
        keys = [k for c in (raw.get("characters") or {}).values() for k in ("motions", "commands") if c.get(k) == n]
        if keys and not said:
            if "commands" in keys:
                job.files_open.add(v)
            continue   # (only the character names it)
        out[_data_name(job, raw, n)] = v
    if out:
        job.out["data"] = out
        job.converted("The scripts' data files. They are copied as they are: look in them for item numbers, seats and file paths too.")


def _data_name(job, raw, n):
    """The name of a data file in format 2: its own, but "options" is the Mod Loader's there."""
    if n != mod2files.OPTIONS_DATA:
        return n
    new = unique("options-file", set(raw["data"]))
    job.data_names[n] = new
    job.note("The data file \"options\" is called \"%s\" now: hod.data(\"options\") is always the player's choices in format 2." % new)
    return new


def _bins(job, raw, b):
    if raw.get("bins"):
        job.out["bins"] = copy.deepcopy(raw["bins"])
        job.converted("The scripts' data files in binary form (bins).", b + ("bins",))
    elif "bins" in raw:
        job.mark("left", b + ("bins",))


def _motions(job, raw, b):
    """Other animations for moves of the game's characters: "motions" of each character now."""
    for n, e in enumerate(raw.get("motions") or []):
        who = "%scharacter/%s" % (gamenames.PREFIX, _Host(e["base"]).host.name)
        job.motions.setdefault(who, []).append(copy.deepcopy({k: e[k] for k in ("action", "anim")}))
        job.converted("The motions it changes on the game's own characters, as \"motions\" of each.", b + ("motions", n))
    if "motions" in raw and not raw["motions"]:
        job.mark("left", b + ("motions",))


def _sound(job, path, sid):
    """(sound id, art id) of a sound bank the mod makes at a game path, or None. Made once."""
    key = path.lower()
    if key in job.banks:
        return job.banks[key]
    stem = path.rpartition("/")[2].rpartition(".")[0]
    runs = [r for r in job.runs if r.target.lower().rpartition("/")[2] in (stem.lower() + ".xsb", stem.lower() + ".xwb")]
    got = None
    if runs and job.out.get("scripts"):
        r = runs[0]
        twin = [x for x in job.runs if x.key == r.key and x.target.lower().rpartition("/")[2].startswith("vxj_" + stem.lower()[3:] + ".")]
        try:
            if r.kind == "rom-sound":
                params, name = one_bank(r.params, r.out.rpartition(".")[0])
                aid = add_art(job, r.kind, params, "bank-" + sid)
                if name != stem:
                    job.note("The sound bank %s is called %s now: format 2 asks for that form. The cues keep their names." % (stem, name))
            elif r.kind == "host-voice-lines":
                aid = add_art(job, r.kind, r.params, "lines")
            else:
                raise ValueError(r.kind)
            got = (unique(slug(sid, "sound"), job.used_ids["sounds"]), aid)
            job.out.setdefault("sounds", []).append({"id": got[0], "art": aid})
            claim(job, runs + twin, "The scripts' sound banks, by the same recipes.")
            for e in ("xsb", "xwb"):
                job.mod_paths["%s.%s" % (key.rpartition(".")[0], e)] = "local b = hod.data(\"assets\").sounds[\"%s\"] and then hod.sound_bank(b.xsb, b.xwb)" % got[0]
        except (ValueError, KeyError):
            got = None
    job.banks[key] = got
    return got


def _assets(job, raw, b):
    a, p = raw.get("assets") or {}, b + ("assets",)
    if "assets" in raw and not any(a.values()):
        job.mark("left", p)
    for n, s in enumerate(a.get("sounds") or []):
        if _sound(job, s["bank"], s["id"]):
            job.mark("converted", p + ("sounds", n))
        else:
            made = any(r.target.lower() == s["bank"].lower() for r in job.runs)
            job.decide([p + ("sounds", n)], "The sound bank \"%s\" (%s) %s." % (s["id"], s["bank"], "can't be made in format 2" if made else
                       "is one of the game's own, and format 2 lists only the mod's"),
                       "In the script, load it by its path: hod.sound_bank(\"%s\", \"%s\")" % (s["bank"], s["bank"][:-3] + "xwb") if not made else
                       "Make it with a recipe format 2 knows: \"sounds\": [{\"id\": \"%s\", \"art\": \"<recipe>\"}]" % s["id"])
    made = {r.target.lower() for r in job.runs}
    for n, s in enumerate(a.get("sprites") or []):
        if s["path"].lower() in made:
            job.left_out("behaviour.assets.sprites: a script finds the sprite of one of the mod's items as hod.data(\"assets\").sprites[\"<item id>\"] "
                         "now.", p + ("sprites", n))
        else:
            job.decide([p + ("sprites", n)], "Scripts find the game's sprite %s as \"%s\" in hod.data(\"assets\"), and format 2 lists only the sprites of the "
                       "mod's own items there." % (s["path"], s["id"]), "In the script, name it by its path: hod.sprite(\"%s\")" % s["path"])
    if a.get("textures"):
        job.decide([p + ("textures",)], "The pictures scripts draw (%s) can't be listed in format 2 yet." % ", ".join(t["id"] for t in a["textures"][:8]),
                   "Keep the format 1 mod for them, or draw with the sprites of the mod's items.", cant=True)
    for k in ("sounds", "sprites", "textures"):
        if k in a and not a[k]:
            job.mark("left", p + (k,))


def _menu_labels(job, raw, b):
    slots = {v: k for k, v in kinds.HEADER_SLOTS.items()}
    for n, e in enumerate(raw.get("menu_labels") or []):
        p = b + ("menu_labels", n)
        who = [(job.char_ids.get(identity.parse(c["character"])) if identity.is_uuid(c.get("character")) else None) if isinstance(c, dict)
               else job.character_name(c) for c in e["characters"]]
        if all(who):
            for w in who:
                job.slot_names.setdefault(w, {})[slots[e["slot"]]] = e["text"]
            job.converted("The headers of the equipment list, as \"slot_names\" of each character.", p)
        else:
            job.decide([p], "The header \"%s\" is for a character that is neither the game's nor this mod's." % e["text"],
                       "Write it in the character you mean: \"slot_names\": {\"%s\": \"%s\"}" % (slots[e["slot"]], e["text"]))
    if "menu_labels" in raw and not raw["menu_labels"]:
        job.mark("left", b + ("menu_labels",))


def _menu_icons(job, raw, b):
    for n, e in enumerate(raw.get("menu_icons") or []):
        p = b + ("menu_icons", n)
        oid = e["frame"].partition("/")[0] if isinstance(e["frame"], str) else None
        runs = [r for r in job.runs if r.kind == "card-icon-art"] if oid else []
        png = next(iter((runs[0].params.get("files") or {}).values()), None) if runs else None
        who = []
        for c in e["characters"]:
            if isinstance(c, dict):
                who.append(job.char_ids.get(identity.parse(c["character"])) if identity.is_uuid(c["character"]) else None)
            else:
                who.append(job.character_name(c))
        if png and all(who):
            for w in who:
                job.slot_icons.setdefault(w, {})[e["slot"]] = png
            claim(job, runs, "The picture in the \"%s\" slot of the equipment page." % e["slot"])
            job.mark("converted", p)
        else:
            job.decide([p], "The picture of the \"%s\" slot is a frame of the game's menu file, and format 2 takes a picture." % e["slot"],
                       "Write \"slot_icons\": {\"%s\": \"files/icons/slot.png\"} in the character." % e["slot"])
    if "menu_icons" in raw and not raw["menu_icons"]:
        job.mark("left", b + ("menu_icons",))
