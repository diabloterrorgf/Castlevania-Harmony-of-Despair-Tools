"""A level's references to game mods, their enemies and their items, by UUID (docs/research/UUID_IDENTITY_DESIGN.md
§3, §5, §9.2, piece C5; docs/research/ITEM_SLOTS_SPEC.md §10b). Names (mod ids, item ids, enemy names) are display
text and game-file names only; what a level means is the UUID.

- **Needs** (`needs_mods`): the game mods a level needs, [{"uuid", "name"}] plus "features": [feature ids] when only
  some of that mod's features are needed (hidden warp mirrors: the "hidden-warp" feature of Enhanced Level Editor
  Features). The old `needs_hodmods` ids are still written next to it for this release's Mod Loader, which matches
  ids; they are worked out from the UUIDs on this PC (`needs_ids`), so a renamed mod id still matches. Old packs and
  projects with ids only are read as legacy (identity.LEGACY_NAMES, §12 D5) and get UUIDs (`needs_refs`).
- **Mod enemies**: a custom enemy's {"mod": {uuid, name}, "enemy": {uuid, name}} say which; its `base`
  "mod:<mod id>/<enemy>" (what the build and the game files use) is worked out again from them (`resolve_mod_enemies`).
- **Item map** (`item_slots`): {"<item uuid>": {"kind", "index", "name", "mod": {uuid, name}}} for every item-slot item
  the level gives (chests, pickups, gimmicks with an item, chest pools, custom enemies' drops), as numbered when the
  map was made. A level's words stay numbers (`type << 16 | index`); on open, Play, Install and Export the words of an
  item whose number moved on this PC are rewritten (`remap_items`), then the map.

The item numbers of this PC come from a "numbers" dict (`slot_numbers`): {"at": {item uuid: (kind, index)} for every
item the Mod Loader's registry numbers (on or off) and every format 2 item the last start numbered, "items": {item uuid: {"kind", "index", "name", "mod_uuid",
"mod_id", "mod_title", "on"}}}. The editor's server sets NUMBERS to a function that makes it; without one (tests, the
command line) words are left as they are.
"""
import copy
import os

from . import identity, itemslots, musiczones, stagetime, ziputil

BUILTIN_DIR = None   # (None: <tools>/tools/modloader/mods; the tests point it elsewhere)
NUMBERS = None       # () -> numbers dict, or None: set by the editor's server (the Mod Loader's registry)
_BUILTIN_CACHE = {}

# Built-in game mods folded into another (the user, 2026-12-06): Custom time limit and Music zones are part of Enhanced
# Level Editor Features now. A level, pack or loader state that names the old id or uuid means that mod, with no re-save.
ELEF_UUID = "0269e513-dc78-5ec0-896b-21ec5404af07"   # (Enhanced Level Editor Features, id "collision-shapes")
FOLDED_IDS = {stagetime.LEGACY_ID: stagetime.MOD_ID, musiczones.LEGACY_ID: musiczones.MOD_ID}
FOLDED_UUIDS = {identity.parse(stagetime.LEGACY_UUID): identity.parse(ELEF_UUID),
                identity.parse(musiczones.LEGACY_UUID): identity.parse(ELEF_UUID)}
FOLDED_NAME = "Enhanced Level Editor Features"


def folded_id(h):
    """A game mod id, with the ids of the mods folded into another (FOLDED_IDS) as that mod's."""
    return FOLDED_IDS.get(h, h) if isinstance(h, str) else h


def _builtin_dir():
    from . import library
    return BUILTIN_DIR or os.path.join(library.ROOT, "tools", "modloader", "mods")


def _read_manifest(path):
    import json
    with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:
        m = json.loads(f.read(4 << 20).decode("utf-8"))
    return m if isinstance(m, dict) else None


def builtin_mods(builtin_dir=None):
    """{mod uuid: {"id", "title", "features": [feature ids]}} of the game mods that come with the tools (their manifests'
    uuid, else their migration one while legacy names are read). Read once per file version."""
    d = builtin_dir or _builtin_dir()
    try:
        files = [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.lower().endswith(".hodmod")]
    except OSError:
        return {}
    if builtin_dir is None and BUILTIN_DIR is None:   # (Dana's mods no longer shipped, added in the Mod Loader: as the tools' own,
        from . import shippedmods
        files += shippedmods.added_copies()   # shippedmods.FORMER)
    try:
        key = (d, tuple((f, os.path.getmtime(f)) for f in files))
    except OSError:
        return {}
    if key in _BUILTIN_CACHE:
        return _BUILTIN_CACHE[key]
    out = {}
    for f in files:
        try:
            m = _read_manifest(f)
            mid = m.get("id") if m else None
            if not isinstance(mid, str) or not itemslots.ID_RE.match(mid):
                continue
            u = identity.parse(m["uuid"]) if m.get("uuid") is not None else identity.migrate_hodmod(mid, m.get("author"))
        except Exception:  # noqa: BLE001  (a damaged mod file, or one without a uuid once legacy names are off)
            continue
        feats = [x.get("id") for x in m.get("features") or [] if isinstance(x, dict) and isinstance(x.get("id"), str)]
        bh = m.get("behaviour") if isinstance(m.get("behaviour"), dict) else {}
        if m.get("format_version") == 2:   # (format 2: the shapes and tags are in "levels", OPENHOD_FORMAT2_STAGE_KEYS.md)
            bh = m.get("levels") if isinstance(m.get("levels"), dict) else {}
        # (engine kinds took over the old proxy features, kinds.LEGACY_FEATURES: levels that name them still find the mod)
        feats += [f for f, key in (("collision-shapes", "collision_shapes"), ("hidden-warp", "gimmick_tags"))
                  if bh.get(key) and f not in feats]
        out.setdefault(u, {"id": mid, "title": str(m.get("title") or mid)[:80], "features": feats})
    if len(_BUILTIN_CACHE) > 4:
        _BUILTIN_CACHE.clear()
    _BUILTIN_CACHE[key] = out
    return out


def kit_mods(builtin_dir=None):
    """builtin_mods() and the game mods players added that have an enemy_kit ({uuid: {"id", "title", "features": [],
    "added": True}}; the tools' own win on an id or uuid): the mods whose enemies a level may name."""
    from . import customenemies
    out = dict(builtin_mods(builtin_dir))
    ids = {v["id"] for v in out.values()}
    for mid, k in customenemies.kit_mods().items():
        former = k.get("former") is True   # (one of Dana's mods the tools no longer ship, within FORMER: as the tools'
        if (not k["builtin"] or former) and k["uuid"] and k["uuid"] not in out and mid not in ids:   # own, by id)
            out[k["uuid"]] = dict({"id": mid, "title": k["title"], "features": []}, **({} if former else {"added": True}))
    return out


def _by_id(mods):
    return {v["id"]: u for u, v in mods.items()}


# ------------------------------------------------------------------ needs
def needs_refs(ids, mods=None, more=()):
    """Needs as ids (needs_hodmods: mod ids, or feature ids of a mod) -> needs_mods [{"uuid", "name"} (+ "features",
    + "whole")]. An id no mod here has nor offers as a feature is left out (returned in the second value).
    more: refs to add (the mods of the level's item-slot items: its map's {uuid, name}); one that isn't a mod that comes
    with the tools gets "added": true (a mod the player adds: this release's Mod Loader can't match it by id, so it is
    named in needs_mods only, never in needs_hodmods)."""
    mods = builtin_mods() if mods is None else mods
    by_id, out, unknown = _by_id(mods), {}, []
    for h in ids or []:
        if not isinstance(h, str):
            continue
        if h not in by_id:   # (a game mod folded into another: that mod, whole)
            h = folded_id(h)
        u = by_id.get(h)
        if u:
            e = out.setdefault(u, {"uuid": u, "name": mods[u]["title"]})
            e["whole"] = True
            continue
        u = next((k for k, v in mods.items() if h in v["features"]), None)
        if u:
            e = out.setdefault(u, {"uuid": u, "name": mods[u]["title"]})
            if h not in e.setdefault("features", []):
                e["features"].append(h)
        else:
            unknown.append(h)
    for r in more or []:
        u = identity.parse(r["uuid"]) if identity.is_uuid((r or {}).get("uuid")) else None
        if u and u not in out:
            out[u] = {"uuid": u, "name": str(r.get("name") or "")[:80], "whole": True}
            if u not in mods:
                out[u]["added"] = True
    res = []
    for e in out.values():   # ("whole" is said only beside "features": a ref without features is the whole mod)
        if "features" not in e:
            e.pop("whole", None)
        else:
            e["features"].sort()
        res.append(e)
    return sorted(res, key=lambda e: e["uuid"]), unknown


def clean_needs(v):
    """A needs_mods list from a file -> cleaned [{"uuid", "name", ["features", "whole", "added"]}] (at most 16; a bad entry is left
    out), or None when the file has none (a level or pack from before UUIDs)."""
    if not isinstance(v, list):
        return None
    out, seen = [], set()
    for e in v[:16]:
        if not isinstance(e, dict) or not identity.is_uuid(e.get("uuid")):
            continue
        u = identity.parse(e["uuid"])
        folded = u in FOLDED_UUIDS   # (a game mod folded into another: that mod, whole)
        if folded:
            u = FOLDED_UUIDS[u]
        if u in seen:
            if folded:   # (the mod named for some features only, and an old mod now part of it: the whole mod)
                for r in out:
                    if r["uuid"] == u and "features" in r:
                        r["whole"] = True
            continue
        seen.add(u)
        r = {"uuid": u, "name": FOLDED_NAME if folded else " ".join(str(e.get("name") or "").split())[:80]}
        if folded:
            out.append(r)
            continue
        fs = e.get("features")
        if isinstance(fs, list):
            r["features"] = sorted({f for f in fs[:8] if isinstance(f, str) and itemslots.ID_RE.match(f)})
            if e.get("whole") is True:
                r["whole"] = True
        if e.get("added") is True:
            r["added"] = True
        out.append(r)
    return out


def unknown_id(u):
    """The id a need whose mod this PC doesn't have is given for the Mod Loader, which matches ids: one no mod has,
    so its start says it is missing."""
    return "uuid-" + identity.compact(u)[:12]


def needs_ids(refs, mods=None):
    """needs_mods -> the ids this release's Mod Loader matches (needs_hodmods): each mod's id on this PC (a renamed one
    its new id), or only the features asked for; unknown_id() for a mod that comes with the tools elsewhere but not
    here (newer tools); nothing for a mod the player adds ("added": the loader matches only its own mods by id)."""
    mods = builtin_mods() if mods is None else mods
    out = []
    for e in refs or []:
        m = mods.get(e["uuid"])
        if m is None and e.get("added"):
            continue
        if m is None:
            ids = [unknown_id(e["uuid"])]
        elif "features" in e:
            ids = ([m["id"]] if e.get("whole") else []) + list(e["features"])
        else:
            ids = [m["id"]]
        out.extend(i for i in ids if i not in out)
    return out


def no_uuid_notes(project, mods=None):
    """The warnings for a saved level that still loads without UUIDs, through the legacy path (user 2026-12-06 "Warn
    for now"): the level without a uuid, custom enemies whose game mod enemy is named by "mod:<mod id>/<enemy>" only,
    game mods it needs named by id only (needs_hodmods; mods: as needs_refs). Read before prepare() and
    upgrade_needs() change it; a save in the editor writes the UUIDs."""
    from . import customenemies
    if not isinstance(project, dict):
        return []
    name = str(project.get("name") or "?")[:80]
    out = []
    if not identity.is_uuid(project.get("uuid")):
        out.append(identity.no_uuid_note('The level "%s"' % name))
    bases = [str(c.get("base")) for c in project.get("custom_enemies") or [] if isinstance(c, dict) and
             customenemies.is_mod_base(c.get("base")) and not (isinstance(c.get("mod"), dict) and
                                                               isinstance(c.get("enemy"), dict))]
    if bases:
        out.append(identity.no_uuid_note('The game mod enem%s %s in the level "%s"' % (
            "ies" if len(bases) > 1 else "y", ", ".join(sorted(set(bases))[:4]) + (", ..." if len(set(bases)) > 4 else ""),
            name), many=len(bases) > 1))
    hs = [h for h in project.get("needs_hodmods") or [] if isinstance(h, str)] \
        if isinstance(project.get("needs_hodmods"), list) else []
    if hs and identity.legacy_allowed():   # (only those a save turns into UUIDs: an id no mod here has stays in the
        _refs, unknown = needs_refs(hs, mods)   # file, and Play says that mod is missing)
        hs = [h for h in hs if h not in unknown]
    if hs:
        out.append(identity.no_uuid_note('The game mods the level "%s" needs (%s)' % (name, ", ".join(hs[:6])),
                                         many=True))
    return out


def upgrade_needs(project, mods=None):
    """A saved level's legacy needs_hodmods ids (a level imported from a package made before UUIDs, D5) -> needs_mods;
    the ids go. Returns whether it changed. Ids no mod here has stay (they say what it needed)."""
    hs = project.get("needs_hodmods")
    if not isinstance(hs, list):
        return False
    if not identity.legacy_allowed():
        project.pop("needs_hodmods", None)
        return True
    refs, unknown = needs_refs(hs, mods)
    have = clean_needs(project.get("needs_mods")) or []
    project["needs_mods"] = have + [r for r in refs if r["uuid"] not in {h["uuid"] for h in have}]
    if unknown:
        project["needs_hodmods"] = unknown
    else:
        project.pop("needs_hodmods", None)
    return True


# ------------------------------------------------------------------ mod enemies
def enemy_uuid(mod_uuid, name):
    """A mod enemy's uuid: v5(the mod's uuid, "enemy/<name>"), as the editor writes it (mods carry no enemy entries
    yet, so this is its stored value, not a legacy migration)."""
    return identity._v5(mod_uuid, ["enemy", name], "mod enemy")


def kit_enemy_uuid(mod_uuid, name, uuids=None):
    """The uuid of the enemy `name` of a mod: the one its manifest gives it (uuids: {name: uuid}, a format 2 mod's), else
    enemy_uuid's."""
    return (uuids or {}).get(name) or enemy_uuid(mod_uuid, name)


def moved_enemy(base, kits=None):
    """The base today of a mod enemy that a level names by its mod's id and its old module name only ("mod:cotm-enemies/DLL_PWorm"),
    or None. A mod moved to format 2 gives its enemy the UUID that came from the old name (hodlib/modernize_enemies.py).
    kits: customenemies.kit_mods()."""
    from . import customenemies
    p = customenemies.mod_base_parts(base)
    k = (customenemies.kit_mods() if kits is None else kits).get(p[0]) if p else None
    if not k or not k["uuid"] or p[1] in k["names"]:
        return None
    eu = enemy_uuid(k["uuid"], p[1])
    n = next((n for n, u in (k.get("uuids") or {}).items() if u == eu), None)
    return None if n is None else "%s%s/%s" % (customenemies.MOD_PREFIX, p[0], n)


def _enemy_names(mod_id):
    from . import customenemies
    names = set()
    d = os.path.join(customenemies.mod_store(), mod_id)
    try:
        names |= {n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))}
    except OSError:
        pass
    try:
        from .moduleclone import ENEMIES
        names |= set(ENEMIES)
    except Exception:  # noqa: BLE001
        pass
    k = customenemies.kit_mods().get(mod_id)
    if k and customenemies.own_names(k):   # (an added or format 2 mod's enemies are the ones its manifest names)
        names = set(k["names"])
    return sorted(names)


def complete(project):
    """scriptenemies.complete, for a level that is played or given away: the items of the enemies that come along from the
    library are in the level's item map too. (Their words are this PC's numbers: the level's own words come there first.)"""
    from . import scriptenemies
    done = scriptenemies.complete(project)
    if not isinstance(done, dict) or len(done.get("custom_enemies") or []) == len(project.get("custom_enemies") or []):
        return done
    numbers = numbers_now()
    if numbers is None:
        return done
    p = copy.deepcopy(project)
    remap_items(p, numbers)
    p = dict(scriptenemies.complete(p))
    m = item_map(p, numbers)
    p.pop("item_slots", None)
    if m:
        p["item_slots"] = m
    return p


def resolve_mod_enemies(project, mods=None, names=None, strict=True, only=None):
    """Each custom enemy from a game mod gets its base "mod:<mod id>/<enemy>" from its {mod, enemy} UUIDs on this PC
    (the mod's id and the enemy's name there now). names(mod id) -> the enemy names that mod may have (default: its
    kits here and the enemy modules). One without the UUIDs keeps its base while legacy names are read (the editor
    writes them at the next save), else it is refused. Returns [(local id, old base, new base)] changed; raises
    ValueError for one that can't be resolved (strict=False: it keeps its base, as on open; only: the local ids whose
    failure counts, the placed ones in a build: one only in the palette never reaches the game)."""
    mods = kit_mods() if mods is None else mods
    names = names or _enemy_names
    changed, errors = [], []
    for c in project.get("custom_enemies") or []:
        if not isinstance(c, dict):
            continue
        try:
            one = _resolve_one(c, mods, names)
        except ValueError as e:
            if only is None or c.get("id") in only:
                errors.append(str(e))
            continue
        if one:
            changed.append(one)
    if errors and strict:
        raise ValueError("; ".join(errors))
    return changed


def _resolve_one(c, mods, names):
    from . import customenemies
    mod, en = c.get("mod"), c.get("enemy")
    if not (isinstance(mod, dict) and isinstance(en, dict)):
        if customenemies.is_mod_base(c.get("base")) and not identity.legacy_allowed():
            raise ValueError("%s: its game mod enemy is named by mod id only (%s): it was made for an older version; "
                             "open and save the level in the editor" % (c.get("name") or c.get("id"), c["base"]))
        base = moved_enemy(c.get("base"))   # (its mod gives its enemies other names now)
        if base is None:
            return None
        one = (c.get("id"), c["base"], base)
        c["base"] = base
        return one
    try:
        mu, mname = identity.read_ref(mod, "its game mod")
        eu, ename = identity.read_ref(en, "its game mod enemy")
    except identity.IdentityError as e:
        raise ValueError("%s: %s" % (c.get("name") or c.get("id"), e)) from None
    m = mods.get(mu)
    if m is None:
        raise ValueError("%s comes from the game mod %s, which this PC's Mod Loader does not have: add its .hodmod in "
                         "Game mods and turn it on (or update the tools, if it comes with newer ones), or take that "
                         "enemy out" % (c.get("name") or c.get("id"), mname or identity.short(mu)))
    uuids = (customenemies.kit_mods().get(m["id"]) or {}).get("uuids")
    n = next((x for x in names(m["id"]) if kit_enemy_uuid(mu, x, uuids) == eu), None)
    if n is None:
        raise ValueError("%s: the game mod %s has no enemy %s on this PC (build that mod's enemies, or take it out)"
                         % (c.get("name") or c.get("id"), m["title"], ename or identity.short(eu)))
    base = "%s%s/%s" % (customenemies.MOD_PREFIX, m["id"], n)
    if c.get("base") == base:
        return None
    one = (c.get("id"), c.get("base"), base)
    c["base"] = base
    return one


# ------------------------------------------------------------------ items
def _placement_modes():
    from . import survivalarena
    return survivalarena.PLACEMENT_MODES


def _gimmick_slots(g):
    """The word positions of a placed gimmick's items (as items.gimmick_items reads them)."""
    from .items import ITEM_WORDS
    if not isinstance(g, dict) or not isinstance(g.get("params"), str):
        return []
    name = str(g.get("name") or "").lstrip("+")
    n = len(g["params"]) // 8
    try:
        w = [int(g["params"][k * 8:k * 8 + 8], 16) for k in range(n)]
    except ValueError:
        return []
    if name == "treasureBox":
        return list(range(4, n - 1, 2))
    if name == "setItem":
        return list(range(2, n, 3))
    if name in ITEM_WORDS and ITEM_WORDS[name] < n and w[ITEM_WORDS[name]]:
        return [ITEM_WORDS[name]]
    return []


def _words(project):
    """Every item word a level holds, as (get, set) pairs."""
    out = []
    for mode in _placement_modes():
        for g in (project.get(mode) or {}).get("gimmicks") or []:
            for k in _gimmick_slots(g):
                def get(g=g, k=k):
                    return int(g["params"][k * 8:k * 8 + 8], 16)

                def put(v, g=g, k=k):
                    g["params"] = g["params"][:k * 8] + "%08x" % v + g["params"][k * 8 + 8:]
                out.append((get, put))
    for c in project.get("custom_enemies") or []:
        for k in ("common", "rare", "soul"):
            if isinstance(c, dict) and isinstance(c.get(k), int) and not isinstance(c.get(k), bool) and c[k]:
                out.append((lambda c=c, k=k: c[k], lambda v, c=c, k=k: c.__setitem__(k, v)))
    for p in project.get("chest_pools") or []:
        items = p.get("items") if isinstance(p, dict) else None
        for i, v in enumerate(items if isinstance(items, list) else []):
            if isinstance(v, int) and not isinstance(v, bool):
                out.append((lambda items=items, i=i: items[i], lambda v, items=items, i=i: items.__setitem__(i, v)))
    return out


def _word(kind, index):
    return itemslots.value(kind, index, "ref")


def clean_map(v):
    """An item map from a file -> {uuid: {"kind", "index", "name", ["mod"]}} (bad entries left out)."""
    out = {}
    for u, e in (v.items() if isinstance(v, dict) else []):
        if not (identity.is_uuid(u) and isinstance(e, dict) and e.get("kind") in itemslots.KINDS):
            continue
        i = e.get("index")   # (past the stock range: an OpenHoD extension index, up to the chest form's 0xFFFF)
        if not (isinstance(i, int) and not isinstance(i, bool) and
                0 <= i < min(itemslots.index_cap(e["kind"], True), 0x10000)):
            continue
        r = {"kind": e["kind"], "index": i, "name": " ".join(str(e.get("name") or "").split())[:60]}
        if isinstance(e.get("mod"), dict) and identity.is_uuid(e["mod"].get("uuid")):
            r["mod"] = {"uuid": identity.parse(e["mod"]["uuid"]), "name": " ".join(str(e["mod"].get("name") or "").split())[:80]}
        out[identity.parse(u)] = r
        if len(out) >= 0x10000:   # (more than a level has words for: a file from outside)
            break
    return out


def _free_index(kind, taken):
    """The highest index of a kind whose word isn't in taken (far from the numbers items get), or None."""
    top = min(itemslots.index_cap(kind, True), 0x10000)
    return next((i for i in range(top - 1, -1, -1) if _word(kind, i) not in taken), None)


def remap_items(project, numbers):
    """Rewrite the words of the level's mapped items whose number moved on this PC (old type << 16 | index -> new),
    all at once (two items that swapped numbers swap back right), then the map. Items the registry here doesn't
    number keep their words, but for one whose word is another item's number here: that one moves to a word nobody
    has (_free_index), or the two would be one item from the next save on. -> [(name, old word, new word)]."""
    m = clean_map(project.get("item_slots"))
    at = (numbers or {}).get("at") or {}
    move, moved = {}, []
    for u, e in m.items():
        now = at.get(u)
        if not now:
            continue
        old, new = _word(e["kind"], e["index"]), _word(now[0], now[1])
        if old != new:
            move[old] = new
            shown = (((numbers or {}).get("items") or {}).get(u) or {}).get("name") or e["name"] or identity.short(u)
            moved.append((shown, old, new))
            e["kind"], e["index"] = now
    here = {_word(kind, index) for kind, index in at.values()}
    lost = [e for u, e in m.items() if not at.get(u) and _word(e["kind"], e["index"]) in here]
    if lost:
        taken = here | {_word(e["kind"], e["index"]) for e in m.values()} | {get() for get, _put in _words(project)}
        for e in lost:
            old = _word(e["kind"], e["index"])
            index = _free_index(e["kind"], taken)
            if index is not None:
                move[old] = _word(e["kind"], index)
                e["index"] = index
                taken.add(move[old])
    if move:
        for get, put in _words(project):
            v = get()
            if v in move:
                put(move[v])
    if m or "item_slots" in project:
        project["item_slots"] = m
        if not m:
            del project["item_slots"]
    return moved


def item_map(project, numbers):
    """The level's item map made again from its words: an item the map already has at a word keeps it (the map and
    the words are numbered alike); a word no entry has is the item-slot item this PC numbers so, if any. Only the
    items the level still gives stay."""
    old = clean_map(project.get("item_slots"))
    by_word = {_word(e["kind"], e["index"]): u for u, e in old.items()}
    info = (numbers or {}).get("items") or {}
    now = {}
    for u, (kind, index) in ((numbers or {}).get("at") or {}).items():
        now.setdefault(_word(kind, index), u)
    out = {}
    for get, _put in _words(project):
        w = get()
        u = by_word.get(w) or now.get(w)
        if not u or u in out:
            continue
        if u in old:
            out[u] = old[u]
            continue
        it = info.get(u) or {}
        kind, index = numbers["at"][u]
        e = {"kind": kind, "index": index, "name": str(it.get("name") or "")[:60]}
        if identity.is_uuid(it.get("mod_uuid")):
            e["mod"] = {"uuid": it["mod_uuid"], "name": str(it.get("mod_title") or it.get("mod_id") or "")[:80]}
        out[u] = e
    for u, e in out.items():   # (names and mods as this PC has them now)
        it = info.get(u)
        if it:
            e["name"] = str(it.get("name") or e["name"])[:60]
            if identity.is_uuid(it.get("mod_uuid")):
                e["mod"] = {"uuid": it["mod_uuid"], "name": str(it.get("mod_title") or it.get("mod_id") or "")[:80]}
    return out


def item_mods(item_map_):
    """[{"uuid", "name"}] of the mods whose items a level's map holds (one per mod; needs_refs(more=) marks those the
    player adds)."""
    out = {}
    for e in item_map_.values():
        if e.get("mod"):
            out.setdefault(e["mod"]["uuid"], dict(e["mod"]))
    return sorted(out.values(), key=lambda r: r["uuid"])


def numbers_now():
    """This PC's numbers (NUMBERS()), or None when there is no source or it fails (the words are then kept)."""
    if NUMBERS is None:
        return None
    try:
        return NUMBERS()
    except Exception as e:  # noqa: BLE001  (the Mod Loader's data can't be read: nothing is rewritten)
        import sys
        sys.stderr.write("item numbers: %s\n" % e)
        return None


def prepare(project, numbers=None, mods=None, names=None, strict=True):
    """What open, Play, Install and Export do to a level before using it: mod enemies' bases from their UUIDs, the
    words of items whose number moved rewritten, the item map made again. Works on a deep copy -> (project, notes):
    notes say what moved. Raises ValueError for a mod enemy that can't be resolved (strict=False: open, which keeps it)."""
    from . import customenemies, scriptenemies
    p = copy.deepcopy(project)
    notes = []
    resolve_mod_enemies(p, mods, names, strict, only=set(customenemies.placed_ids(scriptenemies.complete(p))) if strict else None)   # (whom a placed one lets go counts too)
    if numbers is None:
        numbers = numbers_now()
    if numbers is not None:
        for name, old, new in remap_items(p, numbers):
            notes.append("%s has another number on this PC (%#x, was %#x): the level now gives it there" % (name, new, old))
        m = item_map(p, numbers)
        if m:
            p["item_slots"] = m
        else:
            p.pop("item_slots", None)
    return p, notes


_GAME_TEXT = {}


def _game_string(ref):
    """The game's own base string a {"game": [group, index]} text entry names (ITEM_SLOTS_SPEC.md: text-add's), or None."""
    g = ref.get("game") if isinstance(ref, dict) else None
    if not (isinstance(g, list) and len(g) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in g)):
        return None
    from . import items, library
    path = os.path.join(library.GAME_DATA, "data", "text", "textres_en.txrc")
    if path not in _GAME_TEXT:
        _GAME_TEXT[path] = items._text(path)
    t = _GAME_TEXT[path]
    if t and 0 <= g[0] < len(t) and 0 <= g[1] < len(t[g[0]]) and t[g[0]][g[1]] not in ("", "NO_DATA"):
        return t[g[0]][g[1]]
    return None


def _item_name(it):
    """An item_slots entry's display name: its English text (a string, or the game's own string by {"game": [group,
    index]}), else its id."""
    tx = it.get("text") or {}
    name = tx.get("en") if isinstance(tx, dict) else None
    if isinstance(name, list):
        name = name[0] if name else None
    if isinstance(name, dict):
        name = _game_string(name)
    return name if isinstance(name, str) and name else it.get("id")


def slot_numbers(patches, saved, registry_path, catalog=None, migrate=None, given=None, places=None):
    """This PC's numbers (see the module doc): the ones the Mod Loader's registry already holds (its starts wrote them;
    the seeds too) for format 1 items, and for format 2 items the ones the last start gave them (given: {item uuid:
    (kind, index, ...)}, the installed shared package's, mod2check.installed_numbers: a start runs only with the
    package of the mods that are on, so these are its numbers). Never a guess at a new item's number, which only the
    loader's start can give (its checks may leave a mod out and number the rest otherwise). A mod's item added since
    the last start has none until the next start, so it isn't offered yet. A format 2 item keeps no registry number:
    an item of a mod that moved from format 1 to 2 (the boots of Enhanced Level Editor Features) is at the number its
    format 2 start gave it, and the levels that place it at its old one are rewritten to that. patches: every readable
    mod (hodmod.Patch, as the loader lists its files); saved: the loader's state ({mod id: {"enabled"}}); registry_path:
    its item_slots.json; catalog: identity.Catalog (unused, kept for callers); migrate: how a v1 registry key migrates
    (hodmods.Mods.v1_item_uuid); places: {item uuid: (kind, index)} for items that are part of the game (builtinmods.PLACES),
    which a level may give before any start has numbered them."""
    seen, ids, info, mod2 = set(), set(), {}, set()
    for p in patches:   # (the first listed of one id or one uuid wins, as in the scan)
        if p.uuid in seen or p.id in ids:
            continue
        seen.add(p.uuid)
        ids.add(p.id)
        on = bool((saved.get(p.id) or {}).get("enabled"))
        head = {"mod_uuid": p.uuid, "mod_id": p.id, "mod_title": str(p.m.get("title") or p.id)[:80], "on": on}
        for it in p.m.get("item_slots") or []:
            name = _item_name(it)
            info[it["uuid"]] = dict(head, kind=it["kind"], name=" ".join(str(name or "").split())[:60], id_name=it.get("id"))
        for it in (p.m["mod2"].items if p.m.get("mod2") else ()):   # (format 2: hodmod2.Item)
            u = identity.parse(it.uuid)
            name = it.name.get("en") if it.name is not None else None
            info[u] = dict(head, kind=it.kind, name=" ".join(str(name or "").split())[:60], id_name=it.id)
            mod2.add(u)
    slots = itemslots.assign(itemslots.load_registry(registry_path, migrate), [], {})   # (the registry and its seeds)
    at = {}
    for kind, entries in slots.registry.items():
        if kind in itemslots.KINDS:
            for u, idx in entries.items():
                at[u] = (kind, idx)
    for u in mod2:   # (the last start's number, never the registry's)
        g = (given or {}).get(u)
        if g and g[0] == info[u]["kind"] and isinstance(g[1], int) and not isinstance(g[1], bool):
            at[u] = (g[0], g[1])
        else:
            at.pop(u, None)
    used = set(at.values())
    for u, (kind, i) in (places or {}).items():
        if u in mod2 and u not in at:
            while (kind, i) in used:   # (another item is there: the next one below)
                i -= 1
            used.add((kind, i))
            at[u] = (kind, i)
    for u, it in info.items():
        if u in at and at[u][0] == it["kind"]:
            it["index"] = at[u][1]
        else:
            it["on"] = False
            at.pop(u, None)
    return {"at": at, "items": info}


def picker_items(numbers, have=()):
    """Catalog entries (as items.catalog()'s, plus "mod", "mod_title", "mod_uuid", "uuid", "slot": True) of the item-slot
    items of the mods that are on and numbered in the registry, for the editor's pickers. Ids in `have` keep theirs."""
    from .items import TYPES
    taken = {it["id"] for it in have if isinstance(it, dict)}
    out = []
    for u, it in sorted(((numbers or {}).get("items") or {}).items(), key=lambda x: (x[1]["mod_title"], x[1]["name"])):
        if not it.get("on") or u not in numbers["at"]:
            continue
        kind, index = numbers["at"][u]
        k = itemslots.KINDS[kind]
        iid = k.type << 16 | index
        if iid in taken:
            continue
        taken.add(iid)
        out.append({"type": k.type, "index": index, "id": iid, "kind": TYPES.get(k.type, (kind,))[0],
                    "name": it["name"] or it.get("id_name") or identity.short(u), "package": 0, "mod": it.get("mod_id") or "",
                    "mod_title": it["mod_title"], "mod_uuid": it["mod_uuid"], "uuid": u, "slot": True})
    return out
