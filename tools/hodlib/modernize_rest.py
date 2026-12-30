"""Part of `hodtools modernize` (modernize.py): the end of a conversion. The characters get what they may use (finish()), and whatever
no item, character or script list took, an overlay or an output of a recipe, becomes a question."""
import copy
import re

from . import gamenames, hodmod2, identity, mod2files, recipes, resrecipes
from .modernize import js, slug, unique
from .modernize_chars import _opd_names, _run_was, _sound, add_art, claim, made_files, one_bank, sprite_art


def finish(job):
    _layouts(job)
    out, own = [], set()
    for _u, c in job.characters:
        me = c["id"]
        own.add(me)
        eq = dict({"like": job.like[me]} if me in job.like else {}, items=job.users.pop(me, []))
        if me in job.kinds:
            eq["kinds"] = job.kinds[me]
        if job.rows.get(me):
            eq["rows"] = list(dict.fromkeys(job.rows.pop(me)))
        c["equips"] = eq
        if job.slot_icons.get(me):
            c["slot_icons"] = job.slot_icons.pop(me)
        if job.slot_names.get(me):
            c["slot_names"] = job.slot_names.pop(me)
        order = {k: i for i, k in enumerate(hodmod2.CHARACTER_KEYS)}
        out.append(dict(sorted(c.items(), key=lambda kv: order[kv[0]])))
    for who in dict.fromkeys(list(job.users) + list(job.rows) + list(job.slot_icons) + list(job.slot_names) + [w for w in job.like if w not in own] + list(job.motions)):
        if not who.startswith(gamenames.PREFIX):
            if who not in own and job.users.get(who):
                job.decide([], "The character %s, which wasn't converted, may use %s." % (who, ", ".join(map(js, job.users[who][:12]))),
                           "List them in its \"equips\" when you write it.", was=job.users[who])
            continue
        e = {"id": who}
        eq = dict({"like": job.like[who]} if who in job.like else {}, **{k: v for k, v in (
            ("items", job.users.get(who)), ("rows", list(dict.fromkeys(job.rows.get(who, []))))) if v})
        if eq:
            e["equips"] = eq
        if job.slot_icons.get(who):
            e["slot_icons"] = job.slot_icons[who]
        if job.slot_names.get(who):
            e["slot_names"] = job.slot_names[who]
        if job.motions.get(who):
            e["motions"] = job.motions[who]
        out.append(e)
        if job.users.get(who):
            job.converted("What %s may use of the mod's items, as its \"equips\"." % who)
    if out:
        job.out["characters"] = out
    _leftovers(job)
    if not job.out.get("scripts"):
        for k in ("data", "bins", "sounds", "sprites"):
            job.out.pop(k, None)


def _layouts(job):
    chars = dict(job.characters)
    for n, e in enumerate(job.raw.get("character_layout") or []):
        u = identity.parse(e["character"]) if identity.is_uuid(e.get("character")) else None
        if u in chars:
            chars[u]["layout"] = {k: v for k, v in e.items() if k != "character"}
            job.converted("The skill sets and slot groups of %s." % chars[u]["id"], ("character_layout", n))
        else:
            job.decide([("character_layout", n)], "The mod changes the skill sets of a character that isn't its own, and format 2 has \"layout\" only for the "
                       "mod's own characters.", "Leave it out.", cant=True)
    if job.raw.get("character_layout") == []:
        job.mark("left", ("character_layout",))


def _carry(job, i):
    """Overlay i stays what it is: format 2 reads the same entry."""
    o = job.raw["overlays"][i]
    job.out.setdefault("overlays", []).append(copy.deepcopy(o))
    job.carried.add(i)
    job.runs = [r for r in job.runs if r.path != ("overlays", i)]   # (its file keeps its path: no script line to change)
    job.converted("The game files it replaces or changes, as the same \"overlays\".", ("overlays", i))


def _carried_file(job, i, o):
    """A file the mod carries over one of the game's."""
    if mod2files.TABLE_RE.search(o["target"]):
        now = job.game.read(o["target"]) if job.game else None
        if now is not None and len(now) != len(job.files[o["file"]]):
            job.decide([("overlays", i)], "The mod carries the whole item table %s, with other rows than the game's. A new row would be a slot number, and "
                       "format 2 has none." % o["target"], "Write the new items in \"items\". Changes to the game's own rows can stay in \"overlays\", in a "
                       "table with the game's number of rows.")
            return
        if now is None:
            job.note("The mod carries the whole item table %s. Format 2 takes it only with the game's number of rows: new items go in \"items\"." % o["target"])
    _carry(job, i)


def _leftovers(job):
    """Overlays and recipe outputs nobody took."""
    for i, o in enumerate(job.parsed["overlays"]):
        if (o["build"] or {}).get("kind") in mod2files.RECIPES and ("overlays", i) not in job.said:
            _carry(job, i)
    for i, o in enumerate(job.parsed["overlays"]):
        m = re.match(r"data/sound/(.+)\.xsb\Z", o["target"], re.I)
        if m and any(r.path == ("overlays", i) and not r.claimed for r in job.runs):
            if job.out.get("scripts"):
                _sound(job, o["target"], m.group(1).rpartition("_")[2] or m.group(1))
    groups = {}
    for r in job.runs:
        if not r.claimed and r.path not in job.said:
            groups.setdefault(r.key, []).append(r)
    for runs in groups.values():
        _unused(job, runs)
    _loose(job)
    cards = [r for r in job.runs if r.kind == "card-icon-art" and r.claimed]
    for i, o in enumerate(job.parsed["overlays"]):
        p = ("overlays", i)
        if p in job.said or any(q[:2] == p for q in job.said):
            continue
        kind = (o["build"] or {}).get("kind")
        if cards and kind == "card-icon-art":
            job.mark("converted", p)
        elif kind in ("font-glyphs", "opd-append"):
            _carry(job, i)
        elif kind in recipes.KINDS:
            job.decide([p], "The mod changes the game's file %s (recipe \"%s\"), and format 2 has no words for that." % (o["target"], kind),
                       "Leave it out, or keep the format 1 mod.", cant=True)
        elif kind is None:
            _carried_file(job, i, o)
        else:
            job.group("replaced", p, "The mod changes these files of the game with a recipe format 2 has no words for: %s.",
                      "Keep the format 1 mod for them, or leave them out.", cant=True, what=o["target"])
    _conditions(job)


def _conditions(job):
    """Overlays that depend on a choice or an optional file: what was converted from them is always on now."""
    for i, o in enumerate(job.parsed["overlays"]):
        if i in job.carried:
            continue
        other = ["%s=%s" % (k, v) for k, v in o["if"] if not (v == "installed" and o["target"].startswith(k.replace(".", ":") + "/"))]
        if other:   # (a change of that DLC's own file goes with the DLC by itself. "left": taken up by something else, as equips)
            paths = [p for p, how in job.said.items() if p[:2] == ("overlays", i) and how in ("converted", "left")]
            if paths:
                job.decide([("overlays", i, "enabled_if")], "In format 1 \"%s\" (%s) was only on with %s. What this tool made of it is always on." % (
                    o["id"], o["target"], " and ".join(other)), "Keep it if it should always be on, or take it out of the new mod.")
        elif o["if"]:
            job.left_out("\"enabled_if\" for a DLC: format 2 leaves out by itself what needs a DLC the player doesn't have.", ("overlays", i, "enabled_if"))


def _unused(job, runs):
    """The outputs of one recipe that no item, character or script list took."""
    r, was = runs[0], _run_was(runs)
    files = ", ".join(dict.fromkeys(x.target.rpartition("/")[2] or x.target for x in runs[:8])) + (" and %d more" % (len(runs) - 8) if len(runs) > 8 else "")
    changed = [x for x in runs if x.package is None and not x.new]
    if changed:
        job.decide([x.path for x in runs], "The recipe \"%s\" changes files of the game itself (%s), and format 2 has no words for that." % (
            r.kind, ", ".join(x.target for x in changed[:6])), "Keep the format 1 mod for it, or give the art to one of the mod's own items.", cant=True, was=was)
        return
    opds = _opd_names(r) or ([q.out for q in runs if q.out.lower().endswith(".opd")] if r.kind in resrecipes.KINDS else None)
    if r.kind in ("rom-sound", "host-voice-lines") and _banks(job, runs):
        return
    if r.kind == "host-body-art" or opds:
        outs = {q.out.lower().rpartition("/")[2] for q in runs}
        named = opds if not opds or "" in outs else [x for x in opds if made_files(r, [x]) & outs] or opds
        ids = []
        try:
            for x in named or [None]:
                ids.append((x, sprite_art(job, r, [x] if x else [], (x or "sprite.opd")[2 if (x or "").startswith("p_") else 0:-4])))
        except ValueError as e:
            job.decide([x.path for x in runs], "The sprite files %s can't be made in format 2: %s." % (files, e), "Carry the finished files, if they are yours to "
                       "share.", cant=True, was=was)
            return
        for x, art in ids:
            for q in runs:
                if x and q.out.lower() == x:
                    job.mod_paths[q.target.lower()] = "hod.data(\"assets\").sprites[\"<the item you gave it to>\"].path"
            job.loose.append((x or files, art["art"], [q.path for q in runs]))
        return
    for x in runs:
        job.group(("recipe", r.kind), x.path, "The recipe \"%s\" makes %%s, and format 2 can't use that recipe yet." % r.kind,
                  "Carry the finished files, if they are yours to share, or keep the format 1 mod.", cant=True, what=x.target.rpartition("/")[2] or x.target)


def _banks(job, runs):
    """The sound banks of a recipe nobody took. True when everything about them is said."""
    r = runs[0]
    names = [b["name"] for b in r.params.get("banks", [])] if r.kind == "rom-sound" else ["VX_" + r.params["name"]]
    if not job.out.get("scripts"):
        job.decide([x.path for x in runs], "The recipe \"%s\" makes the sound bank%s %s, and the mod has no script that could play %s." % (
            r.kind, "s" * (len(names) > 1), ", ".join(names), "them" if len(names) > 1 else "it"),
            "Leave it out, or write a script for it and name the bank: \"art\": [{\"id\": \"lines\", \"kind\": \"%s\", \"params\": {...}}], \"sounds\": [{\"id\": \"lines\", "
            "\"art\": \"lines\"}]" % r.kind, was=_run_was(runs))
        return True
    try:
        for n in names:
            params, new = one_bank(r.params, n) if r.kind == "rom-sound" else (r.params, n)
            sid = unique(slug(n.partition("_")[2] or n, "sound"), job.used_ids["sounds"])
            job.out.setdefault("sounds", []).append({"id": sid, "art": add_art(job, r.kind, params, "bank-" + sid)})
            for e in ("xsb", "xwb"):
                job.mod_paths["data/sound/%s.%s" % (n.lower(), e)] = "local b = hod.data(\"assets\").sounds[\"%s\"] and then hod.sound_bank(b.xsb, b.xwb)" % sid
            if new != n:
                job.note("The sound bank %s is called %s now: format 2 asks for that form. The cues keep their names." % (n, new))
    except (ValueError, KeyError):
        return False
    claim(job, runs, "The scripts' sound banks, by the same recipes.")
    return True


def _loose(job):
    """The sprites that only the scripts know: a list of their own, or one question without a script."""
    if not job.loose:
        return
    if job.out.get("scripts"):
        made = {}
        for x, aid, paths in job.loose:
            low = x.lower()
            sid = unique(slug(low[2 if low.startswith("p_") else 0:].rpartition(".opd")[0] or low, "sprite"),
                         job.used_ids["sprites"] | {m.id for m in job.items})
            job.used_ids["sprites"].add(sid)
            made[low] = sid
            job.out.setdefault("sprites", []).append({"id": sid, "art": {"art": aid}})
            job.converted("The sprites only the scripts draw, as \"sprites\" (a script finds one as hod.data(\"assets\").sprites[\"<id>\"].path).", *paths)
        for r in job.runs:
            sid = made.get(r.out.lower().rpartition("/")[2])
            if sid:
                job.mod_paths[r.target.lower()] = "hod.data(\"assets\").sprites[\"%s\"].path" % sid
        return
    can = [m.id for m in job.items if m.kind != "weapon" and "art" not in m.out]
    n = len(job.loose)
    few = " Only an item that is no weapon can have one, and one each: %s." % (
        "this mod has %d such item%s for %d sprite%s, so not all of them fit in format 2 yet" % (len(can), "s" * (len(can) != 1), n, "s" * (n != 1)) if len(can) < n else
        "this mod has %s" % ", ".join(can[:12]))
    job.decide(list(dict.fromkeys(p for _x, _a, paths in job.loose for p in paths)), "Format 1 put %s in the game's folders or its package, where only the scripts know about %s. "
               "In format 2 a sprite belongs to an item, and this tool can't tell to which. The recipe%s in \"art\" already: %s.%s" % (
                   "this sprite" if n == 1 else "these sprites", "it" if n == 1 else "them", " is" if n == 1 else "s are", ", ".join("%s is \"%s\"" % (x, a) for x, a, _p in job.loose), few),
               ["Write each in an item it belongs to: \"art\": %s" % js({"art": job.loose[0][1]}),
                "The scripts then find it as hod.sprite(hod.data(\"assets\").sprites[\"<item id>\"].path). If several items share a sprite, give it to one of them and let "
                "the script use that one's for all.", "Take a recipe out of \"art\" if nothing needs it."])
