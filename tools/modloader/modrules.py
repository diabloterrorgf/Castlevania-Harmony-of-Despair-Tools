"""Which of the game mods that are on must be the same on every PC of an online room (hodlib/modmatch.py says it for one mod),
for the Mod Loader: what a start writes for OpenHoD (kinds\\mod_match.txt), what the page shows, and setting this PC's mods as a
host's file says. An installed pack that adds items, weapons or characters of its own counts too: they are in every stage. A level
that brings items doesn't: it counts for the stage that is played, whose fingerprint (stagefp.py) has its item tables too."""
import hashlib
import io
import json
import os
import re
import uuid

from hodlib import gamepaths, identity, modmatch, stagefp, ziputil

TABLE_RE = re.compile(r"^data/(?:item|player)/(?:([a-z0-9]+)_dlc(\d\d)|[^/]+)\.dat$")   # (item, weapon and character tables; a character's
#                                                                                 own .def is free)
PACK_NAMES = uuid.UUID("5b9e6a0c-7a2f-4a86-9a5e-0d9b0f7c2a11")   # (a pack with no UUID of its own is known by its tables)
_KEPT = {}   # ({(path, size, time): (manifest, files)}; and rules by what they were made from)
_KEPT_MOST = 64


def _read(path):
    """A .hodmod as it is: (hodmod.json, {path under files/: bytes})."""
    st = os.stat(path)
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _KEPT:
        with open(path, "rb") as f:
            z = ziputil.SafeZip(io.BytesIO(f.read()))
        names = [n for n in z.namelist() if n.startswith("files/") and not n.endswith("/")]
        m = json.loads(z.read("hodmod.json").decode("utf-8"))
        for k in [k for k in _KEPT if k[0] == path]:
            del _KEPT[k]
        while len(_KEPT) >= _KEPT_MOST:
            del _KEPT[next(iter(_KEPT))]
        _KEPT[key] = (m, {n: z.read(n) for n in names}, {})
    return key, _KEPT[key]


def _game_file(game_data, target):
    """The path of a file of the game's data, whatever capitals the disk has it in (P_FRANK.OPD: other systems than Windows tell
    them apart), or None."""
    at = game_data
    for part in target.split("/"):
        here = os.path.join(at, part)
        if not os.path.exists(here):
            try:
                same = [n for n in os.listdir(at) if n.lower() == part.lower()]
            except OSError:
                return None
            if not same:
                return None
            here = os.path.join(at, same[0])
        at = here
    return at


def _same_play(game_data):
    """same_play for modmatch.rules: a sprite file with the hit boxes, pivots and timing of the game's own."""
    def same(target, data):
        if not game_data or target.lower().startswith("dlc:"):
            return False
        try:
            from hodlib import looks
            with open(_game_file(game_data, target), "rb") as f:
                looks._same_play(f.read(), data)
            return True
        except Exception:  # noqa: BLE001  (no such file, damaged, or it plays otherwise)
            return False
    return same


def _has_file(game_data):
    """has_file for modmatch.rules: whether the game's data has a file of this name; a DLC target's counts too, because the game can
    read a package's copy instead of its own. Without the game's data every file counts as there."""
    def has(target):
        return not game_data or not os.path.isdir(os.path.join(game_data, "data", "opd")) or \
            _game_file(game_data, re.sub(r"^dlc:\d+/", "", target.lower())) is not None
    return has


def _tools_own(m):
    """Whether it is the tools' own file: not an update of it that somebody added."""
    return bool(m.get("builtin")) and not (m.get("update") or {}).get("used")


def _not_made(m):
    """The mod's own-copy files that this PC hasn't got (a ROM ...), by name: what is made from them is left out here."""
    return [str(s.get("label") or s.get("id")) for s in (m.get("resources") or {}).get("sources") or [] if s.get("state") != "ready"]


def rules(mods, game_data=None, together=None):
    """{mod id: modmatch.rules' answer} for the mods of HODMODS.list; "named" looks at the ones that are on (together: a test
    for those that would be). A mod that can't be
    read must match by its file."""
    named = set()
    for m in mods:
        if (together(m) if together else m.get("enabled")) and m.get("file") and not m.get("broken"):
            try:
                named |= modmatch.names_items(_read(m["file"])[1][0])
            except Exception:  # noqa: BLE001  (said below)
                pass
    out = {}
    for m in mods:
        if m.get("broken") or not m.get("file"):
            continue
        if m.get("built_in"):   # (part of OpenHoD, the same on every PC of a room: the levels that use it are compared)
            out[m["id"]] = {"must": False, "why": [], "fp": None, "characters": False}
            continue
        try:
            _key, (man, files, kept) = _read(m["file"])
            states = {"res.%s" % s["id"]: "ready" if s.get("state") == "ready" else "absent"
                      for s in (m.get("resources") or {}).get("sources") or []}
            if (((m.get("check") or {}).get("plan")) or {}).get("survival_chapters"):   # (the block does nothing in this game)
                man = {k: v for k, v in man.items() if k != "survival_arena"}
            ask = json.dumps([m.get("chosen"), _tools_own(m), sorted(states.items()), sorted(named), game_data, "survival_arena" in man], sort_keys=True,
                             default=str)
            if ask not in kept:
                if len(kept) > 8:
                    kept.clear()
                kept[ask] = modmatch.rules(man, files, m.get("chosen"), _tools_own(m), _same_play(game_data), states, named,
                                          _has_file(game_data))
            out[m["id"]] = kept[ask]
        except Exception as e:  # noqa: BLE001
            out[m["id"]] = {"must": True, "why": ["it could not be read (%s)" % e], "characters": False,
                            "fp": hashlib.sha256(str(m.get("uuid")).encode()).hexdigest()[:16]}
    return out


def pack_rows(packages, level_uuid):
    """The installed packs that add items, weapons or characters to every stage, or change the game's own: rows as mod_rows'."""
    out, packages = [], list(packages)
    compared = stagefp.from_packages(packages)   # ({UUID of a level: its stage fingerprint})
    for p in packages:
        if p.get("kind") not in ("mod", "editor", "music"):
            continue
        h, n = hashlib.sha256(), 0
        level = p["kind"] == "mod" and bool(p.get("stages")) and str(level_uuid(p)) in compared
        for sub in ("item", "player"):
            root = os.path.join(p["folder"], "data", sub)
            for f in sorted(os.listdir(root), key=str.lower) if os.path.isdir(root) else []:
                rel = "data/%s/%s" % (sub, f.lower())
                g = TABLE_RE.match(rel)
                if not g or not os.path.isfile(os.path.join(root, f)):
                    continue
                with open(os.path.join(root, f), "rb") as fh:
                    data = fh.read()
                if g.group(1) and int(g.group(2)) not in (p.get("package"), *gamepaths.OFFICIAL_NAMES):   # (left from another install: never read)
                    continue
                # its own table (an official DLC's number: it stands in for that one's) that only adds items: a level's, or a mod
                # character's own weapons
                if g.group(1) and int(g.group(2)) == p.get("package") and modmatch.adds_only(g.group(1), data) and (
                        level or not modmatch.rows_for_all(g.group(1), data)):
                    continue
                h.update(("%s %d\n" % (re.sub(r"dlc\d\d", "dlc00", rel), len(data))).encode("utf-8") + data)
                n += 1
        if n:
            fp = h.hexdigest()[:16]
            out.append({"id": None, "uuid": str(level_uuid(p) or uuid.uuid5(PACK_NAMES, fp)), "fp": fp, "title": p.get("title") or p["name"],
                        "version": 0, "options": {}, "why": [modmatch.ITEMS]})
    return out


def mod_rows(act, game_data=None):
    """The mods of `act` (what goes into a start) that must match: [{"id", "uuid", "fp", "title", "version", "options", "why"}]."""
    r = rules(act, game_data)
    return [{"id": m["id"], "uuid": str(m["uuid"]), "fp": r[m["id"]]["fp"], "title": m["title"], "version": m.get("version") or 0,
             "options": m.get("chosen") or {}, "why": r[m["id"]]["why"]} for m in act if r.get(m["id"], {}).get("must")]


def plan(host_text, mods, game_data=None, packs=()):
    """How this PC's mods can be set as the host's file says -> {"changes": {mod id: {"enabled", "options"}}, "on", "off", "set":
    [titles], "cant": [{"title", "why"}]}. mods: HODMODS.list; packs: pack_rows of what is installed here. Only what must match is touched. ValueError: not such a file."""
    host = modmatch.read_text(host_text)
    if host is None:
        raise ValueError("the host's list of mods could not be read")
    own = {str(m.get("uuid")).lower() for m in mods if m.get("built_in")}   # (what is part of the game: a host's older tools may name it)
    host, mods = {u: h for u, h in host.items() if u not in own}, [m for m in mods if not m.get("built_in")]
    by, r = {str(m.get("uuid")).lower(): m for m in mods if m.get("uuid") and not m.get("broken")}, rules(mods, game_data)
    def as_host(m):   # (what will be on: the host's, and the free ones that are)
        return str(m.get("uuid")).lower() in host or bool(m.get("enabled") and not r.get(m.get("id"), {}).get("must"))
    lacks = any(u not in by for u in host)
    r2 = rules(mods, game_data, as_host)
    out = {"changes": {}, "on": [], "off": [], "set": [], "cant": []}
    here = {p["uuid"].lower(): p for p in packs}
    for u, h in sorted(host.items(), key=lambda kv: kv[1]["title"]):
        m = by.get(u)
        if m is None and u in here:
            if here[u]["fp"] != h["fp"]:
                out["cant"].append({"title": h["title"] or u, "why": "you have another version of this level or pack: ask the host for theirs"})
            continue
        if m is None:
            out["cant"].append({"title": h["title"] or u, "why": "you don't have it: ask the host for its file (version %d)" % h["version"]
                                if h["version"] else "it is a level or pack you don't have: ask the host for it"})
            continue
        if m.get("enabled") and r2[m["id"]]["fp"] == h["fp"]:
            continue
        if m.get("status") not in ("compatible", "potential"):
            out["cant"].append({"title": m["title"], "why": m.get("reason") or "it can't be on in your game"})
            continue
        opts = dict(m.get("chosen") or {})
        want = {k: v for k, v in h["options"].items() if k in opts}
        would = rules([dict(m, enabled=True, chosen=dict(opts, **want))] + [x for x in mods if x is not m], game_data, as_host)[m["id"]]
        if would["fp"] != h["fp"] and int(m.get("version") or 0) != h["version"]:
            out["cant"].append({"title": m["title"], "why": "the host has version %d, you have version %s" % (h["version"], m.get("version"))})
            continue
        if would["fp"] != h["fp"] and lacks:   # (a mod that isn't here can be what makes the difference)
            out["cant"].append({"title": m["title"], "why": "it isn't the same as the host's yet: get the missing ones first, then try again"})
            continue
        if would["fp"] != h["fp"] and _not_made(m):
            out["cant"].append({"title": m["title"], "why": "it isn't the same as the host's: this PC lacks %s, which parts of it are made "
                                "from. Add it on the mod's page if the host has it" % ", ".join(_not_made(m))})
            continue
        if would["fp"] != h["fp"]:
            out["cant"].append({"title": m["title"], "why": "your copy is not the host's, although it has the same version: ask the host "
                                                            "for the file"})
            continue
        out["changes"][m["id"]] = {"enabled": True, "options": dict(opts, **want)}
        out["set" if m.get("enabled") else "on"].append(m["title"])
    for m in mods:
        if m.get("enabled") and (r2.get(m.get("id")) or {}).get("must") and str(m.get("uuid")).lower() not in host:
            out["changes"][m["id"]] = {"enabled": False, "options": dict(m.get("chosen") or {})}
            out["off"].append(m["title"])
    for u, p in sorted(here.items(), key=lambda kv: kv[1]["title"]):
        if u not in host and u not in by:
            out["cant"].append({"title": p["title"], "why": "the host doesn't have this level or pack, and its items are for every character: "
                                "remove it to play with this host"})
    return out
