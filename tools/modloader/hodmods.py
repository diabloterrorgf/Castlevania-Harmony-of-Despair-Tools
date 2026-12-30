"""The Mod Loader's game mods (.hodmod): which ones it knows, their order, how each fits the configured game where it
stands, switching them on and off, and applying them to the game the loader starts.

A .hodmod is data only (hodlib/hodmod.py reads it): what to change in the running game and where, and the files it
changes. Every function that does the changing is the loader's own; a mod names the ones it needs ("needs"), and
the loader only runs what it allows. Mods are off until turned on, and every one shows what it changes.

Order matters for game files: the mods that are on change them in the list's order, top first, each starting from
what the mods above it left (a mod that adds frames to a sprite file builds on another mod's version of that file).
The game's own copy of every changed file is kept, and the files are made again from it when the mods change.
"""
import dataclasses
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import threading
import time
import uuid

from hodlib import behaviourmod, charseats, cotmkit, gamepaths, hodmod, itemslots, modpackage, playerhost, resources, \
    resrecipes
from hodlib import aotcache, identity, ziputil
from hodlib import charlayout   # (OpenHoD skill sets and slot groups: hodmods\items.json "layouts")
from hodlib import mod2check, mod2enemies, sharedpack   # (mods of format 2: OPENHOD_100_CHAR_MODS.md; the package they share)
from hodlib import known_outputs   # (every game file version the tools' own mods ever made: restore_files)
from hodlib import builtinmods   # (the tools' mods that are part of OpenHoD: in no list there)
from hodlib import kinds   # (engine kinds: spec v0.28)
from hodlib import modstores, version   # (mod save data: the stores next to the game save)
from hodlib import shippedmods   # (the tools' own mods by identity; updates of them: Dana's request 1)
from hodlib import luacheck   # (a behaviour mod's Lua scripts checked at Add: Dana's request 6)
from hodlib import luanames   # (and the hod.* names they use, against this engine's: a warning, never a refusal)



DEVICE_RE = re.compile(r"(con|prn|aux|nul|com[1-9]|lpt[1-9])\Z")


class Mods:
    game = None   # (-> the chosen game's settings, for what has no cfg: modloader.config)
    music_zones = None   # (this start's "music-zones" behaviour data, set by modloader.start_setup: musiczones.computed)
    def __init__(self, builtin_dir, data_dir, load, store, game_data_dir, packages_dir=None, saves=None):
        self.builtin_dir = builtin_dir                          # the ones that come with the tools
        self.user_dir = os.path.join(data_dir, "hodmods")       # the ones added in the loader
        self.backups = os.path.join(data_dir, "hodmod_backups")  # the game's own copies of the files mods change
        self.save_backups = os.path.join(data_dir, "save_backups")   # saves backed up as mods that ask for it go on
        self._load, self._store, self._game_data = load, store, game_data_dir
        self._packages = packages_dir                            # cfg -> the folder of installed DLC packages
        self._saves = saves                                      # cfg -> [(profile/save name, save folder)]
        self.session = None                                      # the running game's (hodmod.Session)
        self.instance_sessions = {}                              # {n: hodmod.Session} for Start Instance 2-6's games
        self.jobs = resources.Jobs(os.path.join(data_dir, "work", "jobs"))                             # files being taken out of the player's dumps
        self.built = os.path.join(data_dir, "built")             # the files mods make, served by the HoD proxy
        self.start_redirects = None                              # (the table for the start being made, or None)
        self.start_seats = None                                  # (this start's charseats.Seats, before_start)
        self.start_on = set()                                    # (the uuids of the mods that are on, before_start)
        self.bh_start = None                                     # (this start's behaviour mods, for Reload)
        self.slots_path = os.path.join(data_dir, itemslots.REGISTRY_FILE)   # the item slots' registry (§6)
        self._swept = False
        self.identity_path = os.path.join(data_dir, "identity.json")   # (the catalog: hodlib/identity.py)
        self._frozen = (None, None)                               # (the catalog, by the file's version)
        self._remembered = set()                                 # (mod files whose UUIDs it has, this run)

    # ------------------------------------------------------------ listing
    CODE = shippedmods.CODE   # (changing the
    # game's program code, or how the game runs it; stage-time, survival-arena: write while the game runs. Not behaviour: its scripts can use only
    # the engine's API, so any mod may have them, spec §1)

    def allowed(self, cfg, builtin=False):
        """The loader functions a mod may use: each mod says what it needs, and it is off until the player turns it
        on. Changing the game's program code is only for the mods that come with the tools."""
        caps = set(hodmod.CAPABILITIES)
        if builtin:
            return caps
        # (where Survival's chapter is chosen in the game a survival_arena block does nothing, so any mod may still have it)
        own = {"survival-arena"} if hodmod.fork_survival_chapters((cfg or {}).get("exe")) else set()
        return caps - (self.CODE - own)

    def listing(self):
        """Every mod file there -> [(path, in the tools' own folder)], the tools' folder first (readable or not, used or
        not: an update a tools update took over, a refused file)."""
        out = []
        for folder, builtin in ((self.builtin_dir, True), (self.user_dir, False)):
            for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                if f.lower().endswith(hodmod.EXT):
                    out.append((os.path.join(folder, f), builtin))
        return out

    def paths(self):
        """The mod files in use -> [(path, builtin)]: builtin for the tools' own mods (layout: an update of one in its
        place, with the built-in's rules)."""
        return self.layout()[0]

    def shipped(self):
        """The tools' record of the mods they ship (shippedmods.load: {id: entry}, None without one), read again when
        the file changes. Only the entries whose file (<id>.hodmod, as make_hodmods.py names it) is in the tools'
        folder count: a package that leaves a mod out (the GitHub release leaves Dana's out) has no built-in of it, and
        the player adds that mod as any other."""
        rec = self._shipped_record()
        if rec is None:
            return None
        here = {os.path.splitext(os.path.basename(p))[0].lower() for p, b in self.listing() if b}
        return {k: v for k, v in rec.items() if k in here}

    def _shipped_record(self):
        """The record as the file has it (shipped)."""
        try:
            st = os.stat(os.path.join(self.builtin_dir, shippedmods.RECORD))
            key = (st.st_size, st.st_mtime_ns)
        except OSError:
            key = None
        cache = self.__dict__.get("_shipped")
        if not cache or cache[0] != key:
            cache = self._shipped = (key, shippedmods.load(self.builtin_dir) if key else None)
        return cache[1]

    def layout(self):
        """-> (paths, refused, updates). paths: [(path, builtin)] in use. With the tools' record (shippedmods), a file in
        the tools' folder is the tools' own only with the shipped uuid, id and version; a higher version is an update
        copied in by hand (the update rules); anything else there is refused: [(path, patch, why)]. An added mod with a
        shipped mod's uuid and id is its update (Dana's request 1): used, in the built-in's place and with its rules,
        while it is newer than the tools' file (a tools update shipping the same or a newer version takes over again);
        updates: {mod id: {"shipped", "version", "file", "used", "added", "reason"}}. One of Dana's mods the tools no
        longer ship (shippedmods.FORMER: an added copy, or one an older tools version left in its folder) is used with
        the tools' own mods' rules while former_problem allows it, the newest copy (the added one on a tie); its entry
        has "former": True and "shipped": None. Without a record: every file in the tools' folder is theirs, as before."""
        raw, rec = self.listing(), self.shipped()
        if rec is None:
            return raw, [], {}
        paths, refused, updates, at = [], [], {}, {}   # (at: mod id -> (index in paths, version) of its tools file)
        stamp = self._templates_stamp()
        for path, in_tools in raw:
            try:
                q = self._patch(path, stamp)
            except (hodmod.PatchError, OSError):
                paths.append((path, in_tools))   # (scan lists it as it can't be read)
                continue
            sh = rec.get(q.id)
            if not sh and shippedmods.is_folded(q.id, q.uuid):   # (Custom time limit, Music zones: part of Enhanced
                continue   # Level Editor Features since 2026-12-06; an old copy, in the tools' folder or added, is left out)
            if not sh and q.id in shippedmods.FORMER:   # (one of Dana's mods, no longer shipped: shippedmods.FORMER)
                why = shippedmods.former_problem(q.m, q.m["title"])
                if why and in_tools:
                    refused.append((path, q, why))
                    continue
                if why:   # (an added mod like any other: scan's rules refuse what it may not do)
                    paths.append((path, False))
                    continue
                u = {"shipped": None, "version": q.m["version"], "file": path, "used": True, "added": not in_tools,
                     "reason": "", "former": True}
                now = at.get(q.id)   # (a copy an older tools version left in its folder, and an added one: the newer
                if now and now[1] > q.m["version"]:   # is used, the added one on a tie)
                    continue
                if now:
                    paths[now[0]] = (path, True)
                else:
                    paths.append((path, True))
                at[q.id] = (now[0] if now else len(paths) - 1, q.m["version"])
                updates[q.id] = u
                continue
            if in_tools:
                why = shippedmods.update_problem(q.m, sh, q.m["title"], higher=False) if sh else (
                    "%s is in the tools' own mods folder, but these tools don't ship it: add it in the Mod Loader "
                    "instead" % q.m["title"])
                if why:
                    refused.append((path, q, why))
                    continue
                if q.m["version"] > sh["version"]:
                    updates[q.id] = {"shipped": sh["version"], "version": q.m["version"], "file": path, "used": True,
                                     "added": False, "reason": ""}
                at[q.id] = (len(paths), q.m["version"])
                paths.append((path, True))
                continue
            if not sh or q.uuid != sh["uuid"]:   # (an added mod of its own; one with a shipped id and another uuid is
                paths.append((path, False))      # scan's as before: the tools' own wins)
                continue
            why = shippedmods.update_problem(q.m, sh, q.m["title"])
            now = at.get(q.id)
            if not why and now and now[1] >= q.m["version"]:
                why = "the tools' own file is version %d, not older" % now[1]
            updates[q.id] = {"shipped": sh["version"], "version": q.m["version"], "file": path, "used": not why,
                             "added": True, "reason": why or ""}
            if why:
                continue
            if now:
                paths[now[0]] = (path, True)
            else:   # (the tools' file is missing or refused: the update stands in for it)
                paths.append((path, True))
        return paths, refused, updates

    @staticmethod
    def loose_id(path):
        """The id a .hodmod names, read without checking the rest (for one that can't be read as a whole), else its
        file name."""
        try:
            import json
            with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:   # (at most 1 MB of it is read)
                v = json.loads(f.read(1 << 20).decode("utf-8")).get("id")
            if isinstance(v, str) and hodmod.ID_RE.match(v):
                return v
        except Exception:  # noqa: BLE001
            pass
        return os.path.splitext(os.path.basename(path))[0].lower()

    def id_still_there(self, mod_id):
        """Whether some mod file still there names this id (readable or not)."""
        return any(self.loose_id(path) == mod_id for path, _b in self.listing())

    def patch_of(self, mod_id):
        """The mod with this id (the tools' own wins over an added copy), or None. (Read once per file version: the
        page asks every 400 ms while files are being taken out.)"""
        stamp = self._templates_stamp()
        for path, _builtin in self.paths():
            try:
                q = self._patch(path, stamp)
            except (hodmod.PatchError, OSError):
                continue
            if q.id == mod_id:
                return q
        return None

    def by_id(self):
        """{mod id: (the mod, builtin)} of every readable mod (patch_of's rules), for a caller that asks about many: each
        patch_of or kit_of reads every mod file again."""
        out, stamp = {}, self._templates_stamp()
        for path, builtin in self.paths():
            try:
                q = self._patch(path, stamp)
            except (hodmod.PatchError, OSError):
                continue
            out.setdefault(q.id, (q, builtin))
        return out

    def kit_of(self, mod_id, mods=None):
        """(the mod, its enemy kit's cotmkit.KitSpec or None) of the mod with this id (patch_of's rules); a kit without
        slots with the names it was made with here. mods: by_id()'s answer, when the caller asks for many."""
        q, builtin = (self.by_id() if mods is None else mods).get(mod_id) or (None, None)
        return (q, cotmkit.spec_of(q.m, builtin, cotmkit.kept_names(q.m))) if q else (None, None)

    def _patch(self, path, stamp=None):
        """The mod file, checked once per content (a broken one raises as hodmod.Patch does, every time). Its bytes are
        read and hashed each time, so a changed, replaced or damaged file is noticed whatever its size and time say. The
        same hodmod.Patch goes to everyone who asks while nothing changed: nobody may change it. What else its reading
        depends on is in the key too: the catalog's frozen UUIDs of this file, the character host templates
        (stamp: their kept.stamp() a caller with many files took once)."""
        cache = self.__dict__.setdefault("_patches", {})   # ({path: (key, patch)})
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            cache.pop(path, None)
            raise
        frozen = self.frozen()
        sha = hashlib.sha256(data).hexdigest()
        key = (sha, tuple(sorted((frozen.get(sha) or {}).items())), stamp or self._templates_stamp())
        hit = cache.get(path)
        if hit and hit[0] == key:
            return hit[1]
        cache.pop(path, None)   # (an older version of this file goes)
        try:
            p = hodmod.Patch(data, frozen)
        except (hodmod.PatchError, OSError, MemoryError):
            raise
        except Exception as e:  # noqa: BLE001  (a damaged or badly made file: only this mod is broken, never the list)
            raise hodmod.PatchError("the file is damaged or badly made (%s: %s)" % (type(e).__name__, e)) from e
        if DEVICE_RE.match(p.id):   # (Windows opens a device, not a file or folder, by such a name)
            raise hodmod.PatchError("id: %s is a name Windows keeps for itself; the mod needs another id" % p.id)
        p.path = path
        cache[path] = (key, p)
        return p

    @staticmethod
    def _templates_stamp():
        return behaviourmod.kept_templates().stamp()

    def patches(self):
        """Every readable mod file (_patch: checked once per content)."""
        out = []
        stamp = self._templates_stamp()
        for path, _builtin in self.paths():
            try:
                out.append(self._patch(path, stamp))
            except (hodmod.PatchError, OSError):
                continue
        return out

    def resources_of(self, p):
        """A mod's resources (hodlib/resources.py: files from the player's own dumps), in the added mods' folder (the
        tools' own mods too: never in the tools' folder), or None for a mod without any."""
        if not p.m.get("resources"):
            return None
        return resources.Resources(self.user_dir, p.id, p.m["resources"])

    def saved(self):
        """{mod id: {"enabled", "options", "order"}} as the player left them."""
        s = self._load("hodmods.json", {})
        out = {k: v for k, v in s.items() if isinstance(k, str) and isinstance(v, dict)
               and k not in shippedmods.FOLDED}   # (Custom time limit, Music zones: part of another mod now, dropped)
        for k, e in shippedmods.FOLDED.items():   # (one of them on: the mod it went into is on too, kept at the next save)
            if isinstance(s.get(k), dict) and s[k].get("enabled") and not (out.get(e["into"]) or {}).get("enabled"):
                out[e["into"]] = dict(out.get(e["into"]) or {}, enabled=True)
        return out

    def built_in(self, cfg):
        """The uuids of the tools' mods that are part of the chosen game (hodlib/builtinmods.py)."""
        return builtinmods.built_in((cfg or {}).get("exe"))

    def built_in_on(self, cfg, saved, own):
        """`saved` as a scan takes it: the mods that are part of the chosen game are on when something here uses them,
        whatever was stored. own: built_in(cfg)."""
        if not own:
            return saved
        out = dict(saved)
        for mid, u in builtinmods.IDS.items():
            if u in own:
                s = saved.get(mid) or {}
                out[mid] = {"enabled": u == builtinmods.LEVELS and self._used(cfg, saved)}
                if "order" in s:
                    out[mid]["order"] = s["order"]
        return out

    def _used(self, cfg, saved):
        """Whether an installed level, a save or another mod that is on uses the levels' extras or the boots."""
        use = self.__dict__.setdefault("_use", builtinmods.Use())
        if cfg.get("content_root") and (self._packages and use.levels(self._packages(cfg)) or
                                        self._saves and use.saves(self._saves(cfg))):
            return True
        known = self.__dict__.setdefault("_uses", {})   # ({mod file's sha256: its answer})
        for p in self.patches():
            if (saved.get(p.id) or {}).get("enabled") and p.id not in builtinmods.IDS:
                if p.sha256 not in known:
                    known[p.sha256] = builtinmods.mod_uses(p.m, getattr(p, "files", None))
                if known[p.sha256]:
                    return True
        return False

    def game_files(self, cfg, saved=None):
        """The game files mods changed on disk before (0.4.1 up to 0.5.5: the loader never writes one now), for the
        configured game (its own records), knowing every version of them a mod makes, so that one is never taken for
        the game's own: every installed mod's, on or off, and every version a mod that came with the tools ever made
        (hodlib/known_outputs.py). A game file that is one of them is a mod's version left behind: restore_files puts
        the game's own back, or asks for it. saved: unused (kept for callers)."""
        gd = self._game_data(cfg)
        if not gd:
            return None
        known, originals, outputs = {t: set(s) for t, s in known_outputs.KNOWN.items()}, {}, {}
        stamp = self._templates_stamp()
        for path, _builtin in self.listing():   # (every file there, used or not)
            try:
                p = self._patch(path, stamp)
            except (hodmod.PatchError, OSError):
                continue
            seen = set()
            for o in p.m["overlays"]:   # (the game's own file each mod was made on, on or off: its first overlay on
                # the file; what a player gives for a lost file must be one of these; any mod's output never is)
                if not hodmod.split_dlc(o["target"]) and not o.get("new"):
                    if o["target"] not in seen:
                        originals.setdefault(o["target"], set()).add(o["expect_sha256"])
                    if o["sha256"] != o["expect_sha256"]:   # (an overlay that leaves the file as it is names no mod
                        # version; an official DLC file was never written on disk; a new file has no game copy)
                        outputs.setdefault(o["target"], set()).add(o["sha256"])
                        known.setdefault(o["target"], set()).add(o["sha256"])
                seen.add(o["target"])
        originals = {t: s - outputs.get(t, set()) for t, s in originals.items()}   # (a mod made on another mod's
        # version names that version as its base: never the game's own)
        return hodmod.Files(gd, self.backups, known, {t: s for t, s in originals.items() if s})

    def scan(self, cfg, saved=None, preparing=None, _no_items=frozenset(), _no_chars=frozenset(), _why=None):
        """Every mod, in the loader's order, with how it fits the game where it stands -> (mods, stack): each mod that
        is on changes the files the mods below it start from; stack holds the files as all of them make them.
        saved: a planned state to look at instead of the stored one. A mod whose files are still being taken out (its
        job running) has no files to make its own from yet, unless it is `preparing`: prepare's own scan. _no_items: the
        UUIDs of the mods whose items this scan leaves out (an earlier pass found them not on: their slots are placeholders and a
        mod naming one of their items can't be on). _no_chars: the same for characters (their mods are left out of the
        seats: hodlib/charseats.py)."""
        own = self.built_in(cfg)
        saved = self.built_in_on(cfg, self.saved() if saved is None else saved, own)
        found, ids, keep = [], set(), set()   # (keep: every mod id there, readable or not, for the sweep)
        uuids = {}   # (mod uuid -> the mod listed with it)
        in_use, refused, updates = self.layout()
        there = {path for path, _b in self.listing()}
        for path in [x for x in list(self.__dict__.get("_patches") or ()) if x not in there]:
            self._patches.pop(path, None)   # (a file taken away is not kept either)
        keep.update(updates)   # (an update's id keeps its resources, used or not)
        for k, (path, q, why) in enumerate(refused):   # (a file in the tools' folder these tools don't ship as it is)
            keep.add(q.id)
            found.append((10 ** 9 - len(refused) + k, {"id": "file:" + os.path.basename(path), "title": q.m["title"],
                                                       "file": path, "builtin": True, "enabled": False,
                                                       "status": "incompatible", "reason": why, "broken": True}, None))
        stamp = self._templates_stamp()
        for k, (path, builtin) in enumerate(in_use):
            try:
                p = self._patch(path, stamp)
            except (hodmod.PatchError, OSError) as e:
                keep.add(self.loose_id(path))   # (its resources stay: it is still there, only unreadable this time)
                if isinstance(e, OSError):   # (held by another program: its id may be unknown; no sweep this time)
                    self._swept = True
                found.append((10 ** 9 + k, {"id": "file:" + os.path.basename(path), "title": os.path.basename(path),
                                            "file": path, "builtin": builtin, "enabled": False, "status": "incompatible",
                                            "reason": str(e), "broken": True}, None))
                continue
            if p.id in ids:   # (the tools' own wins over an added copy with the same id)
                continue
            if p.uuid in uuids:   # (one UUID: two versions of one mod under two ids; the first listed is used)
                q = uuids[p.uuid]
                keep.add(p.id)
                found.append((10 ** 9 + k, {"id": "file:" + os.path.basename(path), "title": p.m["title"],
                                            "file": path, "builtin": builtin, "enabled": False, "status": "incompatible",
                                            "reason": "it is another version of %s (one uuid, another id: %s, not %s): "
                                                      "remove one of them" % (q.m["title"], p.id, q.id),
                                            "broken": True}, None))
                continue
            uuids[p.uuid] = p
            ids.add(p.id)
            keep.add(p.id)
            o = saved.get(p.id, {}).get("order")
            rank = o if isinstance(o, int) and not isinstance(o, bool) and 0 <= o < 10 ** 5 else 10 ** 5
            found.append((rank * 1000 + k, None, (p, path, builtin)))
        found.sort(key=lambda x: x[0])
        # (load_after / load_before of the mods that are on: they take each other's places in the player's order)
        slots_on = [i for i, f in enumerate(found) if f[2] is not None and saved.get(f[2][0].id, {}).get("enabled")]
        if len(slots_on) > 1:
            by_patch = {f[2][0].uuid: f for f in (found[i] for i in slots_on)}
            for i, p in zip(slots_on, hodmod.load_order([found[i][2][0] for i in slots_on])):
                found[i] = by_patch[p.uuid]
        self.remember(list(uuids.values()))
        if not self._swept:   # (once per start: leftovers of a stopped extraction, folders of deleted mods)
            self._swept = True
            try:
                resources.sweep(self.user_dir, keep, self.jobs.live())
            except OSError:
                pass
        gd = self._game_data(cfg)
        fork_files = self.fork_serves_files(cfg)   # (an OpenHoD build serves the mods' game files itself: no proxy needed)
        fork_content = fork_files and self.fork_serves_content(cfg)   # (and official DLC packages' files, if it says so)
        packages = self._packages(cfg) if self._packages and cfg.get("content_root") else None
        stack = hodmod.Stack(gd, self.game_files(cfg, saved), packages)
        mod2 = stack.mod2 = self.mod2_start(cfg, found, saved, stack, _no_items | _no_chars)   # (format 2 mods; None: none)
        out2 = mod2.out if mod2 else frozenset()   # (a mod that can't be on never takes another's number or character)
        slots = stack.slots = self.item_slots(found, saved, stack, _no_items | out2, fork_files, fork_content,
                                              fork_content and self.fork_has(cfg, itemslots.EXT_FEATURE))
        if mod2:
            self.mod2_numbers(cfg, mod2, slots, found, saved, stack)
        stack.layouts = self.char_layouts(   # (OpenHoD skill sets and slot groups: charlayout)
            found, saved, slots, not fork_files or self.fork_has(cfg, charlayout.FEATURE))
        from hodlib import enemyproxy
        listed = [f[2][0] for f in found if f[2] is not None]   # (the mods that are on name their files first)
        kit_names = cotmkit.pick_all([p.m for p in sorted(listed, key=lambda p: not saved.get(p.id, {}).get("enabled"))],
                                     packages)   # ({mod uuid: its enemy kit's modules' names on this PC})
        itemslots.shot_files(slots, {   # (items.json "shot.file": the shot module file each item fires; a note if none)
            it[0].uuid: (it[0].m["title"], it[0].m.get("behaviour"), mod2enemies.shot_names(it[0].m["mod2"]) if it[0].m.get("mod2")
                         else kit_names.get(it[0].uuid) or (it[0].m.get("enemy_kit") or {}).get("shots"))
            for _, broken, it in found if not broken and saved.get(it[0].id, {}).get("enabled")})
        seats = stack.seats = self.char_seats(found, saved, _no_chars | out2, self.seatless(cfg),   # (before the checks:
                                              enemyproxy.any_player_ok(cfg.get("exe")))
        # references resolve to them; seatless on an OpenHoD build with "char-modules": hodlib/charmodules.py)
        itemslots.seat_bits(slots, seats, {it[0].uuid: it[0].m.get("characters") for _, broken, it in found
                                           if not broken})   # (items naming characters: their seats' mask bits)
        shown = {}   # (hosts_for_page: what this scan looked at already)
        clashes = itemslots.table_clashes([(it[0].uuid, it[0].m["title"], it[0].m) for _, broken, it in found
                                           if not broken and saved.get(it[0].id, {}).get("enabled")])
        on_ids = set()   # (the UUIDs of the mods that are on)
        icon_cells = {}   # ({mod uuid: {icon id: cell}}: where this start put the icons its item rows name)
        kit_claims = {}   # (an enemy kit's module names (lower case) and slots of the mods that are on: who has them)
        out = []
        for _, broken, item in found:
            if broken:
                out.append(broken)
                continue
            p, path, builtin = item
            s = saved.get(p.id, {})
            chosen = p.option_values(s.get("options"))
            res_obj = self.resources_of(p)
            res_st = res_obj.status() if res_obj else None
            busy = bool(res_obj) and p.id != preparing and (self.jobs.view(p.id) or {}).get("state") == "running"
            if not builtin and self.CODE & set(p.m["needs"]) - self.allowed(cfg):
                feats = sorted(set(hodmod.FEATURES) & set(p.m["needs"]))
                res = {"status": "incompatible", "build": None, "plan": None,
                       "reason": ("it changes the game's program code, which only the mods that come with the tools may do"
                                  if "code-patch" in p.m["needs"] else
                                  "it changes the game while it runs (%s), which only the mods that come with the tools may "
                                  "do" % ", ".join(sorted({"stage-time", "survival-arena"} & set(p.m["needs"])))
                                  if {"stage-time", "survival-arena"} & set(p.m["needs"]) and not feats else
                                  "it needs a built-in feature of the HoD proxy (%s), which only the mods that come with "
                                  "the tools may use" % ", ".join(feats))}
            elif p.m.get("character") and not builtin:   # (hodmod.CHARACTER_PACKAGES: the tools' own mods only)
                res = {"status": "incompatible", "build": None, "plan": None,
                       "reason": "it adds a player character with game file changes next to its package, which only the "
                                 "mods that come with the tools may do"}
            elif not builtin and cotmkit.added_shots_problem(p.m):   # (shot modules: the HoD proxy's shot pool takes
                # any mod's, but only generic module-clone clones listed as its enemy kit's shots)
                res = {"status": "incompatible", "build": None, "plan": None,
                       "reason": cotmkit.added_shots_problem(p.m)}
            elif not builtin and any(r["kind"] != "module-clone" for r in (p.m.get("enemy_kit") or {}).get("recipes") or []):
                res = {"status": "incompatible", "build": None, "plan": None,
                       "reason": "its enemy kit uses a recipe only the mods that come with the tools may use (a kit of a "
                                 "mod you add is made of module-clone recipes and its own art files)"}
            elif s.get("enabled") and p.uuid in seats.errors:   # (its characters: no seat, a pin or a copied uuid)
                res = {"status": "incompatible", "build": None, "plan": None, "reason": seats.errors[p.uuid]}
            elif s.get("enabled") and p.uuid in clashes:   # (a weapon index another mod above it makes too)
                res = {"status": "incompatible", "build": None, "plan": None, "reason": clashes[p.uuid]}
            elif s.get("enabled") and p.uuid in slots.errors:   # (its items: no number or no table for them)
                res = {"status": "incompatible", "build": None, "plan": None, "reason": slots.errors[p.uuid]}
            elif p.m.get("mod2"):   # (format 2: hodlib/mod2check.py; what the code below asks of a result holds for it too)
                fits = s.get("enabled") and p.uuid not in _no_items | _no_chars
                res = mod2check.check(p, mod2, slots if fits else None, seats if fits else None, stack=stack, chosen=chosen,
                                      packages=packages, reader=res_obj.reader() if res_st and res_st["ready"] and not busy else None)
                if busy and res["status"] == "needs-files":
                    res["reason"] = "is still taking files out of your own games or making its files from them (its settings, the gear, " \
                                    "show how far)"
            elif cfg.get("exe"):   # (its resource recipes run only once its files from your own games are taken)
                res = hodmod.check(p, cfg.get("exe"), gd, chosen, self.allowed(cfg, builtin), packages, stack,
                                   res_obj.reader() if res_st and res_st["ready"] and not busy else None,
                                   slots if s.get("enabled") and p.uuid not in _no_items else None,   # (left out: its
                                   seats if s.get("enabled") and p.uuid not in _no_chars else None)
                # first pass's status and reason, from the numbers it was made with; it is never on in this pass)
                if res["status"] != "incompatible" and (slots.notes.get(p.uuid) or seats.notes.get(p.uuid)):
                    res["reason"] = "; ".join([x for x in [res["reason"]] if x] + slots.notes.get(p.uuid, []) +
                                              seats.notes.get(p.uuid, []))
                if busy and res["status"] == "needs-files":   # (taken, and its files being made in the background)
                    res["reason"] = ("is still taking files out of your own games or making its files from them "
                                     "(its settings, the gear, show how far)")
            else:
                res = {"status": "incompatible", "reason": "choose the game in Settings first", "build": None, "plan": None}
            why = self.any_address_problem(p.m, cfg) if res["status"] != "incompatible" else ""
            if why:   # (enemies and shots without a slot: an engine that doesn't know their lines refuses the whole mod)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None, "reason": why}
            why = self.grown_problem(p.m, res.get("plan"), cfg) if res["status"] != "incompatible" else ""
            if why:   # (more sound banks, enemies... than an older engine takes: it refuses the whole mod)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None, "reason": why}
            why = next(filter(None, (modpackage.own_body_problem(s, p.files) for s in p.m.get("packages") or [])), "") \
                if res["status"] != "incompatible" and self.seatless(cfg) else ""
            if why:   # (left out here, before its package: the other mods start)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None, "reason": why}
            if res["status"] != "incompatible" and any(hodmod.split_dlc(o["target"]) for o in p.m["overlays"]) and \
                    (not fork_content if fork_files else not self.redirects_ready()):   # (the DLC's own copy is never
                # changed: the proxy serves it, or an OpenHoD build whose stamp lists content rows; older builds don't)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it changes official DLC files, which this OpenHoD build doesn't serve (a newer "
                                 "OpenHoD build does)" if fork_files else
                                 "it changes official DLC files, which only the HoD proxy's file redirects can serve "
                                 "(not in this tools' proxy yet)"}
            if res["status"] != "incompatible" and not (fork_files or self.redirects_ready()) and any(
                    o.get("new") or (o["build"] and o["build"]["kind"] in hodmod.RESOURCE_RECIPES) for o in p.m["overlays"]):
                # (new game files, and files made from another game's: only served by the proxy while the game runs,
                # never written into the game)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it adds or changes game files (served by the HoD proxy), which only the proxy's "
                                 "file redirects can serve (not in this tools' proxy yet)"}
            if res["status"] != "incompatible" and (p.m["overlays"] or ((p.m.get("behaviour") or {}).get("assets") or {})
                                                    .get("textures")) and not (fork_files or self.redirects_ready()):   # (the game's own
                # files are never changed: every mod's version of a game file is handed to the game by the HoD proxy)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it changes game files, which only the HoD proxy's file redirects hand the game (the "
                                 "game's own files are never changed), and this tools' HoD proxy doesn't have them "
                                 "(update the tools)"}
            homeless = [o["target"] for o in (res.get("plan") or {}).get("overlays") or []
                        if o.get("new") and not stack.has_folder(o["target"])]
            if res["status"] != "incompatible" and homeless and not (fork_files or self.redirects_new_folders()):   # (the HoD proxy
                # adds a new file only to a folder the game has: in any other the file would be skipped, and the mod
                # half on: chest items whose table is missing)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it adds %s, in a folder that package doesn't have, and this tools' HoD proxy adds new "
                                 "files only to folders the game has" % ", ".join(homeless)}
            fam_feats = res["plan"].get("features") if res.get("plan") else \
                [f["id"] for f in p.m.get("features") or [] if res.get("family") in f["families"]]   # (no plan yet:
            # its files from your own games are not taken, and the proxy's part is told first)
            hub_missing = [f for f in fam_feats or [] if hodmod.proxy_checked(f) and not self.runs_feature(f, cfg)
                           and f not in hodmod.OPTIONAL_FEATURES]   # (an optional one: off at the start, the mod runs)
            own_fields = [e["id"] for e in (p.m.get("behaviour") or {}).get("enemies") or [] if e.get("own_fields")]
            if res["status"] != "incompatible" and not hub_missing and own_fields and not self.runs_feature("fields", cfg):
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "its enemies (%s) use field lines (spec v0.30), which %s" % (", ".join(own_fields),
                                 "this OpenHoD build doesn't read" if fork_files else
                                 "this tools' HoD proxy doesn't read (update the tools)")}
            if res["status"] != "incompatible" and hub_missing and fork_files:   # (an OpenHoD build: what its stamp
                # lists, never the tools' proxy)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it needs %s, which this OpenHoD build doesn't run" % ", ".join(hub_missing)}
            if res["status"] != "incompatible" and hub_missing:   # (never half on: its files without what its cast does)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it runs scripts in the HoD proxy's behaviour engine, which this tools' proxy doesn't "
                                 "have (it is in the proxy's test builds only)" if "behaviour" in hub_missing and
                       set(hub_missing) <= {"behaviour", "kinds"} else
                       "it needs %s from the HoD proxy's feature hub, which this tools' proxy doesn't have "
                       "(update the tools)" % ", ".join(f for f in hub_missing if f != "behaviour")}
            lacks = [f for f in p.m.get("needs_features") or [] if not self.fork_has(cfg, f)]
            if res["status"] != "incompatible" and lacks:   # (needs_features: what the OpenHoD build's stamp must list)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": "it needs %s, which %s" % (", ".join(lacks), "this OpenHoD build doesn't have (a newer "
                                                                              "OpenHoD build does)" if fork_files else
                                                           "only an OpenHoD build has (this game isn't one)")}
            if res_st and not res_st["ready"] and res["status"] != "incompatible":   # (first the files from your own games)
                need = [x["label"] for x in res_st["sources"] if x["required"] and x["state"] != "ready"]
                res = {"status": "needs-files", "build": res.get("build"), "plan": None,
                       "reason": "needs files from your own %s: choose them in its settings (the gear)" % " and ".join(need)}
            needs_kit = None   # (a player module, hodlib/playerhost.py: its host library is compiled on this PC)
            own_module = any(sp.get(playerhost.KEY) is not None for sp in p.m.get("packages") or [])
            hosts = hodmod.host_characters(p.m)   # (character hosts, spec v0.23 A: a clone of an official module built
            # per seat on this PC, any mod may have them; asked for a mod that is on, with this start's seats, or for
            # one left out of this pass's seats with its preferred ones, so its own reason, such as a missing DLC, is
            # the one shown)
            hosted = bool(hosts) and hasattr(playerhost, "hosts_of_mod") and bool(s.get("enabled")) and \
                not getattr(seats, "seatless", False)   # (seatless: one template image per template, T-3, not a
            #                                           seat's host build)
            host_seats = {c["uuid"]: None if c["uuid"] in seats.bench else   # (benched: no host build of its own)
                          seats.at.get(c["uuid"]) or c.get("seat") or charseats.SEATS[1]
                          for c in p.m.get("characters") or []} if hosted else None
            imaged = bool(hosts) and bool(s.get("enabled")) and getattr(seats, "seatless", False)   # (OpenHoD
            # "char-modules": its characters' template images at this start's player slots, OPENHOD_CHAR_MODULES T-3)
            if res["status"] != "incompatible" and (own_module or hosted or imaged):
                try:
                    ph = None if builtin or not own_module else (
                        "incompatible", "it adds a player character's module (native code built on this PC), which "
                                        "only the mods that come with the tools may do")
                    if imaged and not ph:
                        for h in hosts:
                            b = seats.base_of(h["uuid"])
                            at = ("status", h["host"], b)   # (looked at once a scan, as hosts_for_page's: 100
                            if b is not None and at not in shown:   # characters of 12 templates ask the same)
                                shown[at] = playerhost.image_status(h["host"], b, cfg.get("exe"), packages)
                            ph = shown[at] if b is not None else None
                            if ph:
                                break
                    ph = ph or (None if imaged and not own_module else
                                playerhost.status(p.m, cfg.get("exe"), packages, p.id, p.m["version"],
                                                  seats=host_seats) if hosted else
                                playerhost.status(p.m, cfg.get("exe"), packages, p.id, p.m["version"]))
                except (playerhost.PlayerHostError, OSError) as e:
                    ph = ("incompatible", str(e))
                if ph and ph[0] == "incompatible":
                    res = {"status": "incompatible", "build": res.get("build"), "plan": None, "reason": ph[1]}
                elif ph and res["status"] == "needs-files":   # (both: its files first, then the library)
                    needs_kit = {"why": ph[1]}
                    res = dict(res, reason="%s; it also %s" % (res["reason"], ph[1]))
                elif ph:
                    needs_kit = {"why": ph[1]}
                    res = {"status": ph[0], "build": res.get("build"), "plan": None, "reason": ph[1]}
            kit_spec = cotmkit.spec_of(p.m, builtin, kit_names.get(p.uuid))   # (a mod's enemy kit, the manifest's
            # enemy_kit block)
            if res["status"] != "incompatible" and kit_spec:   # (two kits can't share a module name or a clone slot,
                # and an added one can't take the CotM modules' own)
                why = cotmkit.kit_claim_problem(kit_spec, builtin, kit_claims, p.m["title"], bool(s.get("enabled")))
                if why:
                    res = {"status": "incompatible", "build": None, "plan": None, "reason": why}
            if res["status"] != "incompatible" and kit_spec:   # (its enemies' and shot modules' host libraries,
                # hodlib/cotmkit.py: built on this PC, as a player module's)
                try:
                    ck = cotmkit.status(cfg.get("exe"), packages, spec=kit_spec)
                except (cotmkit.CotmKitError, OSError) as e:
                    ck = ("incompatible", str(e))
                if ck and ck[0] == "incompatible":
                    res = {"status": "incompatible", "build": res.get("build"), "plan": None, "reason": ck[1]}
                elif ck and res["status"] == "needs-files":
                    needs_kit = {"why": ck[1]}
                    res = dict(res, reason="%s; it also %s" % (res["reason"], ck[1]))
                elif ck:
                    needs_kit = {"why": ck[1]}
                    res = {"status": ck[0], "build": res.get("build"), "plan": None, "reason": ck[1]}
            enabled = bool(s.get("enabled"))
            if p.uuid in _no_items | _no_chars and (p.uuid in (_why or {}) or
                                                    res["status"] in ("compatible", "potential")):   # (left out of
                # this pass's numbers: never on in it. Here, after every other step, so a reason of their own, such as
                # a library that can't be built here, is the one shown)
                res = {"status": "incompatible", "build": res.get("build"), "plan": None,
                       "reason": (_why or {}).get(p.uuid) or   # (why the earlier pass left it off)
                       ("its items can't be on this start (an item it names belongs to a mod that is off)"
                        if p.uuid in _no_items else
                        "its characters can't be on this start (they got no seat in an earlier pass)")}
                needs_kit = None
            if enabled and res["status"] in ("compatible", "potential") and res.get("plan"):
                stack.commit(p.id, res, p.m["title"])
                on_ids.add(p.uuid)
                icon_cells[p.uuid] = res["plan"].get("icon_cells") or {}
            grants = behaviourmod.grants_items(p.m.get("behaviour"), getattr(p, "files", None) or {})
            out.append({"id": p.id, "title": p.m["title"], "summary": p.m["summary"], "author": p.m["author"],
                        "version": p.m["version"], "made_with": p.m.get("made_with"), "online": p.m["online"], "needs": p.m["needs"], "file": path,
                        "published": p.m.get("published"),   # (where new versions are released: modupdates.py)
                        "builtin": builtin, "enabled": enabled,
                        "built_in": p.uuid in own,   # (part of the game: in no list, on by itself, built_in_on)
                        # (the sound-heap mod on OpenHoD: no size to choose on a heap-grow build, no File table on any)
                        "options": hodmod.shown_options(p, cfg.get("exe") or ""), "chosen": chosen,
                        # (an update of a mod that comes with the tools: layout's entry, used or not, else None)
                        "update": dict(updates[p.id]) if builtin and p.id in updates else None,
                        "status": res["status"], "reason": res["reason"], "build": res.get("build"),
                        "untested": res["status"] == "compatible" and res.get("tested") is False,
                        "files": [o["target"] for o in p.m["overlays"]], "touches": p.m["touches"],
                        "uuid": p.uuid, "requires": [i for i in self.links_for_page(p, "depends", "requires", uuids)
                                                          if builtinmods.IDS.get(i) not in own],
                        "conflicts": self.links_for_page(p, "conflicts_with", "conflicts", uuids),
                        "needs_kit": needs_kit,   # (a library this PC can't build: {"why"}, else None)
                        "code": bool((self.CODE - {"stage-time", "survival-arena"}) & set(p.m["needs"])),   # (program code,
                        # or how the game runs it; stage-time and survival-arena only write values)
                        # (works only in a game the Mod Loader's Start or the editor's Play starts: every mod that
                        # changes anything, plain file-replacing ones too, whose files the HoD proxy hands the game)
                        "needs_start": bool(res.get("plan")),
                        # (a behaviour mod whose scripts name hod.modify_item: said before it goes on, saves backed up)
                        "grants_items": grants,
                        "backup": sorted(set(p.m["backup"]) | ({"saves"} if grants else set())),
                        "warning": p.m["warning"],
                        # (what the HoD proxy said at the game's last start about this mod's features: hooked on a
                        # game build they were not made for, or left off; the mod stays on either way)
                        "proxy_note": self.proxy_note(cfg.get("exe"), list(fam_feats or []) + (
                            ["collision-guard"] if playerhost.of_mod(p.m) or modpackage.carries_modules(p.m.get("packages"))
                            else []), build=res.get("build")),
                        # (a behaviour mod's per-frame budget meter from the game's last start's log, or None)
                        "budget": self.budget_meter(cfg.get("exe"), p.id),
                        # (its characters and their seats on this start, for its details: CHARACTER_SLOTS §8 S7)
                        "characters": self.characters_for_page(p, res, seats, s.get("enabled")),
                        # (its host characters: the template, its DLC and the host build's state, CHARACTER_HOST
                        # H7; and the last start's fallback to the bare host, CH-2)
                        "hosts": self.hosts_for_page(p, res, cfg.get("exe"), packages, shown),
                        "fallback": self.fallback_note(cfg.get("exe"), p.id),
                        # (the last start's CPU time guard stops and why it was turned off, if it was: Gunner
                        # feedback 2026-12-06)
                        "stops": self.stops_note(cfg.get("exe"), p.id),
                        "resources": res_st and {"ready": res_st["ready"], "sources": res_st["sources"], "size": res_st["size"],
                                                 "job": self.jobs.view(p.id)},
                        "changes": self.describe(p, res.get("plan")), "patch": p, "check": res,
                        "kit_names": kit_names.get(p.uuid)})   # (cotmkit.pick_all's)
        gone = set(slots.owner.values()) - on_ids   # (mods with items that turned out not on: again
        seated = set(seats.owner.values()) - on_ids   # without their items, so no mod uses a placeholder; mods with
        if (gone or seated) and len(_no_items) + len(_no_chars) < 64:   # seats that turned out not on: again without
            # them, so the seats are the rule's over the set that is on, charseats §3)
            why = dict(_why or {})   # (the first reason each one had: the next pass can't work it out again)
            for r in out:
                u = r.get("uuid")
                if u in gone | seated and r.get("status") == "incompatible" and r.get("reason"):
                    why.setdefault(u, r["reason"])
            return self.scan(cfg, saved, preparing, frozenset(_no_items | gone), frozenset(_no_chars | seated), why)
        for u in [u for u, m in seats.owner.items() if m not in on_ids]:   # (only if the passes ran out)
            seats.at.pop(u, None)
            seats.bench.pop(u, None)
            seats.characters.pop(u, None)
            del seats.owner[u]
        self.item_step(stack, slots, on_ids, icon_cells, mod2)
        return out, stack

    @staticmethod
    def characters_for_page(p, res, seats, enabled):
        """[{"uuid", "short", "name", "seat", "bench", "swap", "preferred", "pin", "no_seat"}] for a mod's details
        (CHARACTER_SLOTS §8 S7): seat this start's id (None: off, benched or none on this start), bench its parking id
        when it waits on the roster's bench (CHARACTER_ROSTER_DESIGN §2; swap: the seats it can be swapped onto),
        no_seat the reason it has none while on (the "all character seats are in use" refusal, or why the mod can't
        be on) or None. [] for a mod without characters."""
        chars = p.m.get("characters") or []
        if not chars:
            return []
        plan = (res or {}).get("plan") or {}
        at, bench = plan.get("seats") or {}, plan.get("bench") or {}
        sl = getattr(seats, "seatless", False)   # (OpenHoD "char-modules": no seats; "seatless" True on the rows)
        why = None
        if enabled and sl and not all(c["uuid"] in (plan.get("seatless") or {}) for c in chars):
            why = seats.errors.get(p.uuid) or (res or {}).get("reason") or "it is not on this start"
        elif enabled and not sl and not all(c["uuid"] in at or c["uuid"] in bench for c in chars):
            why = seats.errors.get(p.uuid) or (res or {}).get("reason") or "it gets no seat on this start"
        return [dict({"uuid": c["uuid"], "short": identity.short(c["uuid"]), "name": c["name"], "seat": at.get(c["uuid"]),
                 "bench": bench.get(c["uuid"]),
                 "swap": seats.bench_seats(c["uuid"]) if c["uuid"] in bench and c["uuid"] in seats.bench else [],
                 "preferred": c.get("seat"), "pin": c.get("pin"), "no_seat": why}, **({"seatless": True} if sl else {}))
                for c in chars]

    @staticmethod
    def hosts_for_page(p, res, exe, packages, seen=None):
        """[{"character", "host", "title", "seat", "dlc", "dlc_name", "state", "why"}] of a mod's host characters for
        its details (CHARACTER_HOST_DESIGN.md H7): the template (title), the official DLC its module comes from (dlc:
        the package number, dlc_name its name), the seat this start (None: not seated) and the host build's state:
        "placed" (in its installed package), "cached" (built on this PC: Start puts it in place), "building", "unbuilt"
        (Start builds it: the DLC is here), "no-builder" (why: nothing on this PC can), "no-dlc" (why: the DLC is missing or another version), "unknown" (no
        OpenHoD chosen) or "broken" (why: the template can't be read). [] without host characters.
        seen: one scan's dict, so that what many characters share (the installed packages, a template, its image) is
        looked at once in it: 100 characters of 12 templates ask the same 100 times. Never kept after the scan."""
        seen = {} if seen is None else seen

        def once(key, fn):
            if key not in seen:
                try:
                    seen[key] = (fn(), None)
                except (playerhost.PlayerHostError, OSError, ValueError) as x:
                    seen[key] = (None, x)
            got, x = seen[key]
            if x is not None:
                raise x
            return got
        hcs = hodmod.host_characters(p.m)
        if not hcs:
            return []
        at = ((res or {}).get("plan") or {}).get("seats") or {}
        own = {c["uuid"]: c for c in p.m.get("characters") or []}
        try:
            inst = once("installed", lambda: modpackage.installed(packages)
                        if packages and os.path.isdir(packages) else {})
        except (OSError, ValueError):
            inst = {}
        out = []
        for h in hcs:
            seat = at.get(h["uuid"])
            e = {"character": h["character"], "host": h["host"], "title": None, "seat": seat, "dlc": None,
                 "dlc_name": None, "state": "unknown", "why": None}
            out.append(e)
            try:
                t = once(("template", h["host"]), lambda: playerhost.host_template(h["host"]))
            except playerhost.PlayerHostError as x:
                e.update(state="broken", why=str(x))
                continue
            e["title"] = t.get("title")
            e["dlc"] = t["module"].get("package")
            e["dlc_name"] = gamepaths.OFFICIAL_NAMES.get(e["dlc"])
            hb = {"host": h["host"], "character": h["uuid"], "seat": seat or own.get(h["uuid"], {}).get("seat") or 13}
            shared = (inst.get((mod2check.SHARED_ID, mod2check.SHARED_PACKAGE)) or {}).get("folder")
            folder = shared if p.m.get("mod2") else (inst.get((p.id, h["package"])) or {}).get("folder")
            stock = {} if shared and (p.m.get("mod2") or sharedpack.image_files(shared, (h["host"],))) else None
            # (an image the format 2 mods' package has too is built with no character's own values in it)
            slb = (((res or {}).get("plan") or {}).get("seatless_bases") or {}).get(h["uuid"])   # (OpenHoD
            # "char-modules": its template image at this start's player slot, not a seat's host)
            st = (once(("image", folder, h["host"], slb, stock is None),
                       lambda: playerhost.pending_image([folder], h["host"], slb, exe, values=stock)) if slb is not None else
                  playerhost.pending_host(folder, hb, exe)) if exe else None
            if st:
                e["state"] = st
                continue
            if not exe or not playerhost.runtime_of(exe):
                continue
            try:
                _T, B = playerhost._charhost()
            except playerhost.PlayerHostError as x:
                e.update(state="broken", why=str(x))
                continue
            try:
                B.template_module(t, playerhost._host_reader(packages, exe))
                builds, why = once("builder", lambda: playerhost.builder_for(playerhost.runtime_of(exe)))
                e.update(state="unbuilt") if builds else e.update(state="no-builder", why=playerhost.NO_BUILD % ("its host", why))
            except (B.HostBuildError, OSError) as x:
                e.update(state="no-dlc", why=str(x))
        return out

    def char_seats(self, found, saved, no_chars=frozenset(), seatless=False, anywhere=False):
        """This start's character seats (hodlib/charseats.py) for the mods that are on, before their checks:
        charseats.assign over their "characters" blocks; seats.errors[mod uuid] (it is then incompatible). A pin, or a
        built-in character's UUID, on a mod that doesn't come with the tools makes that mod incompatible and keeps it
        out (so a copy never takes the built-in character's seat). no_chars: mods left out (scan's later passes).
        seatless: an OpenHoD build with "char-modules" (self.seatless): charmodules.seatless_seats instead (no seats, no
        4-seat or per-mod limit; OPENHOD_CHAR_MODULES.md T-1). anywhere: its template images run at any address."""
        wanted, refused, templates = [], {}, {}
        for _, broken, item in found:
            if broken:
                continue
            p, _path, builtin = item
            chars = p.m.get("characters")
            if not chars or not saved.get(p.id, {}).get("enabled") or p.uuid in no_chars:
                continue
            if not builtin and any(c.get("pin") is not None or c["uuid"] in charseats.BUILTIN for c in chars):
                refused[p.uuid] = "its character %s is %s, which only the mods that come with the tools may have" % (
                    next(c["name"] or identity.short(c["uuid"]) for c in chars
                         if c.get("pin") is not None or c["uuid"] in charseats.BUILTIN),
                    "pinned to a seat" if any(c.get("pin") is not None for c in chars) else "a built-in character")
                continue
            hosted = {h["uuid"] for h in hodmod.host_characters(p.m)}   # (spec v0.23 B, CHARACTER_HOST_DESIGN §6.2:
            bare = [c for c in chars if c["uuid"] not in hosted]          # an added mod's characters run on a host)
            if not builtin and bare:
                refused[p.uuid] = ("its character %s has no character host (a behaviour.characters entry with \"host\" "
                                   "that names it): a character with its own player module comes only with the mods "
                                   "of the tools" % (bare[0]["name"] or identity.short(bare[0]["uuid"])))
                continue
            wanted.append((p.uuid, p.m["title"], chars))
            templates.update((h["uuid"], h["host"]) for h in hodmod.host_characters(p.m))
        if seatless:
            from hodlib import charmodules
            try:
                seats = charmodules.seatless_seats(wanted, templates, anywhere)
            except (charmodules.CharModuleError, identity.IdentityError) as e:
                seats = charmodules.SeatlessSeats()
                for u, _t, _c in wanted:
                    seats.errors[u] = str(e)
            seats.errors.update(refused)
            return seats
        try:   # (the roster: a mod with no seat waits on the bench when the placed proxy swaps characters in game)
            seats = charseats.assign(wanted, known=self.catalog(), roster=self.roster_ready(), templates=templates)
        except charseats.SeatError as e:   # (a mod given twice: scan lists each UUID once, so never)
            seats = charseats.Seats()
            for u, _t, _c in wanted:
                seats.errors[u] = str(e)
        seats.errors.update(refused)
        return seats

    def item_slots(self, found, saved, stack, no_items=frozenset(), fork_files=False, fork_content=False, ext_ids=False):
        """This start's item numbers (hodlib/itemslots.py) for the mods that are on, before their checks: the registry's
        numbers, new ones for new items, a host package for each table; a mod that can't have its items gets
        slots.errors[mod uuid] (it is then incompatible). found: scan's list. ext_ids: an OpenHoD build with extension
        ids (itemslots.EXT_FEATURE): no per-kind index cap. Items are keyed by UUID; which mod owns
        an item no mod here adds is the catalog's owner (identity.json), never a part of a key."""
        if not any(not broken and saved.get(item[0].id, {}).get("enabled") and item[0].m.get("item_slots") and
                   item[0].uuid not in no_items for _, broken, item in found):   # (no mod that is on adds items: nothing to number or make)
            return itemslots.Slots()
        root = getattr(stack, "dlc_root", None)
        taken = {k: set(v) for k, v in itemslots.disk_tables(
            root, [os.path.basename(f) for f in mod2check.shared_folders(root)]).items()}
        wanted, made, live, patches = [], set(), set(), []
        for _, broken, item in found:
            if broken:
                continue
            p = item[0]
            live.add(p.uuid)
            patches.append(p)
            if not saved.get(p.id, {}).get("enabled"):
                continue
            for kind, first, count, _t in itemslots.declared_tables(p.m, p.id):   # (old-style tables: fixed numbers)
                taken[kind] |= set(range(first, first + count))
            made |= {o["target"] for o in p.m["overlays"]}
            if p.m.get("item_slots") and p.uuid not in no_items:
                wanted.append((p.uuid, p.id, p.m["item_slots"]))
        cat = self.catalog()
        owners = {u: e["owner"] for u, e in (cat.known if cat else {}).items() if e.get("owner")}
        slots = itemslots.assign(itemslots.load_registry(self.slots_path, self.v1_item_uuid(patches, cat)), wanted,
                                 taken, live, owners, ext=ext_ids)
        if slots.problem:   # (never numbered from an empty registry: the file is kept, and the start refused)
            for mid, _id, _items in wanted:
                slots.mod_error(mid, "it adds items, and %s" % self.slots_problem(slots))
        if wanted and (not fork_content if fork_files else not self.redirects_ready()):   # (its tables are new files
            # in official DLC packages: the HoD proxy serves them, or an OpenHoD build whose stamp lists content rows)
            for mid, _id, _items in wanted:
                slots.mod_error(mid, "it adds items, whose tables are new files in official DLC packages, which this "
                                     "OpenHoD build doesn't serve (a newer OpenHoD build does)" if fork_files else
                                "it adds items, whose tables only the HoD proxy's file redirects can serve (not in "
                                "this tools' proxy yet)")
        for _ in range(3):   # (a mod that can't be on leaves its numbers as placeholders: the hosts again without it)
            itemslots.drop_errors(slots)
            before = set(slots.errors)
            itemslots.plan_hosts(slots, stack, made, fork_content if fork_files else self.redirects_new_folders())
            # (an OpenHoD build's content rows add new folders in a package too: files_vfs.cpp BuildTree)
            if set(slots.errors) == before:
                break
        itemslots.drop_errors(slots)
        return slots

    def mod2_start(self, cfg, found, saved, stack, left_out):
        """This scan's format 2 mods (mod2check.Start: which fit the game, clashes, select voices), None when the list has
        none. left_out: the mods an earlier pass found can't be on."""
        mods = [(it[0], bool(saved.get(it[0].id, {}).get("enabled"))) for _, broken, it in found if not broken]
        if not any(p.m.get("mod2") for p, _on in mods):
            return None
        env = mod2check.Env(cfg.get("exe"), self.fork_serves_files(cfg), lambda f: self.fork_has(cfg, f), self.seatless(cfg),
                            stack.dlc_folder)
        return mod2check.Start(env, mods, left_out)

    def mod2_numbers(self, cfg, mod2, slots, found, saved, stack):
        """The format 2 mods' items into slots, after the format 1 mods' (mod2check.Start.number)."""
        patches = [it[0] for _, broken, it in found if not broken]
        declared = [t for p in patches if saved.get(p.id, {}).get("enabled") for t in itemslots.declared_tables(p.m, p.id)]

        def registry():
            reg = slots.registry or itemslots.load_registry(self.slots_path, self.v1_item_uuid(patches, self.catalog()))
            bad = next((x for x in (slots, reg) if getattr(x, "problem", "")), None)
            return reg, self.slots_problem(bad) if bad is not None else ""
        mod2.number(slots, registry, stack, declared, self.fork_has(cfg, itemslots.EXT_FEATURE))

    @staticmethod
    def char_layouts(found, saved, slots, any_size=True):
        """This start's character layouts (hodlib/charlayout.py merged) from the "character_layout" blocks of the mods
        that are on: a mod whose slot groups clash with another's gets slots.errors (it is then incompatible, its items
        out too), a passed-over set count a note. any_size False: the OpenHoD build reads only small layouts (its stamp
        lacks charlayout.FEATURE), so a mod with a bigger one is incompatible too. -> [{"character", "sets", "groups"?, "pages"?}]
        (hodmods\\items.json)."""
        mods = [(item[0].uuid, item[0].m["title"], item[0].m["character_layout"]) for _, broken, item in found
                if not broken and saved.get(item[0].id, {}).get("enabled") and item[0].m.get("character_layout")
                and item[0].uuid not in slots.errors]
        big = {} if any_size else {mu: why for mu, _t, cl in mods for why in [charlayout.past_old_builds(cl)] if why}
        if big:
            for mu, why in big.items():
                slots.mod_error(mu, why)
            itemslots.drop_errors(slots)
            mods = [m for m in mods if m[0] not in big]
        if not mods:
            return []
        layouts, notes, errors = charlayout.merged(mods)
        if errors:
            for mu, why in errors.items():
                slots.mod_error(mu, why)
            itemslots.drop_errors(slots)
            layouts, notes, _e = charlayout.merged([m for m in mods if m[0] not in errors])
        for mu, lines in notes.items():
            slots.notes.setdefault(mu, []).extend(lines)
        return layouts

    @staticmethod
    def start_layouts(act):
        """The layouts of this start (hodmods\\items.json): charlayout.merged over the mods that go in (act: active's
        list), never a mod that is on but left out (incompatible for any reason). The scan's char_layouts already made a
        mod whose groups clash incompatible, so none is refused here."""
        mods = [(m["patch"].uuid, m["patch"].m["title"], m["patch"].m["character_layout"]) for m in act
                if m.get("patch") is not None and m["patch"].m.get("character_layout")]
        return charlayout.merged(mods)[0] if mods else []

    @staticmethod
    def v1_item_uuid(patches, cat):
        """How a v1 registry key "<mod id>/<item id>" migrates (ITEM_SLOTS §6, legacy D5): the stored or frozen UUID of
        that item of the mod here with that id, else the catalog's item with that old name, else itemslots.v1_uuid."""
        here = {(p.id, it["kind"], it["id"]): it["uuid"] for p in patches for it in p.m.get("item_slots") or []}

        def fn(mod_id, kind, item_id):
            if (mod_id, kind, item_id) in here:
                return here[(mod_id, kind, item_id)]
            try:
                u = cat.resolve_legacy(kind, "%s/%s" % (mod_id, item_id)) if cat else None
            except identity.IdentityError:
                u = None
            return u or itemslots.v1_uuid(mod_id, kind, item_id)
        return fn

    @staticmethod
    def item_step(stack, slots, on_ids, icon_cells=None, mod2=None):
        """The loader's own step "Item slots" after the last mod: the tables and text of the items of the mods that are
        on (on_ids: their UUIDs; the slots of the others are placeholders), committed to the stack. A problem is kept
        in stack.item_error (the start stops on it: before_start). icon_cells: {mod uuid: {icon id: cell}}, this
        start's cells of the icons an item's "set" names ({"icon": id}, hodmod item "icon_sets"). mod2: this scan's
        format 2 mods (mod2check.Start) or None: their martial arts go into the same files."""
        stack.item_error = None
        for key, it in list(slots.items.items()):
            if not it.get("icon_sets") or slots.owner.get(key) not in on_ids:
                continue
            cells = (icon_cells or {}).get(slots.owner[key]) or {}
            missing = [iid for _n, iid in it["icon_sets"] if iid not in cells]
            if missing:
                stack.item_error = "the item %s names the icon %s, which its mod doesn't put on a sheet with these " \
                                   "options" % (it["id"], missing[0])
                return
            sets = [list(f) for f in it["set"]]
            for n, iid in it["icon_sets"]:
                sets[n][2] = cells[iid]
            slots.items[key] = dict(it, set=sets)   # (a copy: the manifest keeps the tested cells)
        for key in [k for k in slots.at if slots.owner.get(k) not in on_ids]:
            del slots.at[key]
            del slots.items[key]
            slots.owner.pop(key, None)
        for seg in slots.segments:
            seg["keys"] = {i: k for i, k in seg["keys"].items() if k in slots.at}
        if not slots.at:
            return
        try:
            files = itemslots.build(slots, stack.get)
            if mod2:
                files.update(mod2.martial_files(slots, lambda t: files[t] if t in files else stack.get(t), stack.original,
                                                on_ids))
        except (itemslots.ItemError, ValueError, IndexError, struct.error) as e:
            stack.item_error = "the added items' tables can't be made: %s" % e
            return
        clash = sorted(t for t in files if t in stack.by and not itemslots.composes(t))   # (banks, base-only tables)
        if clash:
            stack.item_error = "%s makes %s itself, where the Mod Loader puts the added items' table: turn it off" % (
                stack.titles.get(stack.by[clash[0]][-1], stack.by[clash[0]][-1]), clash[0])
            return
        stack.commit(itemslots.STEP_ID, {"plan": {"files": files, "overlays": itemslots.step_overlays(files)}},
                     itemslots.STEP_TITLE)

    @staticmethod
    def enemy_records(dlc_root):
        """((enemy UUID, record name), ...) of the mods' enemies in the installed levels, in order."""
        from hodlib import customenemies
        out = set()
        for d in os.listdir(dlc_root) if dlc_root and os.path.isdir(dlc_root) else ():
            if not d.endswith((".old", ".tmp")):
                out.update((o["enemy"], o["game_name"]) for o in customenemies._installed_enemies(os.path.join(dlc_root, d))
                           if isinstance(o.get("enemy"), str) and isinstance(o.get("game_name"), str))
        return tuple(sorted(out))

    def shared_wants(self, mods, short_art, looks=False, dlc_root=None):
        """[(mod entry, sharedpack.Want)] of the format 2 mods that are on and have something in the shared package, in
        load order. mods: the scan's list; short_art: the chosen game lists charmodules.ART_NAMES; looks: it
        lists mod2check.LOOKS; dlc_root: the content folder, whose levels say which records the mods' enemies have."""
        out, records = [], None
        for m in self.active(mods):
            p = m["patch"]
            mod = p.m.get("mod2")
            if mod and sharedpack.needs_package(mod):
                res = self.resources_of(p)
                foes = {d.enemy.uuid for d in mod.drops if d.enemy.source != "game"}
                if foes and records is None:
                    records = self.enemy_records(dlc_root)
                out.append((m, sharedpack.Want(mod, p.files, p.sha256, res,
                                               tuple(sorted(res.values().items())) if res else (), short_art, looks,
                                               tuple(r for r in records or () if r[0] in foes))))
        near = sharedpack.apart([w.mod for _m, w in out], mod2check.format1_characters(
            [m["patch"].m for m in mods if m["enabled"] and m.get("patch")]))   # (as mod2_start counts them)
        return [(m, dataclasses.replace(w, apart=near)) for m, w in out] if near else out

    def shared_stale(self, mods, stack):
        """Whether the installed shared package isn't the one of the format 2 mods that are on: another set, order or
        version of them, one left out, or item numbers a format 1 mod has now; another number of a format 1 mod's item that a
        character of theirs names; or made for a build with other art names."""
        from hodlib import charmodules
        has = stack.mod2.env.has if stack.mod2 else lambda _f: False
        wants = [w for _m, w in self.shared_wants(mods, has(charmodules.ART_NAMES), has(mod2check.LOOKS),
                                                        stack.dlc_root)]
        if not wants:
            return False
        folders = mod2check.shared_folders(stack.dlc_root)
        info = sharedpack.read_info(folders[0]) if len(folders) == 1 else {}
        return info.get("want") != sharedpack.signature(wants) or \
            {w.mod.uuid for w in wants} != {x[0] for x in info.get("mods") or []} or \
            (any(w.mod.items for w in wants) and not stack.mod2.from_package) or sharedpack.looks_stale(info, stack) or \
            (info.get("others") or {}) != sharedpack.other_ids(sharedpack.others(wants, stack.slots))

    def list(self, cfg):
        return self.scan(cfg)[0]

    @staticmethod
    def describe(p, plan=None):
        """What a mod changes, in words: from its plan for this game (its options and build) when it has one."""
        if plan:
            modules, code, overlays = sorted(plan["modules"]), len(plan["early"]) + len(plan.get("early_lib") or []), plan["overlays"]
        else:
            ws = [w for g in p.m["groups"] for w in g["writes"]]
            modules = sorted({w["target"]["module"] for w in ws if w["target"]["kind"] == "guest-module"})
            code = sum(1 for w in ws if w["target"]["kind"].startswith("host-"))
            overlays = p.m["overlays"]
        out = ["values in %s while the game runs" % m for m in modules]
        if p.m.get("item_slots"):   # (hodlib/itemslots.py: numbered by the Mod Loader at each start)
            by = {}
            for it in p.m["item_slots"]:
                by.setdefault(it["kind"], []).append(it["text"]["en"][0] if isinstance(it["text"]["en"][0], str)
                                                     else it["id"])
            out.append("adds %s (the Mod Loader gives them free numbers and makes their tables and text while it is "
                       "on)" % "; ".join("%s %s" % (k if len(v) == 1 else k + "s", ", ".join(v)) for k, v in by.items()))
        if p.m.get("mod2"):   # (a format 2 mod: items by kind, in the shared package; no seats, whether or not it has a plan)
            by = {}
            for it in p.m["mod2"].items:
                by.setdefault(it.kind, []).append(it.name.get("en") or it.id)
            if by:
                out.append("adds %s (OpenHoD: in the shared package, numbered by the Mod Loader)" % "; ".join(
                    "%s %s" % (k if len(v) == 1 else k + "s", ", ".join(v)) for k, v in by.items()))
        if p.m.get("character_layout"):   # (hodlib/charlayout.py: read by OpenHoD builds only)
            out.append("gives %d character%s more skill sets, slots or weapon category pages (OpenHoD only)" % (
                len(p.m["character_layout"]), "" if len(p.m["character_layout"]) == 1 else "s"))
        if p.m.get("characters") and ((plan or {}).get("seatless") is not None or p.m.get("mod2")):   # (OpenHoD "char-modules": no seat; a format 2 mod never has one)
            out.append("adds the character%s %s (OpenHoD: no character seat and no 4-character limit; at most 4 mod "
                       "characters play in one stage)" % ("s" if len(p.m["characters"]) > 1 else "", ", ".join(
                           c["name"] or identity.short(c["uuid"]) for c in p.m["characters"])))
        elif p.m.get("characters"):   # (hodlib/charseats.py: seated at ids 12-15 at each start)
            at = (plan or {}).get("seats") or {}
            out.append("adds the character%s %s (the Mod Loader gives each a character id 12-15 at every start)" % (
                "s" if len(p.m["characters"]) > 1 else "", ", ".join(
                    (c["name"] or identity.short(c["uuid"])) + (" (id %d on this start)" % at[c["uuid"]]
                                                               if c["uuid"] in at else "")
                    for c in p.m["characters"])))
        if (plan.get("survival_arena") if plan else p.m.get("survival_arena")):
            out.append("Survival plays the installed chapter that is a Survival arena, in place of its own stage (keep "
                       "the Mod Loader open while you play; online, each machine plays its own arena)")
        elif plan and plan.get("fork_survival_arena"):   # (OpenHoD: its stage start in source plays it, survivalarena.h)
            out.append("Survival plays the installed chapter that is a Survival arena, in place of its own stage, which "
                       "this OpenHoD build does in its stage start (online, each machine plays its own arena)")
        elif plan and plan.get("survival_chapters"):
            out.append(hodmod.SURVIVAL_CHAPTERS_WHY)
        if (plan.get("stage_time") if plan else p.m.get("stage_time")):
            out.append("the time limit of the chapters that ask for their own, set as each of their stages starts "
                       "(keep the Mod Loader open while you play; other chapters keep 30:00)")
        elif plan and plan.get("fork_stage_time"):   # (OpenHoD: its stage start in source reads them, stagetime.h)
            out.append("the time limit of the chapters that ask for their own, which this OpenHoD build sets as each "
                       "of their stages starts (other chapters keep 30:00)")
        elif p.m.get("mod2") and p.m["mod2"].levels.time_limit:   # (format 2 "levels", the mod not on yet)
            out.append("the time limit of the chapters that ask for their own, which OpenHoD sets as each of their "
                       "stages starts (other chapters keep 30:00)")
        if p.m.get("mod2") and p.m["mod2"].levels.music_zones:   # (OpenHoD checks the zones itself: musiczones.h)
            out.append("the music zones of the chapters that need it: walking into one switches the music")
        feats = plan.get("features") if plan else [f["id"] for f in p.m.get("features") or []]
        if "collision-shapes" in (feats or []):
            out.append("half and quarter collision blocks in the levels that use them (the HoD proxy next to the game "
                       "runs them, from the next start)")
        for f in feats or []:
            if hodmod.FEATURES.get(f) == hodmod.HUB_VAR:
                out.append({"nathan-dss": "Nathan's Dual Set-up System (his card pairs' attacks, summons and menus)",
                            "card-icon": "the card icon on the equipment screen's Enchanted row",
                            "hidden-warp": "warp mirrors that work but are not drawn, in the levels that hide them",
                            "pad-message-box": "the gamepad answering the game's message boxes (A Yes, B No)"
                            }.get(f, f) +
                           " (run by the HoD proxy next to the game, from the next start)")
        if "kinds" in (feats or []) and (p.m.get("behaviour") or {}).get("kinds"):   # (engine kinds, hodlib/kinds.py)
            k = p.m["behaviour"]["kinds"]
            what = []
            if k.get("collision_shapes"):
                what.append("%d collision shape%s for levels to use (%s)" % (
                    len(k["collision_shapes"]), "" if len(k["collision_shapes"]) == 1 else "s",
                    ", ".join(s["name"] for s in k["collision_shapes"])))
            if k.get("gimmick_tags"):
                what.append("warp mirror tags %s" % ", ".join(t["tag"] for t in k["gimmick_tags"]))
            if k.get("menu_icons"):
                own = {c["uuid"]: c.get("name") or "of its own" for c in p.m.get("characters") or []}   # (by UUID: OpenHoD)
                what.append("menu icons for characters %s" % ", ".join(
                    own.get(c, str(c)) if not isinstance(c, dict) else c.get("name") or "of its own"
                    for i in ((plan or {}).get("behaviour") or {}).get("menu_icons") or k["menu_icons"]
                    for c in i["characters"]))
            if k.get("menu_labels"):
                what.append("equipment list headers %s" % ", ".join('"%s"' % i["text"] for i in k["menu_labels"]))
            out.append("; ".join(what) + " (run by the HoD proxy next to the game, from the next start)")
        heads = [t.langs["en"] for c in p.m["mod2"].characters + p.m["mod2"].character_changes
                 for t in c.slot_names.values()] if p.m.get("mod2") else []
        if heads:
            out.append("headers of its own in the equipment list (%s)" % ", ".join('"%s"' % t for t in heads))
        if "behaviour" in (feats or []) and p.m.get("behaviour"):
            out.append("runs its scripts (%s) in the HoD proxy's behaviour engine, where they can use only its API "
                       "(from the next start)" % ", ".join(
                           "%s, %s" % (x["id"], "Lua" if x["kind"] == "lua" else "WebAssembly")
                           for x in p.m["behaviour"]["scripts"]))
        made = [o for o in overlays if o["build"] and o["build"]["kind"] in hodmod.RESOURCE_RECIPES]
        if made:   # (dozens of sprite pages: told as one line)
            uniq = {}
            for o in made:   # (no plan: a file made with and without an optional source is listed twice, told once)
                uniq.setdefault(o["target"], o)
            # (made without an optional source: the converter's own art, not from the player's game; a plan holds only
            # these when the source was not given)
            gen = [o for o in made if any(k.startswith("res.") and v == "absent" for k, v in o["if"])]
            from_src = [o for o in made if not any(k.startswith("res.") and v == "absent" for k, v in o["if"])]
            caps = {hodmod.recipe_capability(o["build"]["kind"], o["build"]["params"]) for o in from_src}
            fallback = " and ".join(sorted({resrecipes.fallback_note(o["build"]["kind"], o["build"]["params"])
                                            for o in gen} - {None})) or "the mod's own art"   # (the mod's words, A8)
            srcs = []
            if "sotn-convert" in caps:
                srcs.append("your own Symphony of the Night disc")
            if "ooe-convert" in caps:
                srcs.append("your own Order of Ecclesia ROM" + (
                    "" if plan else " (when you give it; without it, %s)" % fallback
                    if gen else " (when you give it)"))
            if "pc98-convert" in caps:
                srcs.append("your own Rusty (PC-98) hard-disk image")
            if "rks-convert" in caps:
                srcs.append("your own installed Rosenkreuzstilette (Steam)")
            if "oos-convert" in caps:
                srcs.append("your own Castlevania: Order of Shadows (J2ME) .jar")
            if "pcgame-convert" in caps:
                srcs.append("your own installed Touhou Luna Nights or Gestalt (Steam)")
            if "csplus-convert" in caps:
                srcs.append("your own installed Cave Story+ (Steam)")
            if "lamulana-convert" in caps:
                srcs.append("your own installed La-Mulana (Steam)")
            if "inti-convert" in caps:
                srcs.append("your own installed Bloodstained: Curse of the Moon, Curse of the Moon 2, Grim Guardians: "
                            "Demon Purge or Gal Guardians: Servants of the Dark (Steam; the Mod Loader offers "
                            "Steamless, an optional download, to find its file keys)")
            if "dos-convert" in caps:
                srcs.append("your own Dawn of Sorrow ROM")
            if "por-convert" in caps:
                srcs.append("your own Portrait of Ruin ROM")
            for cap, game in (("cv1-convert", "Castlevania"), ("cv2-convert", "Castlevania II"),
                              ("cv3-convert", "Castlevania III")):
                if cap in caps:
                    srcs.append("your own %s (NES) ROM" % game)
            if "cotm-convert" in caps:
                srcs.append("your own Circle of the Moon ROM")
            if "hodis-convert" in caps:
                srcs.append("your own Harmony of Dissonance ROM")
            if "aos-convert" in caps:
                srcs.append("your own Aria of Sorrow ROM")
            if plan and gen:   # (the optional ROM was not given: the converter's own art)
                # (sprites made only from the ROM, with no stand-in without it: Glyphs' Arma Custos, p_acx00.opd. The
                # HoD proxy then draws nothing for them, "no art (... is not there)": PLAYER_LOG_2026-12-02.md)
                absent = {k for o in gen for k, v in o["if"] if k.startswith("res.") and v == "absent"}
                stand_in = {o["target"] for o in p.m["overlays"] if any((k, "absent") in o["if"] for k in absent)}
                none = sorted({os.path.basename(o["target"]) for o in p.m["overlays"]
                               if o["target"].lower().endswith(".opd") and o["target"] not in stand_in
                               and any((k, "ready") in o["if"] for k in absent)})
                srcs.append("%s (no Order of Ecclesia ROM given: give it in the mod's settings, the gear, for the "
                            "original art%s)" % (fallback, "; without it %s %s no art at all, so nothing is drawn for "
                                                 "%s" % (", ".join(none), "has" if len(none) == 1 else "have",
                                                         "it" if len(none) == 1 else "them") if none else ""))
            src = " and ".join(srcs + ["game files"])
            new = sum(1 for o in uniq.values() if o.get("new"))
            out.append("%d game files made from %s while it is on "
                       "(%d new ones, %d of the game's own changed: %s; the game's own files never change on disk: "
                       "the HoD proxy hands the game the mod's versions only while it is on)" % (
                           len(uniq), src, new, len(uniq) - new,
                           ", ".join(sorted({t.rsplit("/", 1)[0] + "/" for t in uniq}))))
            overlays = [o for o in overlays if o not in made]
        if code:
            out.append("%d small change%s to the game's program code while it runs" % (code, "" if code == 1 else "s"))
        seen = set()
        for o in overlays:
            if o["target"] in seen:   # (several steps of one mod on one file: said once)
                continue
            seen.add(o["target"])
            if o.get("new"):   # (a file the game doesn't have, served beside its own while the mod is on)
                out.append("a new game file %s while it is on (made from your own copy of %s; gone when it is off)" %
                           (o["target"], o["build"]["params"].get("from", "the game's files")))
                continue
            out.append("the game file %s while it is on (%s; the game's own goes back when it is off)" %
                       (o["target"], "made from your own copy" if o["build"] else "the mod's own file"))
        return out

    @staticmethod
    def public(mods):
        """The list as the page shows it: without the mods that are part of the game."""
        return [dict({k: v for k, v in m.items() if k not in ("patch", "check", "kit_names", "built_in")}, order=i)
                for i, m in enumerate(m for m in mods if not m.get("built_in"))]

    @staticmethod
    def active(mods):
        """The mods to apply at the next start: on, and fitting the game (compatible, or potentially so)."""
        return [m for m in mods if m["enabled"] and m["status"] in ("compatible", "potential") and (m.get("check") or {}).get("plan")]

    # ------------------------------------------------------------ changes from the page
    def planned(self, cfg, changes, order):
        """The stored state with the page's plan on it: changes {id: {"enabled", "options"}}, order [ids, top first]."""
        if not isinstance(changes, dict) or (order is not None and not (
                isinstance(order, list) and all(isinstance(x, str) for x in order))):
            raise hodmod.PatchError("changes: {mod id: {enabled, options}}; order: [mod ids]")
        mods = {m["id"]: m for m in self.list(cfg) if not m.get("broken")}
        new = {k: dict(v) for k, v in self.saved().items()}
        for mid, ch in changes.items():
            if (mods.get(mid) or {}).get("built_in"):   # (part of the game: nobody turns it on or off)
                continue
            if mid not in mods or not isinstance(ch, dict):
                raise hodmod.PatchError("%s is not in the list" % mid)
            s = new.setdefault(mid, {})
            if ch.get("options") is not None:
                if not isinstance(ch["options"], dict):
                    raise hodmod.PatchError("options: {option: value}")
                s["options"] = mods[mid]["patch"].option_values(ch["options"])
            if ch.get("enabled") is not None:
                s["enabled"] = bool(ch["enabled"])
        if order is not None:
            for i, mid in enumerate(x for x in order if x in mods):
                new.setdefault(mid, {})["order"] = i
        return new

    def apply(self, cfg, changes, order, running=False):
        """Store the page's plan; with the game closed, the game files as the mods that are on make them. -> notes."""
        new = self.planned(cfg, changes, order)
        trial, stack = self.scan(cfg, new)
        for m in trial:
            if m["id"] in changes and changes[m["id"]].get("enabled") and m["status"] in ("incompatible", "needs-files",
                                                                                        playerhost.STATUS):
                raise hodmod.PatchError("%s can't be turned on: %s" % (m["title"], m["reason"]))
        clash = hodmod.conflicts([m["patch"] for m in self.active(trial)], builtinmods.met(cfg.get("exe")))
        if clash:
            raise hodmod.PatchError("; ".join("%s %s" % c for c in clash))
        was = {k: bool(v.get("enabled")) for k, v in self.saved().items()}
        backing = [m for m in trial if m["id"] in changes and changes[m["id"]].get("enabled") and not was.get(m["id"])
                   and "saves" in (m.get("backup") or [])]
        notes = []
        if backing:   # (each time such a mod goes on: the saves as they are, before it changes anything)
            if running:
                raise hodmod.PatchError("close the game first: %s backs up your saves before it is turned on"
                                        % ", ".join(m["title"] for m in backing))
            where = self.backup_saves(cfg, backing[0]["id"])
            notes.append("your saves were backed up to %s (%s)" % (where, ", ".join(m["title"] for m in backing))
                         if where else "no save to back up was found (%s)" % ", ".join(m["title"] for m in backing))
        if running:   # (a mod whose code changes go in as the game starts: the running game keeps what it started with)
            old = self.saved()
            def fixed(m):   # (what the running game took at its start: code, values for its modules, proxy features)
                plan = (m.get("check") or {}).get("plan") or {}
                return bool(plan.get("early") or plan.get("early_lib") or plan.get("modules") or plan.get("features")
                            or plan.get("files"))   # (files: the HoD proxy's table of this start)
            late = [m["title"] for m in trial if m["id"] in changes and fixed(m)
                    and (new.get(m["id"], {}).get("enabled") or old.get(m["id"], {}).get("enabled"))
                    and (bool(new.get(m["id"], {}).get("enabled")) != bool(old.get(m["id"], {}).get("enabled"))
                         or m["patch"].option_values(old.get(m["id"], {}).get("options"))
                         != m["patch"].option_values(new.get(m["id"], {}).get("options")))]
            if late:
                notes.append("%s: the running game keeps what it started with; the change takes effect when the game "
                             "is next started from the Mod Loader" % ", ".join(late))
        self._store("hodmods.json", new)
        self.save_slots(stack)
        if running:   # (the game's own files are put back only while the game is closed)
            files = self.game_files(cfg)
            if files and files.records():
                return notes + ["the game's own files an older Mod Loader replaced are put back when the game is "
                                "closed (at the next start from the Mod Loader at the latest)"]
            return notes
        return notes + self.restore_files(cfg)

    def backup_saves(self, cfg, why):
        """Copy every profile's save folder to loader_data/save_backups/<time>_<why>/<profile>/... -> that folder, or
        None when the game has no save yet."""
        found = self._saves(cfg) if self._saves else []
        if not found:
            return None
        dst = os.path.join(self.save_backups, "%s_%s_%s" % (time.strftime("%Y%m%d-%H%M%S"), why, uuid.uuid4().hex[:4]))
        for name, folder in found:
            shutil.copytree(folder, os.path.join(dst, *name.replace("\\", "/").split("/")))
        return dst

    def add(self, data, name=""):
        """Add a mod file. A new version of an added mod (one UUID, one id) replaces it. Refused (§12 D1): a mod with
        the id of a mod here that has another UUID (two different mods: the mod file, its resources folder and its
        touches tags go by id), naming both; a mod with the UUID of a mod here under another id; a mod that comes with
        the tools, unless it is an update of one (the tools' record, shippedmods: the shipped uuid and id, a higher
        version than the one in use, nothing privileged the shipped version doesn't have). An update goes in the added
        mods' folder like any added mod (a tools update never overwrites it) and is used in the built-in's place."""
        try:
            p = hodmod.Patch(data, self.frozen())
        except (hodmod.PatchError, OSError, MemoryError):
            raise
        except Exception as e:  # noqa: BLE001  (as _patch)
            raise hodmod.PatchError("the file is damaged or badly made (%s: %s)" % (type(e).__name__, e)) from e
        if DEVICE_RE.match(p.id):
            raise hodmod.PatchError("id: %s is a name Windows keeps for itself; the mod needs another id" % p.id)
        if p.id == mod2check.SHARED_ID:
            raise hodmod.PatchError("%s can't be added: its id %s is the Mod Loader's own package" % (p.m["title"], p.id))
        why = luacheck.problem(p)   # (the engine's own Lua 5.4 loads each script without running it: luac -p, Dana's
        if why:                     # request 6; skipped when the tools have no hodluac.exe)
            raise hodmod.PatchError("%s can't be added: %s" % (p.m["title"], why))
        if self.game and builtinmods.is_built_in((self.game() or {}).get("exe"), p.id, p.uuid):
            raise hodmod.PatchError("%s is %s" % (p.m["title"], builtinmods.WHERE_ARENA if p.uuid == builtinmods.ARENA else builtinmods.WHERE))
        rec = self.shipped()
        if shippedmods.is_folded(p.id, p.uuid) and not (rec and p.id in rec):
            raise hodmod.PatchError("%s is part of %s now, which comes with the tools: turn that on instead"
                                    % (p.m["title"], shippedmods.FOLDED_INTO))
        if rec is not None:
            other = next((i for i, e in sorted(rec.items()) if e["uuid"] == p.uuid and i != p.id), None)
            if other:
                raise hodmod.PatchError("%s comes with the tools already, under the id %s (this one: %s): an update of a "
                                        "mod that comes with the tools keeps its id" % (p.m["title"], other, p.id))
            if p.id in rec:
                why = shippedmods.update_problem(p.m, rec[p.id], p.m["title"])
                now = next((q for q in [self.patch_of(p.id)] if q and q.uuid == p.uuid), None)
                if not why and now and now.m["version"] >= p.m["version"]:
                    why = ("version %d of %s is in use already (this one is version %d): an update must have a higher "
                           "version" % (now.m["version"], now.m["title"], p.m["version"]))
                if why:
                    raise hodmod.PatchError(why)
        if not (rec and p.id in rec):   # (Dana's mods the tools no longer ship: shippedmods.FORMER, their uuids and powers)
            other = next((i for i, e in sorted(shippedmods.FORMER.items()) if e["uuid"] == p.uuid and i != p.id), None)
            if other:
                raise hodmod.PatchError("%s is one of Dana's mods, whose id is %s (this one: %s): another version of it "
                                        "keeps its id" % (p.m["title"], other, p.id))
            if shippedmods.is_former(p.id, p.uuid):
                why = shippedmods.former_problem(p.m, p.m["title"])
                if why:
                    raise hodmod.PatchError(why)
        stamp, older = self._templates_stamp(), []   # (older: this mod's file put here by hand under another name)
        for path, builtin in self.listing():
            if builtin and rec is not None:   # (the tools' own folder: by the record, above)
                continue
            try:
                q = self._patch(path, stamp)
            except (hodmod.PatchError, OSError):
                continue
            if builtin and q.uuid == p.uuid:
                raise hodmod.PatchError("%s comes with the tools already" % p.m["title"])
            if q.id == p.id and q.uuid != p.uuid:
                raise hodmod.PatchError(
                    "%s can't be added: its id %s is the id of %s, a different mod %s (another uuid: %s, not %s). Two "
                    "mods can't share an id: ask the author of the new one to give it another" % (
                        self.who(p), p.id, self.who(q), "that comes with the tools" if builtin else "already added",
                        identity.short(p.uuid), identity.short(q.uuid)))
            if q.uuid == p.uuid and q.id != p.id:
                raise hodmod.PatchError("%s is another version of %s, which is added under the id %s (this one: %s): "
                                        "remove that one first" % (p.m["title"], q.m["title"], q.id, p.id))
            if not builtin and q.uuid == p.uuid:
                older.append(path)
        os.makedirs(self.user_dir, exist_ok=True)
        dst = os.path.join(self.user_dir, p.id + hodmod.EXT)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
        for path in older:   # (the first file of an id by name is the one used: it would stay in this one's place)
            if os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(dst)):
                os.remove(path)
        # (hod.* names this engine doesn't have: a warning only, luanames.py; the page shows the first ones)
        return {"id": p.id, "title": p.m["title"], "update": bool(rec and p.id in rec),
                "name_warnings": luanames.check(luacheck.lua_scripts(p))}

    def remove_update(self, cfg, mod_id, running=False):
        """Delete the added update of a mod that comes with the tools: the shipped version is used again (its saved
        settings, save data and item numbers stay: one id, one uuid). -> (title, notes)."""
        u = self.layout()[2].get(mod_id)
        if not u or not u["added"] or u.get("former"):   # (one of Dana's mods: no shipped version to go back to)
            raise hodmod.PatchError("that mod has no added update")
        j = self.jobs.view(mod_id)
        if j and j["state"] == "running":
            raise hodmod.PatchError("the Mod Loader is taking files out for that mod: stop it first")
        title = self._patch(u["file"]).m["title"]
        os.remove(u["file"])
        return "the update of %s (version %d)" % (title, u["version"]), ([] if running else self.restore_files(cfg))

    @staticmethod
    def who(p):
        """A mod as a message names it: its title and author."""
        return "\"%s\"%s" % (p.m["title"], " by %s" % p.m["author"] if p.m["author"] else "")

    @staticmethod
    def links_for_page(p, key, legacy_key, uuids):
        """depends / conflicts_with as the page checks them (mod ids): the id of each mod here with that UUID, else the
        name the entry gives (no mod here has it, so it is never on); a mod without them: its requires / conflicts ids
        (legacy names, identity.LEGACY_NAMES)."""
        if p.m.get(key) is None:
            return list(p.m[legacy_key]) if identity.legacy_allowed() else []
        return [uuids[d["uuid"]].id if d["uuid"] in uuids else "%s (not added)" % hodmod.link_name(d)
                for d in p.m[key] if not d.get("optional")]   # (never a mod id: ids have no spaces)

    def frozen(self):
        """The catalog's frozen migration UUIDs ({file sha256: {entry path: uuid}}), read again when the file changes;
        the last ones read while it can't be (another tool writing it), none when there is no catalog."""
        cat = self.catalog()
        return cat.frozen if cat else {}

    def catalog(self):
        """The catalog (identity.Catalog, loader_data/identity.json), read again when the file changes; the last one
        read while it can't be (another tool writing it), None when there is none. Read only: writes go through
        Catalog.update."""
        try:
            st = os.stat(self.identity_path)
        except OSError:
            return self._frozen[1]
        key = (st.st_size, st.st_mtime_ns)
        if self._frozen[0] != key:
            try:
                self._frozen = (key, identity.Catalog.load(self.identity_path))
            except identity.IdentityError:
                pass
        return self._frozen[1]

    def remember(self, patches):
        """Record the mods (their items and packages) in the catalog: each UUID with its kind, name, owner and old
        name id (D5: legacy references resolve through it), and a migrated one frozen by the file's sha256, so it holds
        once name-based migration is switched off. Once per mod file version and run; a catalog that can't be written
        now is tried again at the next scan."""
        todo = [p for p in patches if p.sha256 not in self._remembered]
        if not todo:
            return

        def fn(c):
            for p in todo:
                for e in p.identities():
                    try:
                        c.see(e["uuid"], e["kind"], e["name"], owner=e["owner"], migrated=e["from"] != "stored",
                              version=p.m["version"] if e["kind"] == "mod" else None, legacy_id=e["legacy_id"])
                        if e["from"] == "migrated":
                            c.freeze(p.sha256, e["path"], e["uuid"])
                    except identity.IdentityError:   # (a UUID copied onto another thing: not recorded, the rest is)
                        continue
        try:
            identity.Catalog.update(self.identity_path, fn)
        except (identity.IdentityError, OSError, ValueError):
            return
        self._remembered.update(p.sha256 for p in todo)

    @staticmethod
    def _added_former(m):
        """A listed mod is an added copy of one of Dana's mods the tools no longer ship (shippedmods.FORMER)."""
        u = m.get("update") or {}
        return bool(u.get("former") and u.get("added"))

    def remove(self, cfg, mod_id, running=False, delete_saves=False):
        """Delete an added mod (the game's own files come back where it changed them). -> (title, notes). Its save data
        next to the game save stays (every install on that save uses it) unless delete_saves (the dialog's tick): then
        it goes after the mod, with a copy in <content root>\\hodmods\\_backups first (modstores.delete_mod_saves;
        refused while any game runs: then the save data is kept and a note says so)."""
        if delete_saves:
            m = next((x for x in self.list(cfg) if x["id"] == mod_id and not x.get("broken")), None)
            title, notes = self.remove(cfg, mod_id, running)
            if m and (not m["builtin"] or self._added_former(m)) and m.get("uuid"):
                try:
                    bk = modstores.delete_mod_saves(cfg.get("content_root") or "", m["uuid"])
                except (modstores.StoreError, OSError) as e:
                    return title, ["its save data was kept: %s" % e] + notes
                return title, ((["its save data was deleted (a copy: %s)" % bk] if bk else []) + notes)
            return title, notes
        for m in self.list(cfg):
            if m["id"] != mod_id:
                continue
            if m["builtin"] and not self._added_former(m):   # (an added copy of one of Dana's mods goes like any)
                if (m.get("update") or {}).get("former"):
                    raise hodmod.PatchError("%s is a copy an older version of the tools left in its own mods folder (%s): "
                                            "turn it off, or delete that file by hand" % (m["title"], m["file"]))
                raise hodmod.PatchError("%s comes with the tools: turn it off instead%s" % (m["title"], (
                    " (or remove its update to go back to the version the tools ship)"
                    if (m.get("update") or {}).get("added") else "")))
            if m.get("broken"):   # (a file that can't be read: it goes, with the files taken out for it, unless another
                lid = self.loose_id(m["file"])   # mod file still there has the same id)
                j = self.jobs.view(lid)
                if j and j["state"] == "running":
                    raise hodmod.PatchError("the Mod Loader is taking files out for %s: stop it first" % m["title"])
                os.remove(m["file"])
                if not self.id_still_there(lid):
                    resources.delete_all(self.user_dir, lid)
                    saved = self.saved()
                    if saved.pop(lid, None) is not None:   # (added again, it starts off like any new mod)
                        self._store("hodmods.json", saved)
                return m["title"], []
            j = self.jobs.view(mod_id)
            if j and j["state"] == "running":
                raise hodmod.PatchError("the Mod Loader is taking files out for %s: stop it first" % m["title"])
            os.remove(m["file"])
            if not self.id_still_there(mod_id):   # (its files from your own games go with it)
                resources.delete_all(self.user_dir, mod_id)
                self.jobs.clear(mod_id)
            saved = self.saved()
            saved.pop(mod_id, None)
            self._store("hodmods.json", saved)
            return m["title"], ([] if running else self.restore_files(cfg))
        raise hodmod.PatchError("that mod is not in the list")

    # ------------------------------------------------------------ the game files
    REDIRECT_MARK = b"hodredirects 1"   # (in a HoD proxy build that serves the files mods make: HOD_REDIRECTS)
    # (in a HoD proxy build whose redirects also add new folders, so a new file may go in a folder the game lacks,
    # such as data/item in a DLC package without item tables; proxy builds from 2026-11-23 on. Without it,
    # such a mod stays off)
    NEW_FOLDERS_MARK = b"hodredirects new-folders"
    # (in a HoD proxy build that reads roster.txt and swaps benched characters in on the character-select screen:
    # docs/research/CHARACTER_ROSTER_DESIGN.md §7. Without it, a character mod with no seat is incompatible)
    ROSTER_MARK = b"hodroster 1"
    # (in a HoD proxy build with the "chapters" feature, chapters.h: the records of chapters 33-99 kept beside the save,
    # docs/research/DLC_99_AND_HODPATCH.md §11. Without it no chapter above 32 is installed or started)
    CHAPTERS_MARK = b"hodchapters 1"
    # (in a HoD proxy build with "stage-list-99", stagelist.h: Select a Chapter holds 99 entries, not 32,
    # docs/research/DLC_99_AND_HODPATCH.md §7.2. Without it the chapter list stays at 32 stages)
    STAGELIST_MARK = b"hodstagelist99 1"

    @classmethod
    def _proxy_marks(cls):
        """The redirect marks the tools' HoD proxy carries ({mark bytes}), read once per file version."""
        from hodlib import enemyproxy
        try:
            st = os.stat(enemyproxy.PROXY)
        except OSError:
            return set()
        key = (st.st_size, st.st_mtime_ns)
        if getattr(cls, "_ready_key", None) != key:
            try:
                with open(enemyproxy.PROXY, "rb") as f:
                    b = f.read()
            except OSError:
                return set()
            cls._ready_val = {m for m in (cls.REDIRECT_MARK, cls.NEW_FOLDERS_MARK, modstores.PROXY_MARK,
                                          modstores.PROXY_MARK2, modstores.PROXY_MARK3,
                                          cls.ROSTER_MARK, cls.CHAPTERS_MARK, cls.STAGELIST_MARK) if m in b}
            cls._ready_key = key
        return cls._ready_val

    @classmethod
    def redirects_ready(cls):
        """Whether the tools' HoD proxy serves the files mods make at run time (HOD_REDIRECTS): then no game file is
        ever changed on disk; the game's own stay as they are and the proxy hands the game the mods' versions."""
        return cls.REDIRECT_MARK in cls._proxy_marks()

    @classmethod
    def roster_ready(cls):
        """Whether the tools' HoD proxy has the character roster (ROSTER_MARK): benched characters, roster.txt."""
        return cls.ROSTER_MARK in cls._proxy_marks()

    @classmethod
    def chapters_ready(cls):
        """Whether the tools' HoD proxy has the chapters feature (CHAPTERS_MARK): chapters 33-99 in single player."""
        return cls.CHAPTERS_MARK in cls._proxy_marks()

    @classmethod
    def stagelist_ready(cls):
        """Whether the tools' HoD proxy has "stage-list-99" (STAGELIST_MARK): Select a Chapter holds 99 entries."""
        return cls.STAGELIST_MARK in cls._proxy_marks()

    @classmethod
    def redirects_new_folders(cls):
        """Whether the tools' HoD proxy also adds new folders for new files (NEW_FOLDERS_MARK)."""
        return cls.NEW_FOLDERS_MARK in cls._proxy_marks()

    @staticmethod
    def fork_serves_files(cfg):
        """Whether the chosen game is an OpenHoD build with its own mod host (mod_host_api 2 or later, no HoD proxy asked
        for: enemyproxy.fork_host): its file layer serves HOD_REDIRECTS itself, new folders too (RECOMP_FORK_PLAN.md
        §9c), so mods' game files need no HoD proxy there. The official DLC packages' files (content: rows) only on a
        build that says it serves them (fork_serves_content)."""
        exe = (cfg or {}).get("exe")
        if not exe:
            return False
        try:
            from hodlib import enemyproxy
            return enemyproxy.fork_host(gamepaths.game_exe(exe) or exe)
        except (OSError, ValueError, ImportError):
            return False

    FORK_CONTENT_FEATURE = "content-rows"   # (openhod.json "features": the fork's src/hod/host.h kFeatures)

    @classmethod
    def fork_serves_content(cls, cfg):
        """Whether the chosen game is an OpenHoD build (fork_serves_files) that also serves content: rows, the files of
        official DLC packages, new ones such as item tables too (its stamp lists "content-rows": fork 980fc11 and
        later, files_vfs.cpp MountContent). Older fork builds don't: mods with such files stay off there."""
        return cls.fork_has(cfg, cls.FORK_CONTENT_FEATURE)

    @classmethod
    def fork_has(cls, cfg, name):
        """Whether the chosen game is an OpenHoD build (fork_serves_files) whose stamp lists the feature `name` (the
        fork's src/hod/host.h kFeatures: "content-rows", "behaviour", the hub feature ids it runs, "fields", ...).
        kinds.UUID_ROWS is in no stamp: the program itself is asked."""
        exe = (cfg or {}).get("exe")
        if not exe or not cls.fork_serves_files(cfg):
            return False
        try:
            from hodlib import enemyproxy
            exe = gamepaths.game_exe(exe) or exe
            if name == kinds.UUID_ROWS:
                return enemyproxy.fork_exe_has(exe, kinds.UUID_ROWS_MARK)
            return enemyproxy.fork_has_feature(exe, name)
        except (OSError, ValueError, ImportError):
            return False

    @classmethod
    def any_address_problem(cls, m, cfg):
        """Why the chosen game can't run the enemies and shots of the parsed manifest m that have no slot, or "" (it can,
        or the mod has none)."""
        kit = m.get("enemy_kit") or {}
        if not kit.get("any_address"):   # (a script's enemies without a slot name the kit's: hodmod._module_features)
            return ""
        return cotmkit.any_address_problem(kit["shots"], lambda f: cls.fork_has(cfg, f), cls.fork_serves_files(cfg))

    @classmethod
    def grown_problem(cls, m, plan, cfg):
        """Why the chosen game can't hold all that the parsed manifest m has for the behaviour engine (its sound banks, enemies,
        shots, preloads, behaviour.txt; its rows, data files, spawn and motion lines) and its enemy kit, or "": it has no more
        than older engines take, or the game's stamp lists behaviourmod.GROWN_FEATURE, LISTS_FEATURE, COUNTS_FEATURE, CHAR_FEATURE, HELD_FEATURE and TABLES_FEATURE. plan: the check's (this start's rows), None before there is one."""
        got = (plan or {}).get("behaviour") or {}
        try:
            more = behaviourmod.grown_needs(m["behaviour"], got.get("rows"), got.get("size")) if m.get("behaviour") else []
        except behaviourmod.BehaviourError as e:   # (this start's rows pass a limit every engine has)
            return str(e)
        more += hodmod.kit_grown_needs(m.get("enemy_kit"))
        if more and cls.fork_has(cfg, behaviourmod.GROWN_FEATURE):
            more = []
        lists = behaviourmod.list_needs(m["behaviour"], got.get("rows"), got.get("item_rows") or (),
                                        bool(got.get("characters"))) if m.get("behaviour") else []
        if lists and not cls.fork_has(cfg, behaviourmod.LISTS_FEATURE):
            more += lists
        counts = behaviourmod.count_needs(m["behaviour"]) if m.get("behaviour") else []
        if counts and not cls.fork_has(cfg, behaviourmod.COUNTS_FEATURE):
            more += counts
        chars = behaviourmod.char_needs(m["behaviour"]) if m.get("behaviour") else []
        if chars and not cls.fork_has(cfg, behaviourmod.CHAR_FEATURE):
            more += chars
        held = behaviourmod.held_needs(m["behaviour"], cls.fork_has(cfg, behaviourmod.CHAR_FEATURE)) if m.get("behaviour") else []
        if held and not cls.fork_has(cfg, behaviourmod.HELD_FEATURE):
            more += held
        tables = behaviourmod.table_needs(m["behaviour"]) if m.get("behaviour") else []
        if tables and not cls.fork_has(cfg, behaviourmod.TABLES_FEATURE):
            more += tables
        if not more:
            return ""
        return "it has %s: %s" % (" and ".join(more), "this OpenHoD build takes at most the number in brackets (a newer OpenHoD "
                                   "build has no limit)" if cls.fork_serves_files(cfg) else "only an OpenHoD build takes more than "
                                   "the number in brackets (this game isn't one)")

    @classmethod
    def seatless(cls, cfg):
        """Whether this start's characters are seatless (docs/research/OPENHOD_CHAR_MODULES.md T-1..T-8): an OpenHoD
        build whose stamp lists "char-modules", once these tools build its template images (charmodules.TOOLS_READY).
        Otherwise the seat route, exactly as before."""
        from hodlib import charmodules
        return bool(charmodules.TOOLS_READY) and cls.fork_has(cfg, charmodules.FEATURE)

    @classmethod
    def fork_runs_behaviour(cls, cfg):
        """Whether the chosen game is an OpenHoD build that runs the behaviour engine and its hub features in its own
        source (its stamp lists "behaviour": fork phase F5). Then no HoD proxy is placed for them, and runs_feature answers
        from the stamp, not from this tools' dxgi.dll."""
        return cls.fork_has(cfg, hodmod.FORK_BEHAVIOUR)

    def slots_problem(self, slots):
        """The message for a registry file that can't be used (Registry.problem)."""
        return ("the item numbers file %s %s: it is kept as it is and the game is not started from it. Use the tools "
                "that wrote it, or move the file away to start the numbers again (a save's added items may then show "
                "other items)" % (self.slots_path, slots.problem))

    def save_slots(self, stack):
        """The item slots' registry as this scan left it (new numbers kept from now on). Never over a file that could
        not be used (slots.problem: before_start refuses the start)."""
        slots = getattr(stack, "slots", None)
        if slots is not None and slots.changed and not slots.problem:
            try:
                itemslots.save_registry(self.slots_path, slots.registry)
            except OSError as e:
                raise hodmod.PatchError("the item numbers could not be saved (%s): %s" % (self.slots_path, e)) from None

    def save_seats(self, stack, cfg=None):
        """identity.json numbers.character: this start's seats (hodlib/charseats.py record; display and the build
        caches only, so a catalog another tool holds right now never stops the start)."""
        seats = getattr(stack, "seats", None)
        if seats is None:
            return
        if getattr(seats, "seatless", False):   # (OPENHOD_CHAR_MODULES.md T-1: the last seat map, once, for the fork's
            from hodlib import charmodules         # rows adoption; numbers.character itself is kept as it was)
            try:
                if (cfg or {}).get("exe"):
                    charmodules.write_legacy_seats(
                        cfg["exe"], charmodules.legacy_seats_from_catalog(self.identity_path))
            except OSError:
                pass
            return
        try:
            charseats.record(self.identity_path, seats)
        except (identity.IdentityError, OSError):
            pass

    def write_redirects(self, stack):
        """The files the mods that are on make (stack.data), written to built/<hash>/data/..., and the table the HoD
        proxy reads (HOD_REDIRECTS) -> the table's path, or None when no mod makes a file. Older sets are removed.
        A file of an official DLC package (dlc:NN/...) gets a content: row in that package's folder, whether it changes
        one of the package's files or is a new one there (an overlay with new: true, such as a <set>_dlcNN.dat): the
        proxy adds a row whose file the folder doesn't have to the folder's listing, so the game's package scan finds
        it."""
        native = sorted(t for t in stack.data if t.lower().endswith(aotcache.NATIVE_EXTS))
        if native:   # (second guard after hodmod.parse_manifest: a mod's files never hand the game native code)
            raise hodmod.PatchError("a mod would hand the game native code (%s): .dll, .exe, .o and .aot files never "
                                    "come from a .hodmod" % ", ".join(native))
        if not stack.data:
            if os.path.isdir(self.built):   # (no mod makes a file: no set is kept)
                for other in os.listdir(self.built):
                    if re.fullmatch(r"[0-9a-f]{16}", other):
                        shutil.rmtree(os.path.join(self.built, other), ignore_errors=True)
            return None
        h = hashlib.sha256()
        for t in sorted(stack.data):
            h.update(t.encode() + b"\0" + hashlib.sha256(stack.data[t]).digest())
        name = h.hexdigest()[:16]
        folder = os.path.join(self.built, name)
        lines = ["hodredirects 1"]
        if stack.game_data:   # (the game data root the game reads, so the proxy needn't guess it; no update root:
            lines.append("root game %s" % os.path.abspath(stack.game_data))   # the older PC build's update root is the same folder)
        if any(hodmod.split_dlc(t) for t in stack.data) and stack.dlc_root:   # (the folder that holds the packages)
            lines.append("root content %s" % os.path.abspath(stack.dlc_root))
        lines.append("# made by the Mod Loader for one start: game file (lower case) -> the mods' version")
        for t in sorted(stack.data):
            dst = os.path.join(folder, *t.replace("dlc:", "dlc", 1).split("/"))   # (dlc:NN/... is kept as dlcNN/...)
            same = False
            if os.path.isfile(dst) and os.path.getsize(dst) == len(stack.data[t]):
                with open(dst, "rb") as f:
                    same = f.read() == stack.data[t]
            if not same:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".tmp"
                with open(tmp, "wb") as f:
                    f.write(stack.data[t])
                os.replace(tmp, dst)
            d = hodmod.split_dlc(t)
            if d:
                dfolder = stack.dlc_folder(d[0])
                if not dfolder:
                    raise hodmod.PatchError("official DLC package %d is not installed" % d[0])
                spelled = stack.names.get(t)   # (a new file a resource recipe makes there: in the game's spelling)
                rel = spelled.split("/", 1)[1] if spelled and spelled.lower() == t else d[1]
                lines.append("content:%s/%s\t%s" % (dfolder, rel, os.path.abspath(dst)))
            else:   # (a new file in the game's spelling, for its folder's listing: the proxy matches any case)
                lines.append("%s\t%s" % (stack.names.get(t, t), os.path.abspath(dst)))
        table = os.path.join(folder, "redirects.txt")
        with open(table + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(table + ".tmp", table)
        for other in os.listdir(self.built):   # (only the set of this start is kept)
            if other != name and re.fullmatch(r"[0-9a-f]{16}", other):
                shutil.rmtree(os.path.join(self.built, other), ignore_errors=True)
        return table

    def add_redirects(self, extra, game_data, dlc_root, label="the character roster", sub="roster",
                      what="the character roster (roster.txt): the seats' per-seat files and the benched characters' pages"):
        """Files added to this start's redirect table, copies in its folder's `sub`/ (a table made for them when no mod
        makes a file) -> the table's path. extra: {game path: (absolute file, size to pad to or None)} (the character
        roster's, hodlib/roster.py prepare) or {game path: bytes} (installed chapters' item words, hodlib/itemwords.py).
        Raises PatchError for a path the table names already (`label` names who serves it)."""
        table = self.start_redirects
        if table:
            folder = os.path.dirname(table)
            with open(table, encoding="utf-8") as f:
                lines = f.read().splitlines()
        else:
            h = hashlib.sha256()
            for k in sorted(extra):
                h.update(k.encode() + b"\0" + str(extra[k]).encode() + b"\0")
            folder = os.path.join(self.built, h.hexdigest()[:16])
            table = os.path.join(folder, "redirects.txt")
            lines = ["hodredirects 1"] + (["root game %s" % os.path.abspath(game_data)] if game_data else [])
        have = {ln.split("\t", 1)[0].lower() for ln in lines if "\t" in ln}
        if not any(ln.startswith("root content ") for ln in lines):
            lines.insert(1, "root content %s" % os.path.abspath(dlc_root))
        lines.append("# " + what)
        from hodlib import roster
        for game, v in sorted(extra.items()):
            if game.lower() in have:
                raise hodmod.PatchError("%s serves %s, which a game mod's file is already" % (label, game))
            dst = os.path.join(folder, sub, *game.replace("content:", "", 1).split("/"))
            if isinstance(v, (bytes, bytearray)):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with open(dst, "wb") as f:
                    f.write(v)
            else:
                roster._copy(v[0], dst, v[1])
            lines.append("%s\t%s" % (game, os.path.abspath(dst)))
            have.add(game.lower())
        os.makedirs(folder, exist_ok=True)
        with open(table + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(table + ".tmp", table)
        for other in os.listdir(self.built):   # (only the set of this start is kept)
            if other != os.path.basename(folder) and re.fullmatch(r"[0-9a-f]{16}", other):
                shutil.rmtree(os.path.join(self.built, other), ignore_errors=True)
        self.start_redirects = table
        return table

    def restore_files(self, cfg):
        """The game's own files back where an older Mod Loader (0.4.1 up to 0.5.5) wrote a mod's version into the game:
        the loader never writes a game file now (the HoD proxy hands the game the mods' versions, write_redirects).
        Each recorded file goes back from the loader's copy of the game's own (Files.restore); a file that is a mod's
        version with no record (the tools' folder was replaced) gets the copy kept under another game folder key
        (Files._recover), else stays and is named. The records themselves are the journal: each file is put back
        atomically before its record goes, so a crash in between reads as the game's own at the next run, and a file not
        yet put back is put back then. Called with the game closed: at every change in the page, every removal, every
        start, and the page's first look at a game. -> notes (text) for each game file still a mod's version, also kept
        in self.file_notes for the page's banner; never raises for a file (a start is never refused for one: a mod that
        changes such a file can't be on, as its base is wrong, and the other mods run)."""
        files = self.game_files(cfg)
        if not files:
            self.file_notes = []
            return []
        notes = []
        for t in sorted(set(files.records()) | set(files.known)):
            try:
                st = files.state(t)   # (a lost one is looked for under the other game folder keys first)
                if t in files.records():
                    if not files.restore(t):
                        notes.append("the game's %s is still a game mod's version: %s" % (t, files.lost_text(t)))
                elif st == "lost":
                    notes.append("the game's %s is still a game mod's version (an older Mod Loader wrote it, and the "
                                 "tools' folder was replaced since): %s" % (t, files.lost_text(t)))
            except (hodmod.PatchError, OSError) as e:
                notes.append("the game's own %s could not be put back (%s): start again with the game closed" % (t, e))
        self.file_notes = notes
        return list(notes)

    def check_files_once(self, cfg):
        """restore_files once per game folder in this run (the page's first look at a game: the files an older Mod
        Loader wrote go back before anything else), with the game closed. -> the notes of the last run."""
        gd = self._game_data(cfg)
        done = self.__dict__.setdefault("_files_checked", set())
        if gd and os.path.normcase(os.path.abspath(gd)) not in done:
            done.add(os.path.normcase(os.path.abspath(gd)))
            self.restore_files(cfg)
        return list(getattr(self, "file_notes", None) or [])

    # ------------------------------------------------------------ starting the game
    def prepare(self, cfg, mod_id):
        """Make a mod's files from its resources now (in the background job that took them out, Jobs.start's then), so
        the next check finds them made instead of making them while the page waits: one scan, as it would check the
        mod, with the mods above it as they stand."""
        self.scan(cfg, preparing=mod_id)

    def before_start(self, cfg, running, saved=None):
        """Checks and files before the game starts: the mods to apply once it runs. saved: a planned state to start
        with instead of the stored one (the level editor's Play: a level's collision-shape mods on for that run only;
        the next Start goes by the stored state again). Raises PatchError."""
        self.start_seats = None
        mods, stack = self.scan(cfg, saved)
        act = self.active(mods)
        clash = hodmod.conflicts([m["patch"] for m in act], builtinmods.met(cfg.get("exe")))
        if clash:
            raise hodmod.PatchError("the game was not started: " + "; ".join("%s %s" % c for c in clash))
        if self.shared_stale(mods, stack):   # (every number of this start is the one in that package; before item_error,
            # which an old package's martial arts numbers would set)
            raise hodmod.PatchError("the game was not started: the mods' package is not up to date: press Start in the Mod Loader")
        if getattr(stack, "item_error", None):
            raise hodmod.PatchError("the game was not started: " + stack.item_error)
        if getattr(getattr(stack, "slots", None), "problem", ""):
            raise hodmod.PatchError("the game was not started: " + self.slots_problem(stack.slots))
        self.save_slots(stack)
        self.save_seats(stack, cfg)
        self.start_seats = getattr(stack, "seats", None)   # (the save move's seats: hodlib/charsave.py)
        self.start_item_decls = itemslots.items_decls(stack.slots, self.start_layouts(act)) \
            if getattr(stack, "slots", None) is not None else None   # (OpenHoD's hodmods\items.json: modloader)
        self.start_on = {m["patch"].uuid for m in act}   # (the mods that are on: modloader.write_fork_identity)
        self.start_item_at = dict(stack.slots.at) if getattr(stack, "slots", None) is not None else None   # (this start's
        # {item uuid: (kind, index)}: the installed chapters' item words are moved to it, hodlib/itemwords.py)
        if running:
            first = [m["title"] for m in act if m["check"]["plan"]["early"] or m["check"]["plan"].get("early_lib") or m["check"]["plan"]["files"]
                     or m["check"]["plan"].get("features")]
            if first:
                raise hodmod.PatchError("close the game first: %s must be in place before the game starts" % ", ".join(first))
        self.restore_files(cfg)   # (the game's own files back where an older loader wrote a mod's; one it can't
        # put back never stops the start: the page's banner names it)
        self._start_fork_files = self.fork_serves_files(cfg)   # (an OpenHoD build serves the start's files itself)
        self.slot_icon_note = self.add_slot_icons(act, stack)   # (before the debug art: both only add files)
        self.add_debug_art(act, stack)   # (hod.debug's draws: the debug-font art while a script mod's Debug is on)
        # (the proxy's redirect table whenever a mod that is on makes a file: the game's own files are never changed,
        # so the HoD proxy hands the game every mod's version; start_setup then puts the proxy next to the game, or
        # refuses the start)
        if stack.data and not (self._start_fork_files or self.redirects_ready()):   # (never a start that silently leaves a mod's files out: the
            # scan keeps such mods off, so this is only a guard)
            raise hodmod.PatchError("the game was not started: %s change game files, which only the HoD proxy's file "
                                    "redirects hand the game" % ", ".join(sorted({b for t in stack.data
                                                                                  for b in stack.by.get(t) or []})))
        dlc_rows = sorted(t for t in stack.data if hodmod.split_dlc(t)) \
            if self._start_fork_files and not self.fork_serves_content(cfg) else []
        if dlc_rows:   # (the scan keeps such mods off on an OpenHoD build: only a guard)
            raise hodmod.PatchError("the game was not started: %s change official DLC files, which this OpenHoD build "
                                    "doesn't serve (a newer OpenHoD build does)" % ", ".join(sorted({b for t in dlc_rows
                                                                            for b in stack.by.get(t) or []})))
        if stack.data:
            self.start_redirects = self.write_redirects(stack)
        else:
            self.start_redirects = None
            self.write_redirects(hodmod.Stack(stack.game_data, stack.files, stack.dlc_root))   # (removes old sets)
        return act

    DEBUG_ART_FILES = ("data/opd/skill/dbg/p_dbg00.opd", "data/opd/skill/dbg/f_dbg00.csr",
                       "data/opd/skill/dbg/c_dbg00.col", "data/opd/skill/dbg/p_dbg01.opd",
                       "data/opd/skill/dbg/f_dbg01.csr", "data/opd/skill/dbg/c_dbg01.col")   # (debug_font_art.py's outputs)

    def add_debug_art(self, act, stack):
        """The debug-font art (hodlib/debug_font_art.py) among the start's files when a script mod that is on has its
        Debug switch on: the engine draws hod.debug.box / line / point / text / watch with it (bh_debugdraw.h). Not
        when a mod makes it already (the Hitbox overlay's recipe), nor when the tools' HoD proxy can't add a file in a
        new folder; a game file the art needs that can't be read only leaves it out (the calls then return false).
        -> whether the art is there."""
        debug = [m for m in act if (m["patch"].m.get("behaviour") or {}).get("scripts") and
                 (m.get("chosen") or {}).get(behaviourmod.DEBUG_OPTION) in ("on", behaviourmod.DEBUG_STORE)]
        if not debug:
            return False
        if all(t in stack.data for t in self.DEBUG_ART_FILES):
            return True
        if not (getattr(self, "_start_fork_files", False) or (self.redirects_ready() and self.redirects_new_folders())):
            return False
        from hodlib import debug_font_art as dfa

        def read(rel):
            b = stack.get("data/" + rel)
            if b is None:
                raise dfa.DebugFontError("the game's data/%s can't be read" % rel)
            return b
        try:
            out = dfa.files(read)
        except Exception:  # noqa: BLE001  (a game copy the art can't be made from: no debug draws, never no start)
            return False
        for name, data in out.items():
            t = dfa.FOLDER + name
            if t not in stack.data:
                stack.data[t] = data
                stack.names[t] = t
                stack.by.setdefault(t, []).append(debug[0]["id"])
        return True

    def add_slot_icons(self, act, stack):
        """The pictures format 2 mods give a character's slot on the equipment page ("slot_icons", kept in the shared
        package: hodlib/sloticons.py), drawn into the menu's sprite as this start's mods leave it. Each mod entry of
        `act` gets its rows for the engine kind menu_icons ("slot_icons": modloader._kinds_plan); two mods with one
        character's slot: the lower in the list is shown (conflicts.py says so). -> a note when they can't be drawn."""
        from hodlib import sloticons
        for m in act:
            m.pop("slot_icons", None)
        mine = {m["patch"].uuid: m for m in act if m["patch"].m.get("mod2")}
        folders = mod2check.shared_folders(stack.dlc_root) if mine else []
        entries = sloticons.shown([e for e in sloticons.installed(folders[0], sharedpack.read_info(folders[0]))
                                   if e[0] in mine]) if len(folders) == 1 else []
        if not entries:
            return ""
        try:
            pictures = []
            for e in entries:
                with open(e[3], "rb") as f:
                    pictures.append(f.read())
            files, frames = sloticons.compose(lambda rel: stack.get("data/" + rel), pictures)
        except (sloticons.SlotIconError, OSError) as e:   # (never no start over a picture)
            return "the mods' own slot pictures on the equipment page are left out: %s" % e
        for (mod, character, slot, _path), (frame, dim) in zip(entries, frames):
            mine[mod].setdefault("slot_icons", []).append(
                {"slot": slot, "characters": [character], "frame": frame, "dim_frame": dim})
            for rel in files:
                by = stack.by.setdefault("data/" + rel, [])
                if mine[mod]["id"] not in by:
                    by.append(mine[mod]["id"])
        for rel, data in files.items():
            stack.data["data/" + rel] = data
            stack.names.setdefault("data/" + rel, "data/" + rel)
        return ""

    # The HoD proxy's lines about a feature at the game's start (hub.h): hooked on a game build it was not made for
    # (a warning: on all the same), or left off (only what can't be hooked at all, or an older proxy's check)
    PROXY_WARN_RE = re.compile(r"^features: warning: ([a-z0-9-]+): (.+?)\s*$")
    PROXY_OFF_RE = re.compile(r"^features: ([a-z0-9-]+) off \((.+)\)\s*$")
    # (Extended collision's own lines: hodproxy.cpp; its mods name the feature "collision-shapes")
    COLL_WARN_RE = re.compile(r"^collshapes: warning: (.+?)\s*$")
    COLL_OFF_RE = re.compile(r"^collshapes: off \((.+)\)\s*$")
    HUB_OFF_RE = re.compile(r"^features: off \((.+)\)\s*$")   # (the whole hub off: every hub feature, hub.h)
    # Engine kinds' lines (spec v0.28 F; the proxy's K2-K4): "kinds: <kind> on (stage <name>: N shapes from <mods>)",
    # "kinds: <kind> off (<why>)" (a bad file turns that kind off), "kinds: warning: <kind>: <text>". Noted under the
    # mods' feature "kinds"; the on lines are kept for the debug list, never shown as a problem.
    KINDS_RE = re.compile(r"^kinds: (?:(warning): )?([a-z_]+)(?:: | (on|off) \()(.+?)\)?\s*$")
    # The behaviour engine's per-frame budget lines (bh_budget.h, bh_mod.h; docs/research/behaviour_api/
    # LOADER_CONTRACT_2026-11-29.md §2): "<mod>: budget peak|warning|over: owner=<global|player N> pct=<P>
    # [lua=<n>/<cap> wasm=<n>/<cap>] top=<label>" and one "<mod>: budget lines capped (32 KB) this start"
    BUDGET_RE = re.compile(r"^([a-z0-9][a-z0-9-]{0,39}): budget (peak|warning|over): owner=(global|player \d+) "
                           r"pct=(\d+)(?: lua=(\d+)/(\d+) wasm=(\d+)/(\d+))? top=(\S+)\s*$")
    BUDGET_CAP_RE = re.compile(r"^([a-z0-9][a-z0-9-]{0,39}): budget lines capped \(32 KB\) this start\s*$")
    # A host character's mod failing closed (CH-2, spec v0.23 F): "<mod>: scripts stopped; playing on the host's own
    # moves", with anything after it (a reason) kept for the details
    FALLBACK_RE = re.compile(r"^(?:behaviour: )?([a-z0-9][a-z0-9-]{0,39}): scripts stopped; playing on the host's own "
                             r"moves(?![A-Za-z0-9])[ :;,.()-]*(.*?)\)?\s*$")

    @staticmethod
    def budget_level(pct):
        """The meter's colour for a share of the per-frame budget: green under 50%, yellow up to 75%, red above."""
        return "green" if pct < 50 else "yellow" if pct <= 75 else "red"

    @classmethod
    def parse_budget(cls, lines):
        """{mod id: meter} from hodproxy.log lines. A meter: {"pct": the highest share any line gave (peaks at each
        stage_end, warnings and the over during play), "level", "owner" and "top" of that line, "lua"/"wasm"
        ([used, budget] from the highest peak line, else None), "warned", "over" ({"owner", "pct", "top"} of the first
        over: the engine turned the mod off right after), "capped" (the proxy stopped writing these lines)}."""
        out = {}
        for ln in lines:
            m = cls.BUDGET_RE.match(ln)
            if not m:
                c = cls.BUDGET_CAP_RE.match(ln)
                if c:
                    out.setdefault(c.group(1), {"pct": -1})["capped"] = True
                continue
            mid, kind, owner, pct, top = m.group(1), m.group(2), m.group(3), int(m.group(4)), m.group(9)
            b = out.setdefault(mid, {"pct": -1})
            if pct > b["pct"]:
                b.update(pct=pct, owner=owner, top=top)
            if kind == "peak" and m.group(5) is not None and pct >= b.get("peak_pct", -1):
                b["peak_pct"] = pct
                b["lua"], b["wasm"] = [int(m.group(5)), int(m.group(6))], [int(m.group(7)), int(m.group(8))]
            if kind == "warning":
                b["warned"] = True
            if kind == "over" and not b.get("over"):
                b["over"] = {"owner": owner, "pct": pct, "top": top}
        for mid, b in out.items():
            b.pop("peak_pct", None)
            if b["pct"] < 0:   # (only the capped notice: nothing to show but that)
                b.update(pct=0, owner=None, top=None)
            b["level"] = "red" if b.get("over") else cls.budget_level(b["pct"])
            for k, v in (("lua", None), ("wasm", None), ("owner", None), ("top", None), ("warned", False),
                         ("over", None), ("capped", False)):
                b.setdefault(k, v)
        return out

    @classmethod
    def budget_meter(cls, exe, mod_id):
        """The per-frame budget meter of behaviour mod `mod_id` at the game's last start (parse_budget), or None."""
        return cls._proxy_log(exe)[1].get(mod_id) if exe else None

    @classmethod
    def fallback_note(cls, exe, mod_id):
        """Whether behaviour mod `mod_id`'s host character fell back to the bare host at the game's last start (CH-2):
        {"why": what the line added after it, or ""}, or None."""
        return cls._proxy_log(exe)[2].get(mod_id) if exe else None

    # A behaviour mod's CPU time guard stop (proxy bh_lua.h): "<mod>: handler stopped by the CPU time guard (n of 3
    # within 10 s)", from proxies after 0.8.1 followed by ": <handler>[ #n], script CPU ..."; and its fail-closed line
    # "<mod>: turned off for the rest of this start: <why>"
    STOP_RE = re.compile(r"^([a-z0-9][a-z0-9-]{0,39}): handler stopped by the CPU time guard \((\d+) of \d+ within 10 s\)"
                         r"(?:: ([A-Za-z0-9_:.-]+(?: #\d+)?))?")
    OFF_RE = re.compile(r"^([a-z0-9][a-z0-9-]{0,39}): turned off for the rest of this start: (.*?)\s*$")

    @classmethod
    def parse_stops(cls, lines):
        """{mod id: {"count": time stops, "last": the last stopped handler's label or "", "off": why the mod was turned
        off or None}} from hodproxy.log lines; only mods with a stop or a fail-closed line."""
        out = {}
        for ln in lines:
            m = cls.STOP_RE.match(ln)
            if m:
                d = out.setdefault(m.group(1), {"count": 0, "last": "", "off": None})
                d["count"] += 1
                d["last"] = m.group(3) or d["last"]
                continue
            m = cls.OFF_RE.match(ln)
            if m and m.group(1) in out or m and "CPU time guard" in m.group(2):
                d = out.setdefault(m.group(1), {"count": 0, "last": "", "off": None})
                d["off"] = d["off"] or m.group(2)
        return out

    @classmethod
    def stops_note(cls, exe, mod_id):
        """Behaviour mod `mod_id`'s CPU time guard stops at the game's last start (parse_stops), or None."""
        if not exe:
            return None
        cls._proxy_log(exe)
        return (getattr(cls, "_pstops", None) or {}).get(mod_id)

    @classmethod
    def parse_fallback(cls, lines):
        """{mod id: {"why"}} of hodproxy.log's fallback lines (FALLBACK_RE): the first line of each mod."""
        out = {}
        for ln in lines:
            m = cls.FALLBACK_RE.match(ln)
            if m and m.group(1) not in out:
                out[m.group(1)] = {"why": m.group(2).strip()}
        return out

    @classmethod
    def proxy_notes(cls, exe):
        """{feature id: [(kind, what the HoD proxy said about it)]} from the game's last start (<exe folder>\\hodmods\\
        hodproxy.log), {} without one or with one older than these tools' proxy. Read again only when the log
        changes."""
        return cls._proxy_log(exe)[0]

    LOADER_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "loader_data")   # (modloader.DATA)

    _PROXYLOG = None

    @classmethod
    def _proxylog(cls):
        """proxylog.py, by its file (the name "modloader" is the server script when a test runs from this folder); loaded
        once: a scan asks for it several times for every mod."""
        if Mods._PROXYLOG is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("hodmods_proxylog", os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "proxylog.py"))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            Mods._PROXYLOG = mod
        return Mods._PROXYLOG

    @classmethod
    def _proxy_log(cls, exe):
        """(proxy_notes, parse_budget, parse_fallback) of the game's last start's hodproxy.log: ({}, {}, {}) without one
        or with one older than these tools' proxy. Read again only when the log changes."""
        from hodlib import enemyproxy
        try:
            proxylog = cls._proxylog()
            gexe = gamepaths.game_exe(exe)
            fork = enemyproxy.is_fork(gexe)
            if fork:   # (OpenHoD writes no hodproxy.log: its engine's lines are in the game's own log, newest start)
                logs = proxylog.fork_logs(gexe, cls.LOADER_DATA)
                if not logs:
                    cls._pstops = {}
                    return {}, {}, {}
                log = logs[0][1]
            else:
                log = os.path.join(os.path.dirname(gexe), "hodmods", "hodproxy.log")
            st = os.stat(log)
            try:   # (a log from before these tools' proxy was made is an older proxy's: 0.5.0's said "off" for
                #     what 0.5.1's runs; the next start writes a new one)
                if not fork and st.st_mtime_ns < os.stat(enemyproxy.PROXY).st_mtime_ns:
                    cls._pstops = {}
                    return {}, {}, {}
            except OSError:
                pass
            key = (log, st.st_size, st.st_mtime_ns)
            cached = getattr(cls, "_pnote", None)
            if cached and cached[0] == key:
                return cached[1], cached[2], cached[3]
            with open(log, encoding="utf-8", errors="replace") as f:
                lines = f.read(1 << 20).splitlines()
            if fork:
                lines = [t.split(proxylog.FORK_HEAD, 1)[1] for t in lines if proxylog.FORK_HEAD in t]
        except (OSError, TypeError, ValueError):
            cls._pstops = {}
            return {}, {}, {}
        out = {}
        for ln in lines:
            m = cls.PROXY_WARN_RE.match(ln) or cls.PROXY_OFF_RE.match(ln)
            c = None if m else cls.COLL_WARN_RE.match(ln) or cls.COLL_OFF_RE.match(ln)
            if m:
                fid, note = m.group(1), ("warning" if m.re is cls.PROXY_WARN_RE else "off", m.group(2))
            elif c:
                fid, note = "collision-shapes", ("warning" if c.re is cls.COLL_WARN_RE else "off", c.group(1))
            elif cls.HUB_OFF_RE.match(ln):
                fid, note = "*hub", ("off", cls.HUB_OFF_RE.match(ln).group(1))
            elif cls.KINDS_RE.match(ln):
                k = cls.KINDS_RE.match(ln)
                fid, note = "kinds", (k.group(1) or k.group(3) or "warning", "%s: %s" % (k.group(2), k.group(4)))
            else:
                continue
            if note not in out.setdefault(fid, []):
                out[fid].append(note)
        budget = cls.parse_budget(lines)
        fallback = cls.parse_fallback(lines)
        cls._pstops = cls.parse_stops(lines)
        cls._pnote = (key, out, budget, fallback)
        return out, budget, fallback

    # HarmonyRecomp v0.6.0 itself, as the loader names it (hodmod.KNOWN_BUILDS, or the release tag of a Setup build): the
    # proxy's "differs" warnings there come from the Setup compiling the game on each PC (other compiler libraries:
    # PLAYER_LOG_2026-12-02.md), not from other game code
    V060_BUILDS = ("harmonyrecomp-v0.6.0", "harmonyrecomp-v0.6.0-2d977c2")

    @classmethod
    def proxy_note(cls, exe, feats, build=None):
        """The words the Mod Loader shows with a mod whose features `feats` the HoD proxy warned about or left off at
        the game's last start, or None. build: the game exe's build name (hodmod.check's "build"), or None."""
        notes = cls.proxy_notes(exe) if exe and feats else {}
        warned, off = [], []
        for f in dict.fromkeys(feats):
            hub = f == "collision-guard" or hodmod.FEATURES.get(f) == hodmod.HUB_VAR
            for kind, text in [n for n in notes.get(f, []) + (notes.get("*hub", []) if hub else [])
                               if n[0] != "on"][:3]:   # (a kinds "on" line is no problem)
                (warned if kind == "warning" else off).append("%s (%s)" % (f, text))
        said = []
        if warned and build in cls.V060_BUILDS and all("differs from HarmonyRecomp" in w for w in warned):
            # (fingerprint warnings only: a kinds or collshapes warning of another kind keeps the plain wording)
            said.append("ran on game code your PC compiled differently from the copy these tools were checked on "
                        "(normal for the older PC build's setup, which compiles the game on each PC); they usually work: if "
                        "this mod misbehaves, send hodmods\\hodproxy.log: %s" % "; ".join(warned))
        elif warned:
            said.append("ran with warnings and may not work: %s"
                        % "; ".join(warned))
        if off:
            said.append("could not run: %s" % "; ".join(off))
        return ("At the game's last start, features of this mod " + "; others ".join(said)) if said else None

    @staticmethod
    def features(act):
        """The HoD proxy features the active mods use ({capability: environment variable})."""
        return {f: hodmod.FEATURES[f] for m in act for f in m["check"]["plan"].get("features") or [] if f in hodmod.FEATURES}

    @classmethod
    def runs_feature(cls, fid, cfg):
        """hub_ready for the chosen game (cfg): on an OpenHoD build with its own mod host (fork_serves_files) the HoD
        proxy is never placed, so the answer is the build's own, whether its stamp lists `fid` (fork_has; an older fork
        build lists none of these); on any other game, this tools' dxgi.dll (hub_ready), as before."""
        if cfg is not None and cls.fork_serves_files(cfg):
            return cls.fork_has(cfg, fid)
        return cls.hub_ready(fid)

    @classmethod
    def hub_ready(cls, fid):
        """Whether the tools' HoD proxy has the feature hub and runs feature `fid`; for "behaviour", whether it has the
        behaviour engine (a build with HOD_FEATURE_BEHAVIOUR: it reads HOD_BEHAVIOUR). For the chosen game, which may
        be an OpenHoD build: runs_feature."""
        from hodlib import enemyproxy
        try:
            st = os.stat(enemyproxy.PROXY)
            key = (st.st_size, st.st_mtime_ns)
            if getattr(cls, "_hub_key", None) == key:
                return fid in cls._hub_val
            with open(enemyproxy.PROXY, "rb") as f:
                b = f.read()
        except OSError:   # (being rebuilt, or locked: the feature stays off for this start)
            return False
        cls._hub_val = {i for i, v in hodmod.FEATURES.items() if v == hodmod.HUB_VAR and
                        hodmod.HUB_VAR.encode() in b and i.encode() + b"\0" in b} | \
            ({"behaviour"} if hodmod.BEHAVIOUR_VAR.encode() + b"\0" in b else set()) | \
            ({"kinds"} if kinds.PROXY_MARK in b else set()) | \
            ({"kinds2"} if kinds.PROXY_MARK2 in b else set()) | \
            ({"kinds3"} if kinds.PROXY_MARK3 in b else set()) | \
            ({"kinds4"} if kinds.PROXY_MARK4 in b else set()) | \
            ({"gates"} if kinds.GATES_MARK in b else set()) | \
            ({"boss"} if kinds.BOSS_MARK in b else set()) | \
            ({"labels"} if kinds.LABELS_MARK in b else set()) | \
            ({"fields"} if behaviourmod.FIELDS_MARK in b else set()) | \
            ({"motions"} if behaviourmod.MOTIONS_MARK in b else set())   # (engine kinds: it reads HOD_FEATURE_DATA\kinds\;
        #   motions: it reads behaviour.txt's "motion" lines, bh_basemotions.h;
        #   field lines: it reads behaviour.txt's "field" lines, spec v0.30)
        cls._hub_key = key
        return fid in cls._hub_val

    @staticmethod
    def hub_settings(act, ids):
        """{feature id: settings} for the hub features of this start; two mods giving one feature different settings
        raise PatchError (the proxy reads one file per feature)."""
        out, by, shared = {}, {}, {}
        for m in act:
            mine = set((m.get("check") or {}).get("plan", {}).get("features") or [])   # (this game's family only)
            for f in m["patch"].m.get("features") or []:
                if f["id"] not in ids or f["id"] not in mine:
                    continue
                st = ((m.get("check") or {}).get("plan", {}).get("settings") or {}).get(f["id"]) or f.get("settings") or {}
                if f["id"] in hodmod.SHARED_FEATURES:   # (card-icon: every mod's settings, merged below)
                    shared.setdefault(f["id"], []).append(st)
                    continue
                if f["id"] in out and out[f["id"]] != st:
                    raise hodmod.PatchError("the game was not started: %s and %s both use %s with other settings: turn "
                                            "one of them off" % (by[f["id"]], m["title"], f["id"]))
                out[f["id"]], by[f["id"]] = st, m["title"]
        for fid, all_settings in shared.items():
            try:
                out[fid] = hodmod.merge_settings(fid, all_settings)
            except hodmod.PatchError as e:
                raise hodmod.PatchError("the game was not started: %s" % e) from None
        return out

    @staticmethod
    def hub_computed(act, ids, installed=None):
        """{feature id: the settings the Mod Loader works out itself} (hodmod.COMPUTED_SETTINGS) for the hub features
        of this start: nathan-dss's from the number of the package of the mod that names it (installed:
        modpackage.installed(content folder), {(mod id, package id): {"package", ...}}), card-icon's frames from the
        mods' checks (plan["feature_values"]; every mod's the same). Raises PatchError when one can't be worked out."""
        out, by = {}, {}
        for m in act:
            plan = (m.get("check") or {}).get("plan") or {}
            for fid in plan.get("features") or []:
                if fid not in ids or fid not in hodmod.COMPUTED_SETTINGS:
                    continue
                if fid == "nathan-dss":
                    specs = m["patch"].m.get("packages") or []
                    spec = next((s for s in specs if (s.get(playerhost.KEY) or {}).get("code") == "nathan"), None) or \
                        (specs[0] if len(specs) == 1 else None)
                    inst = (installed or {}).get((m["id"], spec["id"])) if spec else None
                    if not inst:
                        raise hodmod.PatchError("the game was not started: %s's package is not installed, so the "
                                                "nathan-dss settings can't name its text" % m["title"])
                    vals = hodmod.nathan_dss_computed(inst["package"])
                else:
                    vals = (plan.get("feature_values") or {}).get(fid)
                    if not vals or set(vals) != set(hodmod.COMPUTED_SETTINGS[fid]):
                        raise hodmod.PatchError("the game was not started: %s's files give no %s for %s" % (
                            m["title"], ", ".join(hodmod.COMPUTED_SETTINGS[fid]), fid))
                if fid in out and out[fid] != vals:
                    raise hodmod.PatchError("the game was not started: %s and %s use %s with other values (%s / %s): turn "
                                            "one of them off" % (by[fid], m["title"], fid, out[fid], vals))
                out[fid], by[fid] = vals, m["title"]
        return out

    @staticmethod
    def hub_data(act, ids):
        """{feature id: {file: bytes}}: the data files the hub features of this start read (made by the mods' resource
        recipes, hodmod.FEATURE_DATA); two mods giving one feature other data raise PatchError."""
        out, by = {}, {}
        for m in act:
            for fid, files in ((m.get("check") or {}).get("plan") or {}).get("feature_data", {}).items():
                if fid not in ids:
                    continue
                if fid in out and out[fid] != files:
                    raise hodmod.PatchError("the game was not started: %s and %s both use %s with other data: turn one "
                                            "of them off" % (by[fid], m["title"], fid))
                out[fid], by[fid] = files, m["title"]
        return out

    def write_feature_data(self, settings, data=None, computed=None):
        """Each hub feature's settings file, <loader data>/features/<id>/<id>.txt, and its data files (data: {id:
        {file: bytes}}, hub_data), for this start (other features' folders, and other files in a feature's folder,
        go) -> the folder for HOD_FEATURE_DATA. computed: {id: the loader's own settings for it} (hub_computed)."""
        data, computed = data or {}, computed or {}
        texts = {fid: hodmod.hub_settings_text(fid, settings[fid], computed.get(fid)) for fid in settings}   # (all
        # checked before anything is written)
        root = self.feature_root()
        ids = set(settings) | set(data)
        for d in os.listdir(root):
            if d not in ids and d not in ("behaviour", kinds.FOLDER, "roster") and hodmod.ID_RE.match(d):   # (behaviour/:
                # write_behaviour's; kinds/: the start's kind files, kinds.write_files; roster/: the character roster's
                # copies, hodlib/roster.py, made again only when changed)
                shutil.rmtree(os.path.join(root, d), ignore_errors=True)
        for fid in sorted(ids):
            folder = os.path.join(root, fid)
            os.makedirs(folder, exist_ok=True)
            keep = {fid + ".txt"} if fid in settings else set()
            if fid in settings:
                with open(os.path.join(folder, fid + ".txt"), "w", encoding="utf-8", newline="\n") as f:
                    f.write(texts[fid])
            for name, b in sorted(data.get(fid, {}).items()):
                if name not in hodmod.FEATURE_DATA.get(fid, ()):
                    raise hodmod.PatchError("feature %s reads no data file %s" % (fid, name))
                keep.add(name)
                dst = os.path.join(folder, name)
                if os.path.isfile(dst) and os.path.getsize(dst) == len(b):
                    with open(dst, "rb") as f:
                        if f.read() == b:
                            continue
                tmp = dst + ".%s.tmp" % uuid.uuid4().hex[:6]
                with open(tmp, "wb") as f:
                    f.write(b)
                os.replace(tmp, dst)
            for n in os.listdir(folder):   # (a data file of an earlier start that this one has not: the proxy reads no
                if n not in keep:          # stale file)
                    p = os.path.join(folder, n)
                    if os.path.isfile(p):
                        os.remove(p)
        return os.path.abspath(root)

    def feature_root(self):
        """The folder HOD_FEATURE_DATA names: the hub features' settings and behaviour/ (made when missing)."""
        root = os.path.abspath(os.path.join(os.path.dirname(self.built), "features"))
        os.makedirs(root, exist_ok=True)
        return root

    @staticmethod
    def script_mods(act):
        """The mods of act with scripts for the behaviour engine, in load order."""
        return [m for m in act if "behaviour" in ((m.get("check") or {}).get("plan") or {}).get("features", [])
                and m["patch"].m.get("behaviour")]

    @classmethod
    def script_mods_max(cls, cfg):
        """How many script mods a start of the chosen game runs, None: no limit (behaviourmod.script_mods_max, from its stamp)."""
        return behaviourmod.script_mods_max([f for f in (behaviourmod.MODS_FEATURE,) if cls.fork_has(cfg, f)])

    @staticmethod
    def mod_voices(act):
        """The voice-name tags of the sound banks the mods of act with characters bring (hodmod.BEHAVIOUR_COMPUTED
        "mod-voices"): as bh_sound.h voice_name_tag reads them, "VX_<tag>" up to the next _ or the dot."""
        tags = set()
        for m in act:
            plan = (m.get("check") or {}).get("plan") or {}
            banks = list((plan.get("mod2") or {}).get("voice_banks") or [])
            b = m["patch"].m.get("behaviour") or {}
            if not plan.get("mod2") and any("host" in r for r in (b.get("characters") or {}).values()):   # (a format 1 mod's)
                banks += [s["xsb"] for s in (b.get("assets") or {}).get("sounds") or []]
            for x in banks:
                t = re.match(r"VXJ?_([A-Za-z0-9]{1,15})[_.]", re.split(r"[/\\]", x)[-1])
                if t:
                    tags.add(t.group(1))
        return {"tags": sorted(tags)}

    @classmethod
    def behaviour_mods(cls, act, installed=None, cfg=None, start=None):
        """This start's behaviour mods, in load order (the list's): [(mod id, block, files, debug)]. A mod that lists
        a skill row or an enemy clone slot an earlier one already lists, or whose enemies pass the 48 in all of
        an engine without behaviourmod.GROWN_FEATURE (cfg: the chosen game), raises PatchError: the engine would refuse it. installed: as hub_computed's, for the data files
        {"computed": feature id} (that feature's computed settings for this mod, as JSON). start: all the start's mods when
        act is only one of them (a Reload)."""
        mods = cls.script_mods(act)

        def built(m, plan):   # (the recipes' outputs, audit C3, and the computed data files of this start)
            out = dict(plan.get("behaviour_data") or {})
            comp = [d for d in m["patch"].m["behaviour"].get("data") or [] if "computed" in d]
            if comp:
                vals = cls.hub_computed([m], {d["computed"] for d in comp}, installed)
                if any(d["computed"] == "package-text" for d in comp):   # (no feature: the mod's one package's
                    specs = m["patch"].m.get("packages") or []            # number, hodmod.BEHAVIOUR_COMPUTED)
                    inst = (installed or {}).get((m["id"], specs[0]["id"])) if len(specs) == 1 else None
                    if not inst:
                        raise hodmod.PatchError("the game was not started: %s's package is not installed, so its "
                                                "package-text data can't name its text" % m["title"])
                    vals["package-text"] = hodmod.package_text_computed(inst["package"])
                if any(d["computed"] == "music-zones" for d in comp):   # (the installed chapters' music zones,
                    vals["music-zones"] = cls.music_zones or {"stages": {}}   # hodlib/musiczones.py: start_setup's)
                if any(d["computed"] == "options" for d in comp):   # (the mod's own chosen options, hodmod
                    vals["options"] = {k: v for k, v in (m.get("chosen") or {}).items()   # .BEHAVIOUR_COMPUTED)
                                       if k != behaviourmod.DEBUG_OPTION}
                    vals["options"][hodmod.OPTIONS_SYSTEM] = hodmod.system_name()
                if any(d["computed"] == "mod-voices" for d in comp):
                    vals["mod-voices"] = cls.mod_voices(act if start is None else start)
                out["data"] = dict(out.get("data") or {}, **{
                    d["name"]: json.dumps(vals[d["computed"]], sort_keys=True).encode("ascii")
                    for d in comp if d["computed"] in vals})   # (one the check left out: write_mods says so)
            return out

        def block(m):   # (rows, items and characters with this start's numbers: the check's plan; built: its data
            # and bins a resource recipe made, audit C3, and its computed data files)
            plan = (m.get("check") or {}).get("plan") or {}
            b, got = dict(m["patch"].m["behaviour"], built=built(m, plan)), plan.get("behaviour")
            if any("module" in e for e in b.get("enemies") or []):   # (modules without a slot: their files on this PC)
                try:
                    b["module_paths"] = cotmkit.module_paths(m["patch"].m, m.get("builtin"), m.get("kit_names"))
                except cotmkit.CotmKitError as e:
                    raise hodmod.PatchError("%s: %s: start the game again" % (m["title"], e)) from None
            return dict(b, rows=got["rows"], items_data=got["items"], characters_data=got.get("characters"),
                        commands_data=got.get("commands"),   # (a format 2 character's typed commands: mod2check)
                        api=got.get("api") or b["api"], mod_uuid=got.get("mod_uuid"),   # (a format 2 mod's: mod2check)
                        assets=got.get("assets") or b.get("assets"),   # (a format 2 mod's, with this start's names)
                        textures_data=got.get("textures"),   # (assets.textures: the sprite's frames, v0.52)
                        item_rows=got.get("item_rows") or [],   # (item_rows: spec v0.27 "item" lines)
                        motion_lines=got.get("motions") or []) if got else b   # (base-module motions)
        clash = behaviourmod.row_clashes([(m["id"], block(m)["rows"]) for m in mods])
        clash.update(behaviourmod.enemy_clashes([(m["id"], block(m).get("enemies") or []) for m in mods], clash,
                                                 cls.fork_has(cfg, behaviourmod.GROWN_FEATURE)))
        clash.update(behaviourmod.motion_clashes([(m["id"], block(m).get("motion_lines") or []) for m in mods], clash))
        clash = {m["id"]: clash[m["id"]] for m in mods if m["id"] in clash}   # (in load order)
        if clash:
            title = {m["id"]: m["title"] for m in mods}
            raise hodmod.PatchError("the game was not started: %s" % "; ".join(
                "%s: %s (turn one of them off)" % (title[mid], re.sub(r"(added by|an enemy of) (\S+)$", lambda x: x.group(1) + " " +
                                                                    title.get(x.group(2), x.group(2)), why))
                for mid, why in clash.items()))
        return [(m["id"], block(m), m["patch"].files,
                 (m.get("chosen") or {}).get(behaviourmod.DEBUG_OPTION) in ("on", behaviourmod.DEBUG_STORE))
                for m in mods]

    FORK_STORES_FEATURES = ("stores", "stores-guard", "stores-big")   # (the fork's src/hod/host.h kFeatures: its own
    # mod stores, as the tools' proxy marks below; an OpenHoD build never reads the tools' dxgi.dll)

    @classmethod
    def stores_ready(cls, cfg=None):
        """Whether mod stores are kept for the chosen game (cfg): on an OpenHoD build (fork_serves_files) whether its stamp
        lists "stores"; on any other game whether the tools' HoD proxy keeps them (modstores.PROXY_MARK: reads stores.txt
        and the store lines)."""
        if cfg is not None and cls.fork_serves_files(cfg):
            return cls.fork_has(cfg, cls.FORK_STORES_FEATURES[0])
        return modstores.PROXY_MARK in cls._proxy_marks()

    @classmethod
    def stores_guard(cls, cfg=None):
        """Whether the store version is guarded too (the stamp's "stores-guard" on an OpenHoD build; otherwise the tools'
        HoD proxy: modstores.PROXY_MARK2, reads mod_version)."""
        if cfg is not None and cls.fork_serves_files(cfg):
            return cls.fork_has(cfg, cls.FORK_STORES_FEATURES[1])
        return modstores.PROXY_MARK2 in cls._proxy_marks()

    @classmethod
    def stores_big(cls, cfg=None):
        """Whether 1 MB / 16,384-key stores are taken (the stamp's "stores-big" on an OpenHoD build; otherwise the tools'
        HoD proxy: modstores.PROXY_MARK3); without it Import refuses a store past 64 KB."""
        if cfg is not None and cls.fork_serves_files(cfg):
            return cls.fork_has(cfg, cls.FORK_STORES_FEATURES[2])
        return modstores.PROXY_MARK3 in cls._proxy_marks()

    def write_behaviour(self, act, content_root=None, game_dir=None, installed=None, cfg=None):
        """The behaviour mods' files for this start (behaviour_mods; installed: hub_computed's) into
        <feature_root>/behaviour/ (other mods' folders go), with stores.txt and the store lines when the proxy keeps
        stores and the content root can hold them (modstores.start_stores; why not: self.store_note) -> the
        ids with a comma between ("" with none; behaviourmod.list_value makes HOD_BEHAVIOUR of them). cfg: the chosen game (runs_feature: an OpenHoD build answers from its stamp).
        Script mods past what the game runs (script_mods_max, behaviourmod.fitting) are left out; modloader.script_limit
        says which. Raises PatchError, OSError."""
        self.bh_start = None
        ready = (lambda f: Mods.fork_has(cfg, f)) if cfg is not None and Mods.fork_serves_files(cfg) else \
            self.hub_ready   # (runs_feature, through this object's hub_ready for any other game)
        fork = cfg is not None and Mods.fork_serves_files(cfg)   # (stores too: the stamp's, never the tools' dxgi.dll)
        ready_stores = Mods.stores_ready(cfg) if fork else self.stores_ready()
        guard = Mods.stores_guard(cfg) if fork else self.stores_guard()
        scripted = Mods.script_mods(act)
        kept = behaviourmod.fitting([m["id"] for m in scripted], Mods.script_mods_max(cfg))
        over = {m["id"] for n, m in enumerate(scripted) if n not in kept}
        act = [m for m in act if m["id"] not in over]   # (first: what a left-out mod adds can't refuse the start)
        for m in act if cfg is not None else []:   # (the scan keeps such a mod off: only a guard)
            why = Mods.any_address_problem(m["patch"].m, cfg) or Mods.grown_problem(
                m["patch"].m, (m.get("check") or {}).get("plan"), cfg)
            if why:
                raise hodmod.PatchError("the game was not started: %s: %s" % (m["title"], why))
        mods = self.behaviour_mods(act, installed, cfg)
        by_id = {m["id"]: m for m in act}
        try:
            lines, self.store_note = modstores.start_stores(
                self.feature_root(), content_root or "", game_dir,
                [(mid, by_id[mid]["patch"].uuid, by_id[mid]["title"], block.get("store_from") or [],
                  (by_id[mid].get("chosen") or {}).get(behaviourmod.DEBUG_OPTION) == behaviourmod.DEBUG_STORE,
                  by_id[mid]["patch"].m.get("version") if hasattr(by_id[mid]["patch"], "m") else None)
                 for mid, block, _f, _d in mods], version.VERSION, ready_stores, proxy_v2=guard)
            self.store_newer = []   # (Start's summary: enabled mods whose store is from a newer version, §3.4)
            if lines is not None and guard:
                self.store_newer = modstores.newer_notes(content_root or "", [
                    (l["uuid"], by_id[mid]["title"], l["mod_version"], l["debug_store"])
                    for mid, l in lines.items() if "mod_version" in l])
            old = [mid for mid, block, _f, _d in mods if block.get("motion_lines")]
            if old and not ready("motions"):   # (an older proxy refuses unknown behaviour.txt lines)
                raise behaviourmod.BehaviourError(
                    "%s changes a character's motions, which this HoD proxy can't do: update the tools" %
                    ", ".join(by_id[mid]["title"] for mid in old))
            fields = ready("fields")
            if fields:   # (spec v0.30 F: the old options go as field lines, for one release; K8 drops it)
                for mid, block, _f, _d in mods:
                    for e in block.get("enemies") or []:
                        for name in e.get("translated") or []:
                            sys.stderr.write("behaviour: %s enemy %s: option %s is now field lines (spec v0.30)\n" % (
                                mid, e["id"], name))
            behaviourmod.clear_reload(self.feature_root())   # (the last start's Reload requests: never this start's)
            value = behaviourmod.write_mods(self.feature_root(), mods, lines, fields=fields,
                                            most=Mods.script_mods_max(cfg),
                                            grown=Mods.fork_has(cfg, behaviourmod.GROWN_FEATURE))
            self.bh_start = {"act": [m for m in act if m["id"] in {mid for mid, _b, _f, _d in mods}],
                             "start": list(act), "installed": installed, "fields": fields, "cfg": cfg}   # (what Reload writes again: reload_behaviour)
            return value
        except (behaviourmod.BehaviourError, modstores.StoreError) as e:
            raise hodmod.PatchError("the game was not started: %s" % e) from None

    def reloadable(self):
        """This start's behaviour mods a Reload takes (Debug on: v0.20 F is a debug tool) -> [{id, title, when}] in load
        order (when: "stage" or "now", the block's "reload"); [] when the last start had none."""
        st = getattr(self, "bh_start", None) or {}
        return [{"id": m["id"], "title": m["title"], "when": m["patch"].m["behaviour"].get("reload", "stage")}
                for m in st.get("act") or []
                if (m.get("chosen") or {}).get(behaviourmod.DEBUG_OPTION) in ("on", behaviourmod.DEBUG_STORE)]

    def reload_behaviour(self, mod_id):
        """Reload (spec v0.20 F): mod_id's scripts and data written again from its .hodmod as it is now (the start's
        options, rows, seats and recipe outputs kept), then a request for the HoD proxy, which answers in its log ->
        {seq, when, changed: [file names]}. Raises PatchError: not a Debug mod of this start, a changed id or uuid, or
        a block whose manifest changed (a new start)."""
        mods = {m["id"]: m for m in (getattr(self, "bh_start", None) or {}).get("act") or []}
        if mod_id not in {m["id"] for m in self.reloadable()}:
            raise hodmod.PatchError("Reload is for this start's script mods with Debug on%s" % (
                "" if mod_id not in mods else ": turn Debug on for %s and start the game again" % mods[mod_id]["title"]))
        m = mods[mod_id]
        now = self.patch_of(mod_id)
        if now is None or not now.m.get("behaviour"):
            raise hodmod.PatchError("%s: its mod file is gone or has no scripts now" % m["title"])
        if now.uuid != m["patch"].uuid:
            raise hodmod.PatchError("%s: its mod file now has another uuid (its save data's key): that needs a new "
                                    "start" % m["title"])
        st = self.bh_start
        try:
            got = self.behaviour_mods([dict(m, patch=now)], st["installed"], st.get("cfg"), st.get("start"))
            if len(got) != 1:
                raise behaviourmod.BehaviourError("its scripts are not in this start's plan")
            mid, block, files, debug = got[0]
            changed = behaviourmod.reload_files(self.feature_root(), mid, block, files, debug, st["fields"])
            when = now.m["behaviour"].get("reload", "stage")
            seq = behaviourmod.reload_request(self.feature_root(), mid, when)
        except (behaviourmod.BehaviourError, KeyError) as e:
            raise hodmod.PatchError("%s was not reloaded: %s" % (m["title"], e)) from None
        return {"seq": seq, "when": when, "changed": changed}

    def after_start(self, cfg, act, find_pid):
        """Find the game process (the configured exe) and keep the mods applied in it, on a thread of its own."""
        if self.session:
            self.session.stop.set()   # (the last start's game)
            self.session = None
        if not act:
            return
        exe = gamepaths.game_exe(cfg.get("exe"))
        sess = self.session = self._new_session(cfg, act)   # (shows "waiting for the game" until it is found)
        entries = sess.entries

        def run():
            end = time.time() + 180   # (a first start can run a setup step before the game itself)
            pid = None
            while time.time() < end and pid is None and not sess.stop.is_set():
                try:
                    pid = find_pid(exe)   # (by full path: another install's game, same exe name, is not it)
                except (Exception, SystemExit):   # noqa: BLE001  (not there yet)
                    pid = None
                if pid is None:
                    time.sleep(0.05)
            if pid is None:
                for mid, _ in entries:
                    sess._set(mid, state="failed", msg="the game did not start")
                return
            self._attach(sess, pid, exe)

        threading.Thread(target=run, daemon=True).start()

    def after_instance(self, n, cfg, act, pid):
        """Start Instance n (2-6) started its game (process pid): the same game mods as Play's start (act), kept
        applied in that game by a session of its own (its own memory: the Survival arena, stage times, module
        writes...). A session of an earlier instance n stops first."""
        old = self.instance_sessions.pop(int(n), None)
        if old is not None:
            old.stop.set()
        if not act:
            return
        sess = self.instance_sessions[int(n)] = self._new_session(cfg, act)
        exe = gamepaths.game_exe(cfg.get("exe"))
        threading.Thread(target=self._attach, args=(sess, pid, exe), daemon=True).start()

    def _attach(self, sess, pid, exe):
        """The session's game is process pid (it must be the exe): run it there until the game closes. An OpenHoD game
        (enemyproxy.fork_without_proxy) is opened for reading only: it takes no memory patching (hodmod.check refuses
        every mod that would write it), so a write that slips through fails loudly instead of going in."""
        from hodlib import directplay, enemyproxy
        if directplay.api_route(exe):   # (OpenHoD with game API 6: no process handle at all)
            return self._attach_api(sess, pid, exe)
        try:
            proc = hodmod.Proc(pid, write=not enemyproxy.fork_without_proxy(exe))
        except OSError as e:
            for mid, _ in sess.entries:
                sess._set(mid, state="failed", msg=str(e))
            return
        img = proc.image_path() or ""
        if not gamepaths.same_file(img, exe):   # (by the file: the two may be spelled differently)
            for mid, _ in sess.entries:
                sess._set(mid, state="failed", msg="the running game is not the one in Settings (%s)" % img)
            return
        sess.proc = proc
        sess.run()

    def _attach_api(self, sess, pid, exe, tries=20, every=1.0):
        """_attach on an OpenHoD build serving game API 6 (T-modloader-openhod-api): the game is never opened. Every mod
        such a build takes does its work in the game's source or its files (hodmod.check refuses memory writes there),
        so each mod's status comes from the game's own mods.loaded, read through the API of a game started here
        (directplay.client); the game's end is watched by its process id."""
        from hodlib import directplay, openhodapi, procs
        owned = directplay.owns(pid)
        loaded = None
        for _ in range(tries if owned else 0):   # (the mod host publishes what it took as the game boots)
            try:
                with directplay.client("read", timeout=5.0, name="hodtools-loader-mods") as c:
                    loaded = c.call("mods.loaded")
            except (openhodapi.ApiError, ConnectionError, TimeoutError, OSError):
                loaded = None
            if isinstance(loaded, dict) and loaded.get("state") not in (None, "stock"):
                break
            if sess.stop.wait(every):
                return
        feats = set(loaded.get("features") or []) if isinstance(loaded, dict) and isinstance(
            loaded.get("features") or [], list) else None
        given = set(loaded.get("vars") or []) if feats is not None else set()
        data = feats is not None and (loaded.get("feature_data") or hodmod.HUB_DATA_VAR in given)
        started = {m["id"] for m in (getattr(self, "bh_start", None) or {}).get("act") or []}

        def took(f):   # (the answer's features are HOD_FEATURES' alone: scripts have a variable of their own, and the
            var = hodmod.FEATURES.get(f)   # engine kinds' files are read from the feature data folder, HOD_KINDS is not)
            return hodmod.BEHAVIOUR_VAR in given if var == hodmod.BEHAVIOUR_VAR else bool(data) if var == hodmod.KINDS_VAR \
                else f in feats
        for mid, plan in sess.entries:
            want = list(plan.get("features") or [])
            miss = [f for f in want if feats is not None and not took(f)]
            if plan.get("early") or plan.get("modules") or plan.get("early_lib"):
                sess._set(mid, state="failed", msg="it writes the game's memory, which an OpenHoD game takes no more of")
            elif "behaviour" in want and started and mid not in started:   # (write_behaviour: past script_mods_max)
                sess._set(mid, state="failed", msg="left out of this start: more script mods are on than the game runs")
            elif miss:
                sess._set(mid, state="failed", msg="the game did not take %s (the game's own list of what it took)"
                          % ", ".join(miss))
            elif want and not plan.get("files"):
                sess._set(mid, state="applied", msg="on: the game runs it" + (
                    "" if feats is not None else " (not checked: the game did not say what it took)" if owned
                    else " (not checked: the game was not started from here)"))
            else:
                sess._set(mid, state="applied", msg="in place (it changes game files only)")

        def alive():   # (instances 2-6 are not the game started with tokens: their own pid among the exe's)
            if owned:
                return directplay.owns(pid)
            try:
                return pid in procs.exe_pids(exe)[0]
            except OSError:
                return False
        while not sess.stop.is_set() and alive():
            sess.stop.wait(every)
        for mid, _ in sess.entries:
            if sess._status[mid]["state"] != "failed":
                sess._set(mid, state="ended", msg="the game it was in has closed")

    def _new_session(self, cfg, act):
        """A session for one game started with these game mods (act), not attached to a game yet."""
        entries = [(m["id"], m["check"]["plan"]) for m in act]
        sess = hodmod.Session(None, entries)
        for m in act:   # (the settings this game was started with: the page tells them from settings saved since; and
            # whether the mod needs the loader running once in: module and library writes go in again at each load)
            plan = m["check"]["plan"]
            sess._set(m["id"], options=dict(m.get("chosen") or {}),
                      needs_loader=bool(plan.get("modules") or plan.get("early_lib") or plan.get("stage_time")
                                        or plan.get("survival_arena")))
        if any(m["check"]["plan"].get("survival_arena") for m in act):   # (the installed chapter that is the arena)
            from hodlib import survivalarena
            try:
                arenas = survivalarena.arenas_from_content(self._packages(cfg) if self._packages else None)
                sess.survival_arena = survivalarena.pick(arenas, survivalarena.chosen(os.path.dirname(self.user_dir)))
            except Exception as e:  # noqa: BLE001  (no content folder: no arena)
                sess.survival_arena = (None, "the installed chapters could not be read (%s)" % e)
        if any(m["check"]["plan"].get("stage_time") for m in act):   # (the installed chapters' own time limits)
            from hodlib import stagetime
            try:
                sess.stage_limits = stagetime.limits_from_content(self._packages(cfg) if self._packages else None)
            except Exception:  # noqa: BLE001  (no content folder: no chapter asks for one)
                sess.stage_limits = {}
            if not sess.stage_limits:   # (no chapter has its own limit: stage_time needs no loader for this game;
                for m in act:            # Enhanced Level Editor Features carries it for every start)
                    plan = m["check"]["plan"]
                    if plan.get("stage_time") and not (plan.get("modules") or plan.get("early_lib")
                                                       or plan.get("survival_arena")):
                        sess._set(m["id"], needs_loader=False)
        return sess

    def status(self):
        return self.session.status() if self.session else {}

    def instance_status(self):
        """{"n": {patch id: status}} for Start Instance 2-6's games (the ones that closed say "ended")."""
        return {str(n): s.status() for n, s in sorted(self.instance_sessions.items())}
