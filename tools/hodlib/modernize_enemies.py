"""Part of `hodtools modernize` (modernize.py): a format 1 mod's own enemies and shots (`enemy_kit`, the script block's `enemies`
and `shots`, the shot clones in its package and an item's `shot`) as format 2's `enemies` and `shots`
(docs/research/OPENHOD_FORMAT2_ENEMIES.md section 7). Nothing gets a number: an enemy keeps the UUID levels know it by
(levelrefs.enemy_uuid of its old module name), a shot is named by its id, and a drop goes in "loot"."""
import copy
import re

from . import itemslots, levelrefs, mod2enemies
from .modernize import js, legal_id, plain_text, slug, unique

TEMPLATE_OF = {t["module"].lower(): n for n, t in mod2enemies.TEMPLATES.items()}   # ({module: game: enemy name})
SHOT_OF = {t["module"].lower(): n for n, t in mod2enemies.SHOTS.items()}           # ({module: format 2 shot base})
ENEMY_STRINGS = ("module_name", "sprite", "common_sprite", "pdb_path")    # (an enemy clone's names that follow from format 2's keys)
SHOT_STRINGS = ("sprite", "common_sprite")
KIND_OF = {v: k for k, v in itemslots.SHOT_TYPE.items()}                  # ({a soul clone's category: the item kind})
GAME_SHOT = 11                                                            # (preload_shots' category of an enemy's shot)
NUMBER_RE = r"(?<![\w.])(?:0[xX]0*%X|%d)(?![\w.])"


def _num(v):
    try:
        return int(v, 0) if isinstance(v, str) else int(v) if isinstance(v, int) and not isinstance(v, bool) else None
    except ValueError:
        return None


def _chance(tenths):
    v = round(tenths / 10, 4)
    return int(v) if v == int(v) else v


class _Parts:
    """What the format 1 manifest says about one mod's enemies and shots."""

    def __init__(self, job):
        self.job, self.kit = job, job.raw.get("enemy_kit") or {}
        bh = job.raw.get("behaviour") or {}
        self.lines = {k: list(enumerate(bh.get(k) or [])) for k in ("enemies", "shots")}
        self.used_lines = {"enemies": set(), "shots": set()}
        self.clones = {}     # ({module name, small letters: (path, params)}: the package's module-clone recipes)
        self.made = {}       # ({folder or file, small letters: (path, kind, params)}: what the packages make)
        for i, s in enumerate(job.raw.get("packages") or []):
            for rel, r in (s.get("make") or {}).items():
                p = ("packages", i, "make", rel)
                if r.get("kind") == "module-clone":
                    self.clones[str((r.get("params") or {}).get("name", "")).lower()] = (p, r.get("params") or {})
                else:
                    self.made[rel.lower()] = (p, r.get("kind"), r.get("params") or {})
        self.ids = set()     # (one list for enemies and shots: the script engine keeps both in one)
        self.shot_ids = {}   # ({shot module, small letters: format 2 shot id})
        self.shot_sets = {}  # ({format 2 shot id: the clone's "set"})
        self.art_paths = {}  # ({package path of an art recipe: art id})
        self.voices = None   # (the art id of the kit's voice recipe)

    def line(self, key, module, slot):
        """(index, line) of the script block's line for a module, or (None, None)."""
        for n, line in self.lines[key]:
            if str(line.get("module", "")).lower() == module.lower() or slot is not None and _num(line.get("slot")) == slot:
                self.used_lines[key].add(n)
                return n, line
        return None, None

    def name(self, line, fallback):
        if line and legal_id(line.get("id")) and line["id"] not in self.ids:
            self.ids.add(line["id"])
            return line["id"]
        return unique(slug(fallback, "enemy"), self.ids)

    def sprite(self, path, module, why):
        """A format 2 art source for a game path a clone names ("data/enemy/{name}/p_x.opd"), or raises ValueError."""
        job = self.job
        path = path.replace("{name}", module)
        folder, _s, file = path.rpartition("/")
        got = self.made.get(folder.lower() + "/") or self.made.get(path.lower())
        if got:
            p, kind, params = got
            if p not in self.art_paths:
                try:
                    self.art_paths[p] = job_art(job, kind, params, slug(module.replace("DLL_", "").replace("dllshot", ""), "art") + "-art")
                except ValueError as e:
                    raise ValueError("its art (%s, recipe \"%s\") can't be made in format 2: %s" % (path, kind, e)) from None
                for r in job.runs:
                    if r.path == p:
                        r.claimed = True
                job.mark("converted", p)
            return {"art": self.art_paths[p], "file": file}
        for i, s in enumerate(job.raw.get("packages") or []):
            own = "files/packages/%s/%s" % (s.get("id"), path)
            hit = next((n for n in job.files if n.lower() == own.lower()), None)
            if hit:
                job.own_used.add(hit)
                return hit
        raise ValueError("%s names %s, which neither the mod's package makes nor carries" % (why, path))


def job_art(job, kind, params, hint):
    from .modernize_chars import add_art
    return add_art(job, kind, copy.deepcopy(params), hint)


def convert_enemies(job):
    """enemy_kit, behaviour.enemies, behaviour.shots and the items' shots -> "enemies", "shots", items' "shot" and "loot"."""
    parts = _Parts(job)
    kit = parts.kit
    k = ("enemy_kit",)
    if "enemy_kit" in job.raw and not kit:
        job.left_out("enemy_kit: it is empty.", k)
    if kit:
        job.left_out("The enemies' package, addresses and the DLC they need (enemy_kit.package, slot, templates): OpenHoD gives a mod's enemies and "
                     "shots their module files and addresses, and the Mod Loader sees which DLC they need.",
                     *[k + (x,) for x in ("package", "templates") if x in kit])
        if "items" in kit:
            job.left_out("enemy_kit.items: the names of the items its enemies drop. Each item carries its own name now.", k + ("items",))
        _shots(job, parts)
        _enemies(job, parts)
        _kit_recipes(job, parts)
    _left_lines(job, parts)
    _item_shots(job, parts)
    _script_numbers(job, parts)


# ------------------------------------------------------------------ shots
def _shots(job, parts):
    k = ("enemy_kit", "shots")
    shots = parts.kit.get("shots") or {}
    if not isinstance(shots, dict):
        return
    for module, slot in shots.items():
        p = k + (module,)
        got = parts.clones.get(module.lower())
        n, line = parts.line("shots", module, _num(slot))
        lp = ("behaviour", "shots", n) if line else None
        if got is None:
            job.decide([p], "The shot %s has no module-clone recipe in the mod's package, so this tool can't tell what it is made from." % module,
                       "Write it by hand in \"shots\" (HODMOD_REFERENCE_FOR_AI.md 2A.6), or keep the format 1 mod.")
            continue
        cp, params = got
        base = SHOT_OF.get(str(params.get("template", "")).lower())
        if base is None:
            job.decide([p, cp], "The shot %s is a copy of %s, and format 2 copies only %s." % (module, params.get("template"), " and ".join(
                "%s (\"base\": \"%s\")" % (t["module"], n) for n, t in mod2enemies.SHOTS.items())), "Keep the format 1 mod for it.", cant=True)
            continue
        sid = parts.name(line, module.replace("dllshot", "") or module)
        out = {"id": sid, "base": base}
        strings, sets = params.get("strings") or {}, {x: _num(v) if x != "category" or not isinstance(v, str) else v for x, v in (params.get("set") or {}).items()}
        bad = [x for x in strings if x not in SHOT_STRINGS] + [x for x in sets if x not in ("shot_id", "soul_id", "category", "attack")]
        if bad:
            job.decide([cp], "The shot %s's recipe changes %s, and format 2 has no key for that." % (module, ", ".join(bad)),
                       "Leave it out, or keep the format 1 mod.", cant=True)
            continue
        try:
            out["art"] = parts.sprite(strings["sprite"], module, "the shot %s" % module) if "sprite" in strings else None
        except ValueError as e:
            job.decide([cp], "The shot %s: %s." % (module, e), "Give it a sprite: \"art\": \"files/<folder>/p_x.opd\" or {\"art\": \"<recipe>\", "
                       "\"file\": \"p_x.opd\"}.")
            continue
        if out["art"] is None:
            job.decide([cp], "The shot %s has no sprite of its own (strings.sprite), and a format 2 shot needs one." % module,
                       "Give it one: \"art\": \"files/<folder>/p_x.opd\".")
            continue
        if "attack" in sets:
            out["attributes"] = sets["attack"]
        if line:
            script = {x: line[x] for x in mod2enemies.SHOT_SCRIPT_KEYS if x in line}
            if script:
                out["script"] = script
            if line.get("base") not in (None, mod2enemies.SHOTS[base]["base"]):
                job.decide([lp + ("base",)], "The script line of the shot %s says \"base\": %s, but its module is a copy of %s." % (
                    sid, js(line.get("base")), params.get("template")), "Correct one of them.")
            else:
                job.mark("converted", *[lp + (x,) for x in ("id", "slot", "module", "base") + mod2enemies.SHOT_SCRIPT_KEYS if x in line])
        job.out.setdefault("shots", []).append(out)
        parts.shot_ids[module.lower()] = sid
        parts.shot_sets[sid] = sets
        job.mark("converted", p, cp)
        if "common_sprite" in strings:
            job.left_out("A soul shot's second sheet (strings.common_sprite): a format 2 shot has its one sprite.", cp + ("params", "strings", "common_sprite"))
    if parts.shot_ids:
        job.converted("The mod's own shots, by name (\"shots\"): their module files and shot ids are OpenHoD's now.")


def _preloads(job, parts, line, lp, me):
    """The shot ids a line's preload_shots name."""
    out = []
    for n, s in enumerate(line.get("preload_shots") or []):
        cat, num = _num(s.get("category")), _num(s.get("id"))
        sid = next((x for x, st in parts.shot_sets.items() if (cat == GAME_SHOT and st.get("shot_id") == num) or (
            cat != GAME_SHOT and "soul_id" in st and st["soul_id"] == num and _num(st.get("category", 0)) == cat)), None)
        if sid:
            out.append(sid)
            job.mark("converted", lp + ("preload_shots", n))
        elif "shot" in s and s["shot"] in parts.shot_sets:
            out.append(s["shot"])
            job.mark("converted", lp + ("preload_shots", n))
        else:
            job.decide([lp + ("preload_shots", n)], "The enemy %s preloads %s, which is no shot of this mod. A format 2 enemy lists only the mod's own "
                       "shots." % (me, js(s)), "Preload it from a script (hod.preload_shot), or leave it out.", cant=True)
    return out


# ------------------------------------------------------------------ enemies
def _enemies(job, parts):
    k = ("enemy_kit", "enemies")
    kit_enemies = parts.kit.get("enemies") or {}
    drops = []
    for module, e in kit_enemies.items():
        p = k + (module,)
        slot = _num(e.get("slot"))
        n, line = parts.line("enemies", module, slot)
        lp = ("behaviour", "enemies", n) if line else None
        copy_of = TEMPLATE_OF.get(str(e.get("template", "")).lower())
        if copy_of is None:
            job.decide([p + ("template",)], "The enemy %s is a copy of %s, and only copies of %s are turned into format 2 here." % (module, e.get("template"), " and ".join(
                "%s (game:enemy/%s)" % (t["module"], n) for n, t in mod2enemies.TEMPLATES.items())),
                'Keep the format 1 mod for it, or write it by hand: "copy_of" takes every DLC enemy in an OpenHoD with the feature dlc-copies.', cant=True)
            continue
        me = parts.name(line, e.get("title") if isinstance(e.get("title"), str) else module.replace("DLL_", ""))
        out = {"id": me, "uuid": e.get("uuid") or levelrefs.enemy_uuid(job.out["uuid"], module), "copy_of": "game:enemy/" + copy_of}
        title, desc = e.get("title"), e.get("desc")
        out["name"] = plain_text(title) if isinstance(title, dict) and "en" in title else title
        if desc:
            out["description"] = plain_text(desc) if isinstance(desc, dict) and "en" in desc else desc
        out["boss"] = bool(e.get("boss"))
        job.mark("converted", *[p + (x,) for x in ("title", "desc", "boss", "template", "slot", "uuid") if x in e])
        mine = []
        out["stats"] = _stats(job, e.get("stats") or {}, p + ("stats",), me, module, mine)
        recipe = next(((i, r["params"]) for i, r in enumerate(parts.kit.get("recipes") or []) if r.get("kind") == "module-clone" and
                       str((r.get("params") or {}).get("name", "")).lower() == module.lower()), (None, {}))
        strings = recipe[1].get("strings") or {}
        if recipe[0] is not None:
            rp = ("enemy_kit", "recipes", recipe[0])
            bad = [x for x in strings if x not in ENEMY_STRINGS] + list(recipe[1].get("set") or {})
            if "pdb_path" in strings and strings["pdb_path"] != "VX_%s" % e.get("voice"):
                bad.append("pdb_path (%s, not the enemy's voice VX_%s)" % (strings["pdb_path"], e.get("voice")))
            if bad:
                job.decide([rp], "The enemy %s's recipe changes %s, and format 2 has no key for that." % (module, ", ".join(bad)),
                           "Leave it out, or keep the format 1 mod.", cant=True)
            else:
                job.mark("converted", rp)
        if "sprite" in strings:
            try:
                out["art"] = parts.sprite(strings["sprite"], module, "the enemy %s" % module)
                out["portrait"] = {"art": out["art"]["art"]} if isinstance(out["art"], dict) else out["art"]
            except ValueError as ex:
                job.decide([p], "The enemy %s: %s." % (module, ex), "Give it its art: \"art\": \"files/<folder>/p_x.opd\", and a Compendium picture "
                           "(\"portrait\").")
                continue
        else:
            job.decide([p], "The enemy %s has the copied enemy's own sprite, and format 2 asks for a Compendium picture of its own (\"portrait\")." % module,
                       "Write \"portrait\": \"files/<folder>/<picture>\" in its entry.")
        if e.get("voice"):
            out["voice"] = _voice(job, parts, e["voice"])
            if out["voice"] is None:
                job.decide([p + ("voice",)], "The enemy %s speaks with the sound bank VX_%s, and this tool can't tell which of the mod's recipes makes it." % (
                    me, e["voice"]), "Write \"voice\": {\"art\": \"<the recipe's id>\", \"file\": \"VX_%s.xsb\"} in its entry." % e["voice"])
                del out["voice"]
            else:
                job.mark("converted", p + ("voice",))
        elif "voice" in e:
            job.mark("converted", p + ("voice",))
        fires = []
        for x in e.get("kit_shots") or []:
            sid = parts.shot_ids.get(str(x).lower())
            if sid is None:
                job.decide([p + ("kit_shots",)], "The enemy %s fires %s, which is no shot this tool could move." % (me, x), "List the shot's id in its \"shots\" "
                           "once you have written the shot.")
            elif sid not in fires:
                fires.append(sid)
        if "kit_shots" in e:
            job.mark("converted", p + ("kit_shots",))
        if line:
            fires += [x for x in _preloads(job, parts, line, lp, me) if x not in fires]
            out["script"] = _script(job, line, lp, me, copy_of, e.get("voice"))
            if not out["script"]:
                del out["script"]
        if fires:
            out["shots"] = fires
        order = mod2enemies.ENEMY_KEYS
        job.out.setdefault("enemies", []).append({x: out[x] for x in order if x in out})
        drops += mine
    if job.out.get("enemies"):
        job.converted("The mod's own enemies (\"enemies\"), each with the UUID levels know it by, so levels made with the format 1 mod find them "
                      "(install those levels again: the enemies' modules have no fixed address now).")
    if drops:
        loot = job.out.setdefault("loot", {})
        loot["drops"] = loot.get("drops", []) + drops
        job.converted("What the mod's enemies drop, in \"loot\" (an enemy's drop slots are left empty: the drop is rolled by name).")


def _stats(job, st, p, me, module, drops):
    missing = [x for x in ("hp", "attack", "defense", "points", "resist", "common", "rare", "soul", "common_chance", "rare_chance", "soul_chance")
               if x not in st]
    if missing:   # (format 1 writes a kit's stats over the copied enemy's record: a key left out keeps the copy's value. Format 2 has 0, no drops)
        job.decide([p], "The enemy %s leaves out %s in its stats, so in format 1 it kept the copied enemy's own. A format 2 enemy has 0 for each stat left out, "
                   "and no drops." % (me, ", ".join(missing)), "Write the copied enemy's values in its \"stats\" (and its drops in \"loot\"), or leave them "
                   "at 0 if that is what you want.")
    out = {x: st[x] for x in mod2enemies.STATS if x in st}
    out = dict({"hp": st.get("hp")}, **{x: v for x, v in out.items() if x != "hp"})
    resist = st.get("resist") or []
    out.update(("resist_" + r, v) for r, v in zip(mod2enemies.RESIST, resist) if v)
    job.mark("converted", *[p + (x,) for x in list(mod2enemies.STATS) + ["resist"] if x in st])
    if st.get("defense2"):
        job.decide([p + ("defense2",)], "The enemy %s has a second defense (%s), and format 2 has no key for it." % (me, st["defense2"]), "Leave it out.", cant=True)
    elif "defense2" in st:
        job.mark("left", p + ("defense2",))
    for item, chance in (("common", "common_chance"), ("rare", "rare_chance"), ("soul", "soul_chance")):
        code, rate = st.get(item), st.get(chance)
        if not code or not rate:
            job.mark("left", *[p + (x,) for x in (item, chance) if x in st])
            continue
        kind = next((x.name for x in itemslots.KINDS.values() if x.type == code >> 16), None)   # (a drop code: type << 16 | index)
        name, why = job.known((kind, code & 0xFFFF), "drop 0x%X" % code) if kind else (None, "type %d is no item" % (code >> 16))
        if name is None:
            job.decide([p + (item,)], "What the enemy %s drops can't be named: %s." % (me, why), "Write \"loot\": {\"drops\": [{\"enemy\": \"%s\", \"item\": "
                       "\"<item>\", \"chance\": %s}]}" % (me, _chance(rate)))
            job.mark("todo", p + (chance,))
            continue
        drops.append({"enemy": me, "item": name, "chance": _chance(rate)})
        job.mark("converted", p + (item,), p + (chance,))
    return out


def _voice(job, parts, voice):
    """The voice of an enemy ({"art", "file"}) from the one kit recipe that is neither a module clone nor any art already used."""
    if parts.voices:
        return {"art": parts.voices, "file": "VX_%s.xsb" % voice}
    used = {(a["kind"], js(a["params"])) for a in job.out.get("art", []) if a["id"] in parts.art_paths.values()}
    rest = [(i, r) for i, r in enumerate(parts.kit.get("recipes") or []) if r.get("kind") != "module-clone" and
            (r.get("kind"), js(r.get("params") or {})) not in used and not _same_as_made(parts, r)]
    if len(rest) != 1 or not any(w in str(rest[0][1].get("kind")) for w in ("voice", "sound")):
        return None
    i, r = rest[0]
    try:
        aid = job_art(job, r["kind"], r.get("params") or {}, "voices")
    except ValueError:
        return None
    parts.art_paths[("enemy_kit", "recipes", i)] = parts.voices = aid
    job.mark("converted", ("enemy_kit", "recipes", i))
    return {"art": aid, "file": "VX_%s.xsb" % voice}


def _same_as_made(parts, r):
    return any(kind == r.get("kind") and params == (r.get("params") or {}) for _p, kind, params in parts.made.values())


def _kit_recipes(job, parts):
    """The kit's own art recipes: the package makes the same, and that was converted."""
    for i, r in enumerate(parts.kit.get("recipes") or []):
        p = ("enemy_kit", "recipes", i)
        if p in job.said:
            continue
        if r.get("kind") == "module-clone":
            continue   # (an enemy that wasn't converted: its own question says so)
        if _same_as_made(parts, r):
            job.mark("converted", p)
        else:
            job.decide([p], "The enemies' recipe \"%s\" makes something this tool can't place in format 2." % r.get("kind"),
                       "Give what it makes to an enemy (\"art\", \"voice\"), or leave it out.", cant=True)


def _script(job, line, lp, me, copy_of, voice):
    out = {}
    base = mod2enemies.TEMPLATES[copy_of]["base"]
    if line.get("base") not in (None, base):
        job.decide([lp + ("base",)], "The script line of the enemy %s says \"base\": %s, but it is a copy of game:enemy/%s." % (me, js(line["base"]), copy_of),
                   "Correct one of them.")
    else:
        job.mark("converted", *[lp + (x,) for x in ("id", "slot", "module", "base") if x in line])
    for x in ("think", "fields"):
        if x in line:
            out[x] = copy.deepcopy(line[x])
            job.mark("converted", lp + (x,))
    t = line.get("touch")
    if isinstance(t, dict) and set(t) <= {"status"}:
        out["touch"] = list(t.get("status") or [])
        job.mark("converted", lp + ("touch",))
    options = {x: v for x, v in (line.get("options") or {}).items() if x != "bank"}
    if options:
        out["options"] = copy.deepcopy(options)
    if "options" in line:
        job.mark("converted", lp + ("options",))
        bank = line["options"].get("bank")
        if bank is not None and bank != "VX_%s" % voice:
            job.decide([lp + ("options", "bank")], "The script line of the enemy %s plays the sound bank %s, which isn't its voice (%s). A format 2 enemy's "
                       "bank is its \"voice\"." % (me, bank, "VX_%s" % voice if voice else "none"),
                       "Write \"voice\": {\"art\": \"<recipe>\", \"file\": \"%s.xsb\"} in its entry, or leave the bank out." % bank)
        elif "bank" in line["options"]:
            job.left_out("An enemy's options.bank: format 2 takes it from the enemy's \"voice\".", lp + ("options", "bank"))
    if "preload_shots" in line and not line["preload_shots"]:
        job.mark("left", lp + ("preload_shots",))
    return out


def _left_lines(job, parts):
    """Script lines of enemies and shots no kit entry had."""
    for key, what in (("enemies", "enemy"), ("shots", "shot")):
        for n, line in parts.lines[key]:
            if n in parts.used_lines[key]:
                continue
            job.decide([("behaviour", key, n)], "The script line of the %s %s names %s, which is no %s of this mod's enemy_kit; format 2 has scripts only "
                       "for the mod's own enemies and shots." % (what, js(line.get("id")), js(line.get("module") or line.get("slot")), what),
                       "Leave it out, or keep the format 1 mod.", cant=True)
        if key in (job.raw.get("behaviour") or {}) and not parts.lines[key]:
            job.mark("left", ("behaviour", key))


# ------------------------------------------------------------------ items' shots
def _item_shots(job, parts):
    """An item fires the mod's shot: from its "shot" declaration, or from a soul clone that took its number (set.soul_id)."""
    got = {}
    for sid, sets in parts.shot_sets.items():
        if "soul_id" not in sets:
            continue
        kind = KIND_OF.get(_num(sets.get("category", 0)))
        own = [m for m in job.items if (m.kind, m.index) == (kind, sets["soul_id"])]
        if own:
            got[own[0].id] = sid
        else:
            g = job.known((kind, sets["soul_id"]), "%s %d" % (kind, sets["soul_id"]))[0] if kind else None
            job.decide([], "The shot %s takes the place of the shot of %s, which isn't one of this mod's items. A format 2 shot is fired only by the mod's own "
                       "items." % (sid, g or "the item %s %s" % (kind, sets["soul_id"])), "Leave it out, or keep the format 1 mod.", cant=True, was=sets)
    for m in job.items:
        raw = job.raw
        for k in m.where:
            raw = raw[k]
        if "shot" not in raw:
            continue
        p = m.where + ("shot",)
        sh, sid = raw["shot"], None
        if isinstance(sh, dict):
            mod = str(sh.get("module", ""))
            if mod.lower() in parts.shot_ids:
                sid = parts.shot_ids[mod.lower()]
            elif sh.get("line") and mod.lower() == str(job.out["uuid"]).lower():
                sid = sh["line"] if sh["line"] in parts.shot_sets else None
        if sid is None or got.get(m.id, sid) != sid:
            job.decide([p], "The item %s fires %s, which is no shot this tool could move%s." % (
                m.id, js(sh), " (its soul clone is %s)" % got[m.id] if m.id in got else ""),
                "Write the shot in \"shots\" and its id in the item's \"shot\" (HODMOD_REFERENCE_FOR_AI.md 2A.6), or keep the format 1 mod.", cant=True)
            continue
        got[m.id] = sid
        job.mark("converted", p)
    for m in job.items:
        if m.id in got:
            m.out["shot"] = got[m.id]
    if got:
        job.converted("Which of the mod's shots its items fire (an item's \"shot\"): %s." % ", ".join("%s fires %s" % kv for kv in got.items()))


# ------------------------------------------------------------------ scripts
def _script_numbers(job, parts):
    """The script lines that name one of the mod's shots by the number format 1 gave it."""
    nums = {st["shot_id"]: sid for sid, st in parts.shot_sets.items() if _num(st.get("shot_id")) is not None}
    if not nums:
        return
    bh = job.raw.get("behaviour") or {}
    places = []
    for s in bh.get("scripts") or []:
        text = job.files.get(s.get("lua") or "")
        if text is None:
            continue
        for ln, row in enumerate(text.decode("utf-8", "replace").splitlines(), 1):
            code = row.partition("--")[0]
            for num, sid in nums.items():
                if re.search(NUMBER_RE % (num, num), code, re.I):
                    places.append("%s:%d (%s)" % (s["lua"], ln, sid))
    if places:
        job.decide([], "The scripts name the mod's own shots by the numbers format 1 gave them (%s). Format 2 shots have no fixed number: %s." % (
            ", ".join("0x%X is %s" % kv for kv in nums.items()), "; ".join(places[:12]) + (" and %d more" % (len(places) - 12) if len(places) > 12 else "")),
            "Name the shot instead: hod.enemy_shot(e, {shot = \"%s\", ...}), and leave the number out." % next(iter(nums.values())), was=places)
