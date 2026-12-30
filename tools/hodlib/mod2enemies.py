"""Enemies and their shots in mod format 2 (docs/research/OPENHOD_FORMAT2_ENEMIES.md).

hodmod2's reader gives this module the manifest's "enemies" and "shots"; everything else in the tools gets them in the form
a format 1 mod without slots has, so there is one way to install an enemy:

  read(reader, enemies, shots)   (Enemy, ...), (Shot, ...)
  enemy_kit(mod)                 what hodmod._enemy_kit gives ("any_address"), plus "mod2": True and each enemy's "uuid"; None
                                 for a mod without enemies (its shots need nothing built)
  kit_art(mod, ...)              the enemies' sprites, pictures and voices as files of their kit (cotmkit.build_kit)
  shot_art(mod, ...)             the shots' sprites as files of the shared package (sharedpack.make_part)
  shots_doc(mods)                the shared package's openhod_shots.json: a shot is data and OpenHoD's own code, no module
  behaviour(mod)                 the script block's {"enemies", "shots"}, {} for a mod without scripts or enemies

Nothing here picks a number: the enemies' module names are picked on each PC (cotmkit.pick_all), addresses and shot ids by
OpenHoD. A shot is asked for by a file name (items.json, the script block's lines) that no file has: shot_name.
"""
import dataclasses
import difflib
import hashlib
import json
import re

from . import customenemies, identity, itemslots

MAX_ENEMIES = 256      # (no limit of the game's, as hodmod2.MAX_CHARACTERS: only so that a broken file is refused)
# The enemies that can be copied: every DLC enemy (template). These two also run as a module built here, in a game without
# hodlib/dlccopies.FEATURE, and have a template of the script engine:
#   art: whether a copy without "art" has the enemy's own; base: the script engine's name of the template
TEMPLATES = {"r-vampire-bat": {"module": "DLL_FCbat", "dlc": 4, "art": True, "base": "bat"},
             "legion": {"module": "DLL_Region", "dlc": 2, "art": False, "base": "legion"}}
# The official shots whose behaviour a mod's shot has, as OpenHoD's own code (its src/hod/scriptenemy/modshots.cpp): no DLC is
# needed. module: format 1's copy of it (modernize_enemies.py); most: the attack flags' largest value, as that copy had room
SHOTS = {"legion-body": {"module": "dllshotRegionHuman", "base": "legion_body", "most": 0xFFFF},
         "zombie-soul": {"module": "dllshotSoulFCzombi", "base": "zombie_soul", "most": 0x7FFF}}
SHOTS_FEATURE = "mod-shots"                # (what an OpenHoD with them lists in its stamp: host.h)
SHOTS_FILE = "openhod_shots.json"          # (in the shared package)
ENEMY_SHOT = 11                            # (the shot type of an enemy's: itemslots.SHOT_TYPE has the skills')
SHOT_NAME_CHARS = 13                       # (letters and digits after "dllshot": never the 5 of an enemy made from scratch's)
ITEM_SHOT = "zombie-soul"                  # (the shot a skill fires)
RESIST = ("slash", "strike", "pierce", "fire", "ice", "lightning", "holy", "dark", "curse", "stone", "poison")   # (an enemy
#                                            record's order, customenemies.RESIST: not an armor row's)
STATS = {k: customenemies.LIMITS[k] for k in ("hp", "attack", "defense", "points")}
NO_DROPS = {k: 0 for k in ("common", "rare", "common_chance", "rare_chance", "soul", "soul_chance")}   # (written out: left
#                                            out, the record keeps the copied enemy's own. Drops are in "loot")


def template(ref):
    """TEMPLATES' row for a "game:enemy/..." reference (hodmod2.Ref); None: no DLC enemy that can be copied."""
    if ref.name in TEMPLATES:
        return TEMPLATES[ref.name]
    from . import gamenames
    key = gamenames.find("enemy", ref.name).key
    if key not in customenemies.BASES:
        return None
    return {"module": key, "dlc": customenemies.BASES[key][0], "art": True, "base": None}


def official(e):
    """Whether a copy needs a game that runs it on the official module (hodlib/dlccopies.py)."""
    return bool(e.copy_of) and e.copy_of.name not in TEMPLATES


TAG_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"
NO_SPRITE = "p_n.opd"  # (named by an enemy's module in place of the DLC's shared effects sheet, and never there: moduleclone.FC_COMMON)
BANK_RE = re.compile(r"^VX_(ENEMY_[A-Z0-9_]{1,24})\.xsb\Z")   # (customenemies.read_mod_enemy's bank names)
ENEMY_KEYS = ("id", "uuid", "copy_of", "name", "description", "boss", "stats", "art", "portrait", "voice", "shots", "script")
SHOT_KEYS = ("id", "base", "art", "attributes", "script")
SCRIPT_KEYS = ("think", "touch", "fields", "options")
SHOT_SCRIPT_KEYS = ("think", "path")
TOUCH = ("poison", "curse", "stone")
OWN_KEYS = ("id", "uuid", "body", "file", "name", "description", "stats", "script", "limits")   # (an enemy made from scratch)


@dataclasses.dataclass(frozen=True)
class Source:
    """One file of a folder of the mod or of an art recipe's result. source: "folder" (path: ends in "/") or "art" (art: the
    recipe's id); file: the file's name there, "" when the manifest leaves it to be the only one of its kind."""
    source: str
    path: str = ""
    art: str = ""
    file: str = ""


@dataclasses.dataclass(frozen=True)
class Enemy:
    id: str
    uuid: str
    copy_of: object            # (hodmod2.Ref: a game: enemy in TEMPLATES)
    name: object               # (hodmod2.Text)
    description: object
    boss: bool
    stats: dict                # ({name: value}, as written)
    art: Source | None         # (None: the copied enemy's own)
    portrait: Source
    voice: Source | None       # (file: "VX_ENEMY_....xsb", always given)
    shots: tuple               # (shot ids it fires)
    script: dict               # (SCRIPT_KEYS, as written)
    file: str = ""             # (made from scratch, "body": "own": its .hodenemy file, which has all the rest: hodlib/
    code: str = ""             #  scriptenemies.py; the mod's .lua or .wasm in place of its script, "" for its own)
    limits: dict = dataclasses.field(default_factory=dict)

    @property
    def bank(self):
        """The name of its voice bank as a kit has it (ENEMY_...), or None."""
        return BANK_RE.match(self.voice.file).group(1) if self.voice else None


@dataclasses.dataclass(frozen=True)
class Shot:
    id: str
    uuid: str                  # (made from the mod's and its id: its files are named by it)
    base: str                  # (a key of SHOTS)
    art: Source
    attributes: int | None     # (None: the copied shot's)
    script: dict               # (SHOT_SCRIPT_KEYS, as written)


# ------------------------------------------------------------------ reading
def scan_script(v, path, key):
    """Whether hodmod2._scan passes a key of a manifest by: an item's "shot" that is a text, and an enemy's or shot's script
    lines, where words like "index" mean something else."""
    if key == "shot":
        return bool(re.fullmatch(r"items\[\d+\]", path)) and isinstance(v, str) and not v.isdigit()
    return key == "script" and bool(re.fullmatch(r"(enemies|shots)\[\d+\]", path))


class _Read:
    def __init__(self, reader):
        from . import hodmod2
        self.r, self.h = reader, hodmod2

    def err(self, path, why):
        return self.h.Mod2Error(path, why)

    def source(self, v, path, *ends):
        """The Source of a folder, a file in one, or an art recipe's result ({"art": id, "file": name})."""
        what = " or ".join(ends)
        if isinstance(v, dict):
            self.h._keys(v, path, ("art", "file"), "an art recipe's result")
            name = v.get("file", "")
            if "file" in v and (not isinstance(name, str) or not name.lower().endswith(ends) or re.search(r"[/\\]", name)):
                raise self.err(path + ".file", "the name of one %s file the recipe makes" % what)
            return Source("art", art=self.r.art_id({k: x for k, x in v.items() if k != "file"}, path), file=name)
        if isinstance(v, str) and v.lower().endswith(ends):
            f = self.r.file(v, path, *ends)
            return Source("folder", path=f.rpartition("/")[0] + "/", file=f.rpartition("/")[2])
        a = self.r.folder(v, path)
        return Source("folder", path=a.path)

    def shot_ids(self, v, path, shots):
        out = []
        for i, x in enumerate(self.h._list(v, path, None)):
            if not isinstance(x, str) or x not in shots:
                near = difflib.get_close_matches(str(x), list(shots), 1)
                raise self.err("%s[%d]" % (path, i), 'the id of one of the mod\'s "shots"%s' % (
                    ": did you mean %s?" % near[0] if near else ""))
            if x in out:
                raise self.err("%s[%d]" % (path, i), "%s is listed twice" % x)
            out.append(x)
        return tuple(out)

    def script(self, v, path, known):
        self.h._keys(v, path, known, '"script"')
        if not self.r.m.get("scripts"):
            raise self.err(path, 'only for a mod with "scripts"')
        if v.get("think") not in ("instead", "beside"):
            raise self.err(path + ".think", '"instead" of the copied one\'s own code, or "beside" it')
        t = v.get("touch", ["poison"])
        if not isinstance(t, list) or not t or any(x not in TOUCH for x in t) or len(set(t)) != len(t):
            raise self.err(path + ".touch", "a list of %s" % ", ".join(TOUCH))
        if "bank" in (v.get("options") if isinstance(v.get("options"), dict) else {}):
            raise self.err(path + ".options.bank", 'leave it out: it follows from "voice"')
        return dict(v)

    def stats(self, v, path):
        known = tuple(STATS) + tuple("resist_" + r for r in RESIST)
        self.h._keys(v, path, known, '"stats"')
        self.h._need(v, path, "hp")
        return {k: self.h._whole(x, "%s.%s" % (path, k), *STATS.get(k, (-100, 100))) for k, x in v.items()}

    def enemy(self, e, p, shots):
        h, r = self.h, self.r
        if "body" in e:
            return self.own(e, p)
        h._keys(e, p, ENEMY_KEYS, "an enemy")
        c = h._need(e, p, "copy_of")
        which = "game:enemy/<name of a DLC enemy>, such as game:enemy/r-vampire-bat (hodtools names finds them)"
        if not isinstance(c, str) or not c.startswith("game:"):
            raise self.err(p + ".copy_of", which)
        ref = r.game(c, p + ".copy_of", ("enemy",), "an enemy")
        if template(ref) is None:
            raise self.err(p + ".copy_of", "only DLC enemies can be copied: %s" % which)
        if "art" not in e and not template(ref)["art"]:
            raise self.err(p, 'needs "art": a copy of %s has none of its own' % c)
        if not isinstance(e.get("boss", False), bool):
            raise self.err(p + ".boss", "true or false")
        name, desc = h._text(h._need(e, p, "name"), p + ".name"), h._text(e.get("description", ""), p + ".description", empty=True)
        for t, key, most in ((name, "name", 40), (desc, "description", 120)):   # (customenemies.read_mod_enemy's limits)
            if len(t.langs["en"]) > most:
                raise self.err("%s.%s" % (p, key), "at most %d characters in English (%d here)" % (most, len(t.langs["en"])))
        voice = self.source(e["voice"], p + ".voice", ".xsb") if "voice" in e else None
        if voice and voice.source == "folder" and not voice.file and r.files is not None:
            banks = [n.rpartition("/")[2] for n in sorted(r.files) if n.rpartition("/")[0] + "/" == voice.path and
                     BANK_RE.match(n.rpartition("/")[2])]
            voice = dataclasses.replace(voice, file=banks[0]) if len(banks) == 1 else voice
        if voice and not BANK_RE.match(voice.file):
            raise self.err(p + ".voice", 'needs one sound bank VX_ENEMY_<NAME>.xsb: "files/<folder>/VX_ENEMY_<NAME>.xsb", or '
                                         '{"art": "<id>", "file": "VX_ENEMY_<NAME>.xsb"}')
        if voice and voice.source == "folder" and r.files is not None and voice.path + voice.file[:-4] + ".xwb" not in r.files:
            raise self.err(p + ".voice", "a bank is an .xsb and an .xwb: there is no %s.xwb" % voice.file[:-4])
        return Enemy(e["id"], r.enemies[e["id"]][1], ref, name, desc, e.get("boss", False),
                     self.stats(h._need(e, p, "stats"), p + ".stats"),
                     self.source(e["art"], p + ".art", ".opd") if "art" in e else None,
                     self.portrait(h._need(e, p, "portrait"), p + ".portrait"), voice,
                     self.shot_ids(e.get("shots", []), p + ".shots", shots),
                     self.script(e["script"], p + ".script", SCRIPT_KEYS) if "script" in e else {})

    def own(self, e, p):
        """An enemy made from scratch in the Enemy Maker: "body": "own", and the file it exports."""
        from . import luaenemy
        h, r = self.h, self.r
        if e["body"] != "own":
            raise self.err(p + ".body", '"own": an enemy made from scratch (a copy of a game enemy has "copy_of" instead)')
        if "copy_of" in e:
            raise self.err(p, 'has "body": "own" and "copy_of": an enemy is one or the other')
        h._keys(e, p, OWN_KEYS, "an enemy made from scratch")
        name, desc = h._text(h._need(e, p, "name"), p + ".name"), h._text(e.get("description", ""), p + ".description", empty=True)
        for t, key, most in ((name, "name", 40), (desc, "description", 120)):
            if len(t.langs["en"]) > most:
                raise self.err("%s.%s" % (p, key), "at most %d characters in English (%d here)" % (most, len(t.langs["en"])))
        limits = e.get("limits", {})
        h._keys(limits, p + ".limits", tuple(luaenemy.data()["limits"]), '"limits"')
        return Enemy(e["id"], r.enemies[e["id"]][1], None, name, desc, False, self.stats(e["stats"], p + ".stats") if "stats" in e else {}, None,
                     None, None, (), {}, r.file(h._need(e, p, "file"), p + ".file", ".hodenemy"),
                     r.file(e["script"], p + ".script", ".lua", ".wasm") if "script" in e else "",
                     {k: h._whole(v, "%s.limits.%s" % (p, k), 0, 10 ** 9) for k, v in limits.items()})

    def portrait(self, v, path):
        if isinstance(v, str) and not v.lower().endswith(".png"):
            raise self.err(path, 'a .png file of the mod, or {"art": "<id>"}')
        return self.source(v, path, ".png")

    def shot(self, e, p):
        h = self.h
        h._keys(e, p, SHOT_KEYS, "a shot")
        sid, base = h._id(h._need(e, p, "id"), p + ".id"), h._need(e, p, "base")
        if not isinstance(base, str) or base not in SHOTS:
            raise self.err(p + ".base", "%s (an enemy's shot) or %s (a skill's)" % tuple(SHOTS))
        return Shot(sid, identity._v5(self.r.uuid, ["shot", sid], "mod shot"), base,
                    self.source(h._need(e, p, "art"), p + ".art", ".opd"),
                    h._whole(e["attributes"], p + ".attributes", 0, SHOTS[base]["most"]) if "attributes" in e else None,
                    self.script(e["script"], p + ".script", SHOT_SCRIPT_KEYS) if "script" in e else {})


def read(reader, enemies, shots):
    """((Enemy, ...), (Shot, ...)) of the two blocks; Mod2Error when anything in them is wrong. reader: hodmod2._Reader, whose
    "enemies" {id: (kind, uuid)} is filled."""
    rd, got = _Read(reader), {}
    for i, e in enumerate(shots):
        p = "shots[%d]" % i
        if not isinstance(e, dict):
            raise rd.err(p, "an object")
        s = rd.shot(e, p)
        if s.id in got:
            raise rd.err(p + ".id", "%r is used twice" % s.id)
        if s.id in reader.enemies:
            raise rd.err(p + ".id", "an enemy of the mod is called %r: scripts need a name for each" % s.id)
        got[s.id] = s
    return tuple(rd.enemy(e, "enemies[%d]" % i, got) for i, e in enumerate(enemies)), tuple(got.values())


def check_item_shots(items, shots, error):
    """Every item's "shot" is a shot a skill can fire, and each shot serves one kind of item (the kind is in its module)."""
    by, kinds = {s.id: s for s in shots}, {}
    for i, it in enumerate(items):
        if it.shot is None:
            continue
        p = "items[%d].shot" % i
        if it.kind not in itemslots.SHOT_TYPE:
            raise error(p, "a %s fires no shot (only %s do)" % (it.kind, ", ".join(itemslots.SHOT_TYPE)))
        if it.shot not in by:
            near = difflib.get_close_matches(it.shot, list(by), 1)
            raise error(p, 'the id of one of the mod\'s "shots"%s' % (": did you mean %s?" % near[0] if near else ""))
        if by[it.shot].base != ITEM_SHOT:
            raise error(p, 'an item fires a shot whose "base" is %s (%s is %s)' % (ITEM_SHOT, it.shot, by[it.shot].base))
        if kinds.setdefault(it.shot, it.kind) != it.kind:
            raise error(p, "%s is the shot of a %s already: a shot serves one kind of item" % (it.shot, kinds[it.shot]))


# ------------------------------------------------------------------ the format 1 forms
def tag(uuid):
    """What an enemy's or shot's sprite, pages and palettes are named by. The game keeps each of them by its bare file name,
    whatever its folder (823CB510), so no two may share one. 7 characters: a copied module has room for no more (sprite_file).
    Made from the whole UUID: hand-written ones may begin alike."""
    n = int.from_bytes(hashlib.sha256(identity.compact(uuid).lower().encode()).digest(), "big")
    return "".join(TAG_CHARS[n // len(TAG_CHARS) ** k % len(TAG_CHARS)] for k in range(7))


def sprite_file(uuid):
    """The file name of an enemy's or shot's sprite, its own everywhere. No "p_": with "data/enemy/DLL_Abcde/" it is then as
    long as the bat's own path, the shortest one a module is copied with (moduleclone: a string can't grow)."""
    return tag(uuid) + ".opd"


def shot_folder(shot):
    """The folder of a shot's sprite in the shared package."""
    return "data/enemy/oh%s/" % tag(shot.uuid)


def _enemy_clone(e):
    t, own = template(e.copy_of), "data/enemy/{name}/"
    strings = {"module_name": "{name}", "sprite": own + (sprite_file(e.uuid) if e.art else "p_FCbat.opd")}
    if t["module"] == "DLL_FCbat":
        strings["common_sprite"] = own + NO_SPRITE
    return dict({"template": t["module"], "name": e.id, "what": e.name.get("en"), "strings": strings},
                **({} if e.art else {"art": "template"}))


def shot_name(shot):
    """The name a shot is asked for by, "dllshot...": the same on every PC, made from its UUID."""
    h = hashlib.sha256(("shot/" + identity.compact(shot.uuid).lower()).encode()).digest()
    n = int.from_bytes(h, "big")
    return "dllshot" + "".join(TAG_CHARS[n // len(TAG_CHARS) ** k % len(TAG_CHARS)] for k in range(SHOT_NAME_CHARS))


def shot_names(mod):
    """{shot id: its shot_name}, for itemslots.shot_files."""
    return {s.id: shot_name(s) for s in mod.shots}


def shot_paths(mod):
    """{shot id: the path its line in the script block names} (behaviourmod's "module_paths")."""
    return {s.id: "dll/shot/%s.dll" % shot_name(s) for s in mod.shots}


def shots_doc(mods):
    """openhod_shots.json: every shot of the mods, or None without any. type: the kind of item that fires it."""
    out = []
    for m in mods:
        kinds = {i.shot: i.kind for i in m.items if i.shot}
        for s in m.shots:
            e = {"uuid": s.uuid, "id": s.id, "file": shot_name(s) + ".dll", "base": s.base,
                 "type": itemslots.SHOT_TYPE[kinds.get(s.id, "soul")] if s.base == ITEM_SHOT else ENEMY_SHOT,
                 "sprite": shot_folder(s) + sprite_file(s.uuid)}
            if s.attributes is not None:
                e["attack"] = s.attributes
            out.append(e)
    return {"v": 1, "shots": out} if out else None


def stats(e):
    """An enemy's stats as a kit has them. Its drops are none: format 2's are in "loot"."""
    return dict({"attack": 0, "defense": 0, "points": 0}, **{k: v for k, v in e.stats.items() if k in STATS}, **NO_DROPS,
                resist=[e.stats.get("resist_" + r, 0) for r in RESIST])


def dlc_needs(mod):
    """[(official package, what needs it)] of the mod's enemies. (Its shots need none.)"""
    return [(template(e.copy_of)["dlc"], "its enemy %s is a copy of %s" % (e.id, e.copy_of)) for e in mod.enemies if e.copy_of]


def enemy_kit(mod):
    """The mod's enemies as a parsed "enemy_kit", or None without any."""
    if not mod.enemies:
        return None
    from . import dlccopies, mod2check, resrecipes
    direct = dlccopies.supported()   # (the game runs a copy on the official module: nothing is made or built for it)
    return {"package": mod2check.SHARED_PACKAGE, "mod2": True, "any_address": True,
            "recipes": [{"kind": "module-clone", "params": resrecipes.parse("module-clone", _enemy_clone(e))} for e in mod.enemies
                        if e.copy_of and not direct and not official(e)],
            "enemies": {e.id: _own_entry(e) if e.file else {"title": e.name.get("en"), "desc": e.description.get("en"), "boss": e.boss,
                               "template": template(e.copy_of)["module"], "slot": None, "stats": stats(e),
                               **({"official": True, "sprite": sprite_file(e.uuid) if e.art else None} if direct or official(e) else {}),
                               "voice": e.bank, "kit_shots": list(e.shots), "uuid": e.uuid} for e in mod.enemies},
            "shots": {}, "items": [], "templates": sorted({n for n, _w in dlc_needs(mod)}), "files": {}}


def _own_entry(e):
    """The kit entry of an enemy made from scratch: it has no module and no slot ("script"), its .hodenemy says the rest."""
    return {"title": e.name.get("en"), "desc": e.description.get("en"), "boss": False, "template": None, "slot": None, "stats": {},
            "voice": None, "kit_shots": [], "uuid": e.uuid, "script": True}


def behaviour(mod):
    """{"enemies": [...], "shots": [...]} for the mod's script block, {} for a mod without scripts or enemies. An enemy or a
    shot without a "script" has a line too, beside the copied one's code: a script and a preload can only name one with a
    line."""
    if not mod.scripts or not (mod.enemies or mod.shots):
        return {}
    enemies = []
    for e in mod.enemies:
        if e.file:   # (its own script runs it: no line of the mod's)
            continue
        s = json.loads(json.dumps(e.script))
        line = dict({"id": e.id, "module": e.id, "think": s.get("think", "beside"), **({"base": template(e.copy_of)["base"]} if template(e.copy_of)["base"] else {})},
                    **{k: s[k] for k in ("fields", "options") if k in s})
        if "touch" in s:
            line["touch"] = {"status": s["touch"]}
        if e.bank:
            line["options"] = dict(line.get("options") or {}, bank="VX_" + e.bank)
        if e.shots:
            line["preload_shots"] = [{"shot": x} for x in e.shots]
        enemies.append(line)
    return {"enemies": enemies, "shots": [dict({"id": s.id, "module": s.id, "think": s.script.get("think", "beside"),
                                                "base": SHOTS[s.base]["base"]}, **{k: s.script[k] for k in ("path",) if k in s.script})
                                          for s in mod.shots]}


# ------------------------------------------------------------------ the files
def _source_files(who, src, files, art):
    """{file name: bytes} of the folder or art recipe a Source names. files: the mod's; art: {art id: {name: bytes}}."""
    from . import sharedpack
    if src.source == "art":
        got = [(n.rpartition("/")[2], b) for n, b in (art.get(src.art) or {}).items()]
    else:
        got = [(n[len(src.path):], b) for n, b in files.items() if n.startswith(src.path) and "/" not in n[len(src.path):]]
    out = {}
    for n, b in got:
        if out.setdefault(n, b) != b:
            raise sharedpack.PackError("%s: the art recipe %s makes two files named %s" % (who, src.art, n))
    return out


def _one(who, src, mine, end):
    """The name of the file a Source means: the one it names, else the only one with this ending."""
    from . import sharedpack
    got = [n for n in mine if n.lower() == src.file.lower()] if src.file else [n for n in mine if n.lower().endswith(end)]
    if len(got) != 1:
        raise sharedpack.PackError("%s: %s" % (who, "there is no file %s" % src.file if src.file else (
            'needs one %s file, and there are %d: name it ("file", or its path)' % (end, len(got)))))
    return got[0]


def _sprite(who, src, files, art, uuid, folder):
    """{path: bytes} of the one sprite a Source names, in `folder`, it and its pages and palettes named by the uuid."""
    from . import sharedpack
    mine = _source_files(who, src, files, art)
    return sharedpack.named_sprites(who, mine, [_one(who, src, mine, ".opd")], tag(uuid), folder, sprite_file(uuid))[0]


def own_problem(mod, files):
    """What is wrong with the file or the script of one of its enemies made from scratch, "" when all are right."""
    from . import scriptenemies
    for e in mod.enemies:
        if e.file:
            try:
                scriptenemies.kit_files(e, files)
            except (customenemies.CustomEnemyError, KeyError) as ex:
                return "%s: %s" % (e.id, ex)
    return ""


def kit_art(mod, local, res, read, files):
    """{path in the mod's enemy kit: bytes} of its enemies' own sprites, pictures and voice banks (cotmkit.kit_files' art).
    local(enemy id): its module's file name on this PC, its sprite folder's too. res: the mod's resources.Resources, or
    None; read: the game's files; files: the mod's. Raises sharedpack.PackError."""
    import types
    from . import modpackage, sharedpack
    need = {s.art for e in mod.enemies for s in (e.art, e.portrait, e.voice) if s and s.source == "art"}
    try:
        art = sharedpack._recipes(types.SimpleNamespace(mod=mod, files=files, resources=res), read, need) if need else {}
    except modpackage.ModPackageError as e:
        raise sharedpack.PackError(str(e)) from None
    out = {}
    for e in mod.enemies:
        if e.file:   # (made from scratch: its file is the kit)
            from . import scriptenemies
            try:
                out.update({"%s/%s" % (e.id, n): b for n, b in scriptenemies.kit_files(e, files).items()})
            except customenemies.CustomEnemyError as ex:
                raise sharedpack.PackError("%s: %s" % (e.id, ex)) from None
            continue
        if e.art:
            out.update(_sprite("%s: art" % e.id, e.art, files, art, e.uuid, "%s/sprites/%s/" % (e.id, local(e.id))))
        who = "%s: portrait" % e.id
        mine = _source_files(who, e.portrait, files, art)
        out["%s/portrait.png" % e.id] = mine[_one(who, e.portrait, mine, ".png")]
        if e.voice:
            who = "%s: voice" % e.id
            by = {n.lower(): b for n, b in _source_files(who, e.voice, files, art).items()}
            if e.voice.source != "art":   # (finished banks: the distance block on what lacks it; a recipe did it already)
                from . import hostparts
                by = {n: hostparts.near_bank(b)[0] if n.endswith(".xsb") else b for n, b in by.items()}
            for pre in ("VX_", "VXJ_"):
                for ext in (".xsb", ".xwb"):
                    n = pre + e.bank + ext
                    if n.lower() in by:
                        out["%s/sound/%s" % (e.id, n)] = by[n.lower()]
                    elif pre == "VX_" or (pre + e.bank).lower() in {x[:-4] for x in by}:
                        raise sharedpack.PackError("%s: there is no %s" % (who, n))
    return out


def shot_art(mod, files, art):
    """{shot id: {path in the shared package: bytes}}: each shot's sprite. Raises sharedpack.PackError."""
    return {s.id: _sprite("shot %s: art" % s.id, s.art, files, art, s.uuid, shot_folder(s)) for s in mod.shots}
