"""The cotm-enemies game mod's own build on this PC (docs/research/CATACOMBS_PORT.md §3.2-3.3 option B, §5; the mod-enemy
contract in customenemies.py "mod enemies"): what the Mod Loader makes beside the mod's kit package once the mod is on
and the player's CotM USA ROM is taken.

  * The enemy kit, one folder per enemy (customenemies.mod_kit_dir: <tools root>/work/mod_enemies/cotm-enemies/<module>/,
    local to this PC, never shared): enemy.json (ENEMIES: Dana's stats, names and boss flag, Q3/Q9), module/<name>.dll
    (moduleclone.clone_module, run as the resource recipe cotm-enemy-modules), sprites/<name>/ and portrait.png (the
    art kinds cotm-worm-art, cotm-cerberus-art, cotm-bomber-art), sound/ (cotm-voice-banks: Cerberus's bank, the
    bomber's explosion), and items.json beside them (ITEMS, for the editor's chest pickers: hodlib/items.py). The
    recipes' runs are the same ones the kit package's make uses (kept in the mod's resources folder's out/), so the
    enemies' and the kit package's sprites come from one run. write_kit() writes only what changed.
  * The host libraries of the ten modules (moduleclone.build_module with tools/cotmmodule's extra(name), the clone
    kit's dev or release profile): the three enemies' into their kit folders' hodmods/harmonyrecomp/ (customenemies.finalize
    copies them into a chapter's package on install), the seven shot, soul and spell modules' beside the installed kit
    package (<HoDGameMod_NN>/hodmods/harmonyrecomp/<name>.harmonyrecomp.json and harmonyrecomp_<name>.dll, let in through
    enemyproxy.approve_files, as playerhost.place does), so enemyproxy.package_modules lists them and the modules.txt
    line is moduleclone.modules_line(name). Builds are cached (work/mod_kit_hosts/<key>/), keyed by the module file's
    SHA-256, the module code's (playerhost.extra_digest), the builder and the game runtime's build; ensure() runs the
    missing ones in the background, one job at a time, and the Mod Loader's start waits for "ready". Without a cached
    build and without a builder, status() says "needs-clone-building" (playerhost.STATUS), as for Nathan.

The kit package itself is an ordinary package of the mod (make_hodmods.py cotm_enemies): soul rows 116-118 and
learningset row 26 (table-row from DLC 04's rows), their text, the shot modules (cotm-kit-modules) and the sprites they
draw. The mod needs official DLC 02 and 04 (the templates): status() says so before anything is made.
"""
import collections
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid

from . import library, modulelib, playerhost, resrecipes

MOD_ID = "cotm-enemies"
PACKAGE_ID = "cotm-kit"
PROFILE = "harmonyrecomp"
STATUS = playerhost.STATUS
HOSTS = os.path.join(library.ROOT, "work", "mod_kit_hosts")   # (the build cache; never inside the kit store)
ENTRY = "entry.json"
TEMPLATE_DLC = (2, 4)
# (the explicit mark the HoD proxy's dev (hub) builds that register the kit's dll/shot modules carry, whole and
# NUL-terminated in .rdata, matched as hodmods.Mods.REDIRECT_MARK is; release builds have none)
PROXY_MARK = b"hodshotmodules cotm\0"
PROXY_MARK_OLD = b"dllshotLearnCerbs"   # (older dev builds without the mark: a name in hodproxy.cpp read_modules' list)
ART_KINDS = ("cotm-worm-art", "cotm-cerberus-art", "cotm-bomber-art")
KIT_KINDS = ART_KINDS + ("cotm-voice-banks", "cotm-enemy-modules")
LANGS = ("de", "en", "es", "fr", "it", "ja")

NONE = [0] * 11
# Dana's rows (CVHDmods mods/catacombs/tools: poison_worm_module.STATS / ELEMENTS, cerberus_module.STATS,
# catacombs_enemies.hod_stats of CotM enemy 7 for the bomber's framework row), with the Q9 soul rates: worm 40, bomber
# 40 (skeleton_bomber_soul.RATE), Cerberus 0 (its soul comes from the boss chest, CATACOMBS_PORT.md C10). Items none,
# drop rates 0, as Dana's rows. Resist: slash, strike, pierce, fire, ice, lightning, holy, dark, curse, stone, poison (the worm row below puts its 100 at index 8 = curse: B-em-resist-status-labels, rebuild owed T-em-cotm-worm-resist-index).
ENEMIES = {
    "DLL_PWorm": {
        "title": "Poison Worm", "boss": False, "template": "DLL_FCbat", "art": "cotm-worm-art", "voice": None,
        "desc": "A writhing mass of worms that\ndrops poisonous young below.",
        "stats": {"hp": 22, "attack": 4, "defense": 0, "points": 100, "common": 0, "rare": 0, "common_chance": 0,
                  "rare_chance": 0, "soul": 0x60074, "soul_chance": 40, "resist": NONE[:8] + [100, 0, 0]},
        "kit_shots": ["dllshotPWorm"]},
    "DLL_Cerbs": {
        "title": "Cerberus", "boss": True, "template": "DLL_Region", "art": "cotm-cerberus-art",
        "voice": "ENEMY_CERBERUS",
        "desc": "The hound of the underworld.\nIts laser sweeps the room.",   # (ours: Dana's row has none)
        "stats": {"hp": 1200, "attack": 20, "defense": 0, "points": 3000, "common": 0, "rare": 0, "common_chance": 0,
                  "rare_chance": 0, "soul": 0x60075, "soul_chance": 0, "resist": list(NONE)},
        "kit_shots": ["dllshotCerbs", "dllshotLearnCerbs"]},
    "DLL_SBomb": {
        "title": "Skeleton Bomber", "boss": False, "template": "DLL_FCbat", "art": "cotm-bomber-art",
        "voice": "ENEMY_SBOMBER",
        "desc": "A skeleton that throws bombs\nthat burst on impact.",   # (ours: Dana's row has none)
        "stats": {"hp": 4, "attack": 5, "defense": 0, "points": 50, "common": 0, "rare": 0, "common_chance": 0,
                  "rare_chance": 0, "soul": 0x60076, "soul_chance": 40, "resist": list(NONE)},
        "kit_shots": ["dllshotSBomb"]},
}
# The kit package's souls and spell (global indexes, as chests name them) and their text, Dana's: the worm's in
# English only (poison_worm_soul.TEXT), Cerberus's soul and spell and the bomber's soul in six languages
# (cerberus_soul.TEXT, skeleton_bomber_soul.TEXT; Cerberus's soul and spell share one description, as Dana's).
SOUL_TYPE, SPELL_TYPE = 6, 8
WORM_TEXT = ("Poison Worm", "Throws small poison worms that\ncrawl along the floor.")
CERBERUS_TEXT = {
    "en": ("Cerberus", "Lightning Orb", "Calls a lightning orb that rains\npiercing bolts from above."),
    "de": ("Zerberus", "Blitzkugel", "Ruft eine Blitzkugel, die von oben\ndurchdringende Blitze regnen lässt."),
    "es": ("Cerbero", "Orbe de rayos", "Invoca un orbe que hace llover\nrayos perforantes desde arriba."),
    "fr": ("Cerbère", "Orbe de foudre", "Invoque un orbe qui fait pleuvoir\ndes éclairs perçants."),
    "it": ("Cerbero", "Sfera fulminante", "Evoca una sfera che fa piovere\nfulmini perforanti dall'alto."),
    "ja": ("ケルベロス", "ライトニングオーブ", "カミナリのたまを よびだし\nうえから いなずまを ふらせる"),
}
BOMBER_TEXT = {
    "en": ("Skeleton Bomber", "Throws a bomb that explodes\non impact."),
    "de": ("Skelettbomber", "Wirft eine Bombe, die beim\nAufprall explodiert."),
    "es": ("Esqueleto bombardero", "Lanza una bomba que estalla\nal impactar."),
    "fr": ("Squelette bombardier", "Lance une bombe qui explose\nà l'impact."),
    "it": ("Scheletro bombarolo", "Lancia una bomba che esplode\nall'impatto."),
    "ja": ("スケルトンボマー", "ぶつかると ばくはつする\nばくだんを なげる"),
}
SOULS = (116, 117, 118)    # worm, Cerberus, bomber (soul items 0x6E7-0x6E9)
SPELL = 26                 # the Lightning Orb (item 0x75F)
# The three enemies as behaviour scripts (COTM_ENEMIES_BEHAVIOUR_PLAN part G; tools/hodproxy/behaviour/proof/
# proof-cotm-enemies, its README's gaps): when on, all ten modules (the enemies, their shots, the souls and the
# Lightning Orb, plan part D2) are plain clones (no compiled code: extra() None; Cerberus's clone without its slot-103
# word, moduleclone "scripted_drop", gap L1) and make_hodmods.cotm_enemies adds the scripts' behaviour block. On since
# 2026-12-01 (the user's final word: CotM ships as the scripted versions; no compiled CotM code is built or shipped).
SCRIPTED = True
SCRIPTED_MODULES = ("DLL_PWorm", "dllshotPWorm", "DLL_SBomb", "dllshotSBomb", "DLL_Cerbs", "dllshotCerbs",
                    "dllshotSoulPWorm", "dllshotSoulCerbs", "dllshotLearnCerbs", "dllshotSoulSBomb")


def texts(lang):
    """[(name, description)] of the kit package's text bank in its order (groups 13 / 14, index = position): the worm's
    soul, Cerberus's soul, the Lightning Orb, the bomber's soul."""
    c, b = CERBERUS_TEXT.get(lang, CERBERUS_TEXT["en"]), BOMBER_TEXT.get(lang, BOMBER_TEXT["en"])
    return [WORM_TEXT, (c[0], c[2]), (c[1], c[2]), b]


TEXT_INDEX = {"worm": 0, "cerberus": 1, "spell": 2, "bomber": 3}
ITEMS = [{"type": SOUL_TYPE, "index": 116, "name": {lang: texts(lang)[0][0] for lang in LANGS}},
         {"type": SOUL_TYPE, "index": 117, "name": {lang: texts(lang)[1][0] for lang in LANGS}},
         {"type": SOUL_TYPE, "index": 118, "name": {lang: texts(lang)[3][0] for lang in LANGS}},
         {"type": SPELL_TYPE, "index": SPELL, "name": {lang: texts(lang)[2][0] for lang in LANGS}}]


class CotmKitError(ValueError):
    """The kit can't be made, or a host library can't be built or placed."""


OPENHOD_ONLY = "its enemy modules have no guest address of their own, which only OpenHoD runs: the game in use is another"
NOT_SHIPPED = ("this mod needs the CotM enemies' compiled module code, which these tools don't ship: the released tools "
               "carry no compiled mod code (put back the cotm-enemies.hodmod these tools come with)")
NATIVE = {"cotm-enemies": "cotmmodule.cotmmodule"}   # (built-in mods' compiled module code, tools-only: every other mod's
# modules are plain clones, extra() None)


Module = collections.namedtuple("Module", "local slot")   # (a kit module: its file's name on this PC, and its clone slot or None: it
# runs at any address, OpenHoD only, and its name is the mod's own)
NAMES_FILE = "modules.json"   # (in the mod's kit folder: {"mod_uuid", "modules": {the mod's own name: the local one}})


class KitSpec:
    """What a mod's enemy kit is (audit A1): read from the mod's manifest "enemy_kit" block (hodmod._enemy_kit), or, for the
    built-in cotm-enemies mod until its manifest carries the block, from this module's constants (cotm_spec()).
      mod_id, package_id   the mod and the one of its packages the shot modules go beside
      enemies  {module name: {title, desc, boss, template, slot, stats, voice, kit_shots}} in kit order
      shots    {module name: slot}: the package's shot, soul and spell modules
      modules  {module name: Module}: all of them. Slots are all numbers or all None (any_address): then the names are the
               mod's own and `names` ({own name: local name}, pick_names) gives the files'; every name in this module's other
               functions is a file's, a key of enemies, shots and modules the mod's
      slots    {module name: slot} of those with one
      clones   {module name: its module-clone params}, of a kit without slots (the second image: other_image)
      recipes  [(kind, params)]: the resource recipes whose ("kit", path) outputs fill the kit
      items    items.json's rows (the editor's chest pickers)
      templates  the official DLC packages the modules are cloned from
      native   the built-in mod's compiled module code is in use (extra())"""

    def __init__(self, mod_id, package_id, enemies, shots, items, recipes, templates, native=False, uuid=None,
                 added=False, files=None, names=None, clones=None, mod2=None):
        self.mod_id, self.package_id = mod_id, package_id
        self.mod2 = mod2   # (the hodmod2.Mod of a format 2 mod: its art is kit_art's)
        self.files = dict(files or {})   # ({path in the kit: file the mod carries}: its art, enemy_kit.files)
        self.uuid, self.added = uuid, bool(added)   # (an added mod's kit files name its uuid: customenemies.read_mod_enemy)
        self.enemies = {n: dict(e) for n, e in enemies.items()}
        self.shots = dict(shots)
        self.items = list(items)
        self.templates = tuple(templates)
        self.native = bool(native)
        slots = {n: e["slot"] for n, e in self.enemies.items() if not e.get("script")}   # (one made from scratch has no module)
        slots.update(self.shots)
        self.modules = {n: Module(n if s is not None else (names or {}).get(n), s) for n, s in slots.items()}
        self.slots = {n: s for n, s in slots.items() if s is not None}
        self.any_address = not self.slots
        self.recipes = [(k, self.local_params(x) if k == "module-clone" else dict(x)) for k, x in recipes]
        self.clones = {n: self.local_params(x) for n, x in (clones or {}).items()}

    @property
    def key(self):
        """The installed package its shots are in, as modpackage.installed has it."""
        if self.mod2 is not None:
            from . import mod2check
            return (mod2check.SHARED_ID, self.package_id)
        return (self.mod_id, self.package_id)

    @property
    def kinds(self):
        return tuple(k for k, _p in self.recipes)

    def local_params(self, params):
        """A module-clone recipe's params with the module's name on this PC (a clone with a slot: as they are)."""
        mod = self.modules.get(params.get("name"))
        return dict(params) if mod is None or mod.local is None else dict(
            _moduleclone().local_params(params, mod.local))

    def local(self, name):
        """The file name on this PC of the kit's module `name` (a key of modules)."""
        mod = self.modules[name]
        if mod.local is None:
            raise CotmKitError("its enemy kit's module %s has no file name on this PC yet" % name)
        return mod.local

    def owner(self, local):
        """The kit's own name of the module whose file is called `local` here."""
        for n, mod in self.modules.items():
            if mod.local == local:
                return n
        raise CotmKitError("%s is not one of the kit's modules" % local)

    def module(self, name):
        """moduleclone's {"kind", "slot"} of one of the kit's modules (its file's name)."""
        n = self.owner(name)
        return {"kind": "enemy" if n in self.enemies else "shot", "slot": self.modules[n].slot}

    def guest_paths(self):
        """{the mod's own name: the module's guest path}, for behaviour.txt's module lines (behaviourmod: a block's
        "module_paths"); {} for a kit with slots."""
        if not self.any_address:
            return {}
        return {n: _moduleclone().guest_path(self.local(n), self.module(self.local(n))) for n in self.modules}


def module_paths(m, builtin=False, names=None):
    """{the name a line of the parsed manifest m's script block gives an enemy's or shot's module: the guest path it stands
    for here}: guest_paths of its kit, and the paths of a format 2 mod's shots, which no file has (mod2enemies.shot_paths)."""
    spec, mod2 = spec_of(m, builtin, names), m.get("mod2")
    out = spec.guest_paths() if spec else {}
    if mod2 is not None:
        from . import mod2enemies
        out.update(mod2enemies.shot_paths(mod2))
    return out


_COTM = []


def cotm_spec():
    """The built-in cotm-enemies mod's kit, from the constants above (moduleclone.MODULES' slots)."""
    if not _COTM:
        mc = _moduleclone()
        enemies = {n: dict(e, slot=mc.MODULES[n]["slot"]) for n, e in ENEMIES.items()}
        _COTM.append(KitSpec(MOD_ID, PACKAGE_ID, enemies, {n: mc.MODULES[n]["slot"] for n in mc.KIT}, ITEMS,
                             [(k, {}) for k in KIT_KINDS], TEMPLATE_DLC, native=True))
    return _COTM[0]


SHOT_NAME_CHARS = 10   # (a local shot name: dllshot + these, enemyproxy.is_pool_shot_name takes up to 13; never 5, an enemy
#                        made from scratch's, ownkind.shot_module_name)


def kit_uuids(m):
    """{enemy: its UUID} of the enemies of a parsed manifest's kit that have one of their own (format 2)."""
    return {n: e["uuid"] for n, e in ((m.get("enemy_kit") or {}).get("enemies") or {}).items() if e.get("uuid")}


def name_candidates(m, name, shot):
    """The file names to try for the module `name` of the parsed manifest m's kit without slots, the same on every PC:
    the mod's own when a file can have it, then names from the mod's UUID, without end. An enemy's has letters only after
    DLL_: the packages a level with it fits hang on their number (customenemies.variant_name)."""
    from . import customenemies, enemyproxy, levelrefs
    mc = _moduleclone()
    if shot:
        if enemyproxy.is_pool_shot_name(name) and not enemyproxy.OWN_SHOT_RE.match(name):
            yield name
        n, chars = 0, customenemies.LOCAL_NAME_CHARS
        while True:
            h = hashlib.sha256(("%s/shot/%s/%d" % (m["uuid"], name, n)).encode("utf-8")).digest()
            yield "dllshot" + "".join(chars[b % len(chars)] for b in h[:SHOT_NAME_CHARS])
            n += 1
    if mc.module_name_ok(name, "enemy") and customenemies.clone_letters_ok(name) and name[4:].isalpha():
        yield name
    yield from (n for n in customenemies.local_names(levelrefs.kit_enemy_uuid(m["uuid"], name, kit_uuids(m)))
                if n[4:].isalpha())


def pick_names(m, taken=(), kept=None):
    """{the mod's own module name: its file's name on this PC} for the parsed manifest m's enemy kit, {} for one with
    slots or none. kept: the names this kit has here already (kept_names): they stay, so a name is the same from start to
    start. taken: the names of every other module here (any letter case): no new name is one of them, of the game's own
    or of the CotM port's."""
    from . import customenemies, enemyproxy
    kit = m.get("enemy_kit")
    if not kit or not kit.get("any_address"):
        return {}
    mc = _moduleclone()
    used = {x.lower() for x in list(taken) + list(mc.MODULES) + list(mc.TEMPLATES) + list(customenemies.BASES)} | \
        {x.lower() for x in enemyproxy.OFFICIAL_SHOTS}
    out, todo = {}, [(n, False) for n, e in kit["enemies"].items() if not e.get("script")] + [(n, True) for n in kit["shots"]]
    for name, shot in todo:
        k = (kept or {}).get(name)
        if mc.module_name_ok(k, "shot" if shot else "enemy") and k.lower() not in used:
            out[name] = k
            used.add(k.lower())
    for name, shot in todo:
        if name not in out:
            out[name] = next(c for c in name_candidates(m, name, shot) if c.lower() not in used)
            used.add(out[name].lower())
    return {n: out[n] for n, _shot in todo}


def any_address_problem(shots, has, openhod):
    """Why a game can't run a mod's enemies without slots (and its shots, when it has any), or "": has(feature) says what
    its stamp lists, openhod whether it is an OpenHoD build."""
    from . import behaviourmod
    lacks = [f for f in [behaviourmod.MODULE_FEATURE] + [behaviourmod.SHOTS_FEATURE] * bool(shots) if not has(f)]
    if not lacks:
        return ""
    if not openhod:
        return "its enemies have no guest address of their own, which only OpenHoD runs: the game in use is another"
    return "its enemies have no guest address of their own, which this OpenHoD build doesn't run (it lacks %s): update " \
           "OpenHoD" % ", ".join(lacks)


def kept_names(m, store=None, made=None):
    """pick_names' `kept`: the local names written with the mod's kit when it was last made here ({} without one, or when
    the folder is another mod's of the same id). made: customenemies.all_kit_names(store), where it is read already."""
    from . import customenemies
    uid, names = (customenemies.all_kit_names(store) if made is None else made).get(m["id"], (None, {}))
    return dict(names) if uid == m.get("uuid") else {}


def renamed_kept(m, kept):
    """kept_names' `kept` with the mod's own names as its manifest m has them now: an enemy the mod calls by another name
    since the kit was made (format 1's DLL_ExBat, format 2's mist-bat) keeps its file's name, found by its UUID, so the
    installed levels with it still follow the kit (customenemies.refresh_mod_hosts)."""
    from . import levelrefs
    uuids, ens = kit_uuids(m), m["enemy_kit"]["enemies"]
    now = {levelrefs.kit_enemy_uuid(m["uuid"], n, uuids): n for n in ens}
    out = {own: n for own, n in kept.items() if own in ens or own in m["enemy_kit"]["shots"]}
    for own, n in kept.items():   # (a name the mod no longer has: its UUID is the one format 1 made from it)
        new = None if own in out else now.get(levelrefs.enemy_uuid(m["uuid"], own))
        if new is not None:
            out.setdefault(new, n)
    return out


def pick_all(mods, packages_root=None, store=None):
    """{mod uuid: pick_names'} of every one of the parsed manifests `mods` whose enemy kit has no slots, each name unlike
    any other module's here: the other mods', on or off, the installed packages' (packages_root: the official DLC's and
    every level's) and the kits' of mods since removed, which get their names back when they are added again. A name a kit
    has here already stays while nothing else has it; new ones are picked in the order of `mods` (the ones that are on
    first, as the Mod Loader lists them)."""
    from . import customenemies, levelrefs
    new = [m for m in mods if (m.get("enemy_kit") or {}).get("any_address")]
    if not new:
        return {}
    fixed = customenemies.fixed_module_names()
    for m in mods:
        kit = m.get("enemy_kit")
        if kit and not kit.get("any_address"):
            fixed |= {n.lower() for n in list(kit["enemies"]) + list(kit["shots"])}
    here = customenemies.installed_module_names(packages_root)
    made = customenemies.all_kit_names(store)
    claimed, kept, theirs = {}, {}, {}   # ({name: the mod that has it}, {mod uuid: its names}, {mod uuid: names of others'})
    for m in new:
        mine = {("mod", m["id"])} | {
            levelrefs.kit_enemy_uuid(m["uuid"], n, kit_uuids(m)) for n in m["enemy_kit"]["enemies"]}
        theirs[m["uuid"]] = fixed | {n for n, who in here.items() if who - mine}
        kept[m["uuid"]] = {}
        for own, n in renamed_kept(m, kept_names(m, store, made)).items():
            if n.lower() not in theirs[m["uuid"]] and n.lower() not in claimed:
                kept[m["uuid"]][own] = n
                claimed[n.lower()] = m["uuid"]
    uuids = {m["uuid"] for m in new}
    for uid, names in made.values():
        if uid not in uuids:
            for n in names.values():
                claimed.setdefault(n.lower(), uid)
    out = {}
    for m in new:
        u = m["uuid"]
        out[u] = pick_names(m, theirs[u] | {n for n, who in claimed.items() if who != u}, kept[u])
        claimed.update((n.lower(), u) for n in out[u].values())
    return out


def local_package(s, spec):
    """The mod's parsed package s as it is made on this PC: the shot modules of a kit without slots under their local
    names (before modpackage.assemble, like hodmod.start_package); any other package as it is."""
    if not spec or not spec.any_address or s["id"] != spec.package_id:
        return s
    make = {}
    for rel, r in s["make"].items():
        if r["kind"] == "module-clone":
            p = spec.local_params(r["params"])
            rel = "dll/shot/%s.dll" % spec.local(r["params"]["name"]) if not rel.endswith("/") else rel
            r = dict(r, params=p)
        make[rel] = r
    return dict(s, make=make, shot_modules=sorted(r for r in make if r.startswith("dll/shot/")))


def spec_of(m, builtin=False, names=None):
    """The enemy kit of a parsed manifest (hodmod's p, or its dict) -> KitSpec, or None for a mod without one. The
    built-in cotm-enemies mod without a block has the constants' kit (until the CotM switch). names: pick_names' for a
    kit without slots; without them the spec says what the kit is, and nothing can be made from it."""
    mid = m.get("id") if isinstance(m, dict) else None
    kit = m.get("enemy_kit") if isinstance(m, dict) else None
    if not kit:
        return cotm_spec() if builtin and mid == MOD_ID else None
    templates = set(kit["templates"])
    if not builtin:   # (an added mod's: also every official DLC its enemy and shot clones are made from)
        mc = _moduleclone()
        for r in list(kit["recipes"]) + [x for s in m.get("packages") or [] if s["id"] == kit["package"]
                                         for x in s["make"].values()]:
            t = (r.get("params") or {}).get("template") if r.get("kind") == "module-clone" else None
            if t in mc.TEMPLATES:
                templates.add(mc.TEMPLATES[t][0])
    clones = {}
    if kit.get("any_address"):
        for r in list(kit["recipes"]) + [x for s in m.get("packages") or [] if s["id"] == kit["package"]
                                         for x in s["make"].values()]:
            if r["kind"] == "module-clone":
                clones[r["params"]["name"]] = r["params"]
    return KitSpec(mid, kit["package"], kit["enemies"], kit["shots"], kit["items"],
                   [(r["kind"], r["params"]) for r in kit["recipes"]], sorted(templates),
                   native=bool(builtin and mid in NATIVE and
                               "cotm-enemy-modules" in [r["kind"] for r in kit["recipes"]]),
                   uuid=m.get("uuid"), added=not builtin, files=kit.get("files"), names=names, clones=clones,
                   mod2=m.get("mod2") if kit.get("mod2") else None)
    #   (native: the compiled kit, cotm-enemy-modules; a kit of module-clone recipes is plain clones, scripted)


def added_shots_problem(m):
    """Why a mod that is not one of the tools' own can't have the shot modules its packages carry (parsed manifest m), or
    None (it has none, or they are all in order). Any mod may bring shot, soul or spell modules through the HoD proxy's
    shot pool, but only generic clones: each a module-clone make entry of a shot template in the package its enemy_kit
    names, listed in enemy_kit.shots at the slot that entry clones at (none in a kit without slots), and every one of
    the kit's shots made by one such entry (the loader builds their host libraries with the kit: targets())."""
    from . import modpackage
    mc = _moduleclone()
    kit = m.get("enemy_kit") if isinstance(m, dict) else None
    if kit and kit.get("mod2"):   # (its shots have no module: mod2enemies.shots_doc)
        return None
    made = {}   # lower-case name -> slot of the make entries that bring a shot module
    for s in m.get("packages") or []:
        for rel in s.get("shot_modules") or []:
            r = s["make"].get(rel)
            p = (r or {}).get("params") or {}
            if not kit or s["id"] != kit["package"]:
                return ("its package %s brings the shot module %s, which a mod you add may bring only as one of its "
                        "enemy kit's shots (enemy_kit.shots, made by module-clone in enemy_kit.package)" % (s["id"], rel))
            if not r or r["kind"] != "module-clone" or mc.template_kind(p.get("template")) != "shot":
                return ("its package %s brings %s, which is not a module-clone of a shot template: a mod you add may "
                        "bring only generic clones, never other game modules" % (s["id"], rel))
            if rel != modpackage.SHOT_DIR and rel != "dll/shot/%s.dll" % p.get("name"):
                return "its package %s's %s is not the module its recipe makes (%s)" % (s["id"], rel, p.get("name"))
            key = str(p.get("name")).lower()
            if key in made:
                return "its package %s makes the shot module %s twice" % (s["id"], p.get("name"))
            made[key] = (p.get("name"), p.get("slot"))
    shots = (kit or {}).get("shots") or {}
    for name, (nm, slot) in made.items():
        if kit.get("any_address") and nm not in shots:
            return "its shot module %s is not in enemy_kit.shots" % nm
        if shots.get(nm) != slot:
            return ("its shot module %s (slot %s) is not in enemy_kit.shots at that slot" % (
                nm, "0x%08X" % slot if isinstance(slot, int) else slot))
    for name in shots:
        if name.lower() not in made:
            return "enemy_kit.shots names %s, which no module-clone make entry of its package makes" % name
    return None


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _moduleclone():
    from . import moduleclone
    return moduleclone


def _store(store=None, spec=None):
    from . import customenemies
    return os.path.join(customenemies.mod_store(store), (spec or cotm_spec()).mod_id)


# ------------------------------------------------------------------------------------------------ the enemy kit
def enemy_json(name, mod_version, spec=None):
    """The kit's enemy.json of `name` (customenemies.read_mod_enemy's format 1)."""
    spec = spec or cotm_spec()
    e = spec.enemies[name]
    if e.get("script"):
        return {"format": 1, "mod": spec.mod_id, "name": name, "title": e["title"], "desc": e["desc"], "script": True, "mod_version": mod_version,
                "mod_uuid": spec.uuid}   # (the rest: scriptenemies.read_kit)
    at = {"module": spec.local(name)} if spec.any_address else {"image_base": "0x%08X" % spec.slots[name]}
    #    (no slot: the module's file name on this PC, its sprite folder's too)
    k = {"format": 1, "mod": spec.mod_id, "name": name, "title": e["title"], "desc": e["desc"], "boss": e["boss"],
         "template": e["template"], **at,
         "stats": json.loads(json.dumps(e["stats"])), "sprites": [spec.local(name)], "portrait": "portrait.png",
         "mod_version": mod_version, "kit_shots": list(e["kit_shots"])}
    if e.get("official"):   # (it runs on the official module, hodlib/dlccopies.py: "module" is only its name here)
        k["official"] = True
        if e.get("sprite"):
            k["sprite"] = e["sprite"]
        else:
            k["sprites"] = []
    if e["voice"]:
        k["voice"] = e["voice"]
    if spec.added:   # (the kit says which mod made it: a kit left by another mod of this id is refused)
        k["mod_uuid"] = spec.uuid
    return k


def runs(res, read, spec=None):
    """[(kind, params, outputs)] of the kit's resource recipes (spec.recipes), each made once and kept in the mod's
    resources folder's out/ (resrecipes.made): res, the mod's hodlib.resources.Resources with its ROM taken; read(game
    path) -> bytes or None (the game's files, dlc:NN/data/... and dlc:NN/dll/... the official DLC's)."""
    spec = spec or cotm_spec()
    reader = res.reader() if res is not None and hasattr(res, "reader") else None
    if reader is None and not all(resrecipes.is_game(k) for k, _p in spec.recipes):
        raise CotmKitError("its files from your own games are not taken yet")
    out = []
    for kind, params in spec.recipes:
        src = None
        if not resrecipes.is_game(kind):
            sid = resrecipes.source_of(res.spec, kind, params or None)
            if sid is None:
                raise CotmKitError("its resources block takes no source for %s" % kind)
            src = resrecipes.ResourceFiles(reader, sid)
        try:
            out.append((kind, params, resrecipes.made(kind, params, src, read, reader.out_dir if reader else None)[0]))
        except resrecipes.RecipeError as e:
            raise CotmKitError("its enemy kit can't be made (%s)" % e) from None
    return out


def kit_files(made, mod_version, spec=None, mod_files=None, art=None):
    """{path under the kit store's mod folder: bytes}: every enemy's files and items.json, from runs()' outputs
    (made: that list, or {kind: outputs} of recipes without params) and the art the mod carries (spec.files, whose
    bytes are in mod_files: {the mod's file name: bytes}). art: {path: bytes} more (mod2enemies.kit_art)."""
    spec = spec or cotm_spec()
    if isinstance(made, dict):
        made = [(k, {}, o) for k, o in made.items()]
    files = {}
    for kind, params, outputs in made:
        for rel, b in resrecipes.kit_outputs(kind, params, outputs).items():
            files[rel] = b
    files.update(art or {})
    for path, src in spec.files.items():
        if mod_files is None or src not in mod_files:
            raise CotmKitError("its enemy kit's %s is the mod's file %s, which the mod does not carry" % (path, src))
        b = mod_files[src]
        if path.lower().endswith(".xsb"):   # (a finished bank of the mod's: its stage sounds fade with the distance)
            from . import hostparts
            b = hostparts.near_bank(b)[0]
        files[path.replace("{name}", spec.local(path.split("/")[0]))] = b
    for name in spec.enemies:
        files["%s/enemy.json" % name] = (json.dumps(enemy_json(name, mod_version, spec), indent=1,
                                                    ensure_ascii=False) + "\n").encode("utf-8")
    files["items.json"] = (json.dumps({"items": spec.items}, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    if spec.any_address:
        files[NAMES_FILE] = (json.dumps({"mod_uuid": spec.uuid, "modules": {n: spec.local(n) for n in spec.modules}},
                                        indent=1) + "\n").encode("utf-8")
    for name in spec.enemies:   # (what read_mod_enemy needs: its module and its own sprite folder)
        if spec.enemies[name].get("script"):
            continue   # (scriptenemies.kit_files made it whole)
        official = spec.enemies[name].get("official")
        for need in ([] if official else ["%s/module/%s.dll" % (name, spec.local(name))]) + ["%s/portrait.png" % name]:
            if need not in files:
                raise CotmKitError("its enemy kit's %s was not made" % need)
        if not (official and not spec.enemies[name].get("sprite")) and not any(r.startswith("%s/sprites/%s/" % (name, spec.local(name))) for r in files):
            raise CotmKitError("its enemy kit has no sprites for %s" % name)
    return files


def write_kit(files, store=None, spec=None):
    """Write the kit's files into <store>/<mod id>/ where they differ (atomically, file by file), and remove the
    enemies' old files that are not among them (their hodmods/ folders, the host libraries, are left: ensure() keeps
    those by the module file they were built from). -> the paths written."""
    spec = spec or cotm_spec()
    root = _store(store, spec)
    written = []
    for rel, b in sorted(files.items()):
        p = os.path.join(root, *rel.split("/"))
        try:
            with open(p, "rb") as f:
                if f.read() == b:
                    continue
        except OSError:
            pass
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = "%s.%s.tmp" % (p, uuid.uuid4().hex[:8])
        with open(tmp, "wb") as f:
            f.write(b)
        os.replace(tmp, p)
        written.append(rel)
    keep = {rel.lower() for rel in files}
    for name in spec.enemies:
        d = os.path.join(root, name)
        for base, dirs, names in os.walk(d):
            rel_dir = os.path.relpath(base, root).replace("\\", "/")
            if rel_dir.split("/")[1:2] == ["hodmods"]:
                dirs[:] = []
                continue
            for n in names:
                rel = "%s/%s" % (rel_dir, n)
                if rel.lower() not in keep:
                    os.remove(os.path.join(base, n))
    return written


def build_kit(res, read, mod_version, store=None, spec=None, mod_files=None):
    """The enemy kit made and written (runs + kit_files + write_kit) -> the paths written (empty: as it was)."""
    art = None
    if spec is not None and spec.mod2 is not None:
        from . import mod2enemies
        art = mod2enemies.kit_art(spec.mod2, spec.local, res, read, mod_files or {})
    return write_kit(kit_files(runs(res, read, spec), mod_version, spec, mod_files, **({"art": art} if art else {})), store, spec)


# ------------------------------------------------------------------------------------------------ host libraries
def extra(name, spec=None):
    """enemymodule.build's extra sources of the module (tools/cotmmodule: Dana's overrides, ported); None for the
    scripted modules while SCRIPTED is on (plain clones: their behaviour mod runs them), and for every kit that is not a
    built-in mod's (NATIVE: plain clones)."""
    import importlib
    spec = spec or cotm_spec()
    if not spec.native or spec.mod_id not in NATIVE or (SCRIPTED and name in SCRIPTED_MODULES):
        return None
    try:
        return importlib.import_module(NATIVE[spec.mod_id]).extra(name)
    except ModuleNotFoundError as e:   # (a release: Dana's ported module code is not shipped, proxyrelease.DANA_PACKAGES)
        if e.name and NATIVE[spec.mod_id].startswith(e.name):
            raise CotmKitError(NOT_SHIPPED) from None
        raise CotmKitError("the CotM module code for %s can't be built: %s" % (name, e)) from None
    except Exception as e:  # noqa: BLE001  (missing sources: said)
        raise CotmKitError("the CotM module code for %s can't be built: %s" % (name, e)) from None


def _no_module(e):
    """Whether a kit's enemy has nothing to build: it runs on its script, or as a copy on the official DLC's module."""
    return bool(e.get("script") or e.get("official"))


def compiled(spec):
    """The enemies (their titles) and shots of a kit that need a library of their own: [] when targets() has nothing to build."""
    return [str(e.get("title") or n) for n, e in spec.enemies.items() if not _no_module(e)] + list(spec.shots)


def targets(package_folder, store=None, spec=None, prof=PROFILE):
    """[(module name, its module file, the folder its host library goes in, let in here)] of the kit's modules: the
    enemies' in their kit folders, the kit modules' in the installed kit package (None: not installed). prof: the
    recomp profile the host libraries are for (hodmods/<prof>/: playerhost.profile_for the game's runtime)."""
    spec = spec or cotm_spec()
    out = []
    for own in spec.enemies:
        if _no_module(spec.enemies[own]):
            continue
        d, name = os.path.join(_store(store, spec), own), spec.local(own)
        out.append((name, os.path.join(d, "module", name + ".dll"), os.path.join(d, "hodmods", prof), False))
    if package_folder:
        for name in map(spec.local, spec.shots):
            out.append((name, os.path.join(package_folder, "dll", "shot", name + ".dll"),
                        os.path.join(package_folder, "hodmods", prof), True))
    return out


def _info_path(out_dir, name, prof=PROFILE):
    return os.path.join(out_dir, "%s.%s.json" % (name, prof))


def placed(name, xex, out_dir, runtime, xs, approve, anywhere=False):
    """Whether the host library of `name` in out_dir was built from the module file `xex` (and module code `xs`), loads
    with the game's runtime, and (approve) is let in. anywhere: one that runs at any address, else never such a one."""
    from . import enemyproxy, relocmodule
    lib = os.path.join(out_dir, modulelib.module_file(name))
    try:
        with open(_info_path(out_dir, name, playerhost.profile_for(runtime)), encoding="utf-8") as f:
            info = json.load(f)
        return bool(isinstance(info, dict) and info.get("name") == name and os.path.isfile(lib) and
                    relocmodule.runs_anywhere(info) == anywhere and
                    info.get("kit_xex_sha256") == playerhost._sha_file(xex) and info.get("kit_extra_sha256") == xs and
                    not playerhost.usable_with(lib, runtime) and
                    (not approve or playerhost._sha_file(lib) in enemyproxy.approved()))
    except (OSError, ValueError):
        return False


def _entries(cache=None):
    cache = cache or HOSTS
    out = []
    for d in sorted(os.listdir(cache)) if os.path.isdir(cache) else []:
        if ".tmp-" in d:
            continue
        try:
            with open(os.path.join(cache, d, ENTRY), encoding="utf-8") as f:
                e = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(e, dict) and all(isinstance(e.get(k), str) for k in ("name", "xex_sha256", "library_sha256")):
            out.append((os.path.join(cache, d), e))
    return out


def find(name, runtime, xex_sha=None, xs=playerhost.ANY, cache=None, anywhere=False):
    """A cached build of `name` usable with the game's runtime -> (folder, entry) or None: for the module file
    `xex_sha` (and module code xs), or without it (the module not made yet) the newest one of that name. anywhere: as
    placed's (one module file can have both libraries: the first clone slot is relocmodule.BASE)."""
    now = playerhost.runtime_key(runtime)
    best = []
    for folder, e in _entries(cache):
        if e["name"] != name or (xex_sha and e["xex_sha256"] != xex_sha) or \
                (xs is not playerhost.ANY and e.get("extra_sha256") != xs) or \
                (e.get("profile") or PROFILE) != playerhost.profile_for(runtime) or \
                bool(e.get("relocatable")) != anywhere:
            continue
        lib = os.path.join(folder, modulelib.module_file(name))
        try:
            if not os.path.isfile(lib) or playerhost._sha_file(lib) != e["library_sha256"] or \
                    playerhost.usable_with(lib, runtime):
                continue
        except OSError:
            continue
        best.append((e.get("runtime") == now, e.get("made", 0), folder, e))
    if not best:
        return None
    best.sort(key=lambda x: (x[0], x[1]))
    return best[-1][2], best[-1][3]


def other_image(name, data, content_dir, spec):
    """The module `name` (its file's name) of a kit without slots, made again at relocmodule.other_base: a library that runs
    at any address is built from two images. data: its module file's bytes, which must be what the same run makes at
    relocmodule.BASE. content_dir: where the official DLC is installed (its template)."""
    from . import relocmodule
    mc = _moduleclone()
    params = spec.clones.get(spec.owner(name))
    if not params:
        raise CotmKitError("its enemy kit's module %s is made by no module-clone recipe" % name)
    try:
        cs = mc.clone_spec(params)
        src = mc.content_reader(content_dir)(mc.template_source(params["template"])) if content_dir else None
        images = [mc.clone_module(name, src, spec=cs, base=b)[0] for b in (relocmodule.BASE, relocmodule.other_base(
            relocmodule.BASE))]
    except mc.ModuleCloneError as e:
        raise CotmKitError("its enemy module %s can't be made for any address: %s" % (name, e)) from None
    if images[0] != data:
        raise CotmKitError("its enemy module %s was made by other tools or from other params: turn the mod off and on "
                           "again" % name)
    return images[1]


def build(name, xex, runtime, cache=None, log=print, profile=None, ext=None, spec=None, content_dir=None):
    """Build the host library of the module file `xex` into the cache -> (folder, entry). Raises CotmKitError (no
    builder) or the build's error. content_dir: other_image's, for a kit without slots."""
    spec = spec or cotm_spec()
    prof = playerhost.profile_for(runtime)
    if profile is None:
        profile, why = playerhost.builder_for(runtime, fresh=True)
        if not profile:
            raise CotmKitError(playerhost.NO_BUILD % ("the enemy kit's game modules", why))
    cache = cache or HOSTS
    ext = ext if ext is not None else extra(name, spec)
    with open(xex, "rb") as f:
        data = f.read()
    xs = playerhost.extra_digest(ext)
    who = "checkout" if profile.get("source") == "root" else "kit-%s" % (profile.get("tag") or "unknown")
    if prof != PROFILE:   # (OpenHoD's: its own cache entries, as playerhost.cache_key)
        who = "%s-%s" % (prof, who)
    if spec.any_address:
        who = "any-%s" % who
    reloc = {"reloc": other_image(name, data, content_dir, spec)} if spec.any_address else {}
    final = os.path.join(cache, "%s-%s-x%s-%s-%s" % (name, _sha(data)[:16], xs[:8], who, playerhost.runtime_key(runtime)))
    tmp = "%s.tmp-%s" % (final, uuid.uuid4().hex[:8])
    os.makedirs(tmp)
    try:
        src = os.path.join(tmp, name + ".dll")   # (the bytes hashed are the bytes built)
        with open(src, "wb") as f:
            f.write(data)
        info = _moduleclone().build_module(prof, name, src, tmp, extra=ext, log=log, spec=spec.module(name), **reloc)
        os.remove(src)
        lib = os.path.join(tmp, modulelib.module_file(name))
        key = _made_key(name, _sha(data), xs, playerhost.runtime_key(runtime), profile)
        with _JLOCK:
            _MADE[key] = (None, "")   # (made; its check below, and its cache folder once it is there)
        why = playerhost.usable_with(lib, runtime)
        if why:
            with _JLOCK:
                _MADE[key] = (None, why)
            raise CotmKitError("the host library of %s does not load with the game's runtime: %s" % (name, why))
        entry = {"name": name, "xex_sha256": _sha(data), "extra_sha256": xs, "library_sha256": playerhost._sha_file(lib),
                 "profile": prof,
                 "source": profile.get("source"), "tag": profile.get("tag"), "runtime": playerhost.runtime_key(runtime),
                 "made": time.time(), "image_base": info.get("image_base"), "guest_path": info.get("guest_path"),
                 **({"relocatable": True} if spec.any_address else {})}
        with open(os.path.join(tmp, ENTRY), "w", encoding="utf-8", newline="\n") as f:
            json.dump(entry, f, indent=1)
        if os.path.isdir(final):
            shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
        with _JLOCK:
            _MADE[key] = (final, "")
    finally:
        if os.path.isdir(tmp):
            shutil.rmtree(tmp, ignore_errors=True)
    return final, entry


# The loop guard, as playerhost's (B-loader-host-rebuild-loop): a module's host library is built at most once per run
# for the same module file, module code, game runtime build and builder; a build the check refused, or one still in
# the cache that the next ensure() can't find, is said (playerhost.AGAIN) instead of built again.
_MADE = {}   # _made_key -> (its cache folder, or None before it is there; why the check refused it, or "")


def _made_key(name, xex_sha, xs, runtime_key, profile):
    return (name, xex_sha, xs, runtime_key, (profile or {}).get("source"), (profile or {}).get("tag"))


def _again(name, xex_sha, xs, runtime, profile):
    """Why the module `name` must not be built again in this run with the builder `profile` ("" when it may)."""
    with _JLOCK:
        hit = _MADE.get(_made_key(name, xex_sha, xs, playerhost.runtime_key(runtime), profile))
    if not hit:
        return ""
    folder, why = hit
    if why:
        return why
    if not folder or not os.path.isdir(folder):
        return ""
    try:
        return playerhost.usable_with(os.path.join(folder, modulelib.module_file(name)), runtime) or (
            "its build in the cache, %s, is not taken" % os.path.basename(folder))
    except OSError:   # (can't be read now: no sign the build is refused, so a new one may be made)
        return ""
    except Exception as e:  # noqa: BLE001  (a message: whatever else the check raises)
        return "its build in the cache can't be checked: %s" % e


def place(cached, name, xex, out_dir, approve):
    """Copy a cached build into out_dir (its description last, naming the module file and module code it was built
    from) and, for a kit module (approve), let the library in (enemyproxy.approve_files)."""
    from . import enemyproxy
    cdir, entry = cached
    prof = entry.get("profile") or PROFILE   # (entries from before OpenHoD's: the older PC build's)
    with open(_info_path(cdir, name, prof), encoding="utf-8") as f:
        info = json.load(f)
    info.update(kit_xex_sha256=playerhost._sha_file(xex), kit_extra_sha256=entry.get("extra_sha256"))
    if info.get("kit_xex_sha256") != entry["xex_sha256"]:
        raise CotmKitError("the cached host library of %s was built from another module file" % name)
    os.makedirs(out_dir, exist_ok=True)
    jp, lib = _info_path(out_dir, name, prof), os.path.join(out_dir, modulelib.module_file(name))
    if os.path.exists(jp):   # (the description last: never a new one paired with an old library)
        os.remove(jp)
    enemyproxy._atomic_copy(os.path.join(cdir, modulelib.module_file(name)), lib)
    if playerhost._sha_file(lib) != entry["library_sha256"]:
        os.remove(lib)
        raise CotmKitError("the cached host library of %s changed while it was copied" % name)
    if approve:
        enemyproxy.approve_files([lib])
    enemyproxy._atomic_text(jp, json.dumps(info, indent=1))
    return lib


_JOBS = {}   # job key -> {"state": "running" | "done" | "failed", "msg", "started", "thread", "done_names"}
_JLOCK = threading.Lock()


def _run(jkey, todo, runtime, then, cache, spec=None, content_dir=None):
    msg, state = "", "done"
    try:
        for name, src, xex, out_dir, approve, ext in todo:
            cached = build(name, src, runtime, cache=cache, log=lambda s: None, ext=ext, spec=spec,
                           **({"content_dir": content_dir} if content_dir else {}))
            if os.path.isfile(xex) and playerhost._sha_file(xex) == cached[1]["xex_sha256"]:
                place(cached, name, xex, out_dir, approve)
            with _JLOCK:
                _JOBS[jkey]["done_names"].append(name)
    except Exception as e:  # noqa: BLE001  (told through ensure(): the next one tries again)
        state, msg = "failed", "%s" % e
    finally:
        for t in todo:
            try:
                os.remove(t[1])
            except OSError:
                pass
    with _JLOCK:
        _JOBS[jkey].update(state=state, msg=msg, ended=time.time())
    if then:
        try:
            then(state, msg)
        except Exception:  # noqa: BLE001
            pass


def ensure(package_folder, exe, then=None, store=None, cache=None, spec=None):
    """The host libraries of the kit's modules in place -> {"state", "text"}: "ready", "building" (started in the
    background, or running: then(state, msg) is called when it ends), "failed" (the last build failed: the next call
    tries again; or a build of the same inputs made in this run was refused: never built again in this run, _again),
    "needs-kit" (no cached build and no builder here) or "unusable" (no older PC build, a module file missing)."""
    from . import relocmodule
    spec = spec or cotm_spec()
    if not compiled(spec):   # (asked first: OpenHoD's Android app may have no runtime library where this looks for one)
        return {"state": "ready", "text": ""}
    runtime = playerhost.runtime_of(exe)
    if not runtime:
        return {"state": "unusable", "text": "the game in use can't run its enemy modules (they are built for OpenHoD)"}
    if spec.any_address and playerhost.profile_for(runtime) != relocmodule.PROFILE:
        return {"state": "unusable", "text": OPENHOD_ONLY}
    clashes = slot_clashes(os.path.dirname(package_folder), spec) if package_folder else []
    if clashes:   # (Start stops here: the kit's modules and that clone can't both load)
        return {"state": "unusable", "text": _clash_text(clashes)}
    todo = []
    for name, xex, out_dir, approve in targets(package_folder, store, spec, prof=playerhost.profile_for(runtime)):
        if not os.path.isfile(xex):
            return {"state": "unusable", "text": "its module %s was not made (%s)" % (name, os.path.basename(xex))}
        ext = extra(name, spec)
        xs = playerhost.extra_digest(ext)
        if placed(name, xex, out_dir, runtime, xs, approve, spec.any_address):
            continue
        hit = find(name, runtime, playerhost._sha_file(xex), xs, cache=cache, anywhere=spec.any_address)
        if hit:
            place(hit, name, xex, out_dir, approve)
            continue
        todo.append((name, xex, out_dir, approve, ext, xs))
    if not todo:
        return {"state": "ready", "text": ""}
    jkey = "%s/%s|" % spec.key + "|".join("%s:%s:%s" % (t[0], playerhost._sha_file(t[1])[:16], t[5][:8]) for t in todo)
    building = {"state": "building", "text": "the enemy kit's game modules are being built on this PC (%d to go: a few "
                                             "minutes each, once per game version)" % len(todo)}
    with _JLOCK:
        for k, j in list(_JOBS.items()):
            if j["state"] == "running":
                return building
            if k == jkey and j["state"] == "failed":
                _JOBS.pop(k)
                return {"state": "failed", "text": "the enemy kit's game modules could not be built (%s)" % j["msg"]}
    prof, why = playerhost.builder_for(runtime, fresh=True)
    if not prof:
        return {"state": "needs-kit", "text": playerhost.NO_BUILD % ("the enemy kit's game modules", why)}
    for name, xex, _out_dir, _approve, _ext, xs in todo:   # (a build of the same inputs refused in this run: said)
        again = _again(name, playerhost._sha_file(xex), xs, runtime, prof)
        if again:
            return {"state": "failed", "text": playerhost.AGAIN % ("the enemy kit's game module %s" % name, again)}
    cache = cache or HOSTS
    os.makedirs(cache, exist_ok=True)
    jobs = []
    for name, xex, out_dir, approve, ext, _xs in todo:   # (each module file as it was when the job started)
        src = os.path.join(cache, "input.tmp-%s.dll" % uuid.uuid4().hex[:8])
        shutil.copyfile(xex, src)
        jobs.append((name, src, xex, out_dir, approve, ext))
    with _JLOCK:
        t = threading.Thread(target=_run, args=(jkey, jobs, runtime, then, cache, spec, os.path.dirname(package_folder)
                                               if package_folder and spec.any_address else None), daemon=True)
        _JOBS[jkey] = {"state": "running", "msg": "", "started": time.time(), "thread": t, "done_names": []}
        t.start()
    return building


def pending(package_folder, exe, store=None, cache=None, spec=None):
    """What the next ensure() of the kit's modules would find, without doing anything (the Mod Loader's page, before
    Start): "placed" (all in place), "cached" (each one not in place has a usable build in the cache, by ensure()'s
    rules: same module file, same module code, loads with the game's runtime; Start puts them in place), "building" (a
    build is running), or None (one has nothing usable and none is being built, or a module file is missing)."""
    spec = spec or cotm_spec()
    runtime = playerhost.runtime_of(exe)
    if not runtime:
        return None
    with _JLOCK:
        running = any(j["state"] == "running" for j in _JOBS.values())
    out = "placed"
    try:
        for name, xex, out_dir, approve in targets(package_folder, store, spec, prof=playerhost.profile_for(runtime)):
            if not os.path.isfile(xex):
                return None
            xs = playerhost.extra_digest(extra(name, spec))
            if placed(name, xex, out_dir, runtime, xs, approve, spec.any_address):
                continue
            if find(name, runtime, playerhost._sha_file(xex), xs, cache=cache, anywhere=spec.any_address):
                out = "cached" if out == "placed" else out
                continue
            out = "building"
    except (CotmKitError, OSError):
        return None
    return out if out != "building" or running else None


def job_states():
    """{job key: state} of the background builds (for tests)."""
    with _JLOCK:
        return {k: {x: y for x, y in j.items() if x != "thread"} for k, j in _JOBS.items()}


# ------------------------------------------------------------------------------------------------ the mod's status
_PROXY = {"key": None, "val": False}


def _pool(exe=None):
    from . import enemyproxy
    return enemyproxy.pool_size(exe=exe)


def proxy_ready(proxy=None, exe=None):
    """Whether the tools' HoD proxy registers the built-in kit's dll/shot modules (its dev builds: PROXY_MARK in the file, or
    PROXY_MARK_OLD in older ones). `exe`: a fork host (enemyproxy.fork_host) has them by its stamp's marks instead."""
    from . import enemyproxy
    if exe and enemyproxy.fork_host(exe):
        return "hodshotmodules 3" in enemyproxy.fork_marks(exe)
    proxy = proxy or enemyproxy.PROXY
    try:
        st = os.stat(proxy)
        key = (proxy, st.st_size, st.st_mtime_ns)
        if _PROXY["key"] != key:
            with open(proxy, "rb") as f:
                b = f.read()
            _PROXY.update(key=key, val=PROXY_MARK in b or PROXY_MARK_OLD in b or b"hodshotmodules 3\0" in b)   # (the
            # pool's mark too: it registers the CotM seven as any mod's shots, once the old mark goes)
        return _PROXY["val"]
    except OSError:
        return False


def missing_templates(content_dir, spec=None):
    """The official DLC packages (spec.templates) whose template modules are not installed in content_dir."""
    mc = _moduleclone()
    spec = spec or cotm_spec()
    read = mc.content_reader(content_dir) if content_dir else (lambda src: None)
    out = set()
    for t, (pkg, _rel, _sha256, _base) in mc.TEMPLATES.items():
        if pkg not in spec.templates:
            continue
        try:
            if read(mc.template_source(t)) is None:
                out.add(pkg)
        except mc.ModuleCloneError:
            out.add(pkg)
    return sorted(out)


def _own_package(folder, spec=None):
    """Whether the installed package `folder` is this mod's kit package (its mod.json names the mod and package)."""
    from . import modpackage
    spec = spec or cotm_spec()
    if not modpackage.FOLDER_RE.match(os.path.basename(folder)):
        return False
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError, RecursionError):
        return False
    return isinstance(m, dict) and (m.get("hodmod"), m.get("package_id")) == spec.key


def slot_clashes(packages_root, spec=None):
    """Installed modules of other packages that sit where the kit's modules go -> ["<module> in <package>
    (0x...)"]: at a clone slot the kit keeps (moduleclone.RESERVED_SLOTS: a clone made before the slots were kept, or
    by another copy of the tools) under another name, or under one of the kit's module names at another address. Two
    modules at one guest address (or of one name) can't both load: the game would run the wrong code. Not a clash: the
    kit's own package (_own_package), and a kit module at its own slot under its own name in another package, which
    is an installed level's copy of a mod enemy (customenemies._finalize_mod copies the kit's library there; the same
    rule as customenemies._module_clash: same name at the same address is the shared copy)."""
    from . import enemyproxy
    spec = spec or cotm_spec()
    slot_of = {n.lower(): s for n, s in spec.slots.items()}
    slots = set(slot_of.values())
    out = []
    for prof in ("dojutsu", "harmonyrecomp", "hodfork"):
        try:
            mods = enemyproxy.package_modules(packages_root, prof) if packages_root else []
        except OSError:
            mods = []
        own = {}
        for folder, info, _lib in mods:
            if folder not in own:
                own[folder] = _own_package(folder, spec)
            if own[folder]:
                continue
            base = info.get("image_base")
            name = str(info.get("name", "")).lower()
            if name in slot_of:
                # (a kit enemy's name elsewhere; at its own slot: a level's copy. A kit's shot module is never copied
                # into a level: another package having one under its name is a clash)
                bad = base != slot_of[name] or name not in {n.lower() for n in spec.enemies}
            else:
                bad = base in slots and not info.get("relocatable")   # (another module at a kept slot; one that runs
                #                                                       at any address holds none)
            if bad:
                out.append("%s in %s (0x%08X)" % (info.get("name"), os.path.basename(folder), base)
                           if isinstance(base, int) else "%s in %s" % (info.get("name"), os.path.basename(folder)))
    return sorted(set(out))


def kit_claim_problem(spec, builtin, claims, title, enabled):
    """Why an enemy kit can't be on beside the kits that are (claims: {lower-case module name | slot: (mod id, mod title)}, filled
    in scan order by the mods that are on and fit), or None: only modules with a slot claim a name or a slot (the others'
    file names are picked on each PC, pick_names). An added mod's kit also can't take a module name or a clone
    slot of the tools' own CotM modules (moduleclone.MODULES, RESERVED_SLOTS). A kit of a mod that is on is entered."""
    mc = _moduleclone()
    mine = {n.lower(): n for n in spec.slots}
    if not builtin:
        for name, slot in spec.slots.items():
            if name in mc.MODULES or name.lower() in {m.lower() for m in mc.MODULES} or slot in mc.RESERVED_SLOTS:
                return "its enemy kit's module %s (0x%08X) is one of the CotM enemies' own" % (name, slot)
    for key in list(mine) + list(spec.slots.values()):
        who = claims.get(key)
        if who and who[0] != spec.mod_id:
            name = mine.get(key) or next(n for n, s in spec.slots.items() if s == key)
            return "its enemy module %s (0x%08X) is also in the enemy kit of %s: only one of them can be on" % (
                name, spec.slots[name], who[1])
    if enabled:
        for key in list(mine) + list(spec.slots.values()):
            claims[key] = (spec.mod_id, title)
    return None


def _clash_text(clashes):
    return ("an installed module uses a guest address or name the enemy kit's modules keep for themselves (%s): "
            "take the level or mod that brings it out in the Mod Loader (a level's own cloned enemy can be made again "
            "in the editor: it gets a free address)"
            % "; ".join(clashes))


def status(exe, packages_root, installed=None, store=None, cache=None, spec=None):
    """Whether the mod can be turned on: None (it can), ("incompatible", why) or (STATUS, why) when a host library has
    no cached build that fits and nothing here can build it, or an installed clone sits at one of its slots."""
    from . import relocmodule
    from .gamepaths import OFFICIAL_NAMES
    spec = spec or cotm_spec()
    if spec.shots and spec.added and not _pool(exe):
        return ("incompatible", "its shot, soul or spell modules need a HoD proxy with the shot-module pool "
                                "(hodshotmodules 3), and these tools' proxy doesn't have it: update the tools")
    if spec.shots and not spec.added and not proxy_ready(exe=exe):
        return ("incompatible", "its shot, soul and spell modules need a HoD proxy that registers them (0.5.0 or "
                                "later), and these tools' proxy doesn't: update the tools")
    clashes = slot_clashes(packages_root, spec)
    if clashes:
        return ("incompatible", _clash_text(clashes))
    code = compiled(spec)   # (without any, no library is asked for: as ensure)
    runtime = playerhost.runtime_of(exe) if code else None
    if code and not runtime:
        return ("incompatible", "its game modules are built for OpenHoD, and the game in use is another")
    if code and spec.any_address and playerhost.profile_for(runtime) != relocmodule.PROFILE:
        return ("incompatible", OPENHOD_ONLY)
    lacking = missing_templates(packages_root, spec)
    if lacking:
        return ("incompatible", "it needs the official DLC %s (its enemies are made from their modules)" % " and ".join(
            "%02d (%s)" % (n, OFFICIAL_NAMES.get(n, "?")) for n in lacking))
    if not code:
        return None
    if installed is None:
        from . import modpackage
        try:
            installed = modpackage.installed(packages_root) if packages_root else {}
        except (OSError, ValueError):
            installed = {}
    inst = installed.get(spec.key)
    for name, xex, out_dir, approve in targets(inst["folder"] if inst else None, store, spec,
                                               prof=playerhost.profile_for(runtime)):
        if not inst and approve:
            continue
        try:
            xs = playerhost.extra_digest(extra(name, spec))
        except CotmKitError as e:
            return ("incompatible", str(e))
        try:
            if os.path.isfile(xex) and placed(name, xex, out_dir, runtime, xs, approve, spec.any_address):
                continue
            sha = playerhost._sha_file(xex) if os.path.isfile(xex) else None
        except OSError:
            sha = None
        if find(name, runtime, sha, xs, cache=cache, anywhere=spec.any_address):
            continue
        prof, why = playerhost.builder_for(runtime)
        if not prof:
            return (STATUS, playerhost.NO_BUILD % ("its enemies' game modules", why or "nothing here builds it"))
        break
    return None
