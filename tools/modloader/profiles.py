"""Mod profiles: named, saved sets of the game mods (.hodmod) that are on, with their order and options, switched in
one click. Kept in the loader's own data folder (loader_data/profiles.json, next to hodmods.json), never elsewhere.

A profile names each mod by its UUID (what it is) and its id (the loader's key), with its title and version for the
page, and the options chosen for it. Switching to a profile turns its mods on in its order, with its options, and every
other game mod off (hodmods.Mods.apply, as Install does): a mod the profile names that isn't in the loader now is
"missing" and shown as such (the profile keeps it, so it is on again once the mod is added back); one that can't be on
in this game (its status says why) stays off and is said. Chapters are not part of a profile: Export list / Import list
(.hodlist) carry them.

A profile is exported as a .hodprofile file (JSON, FORMAT below) and imported from one under a free name.
"""
import datetime
import json
import os
import re

FORMAT, FORMAT_VERSION = "hodprofile", 1
EXT = ".hodprofile"
FILE = "profiles.json"
MAX_NAME = 60
MAX_PROFILES = 200
MAX_FILE = 1 << 20
NAME_RE = re.compile(r"^[^\x00-\x1f<>:\"/\\|?*]+\Z")


class ProfileError(ValueError):
    pass


def _now():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def clean_name(name):
    n = " ".join(str(name or "").split())
    if not n or len(n) > MAX_NAME or not NAME_RE.match(n):
        raise ProfileError("a profile's name: 1-%d characters, none of < > : \" / \\ | ? *" % MAX_NAME)
    return n


def _entry(e):
    """One profile's mod entry as stored, checked: {"id", "uuid", "title", "version", "options"}, or None."""
    if not isinstance(e, dict) or not isinstance(e.get("id"), str) or not e["id"]:
        return None
    opts = e.get("options") if isinstance(e.get("options"), dict) else {}
    return {"id": e["id"][:80], "uuid": str(e.get("uuid") or "")[:64], "title": str(e.get("title") or e["id"])[:200],
            "version": e.get("version") if isinstance(e.get("version"), int) and not isinstance(e.get("version"), bool)
            else None,
            "options": {str(k)[:80]: v for k, v in opts.items() if isinstance(v, (str, int, float, bool))}}


def _profile(p):
    if not isinstance(p, dict):
        return None
    try:
        name = clean_name(p.get("name"))
    except ProfileError:
        return None
    mods, seen = [], set()
    for e in p.get("mods") if isinstance(p.get("mods"), list) else []:
        e = _entry(e)
        if e and e["id"] not in seen:
            seen.add(e["id"])
            mods.append(e)
    return {"name": name, "made": str(p.get("made") or ""), "changed": str(p.get("changed") or ""), "mods": mods}


class Profiles:
    """The profiles file through the loader's own load/store (modloader._load / _store: its data folder)."""

    def __init__(self, load, store):
        self._load, self._store = load, store

    def read(self):
        d = self._load(FILE, {})
        out, names = [], set()
        for p in d.get("profiles") if isinstance(d.get("profiles"), list) else []:
            p = _profile(p)
            if p and p["name"].lower() not in names:
                names.add(p["name"].lower())
                out.append(p)
        cur = d.get("current") if isinstance(d.get("current"), str) else None
        return {"profiles": out, "current": cur if cur and cur.lower() in names else None}

    def without(self, gone):
        """The same store, read without the entries gone(entry) names (mods that are part of the chosen game). Only to
        read: the file keeps them for another game."""
        store = self

        class Seen(Profiles):
            def read(self):
                d = store.read()
                return dict(d, profiles=[dict(p, mods=[e for e in p["mods"] if not gone(e)]) for p in d["profiles"]])

            def write(self, d):
                raise ProfileError("read only")
        return Seen(self._load, self._store)

    def write(self, d):
        self._store(FILE, {"format": FORMAT, "format_version": FORMAT_VERSION, "profiles": d["profiles"],
                           "current": d.get("current")})

    @staticmethod
    def find(d, name):
        n = str(name or "").strip().lower()
        return next((p for p in d["profiles"] if p["name"].lower() == n), None)

    @staticmethod
    def free_name(d, name):
        base = clean_name(" ".join(str(name or "").split())[:MAX_NAME])
        n, k = base, 2
        while Profiles.find(d, n):
            suffix = " (%d)" % k
            n, k = base[:MAX_NAME - len(suffix)] + suffix, k + 1
        return n

    # ------------------------------------------------------------ changes to the file only (Start is not touched)
    def save(self, name, mods, replace=False):
        """A profile of the mods that are on now (mods: hodmods.Mods.scan's list) under name; replace: overwrite one of
        that name. -> the profile."""
        d = self.read()
        name = clean_name(name)
        old = self.find(d, name)
        if old and not replace:
            raise ProfileError("there is a profile named %s already" % old["name"])
        if not old and len(d["profiles"]) >= MAX_PROFILES:
            raise ProfileError("at most %d profiles" % MAX_PROFILES)
        p = {"name": old["name"] if old else name, "made": old["made"] if old else _now(), "changed": _now(),
             "mods": snapshot(mods)}
        if old:
            d["profiles"][d["profiles"].index(old)] = p
        else:
            d["profiles"].append(p)
        d["current"] = p["name"]
        self.write(d)
        return p

    def rename(self, name, new):
        d = self.read()
        p = self.find(d, name)
        if not p:
            raise ProfileError("no profile named %s" % name)
        new = clean_name(new)
        other = self.find(d, new)
        if other and other is not p:
            raise ProfileError("there is a profile named %s already" % other["name"])
        was, p["name"], p["changed"] = p["name"], new, _now()
        if d["current"] and d["current"].lower() == was.lower():
            d["current"] = new
        self.write(d)
        return p

    def duplicate(self, name, new=None):
        d = self.read()
        p = self.find(d, name)
        if not p:
            raise ProfileError("no profile named %s" % name)
        if len(d["profiles"]) >= MAX_PROFILES:
            raise ProfileError("at most %d profiles" % MAX_PROFILES)
        q = dict(json.loads(json.dumps(p)), name=self.free_name(d, new or p["name"] + " copy"), made=_now(),
                 changed=_now())
        d["profiles"].append(q)
        self.write(d)
        return q

    def delete(self, name):
        d = self.read()
        p = self.find(d, name)
        if not p:
            raise ProfileError("no profile named %s" % name)
        d["profiles"].remove(p)
        if d["current"] and d["current"].lower() == p["name"].lower():
            d["current"] = None
        self.write(d)
        return p["name"]

    def set_current(self, name):
        d = self.read()
        p = self.find(d, name)
        d["current"] = p["name"] if p else None
        self.write(d)

    def export(self, name, path):
        d = self.read()
        p = self.find(d, name)
        if not p:
            raise ProfileError("no profile named %s" % name)
        path = str(path or "")
        if not path:
            raise ProfileError("choose where to save it")
        if not path.lower().endswith(EXT):
            path += EXT
        doc = {"format": FORMAT, "format_version": FORMAT_VERSION, "name": p["name"], "made": p["made"],
               "mods": p["mods"]}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
        return {"path": path, "name": p["name"], "mods": len(p["mods"])}

    def import_file(self, path):
        """A .hodprofile -> the profile added under a free name (an existing one is never overwritten)."""
        try:
            if os.path.getsize(path) > MAX_FILE:
                raise ProfileError("that file is too large for a profile")
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError) as e:
            raise ProfileError("that file can't be read as a profile (%s)" % e) from None
        if not isinstance(doc, dict) or doc.get("format") != FORMAT:
            raise ProfileError("that file is not a mod profile (%s)" % EXT)
        if not isinstance(doc.get("format_version"), int) or doc["format_version"] > FORMAT_VERSION:
            raise ProfileError("that profile was made by a newer Mod Loader: update the tools")
        p = _profile(dict(doc, name=doc.get("name") or os.path.splitext(os.path.basename(path))[0]))
        if not p:
            raise ProfileError("that profile has no usable name")
        d = self.read()
        if len(d["profiles"]) >= MAX_PROFILES:
            raise ProfileError("at most %d profiles" % MAX_PROFILES)
        p["name"] = self.free_name(d, p["name"])
        p["made"], p["changed"] = p["made"] or _now(), _now()
        d["profiles"].append(p)
        self.write(d)
        return p


# ---------------------------------------------------------------- against the loader's mods
def snapshot(mods):
    """The game mods that are on now, in load order -> profile entries."""
    return [{"id": m["id"], "uuid": str(m.get("uuid") or ""), "title": m.get("title") or m["id"],
             "version": m.get("version") if isinstance(m.get("version"), int) else None,
             "options": dict(m.get("chosen") or {})}
            for m in mods if m.get("enabled") and not m.get("broken")]


def match(entry, mods):
    """The loader's mod a profile entry names: by UUID first, then by id (a mod of that id with another UUID is another
    mod). -> the mod, or None."""
    live = [m for m in mods if not m.get("broken")]
    if entry.get("uuid"):
        m = next((m for m in live if str(m.get("uuid") or "").lower() == entry["uuid"].lower()), None)
        if m:
            return m
    return next((m for m in live if m["id"] == entry["id"] and not (entry.get("uuid") and m.get("uuid"))), None)


CANT = ("incompatible", "needs-files", "needs-clone-building")   # (hodmods.Mods.apply refuses to turn these on;
# needs-clone-building: playerhost.STATUS)


def resolve(profile, mods):
    """Each entry of a profile against the loader's mods -> [{entry..., "state": "here" | "missing" | "cant",
    "now": the mod's id, "why", "version_now"}]."""
    out = []
    for e in profile["mods"]:
        m = match(e, mods)
        r = dict(e, now=m["id"] if m else None, version_now=m.get("version") if m else None)
        if m is None:
            r.update(state="missing", why="not in the Mod Loader: add the mod (.hodmod) again and switch to the profile")
        elif m.get("status") in CANT:
            r.update(state="cant", why=m.get("reason") or m.get("status"))
        else:
            r.update(state="here", why="")
        out.append(r)
    return out


def plan(profile, mods):
    """What switching to profile changes -> (changes {id: {"enabled"?, "options"?}}, order [ids], resolved): its mods on
    in its order with its options, every other game mod off; missing ones left out, ones that can't be turned on left
    off (one of them that is on already stays on: Start says why it can't run). Only what differs is in changes, as the
    page's Install sends it (hodmods.Mods.apply checks only the mods it turns on)."""
    res = resolve(profile, mods)
    live = [m for m in mods if not m.get("broken")]
    by_id = {m["id"]: m for m in live}
    on = [r for r in res if r["state"] == "here" or (r["state"] == "cant" and by_id[r["now"]].get("enabled"))]
    want = {r["now"]: r for r in on}
    changes = {}
    for m in live:
        r, ch = want.get(m["id"]), {}
        if bool(r) != bool(m.get("enabled")):
            ch["enabled"] = bool(r)
        if r and r.get("options"):
            chosen = m.get("chosen") or {}
            if any(chosen.get(k) != v for k, v in r["options"].items()):
                ch["options"] = dict(chosen, **r["options"])
        if ch:
            changes[m["id"]] = ch
    order = [r["now"] for r in on] + [m["id"] for m in live if m["id"] not in want]
    return changes, order, res


def same(profile, mods):
    """Whether the game mods as they are now are the profile's (the same on, in its order, with its options), counting
    only the mods that are here."""
    res = resolve(profile, mods)
    want = [(r["now"], r.get("options") or {}) for r in res if r["state"] == "here"]
    now = [(m["id"], m) for m in mods if m.get("enabled") and not m.get("broken")]
    if [i for i, _ in want] != [i for i, _ in now]:
        return False
    for (i, opts), (_j, m) in zip(want, now):
        chosen = m.get("chosen") or {}
        if any(chosen.get(k) != v for k, v in opts.items() if k in chosen):
            return False
    return True


def summary(store, mods):
    """For the page: every profile with its entries' states, and which one the game mods match now."""
    d = store.read()
    out = []
    for p in d["profiles"]:
        res = resolve(p, mods)
        out.append({"name": p["name"], "made": p["made"], "changed": p["changed"], "mods": res,
                    "missing": sum(1 for r in res if r["state"] == "missing"),
                    "cant": sum(1 for r in res if r["state"] == "cant"), "matches": same(p, mods)})
    return {"profiles": out, "current": d["current"], "ext": EXT}
