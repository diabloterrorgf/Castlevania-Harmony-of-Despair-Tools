"""Copies of DLC enemies on the official module (T-em-script-enemies step 10, docs/research/SCRIPT_ENEMIES_PLAN.md 5.5): nothing is
built and no code is copied. OpenHoD runs such a copy on the module of the DLC enemy it is made from and tells it apart by its object
(src/hod/scriptenemy/dlccopy.h).

    supported(exe)            the game does that
    lines(market)             the "dlccopy <record> <hex>" lines of hodmods/baseclones.txt, one for each installed copy, a game mod's
                              too (enemyproxy.base_clone_settings), and notes; made at each start of the game from what is installed,
                              also from levels installed by older tools: no file is changed
    paths_of(...)             a copy's own pictures: which file it draws in place of which

Without the official DLC such a copy is not in the stage; the log of the game says which DLC it needs."""
import json
import os
import re
import struct

from . import enemyclone, safejson

FEATURE = "dlc-copies"   # (what an OpenHoD build that reads such lines lists in its stamp: host.h kFeatures)
TOGETHER = "big-bosses-together"   # (what one lists that puts the second of the four big DLC bosses at another address)
NEEDS_GAME = "%s was installed for a newer OpenHoD, which runs copies of DLC enemies without a build of their own"
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "dlc_opds.json"), encoding="utf-8") as _f:
    # {base: [[where its module's image has it, the path of a sprite file it loads], ...]}, read from the 40 official modules
    OPDS = {k: [(int(at), p) for at, p in v] for k, v in json.load(_f).items()}


def supported(exe=None):
    """Whether the game (the tools' own one, or that at `exe`) runs copies of DLC enemies on the official modules."""
    from . import toolcaps
    return toolcaps.has_feature(FEATURE, exe)


def is_copy(base):
    from . import customenemies
    return isinstance(base, str) and base in customenemies.BASES


def together(exe=None):
    """Whether the game (the tools' own one, or that at `exe`) runs different ones of the four big DLC bosses in one stage."""
    from . import toolcaps
    return toolcaps.has_feature(TOGETHER, exe)


def crowded(bases, exe=None):
    """Whether two different ones of the four big DLC bosses are among `bases` (the enemies of one stage, by their DLC names), for a
    game that holds one of them: their modules are all built for one address. A copy of one then still needs a module of its own."""
    from . import customenemies
    return not together(exe) and len({b for b in bases if b in customenemies.BOSSES}) > 1


def bases_in(enemies):
    """The DLC enemies the custom enemies of a level or recipe are made from, a game mod's too."""
    return [b for e in enemies or [] if isinstance(e, dict) for b in [base_of(e)] if b]


def variants_in(enemies):
    """The DLC enemies the recoloured variants among them run as: always on the official module (they have no entry installed() lists)."""
    return [e["base"] for e in enemies or [] if isinstance(e, dict) and is_copy(e.get("base")) and not e.get("clone") and not e.get("own")]


def loops(e):
    """Whether the AI of the clone `e` is an old one with a loop without a wait: it runs in a module of the copy's own only."""
    from . import clonescript, enemyai
    ai = e.get("ai")
    if not isinstance(ai, dict) or ai.get("level") == "lua" or ai.get("mode") not in ("extend", "replace"):
        return False
    try:
        return clonescript.describe(ai, e.get("base"), [x["name"] for x in e.get("sounds") or []]) is None
    except (enemyai.ScriptError, TypeError, AttributeError, KeyError, ValueError, OverflowError):
        return False   # (a mistake: said where it is checked)


def placed_in(package):
    """The official DLC enemies the stages of a built package place, by their names in its set files."""
    from .stage import SetFile
    out = set()
    d = os.path.join(package, "data", "stage")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not re.search(r"_set(_hard)?\.dat$", f):
            continue
        try:
            with open(os.path.join(d, f), "rb") as h:
                sf = SetFile.parse(h.read())
        except (OSError, ValueError, struct.error, IndexError):
            continue
        out |= {e.name for e in list(sf.enemies) + list(sf.spawners) if is_copy(e.name)}
    return sorted(out)


def on_official(e, enemies, placed=()):
    """Whether the clone `e` of a level with these `enemies` (and official ones `placed`) runs on the official module."""
    return not why_own(e, enemies, placed)


def why_own(e, enemies, placed=()):
    """Why the clone `e` needs a module of its own although the game runs copies on the official ones, or ""."""
    from . import customenemies
    if e.get("base") in customenemies.BOSSES and crowded(bases_in(enemies) + list(placed)):
        return "two different ones of the big DLC bosses are in this level, so a copy of one needs a build of its own"
    if loops(e):
        return "its AI has a loop without a wait in it, which only a build of its own runs: put a wait into the loop, or build it"
    return ""


def clash(enemies, placed=()):
    """The big DLC bosses that would have to share one address: a mod's copies on the official module, variants and the `placed` official ones;
    [] when they can be together. (The level's own copies have a build then: why_own.)"""
    from . import customenemies
    if together():
        return []
    mods = set()
    for e in enemies or []:
        if not isinstance(e, dict) or not str(e.get("base")).startswith("mod:"):
            continue
        try:
            k = customenemies.read_mod_enemy(e["base"], need_module=False)
        except customenemies.CustomEnemyError:
            continue
        if k.get("official"):
            mods.add(k["template"])
    all_of = (mods | set(placed) | set(variants_in(enemies))) & customenemies.BOSSES
    return sorted(all_of) if mods & customenemies.BOSSES and len(all_of) > 1 else []


def main_path(base):
    """The sprite file of `base` itself: (its folder, its file)."""
    folder, _, name = OPDS[base][0][1].rpartition("/")
    return folder.rpartition("/")[2], name


def paths_of(base, module, folder):
    """[[the official path, the copy's own]] of a copy whose sprite folder `module` lies in the package at `folder`: its set under
    names of its own (customenemies.rename_clone_sprites), else under the official ones; [] when it has none."""
    from .customenemies import clone_sprite_name
    stock = OPDS[base][0][1]
    name = stock.rpartition("/")[2]
    d = os.path.join(folder, "data", "enemy", module)
    have = {f.lower(): f for f in os.listdir(d)} if os.path.isdir(d) else {}
    for want in (clone_sprite_name(name, module), name):
        if want and want.lower() in have:
            return [[stock, "data/enemy/%s/%s" % (module, have[want.lower()] if want.lower() != want else want)]]
    return []


def paths_in(base, xex_path):
    """The same from the module file older tools made for the copy (hodlib/enemyclone.clone: the official image with its paths
    replaced where they were), or None when it is none of `base`."""
    try:
        with open(xex_path, "rb") as f:
            x = f.read(0x40000)
    except OSError:
        return None
    if len(x) < 12 or x[:4] != b"XEX2":
        return None
    head = struct.unpack_from(">I", x, 8)[0]
    out = []
    for at, stock in OPDS[base]:
        m = re.compile(rb"(data/enemy/[A-Za-z0-9_/.]{1,80}\.(?:opd|OPD))\0").match(x, head + at)
        if not m:
            return None
        own = m.group(1).decode("ascii")
        if own != stock:
            out.append([stock, own])
    return out


def describe(base, module, ai=None, sounds=(), tag=None, gravity=None, boss=None, scale=1.0, paths=()):
    """What the game gets of one copy. module: the file name its module had, or would have (a game mod's enemy line names it).
    Raises enemyai.ScriptError for an AI that does not run."""
    from . import clonescript, customenemies, enemylua
    d = {"base": base, "dlc": customenemies.BASES[base][0], "module": module, "mode": 0}
    if ai and ai.get("mode") in ("extend", "replace"):
        script = clonescript.describe(ai, base, sounds)
        if script is None:
            from . import enemyai
            bad = clonescript.problems(ai, base, sounds) if ai.get("level") == "lua" else []
            raise enemyai.ScriptError(bad[0][1] if bad else enemylua.LOOP_NOTE, (bad[0][0] or None) if bad else None)
        d.update(script, mode={"extend": 1, "replace": 2}[ai["mode"]])
    if gravity and float(gravity) != 1.0:
        d["gravity"] = round(float(gravity), 2)
    if isinstance(boss, bool):
        d["boss"] = boss
    if tag and sounds:
        d["bank"] = [tag, len(sounds)]
    if float(scale or 1.0) != 1.0:
        d["box"] = list(enemyclone.fly_box(base, scale))
        if enemyclone.walk_box(base):
            d["walk"] = list(enemyclone.walk_box(base, scale))
    if paths:
        d["paths"] = [list(p) for p in paths]
    return d


def line(record, d):
    return "dlccopy %s %s" % (record, json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8").hex())


def read(ln):
    """(record, description) of a line (tests, debug views)."""
    _, record, code = ln.split(" ")
    return record, json.loads(bytes.fromhex(code).decode("utf-8"))


def installed(market):
    """[(package folder name, its installed entry, its recipe's enemy or None, its recipe)] of the installed copies of DLC enemies
    that had a module of their own: the Enemy Maker's and the game mods'."""
    from .customenemies import RECIPE
    out = []
    for d in sorted(os.listdir(market)) if os.path.isdir(market) else []:
        if d.endswith((".old", ".tmp")):
            continue
        try:
            with open(os.path.join(market, d, *RECIPE.split("/")), encoding="utf-8") as f:
                rec = safejson.load(f)
            inst = (rec.get("installed") or {}).get("enemies") or []
            by_id = {e.get("id"): e for e in rec.get("enemies") or [] if isinstance(e, dict) and isinstance(e.get("id"), str)}
        except (OSError, ValueError, AttributeError, TypeError, RecursionError):
            continue
        for o in inst if isinstance(inst, list) else []:
            if isinstance(o, dict) and o.get("clone") and not o.get("script") and isinstance(o.get("game_name"), str):
                out.append((d, o, by_id.get(o["id"]) if isinstance(o.get("id"), str) else None, rec))
    return out


def base_of(o):
    """The DLC enemy an installed copy is made from, or None: a game mod's entry names the mod's enemy."""
    if is_copy(o.get("base")):
        return o["base"]
    if is_copy(o.get("template")):
        return o["template"]
    from . import customenemies
    try:
        return customenemies.read_mod_enemy(o.get("base"), need_module=False)["template"]
    except (customenemies.CustomEnemyError, TypeError):
        return None


def module_of(o):
    """The file name the copy's module had, or would have."""
    n = o.get("runs") or o.get("module")
    return n if isinstance(n, str) else o["game_name"]


def has_module(folder, o):
    """Whether the package at `folder` has a module of its own for the installed copy `o`."""
    return os.path.isfile(os.path.join(folder, "dll", "enemy", module_of(o) + ".dll"))


def lines(market, exe=None):
    """([line, ...], [note, ...], {(package folder name, record): why it has none}). One with a module in its package keeps that where
    the official one can't do: an old AI with a loop without a wait, two different big bosses in one level, or an enemy of a format 1 mod
    with a slot ("")."""
    from . import customenemies, enemyai, enemylua, enemysounds
    out, notes, lost, seen, stages = [], [], {}, set(), {}
    for d, o, e, rec in installed(market):
        record, base = o["game_name"], base_of(o)
        name = "%s (%s)" % (o.get("name") or record, d)
        if record in seen:
            continue
        if not base or not re.fullmatch(r"DLL_[A-Za-z0-9_]{1,11}", record):
            lost[(d, record)] = "%s: it is not known which DLC enemy it is a copy of: install its level again" % name
            continue
        module = module_of(o)
        folder = os.path.join(market, d)
        mod = bool(o.get("mod"))
        if mod and not o.get("enemy") and not o.get("official"):   # (a format 1 mod's with a slot: its script finds it by its module's address)
            lost[(d, record)] = ""
            continue
        built = has_module(folder, o)
        if base in customenemies.BOSSES:
            if d not in stages:
                mine = [(base_of(x), has_module(folder, x)) for f, x, _e, _r in installed(market) if f == d]
                there = placed_in(folder) + variants_in(rec.get("enemies"))
                stages[d] = [b for b, _m in mine] + there, [b for b, m in mine if not m] + there
            # (those with a module of their own keep it, so only the others have to share the address)
            if crowded(stages[d][0], exe) and (built or crowded(stages[d][1], exe)):
                lost[(d, record)] = "" if built else "%s: two different big DLC bosses can't be in one level: %s" % (name, ", ".join(sorted(set(stages[d][0]) & set(customenemies.BOSSES))))
                continue
        paths = o.get("paths")
        if not isinstance(paths, list):
            paths = paths_in(base, os.path.join(folder, "dll", "enemy", module + ".dll"))
            if paths is None:
                paths = paths_of(base, module, folder)
        kw = {"paths": paths}
        if mod:   # (its script, pictures and sounds are the mod's: the script engine's lines have them)
            pass
        elif e is not None:
            try:
                clean = customenemies.check_project({"custom_enemies": [e], "enemy_art": {}})[0][0]
            except (customenemies.CustomEnemyError, IndexError) as ex:
                notes.append("%s: its settings can't be read (%s): it runs as its base" % (name, ex))
                clean = {}
            kw.update(gravity=clean.get("gravity"), boss=(clean.get("clone") or {}).get("boss"), scale=(clean.get("art") or {}).get("scale") or 1.0)
            snd = [x["name"] for x in clean.get("sounds") or []]
            if snd:
                kw.update(sounds=snd, tag=o.get("tag") or enemysounds.clone_tag(o.get("flip") or record[:9]))
            if clean.get("ai"):
                try:
                    describe(base, module, ai=clean["ai"], **kw)
                    kw["ai"] = clean["ai"]
                except (enemyai.ScriptError, TypeError, AttributeError, KeyError, ValueError, OverflowError) as ex:
                    if built and enemylua.LOOP_NOTE in str(ex):
                        lost[(d, record)] = ""
                        continue
                    notes.append("%s: its AI does not run (%s): it runs as its base" % (name, ex))
        if o.get("boss") is not None and mod:
            kw["boss"] = bool(o["boss"])
        seen.add(record)
        out.append(line(record, describe(base, module, **kw)))
    return out, notes, lost
