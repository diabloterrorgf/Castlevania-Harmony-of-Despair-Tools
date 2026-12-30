"""Chapters (.hodchapter) and music packs (.hodmusic) in OpenHoD's Android app: phone.py's commands for them, and what each
kind of .hod* file is to a phone. The work is the PC Mod Loader's own (modloader.py install, music_install and so on); this
side picks the chapter number, says in words what a phone can't do, and keeps a list for the app's screen.

  add FILE            any .hod* file; the file itself stays where it is
  add_many JSON       {"files": [{"path", "name"}]}: copies the app made for this; each is moved in or deleted
  put_in ID           an added chapter or music pack goes into the game (again)
  take_out ID         it leaves the game and stays on the list
  drop ID             it leaves the game and the list, and its file goes
  add_host            what the player lacks of the files a host sent while the game ran (HOST_FILES, phone_room.py)
  own_music           every music pack out: the game plays its own music
  make_music JSON     {"id", "path"}: a soundtrack pack's music, made from the player's own copy of its game, which is kept as for take_rom;
                      without "path" from the copy that is kept already
  take_rom JSON       {"id", "path"}: the player's own copy of a game that a chapter's enemies, tiles or background come from: kept here,
                      whole, for everything that needs it (hodlib/scratch/ownrom.py KEPT); the chapters that waited for it go into the game,
                      and the mods that did get their files (phone_games.py). {"mod": the mod's id, "source", "path"}: the same, asked at a
                      mod; without "path" from the copy that is kept already
  drop_rom GAME       that copy goes. Chapters in the game stay as they are, and mods that have their files

An added chapter or music pack goes into the game at once (a mod is off at first). SHOWN has the list for the screen, so that
opening it starts no Python: {"chapters": [{"id", "title", "author", "chapter", "on", "problem", "needs", "rom", "unlisted"?}], "music": [{"id",
"title", "tracks", "on", "problem", "rom"}], "roms": [{"game", "name", "bytes"}]} (needs: mods, needs(); rom: the game its music or
its enemies, tiles or background are still to be made from; roms: the copies kept here; unlisted: it is in the game, but its file was never added here: it came
in with a save zip (strangers()). It can be removed, and adding its file makes it one like the others). While add_many, make_music and take_rom work they write PROGRESS ({"done", "whole",
"what"}) and look for the file STOP. All three are in modloader/."""
import errno
import glob
import json
import os
import re
import shutil
import time
import traceback
import zipfile
import zlib

SHOWN, PROGRESS, STOP = "content.json", "progress.json", "stop"
HOST_FILES = "host_files.hodlist"
SPARE = 50 << 20   # (left free beside what an install writes)
COMMANDS = ("add_many", "add_host", "put_in", "take_out", "drop", "own_music", "make_music", "take_rom", "drop_rom")
STRANGER = "in:"   # (before the folder's name: the id of a row whose level or music pack is on no list: strangers())
NO_FILE = "it came in with your saves, and its file isn't here: add the file to turn it off and on"
MUSIC_NO_DLC = ("music packs have to wait until your DLC is added: on the app's first screen press Look for new DLC, then "
                "try again")
NO_FILES = ("it is a list that only names chapters and mods. Ask for the list saved with its files, or add the files one by one")
NOT_HERE = {   # (kinds that hold nothing to play)
    "enemy": "it is an enemy for the Enemy Maker on a PC. Here an enemy comes with the chapter that uses it",
    "level": "it is a level to edit in the Level Editor on a PC. Ask its author for the .hodchapter, which is the one to play",
    "save": "it is a save from a PC's Mod Loader. Bring saves in takes the zip that HoD Tools makes for a phone",
}
EXTENSIONS = {".hodmod": "mod", ".hodchapter": "chapter", ".hodmusic": "music", ".hodlist": "list", ".hodenemy": "enemy",
              ".hodprofile": "profile", ".hodsave": "save"}


class ContentError(Exception):
    """Said to the player as it is (phone.py)."""


class Unfit(ContentError):
    """No phone can run it."""


class Stopped(Exception):
    pass


def kind_of(path, name):
    """What a file is, by what is in it (a browser may have renamed it), else by its name; None: nothing of ours."""
    from hodlib import safejson, ziputil
    try:
        with open(path, "rb") as f:
            head = f.read(1 << 16)
        if head[:2] == b"PK":
            with ziputil.SafeZip(path) as z:
                names = set(z.namelist())
                for inside, kind in (("hodmod.json", "mod"), ("hodlist.json", "list"), ("hodsave.json", "save"), ("enemy.json", "enemy")):
                    if inside in names:
                        return kind
                if "manifest.json" in names:
                    if "package.header" in names:
                        return "chapter"
                    man = safejson.loads(z.read("manifest.json").decode("utf-8"))
                    kind = {"hodmusic": "music", "hodlevel": "level"}.get(man.get("format")) if isinstance(man, dict) else None
                    if kind:
                        return kind
        else:
            for word, kind in ((b'"hodlist"', "list"), (b'"hodprofile"', "profile")):
                if head.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] == b"{" and word in head:
                    return kind
    except (zipfile.BadZipFile, zlib.error, ValueError, KeyError, RuntimeError, EOFError, RecursionError):   # (damaged: its reader says how)
        pass
    low = name.lower()
    return "level" if low.endswith(".hodlevel.zip") else EXTENSIONS.get(os.path.splitext(low)[1])


def _room(folder, size, what):
    short = size + SPARE - shutil.disk_usage(folder).free
    if short > 0:
        from hodlib import enemy_made
        short -= enemy_made.make_room(short)   # (kept finished pictures: made again when they are needed)
    if short > 0:
        raise ContentError("there is not enough space for %s: %d MB more are needed on this device" % (what, (short >> 20) + 1))


def _memory(size, what):
    """A music pack is held in memory while it goes in. (Where the system doesn't say what is free, it is tried.)"""
    try:
        with open("/proc/meminfo", encoding="ascii") as f:
            free = int(re.search(r"^MemAvailable:\s+(\d+) kB", f.read(), re.M).group(1)) << 10
    except (OSError, AttributeError, ValueError):
        return
    if size * 2 + (64 << 20) > free:
        raise ContentError("%s is too big for the memory that is free now: close other apps and try again" % what)


class Content:
    """The chapters and music packs of one app folder. add_mod: phone.py's own way to add a .hodmod (path -> its text);
    unfit(HODMODS.list or None) -> {uuid: title} of the mods here that can't run on a phone."""

    def __init__(self, ml, cfg, add_mod, unfit):
        self.ml, self.cfg, self.add_mod, self.unfit = ml, cfg, add_mod, unfit

    # ------------------------------------------------------------ what is here
    def entries(self, kind):
        return self.ml._load("mods.json" if kind == "chapter" else "music.json", [])

    def store(self, kind, entries):
        self.ml._store("mods.json" if kind == "chapter" else "music.json", entries)

    def installed(self, kind):
        """{list id: package} of what is in the game."""
        want = "mod" if kind == "chapter" else "music"
        return {p["mod"]["loader_id"]: p for p in self.ml.packages(self.cfg)
                if p["kind"] == want and (p["mod"] or {}).get("loader_id")}

    def strangers(self, kind):
        """What is in the game and on no list, as rows that find() gives: levels and music that came in with a save zip (the lists aren't in one,
        nor are the files they were installed from), or that are left from a list that was lost."""
        known, out = {e["id"] for e in self.entries(kind)}, []
        for p in self.ml.packages(self.cfg):
            if p["kind"] == ("mod" if kind == "chapter" else "music"):
                if (p["mod"] or {}).get("loader_id") in known:
                    continue
            elif kind != "chapter" or p["kind"] != "editor" or self.ml._what(p) == "editor test chapter":
                continue
            out.append({"id": STRANGER + p["name"], "title": p["title"], "package": p})
        return out

    def whole(self, package):
        """Why the files of a level or music pack in the game stop its start, or "" (modloader.check_installed says so for the start)."""
        ok = package["kind"] == "music" or package["stages"] and (package["mod"] is not None or package["kind"] == "editor")   # (a header that is
        # missing or damaged is put right at the start: modloader.fix_headers)
        if not ok:
            return "its files in the game are not complete: remove it, then add its file again"
        if package["kind"] != "music":
            from hodlib import levelmodules, relocmodule
            built = [i["label"] for i, _why in levelmodules.missing(levelmodules.of_folder(package["folder"]), relocmodule.PROFILE, exe=self.cfg["exe"])]
            if built:
                return "its enemy %s was made by a PC and can't run on this device: remove it" % built[0]
        return ""

    def adopt(self, package, entry_id):
        """The installed package belongs to this list entry from now on: put() then installs over it, with its number. -> what undoes it"""
        path = os.path.join(package["folder"], "mod.json")
        with open(path, "rb") as f:
            was = f.read()

        def write(data):
            with open(path + ".new", "wb") as f:
                f.write(data)
            os.replace(path + ".new", path)
        now = json.dumps(dict(json.loads(was), loader_id=entry_id), indent=1).encode("utf-8")
        write(now)

        def undo():
            try:
                with open(path, "rb") as f:
                    if f.read() != now:   # (the new version is in place already)
                        return
            except FileNotFoundError:
                return
            write(was)
        return undo

    def manifest(self, kind, path):
        from hodlib import chapterpack
        return chapterpack.read_manifest(path) if kind == "chapter" else self.ml._music_manifest(path)

    def uuid_of(self, kind, path):
        try:
            man = self.manifest(kind, path)
            return self.ml._pack_uuid(man, path) if kind == "chapter" else man.get("uuid") or ""
        except (ValueError, OSError):   # (a damaged file on the list is no other version of anything)
            return ""

    def find(self, entry_id):
        for kind in ("chapter", "music"):
            for e in self.entries(kind):
                if e["id"] == entry_id:
                    return kind, e
            for e in self.strangers(kind) if entry_id.startswith(STRANGER) else []:
                if e["id"] == entry_id:
                    return kind, e
        raise ContentError("it is not on the list any more")

    # ------------------------------------------------------------ why something can't be here
    def never(self, path, man, mods=None):
        """Why a chapter can't run on a phone, or "". mods: HODMODS.list, where the caller has it (it takes a while)."""
        from hodlib import levelmodules, relocmodule
        built = [i["label"] for i, _why in levelmodules.missing(levelmodules.of_pack(path), relocmodule.PROFILE, exe=self.cfg["exe"])]
        if built:
            return ("%s made by a PC first, so it can't run on this device. Chapters with the game's own enemies, copies of them, or "
                    "enemies that run on a script work here" % ("its enemy %s has to be" % built[0] if len(built) == 1 else
                                                         "its enemies %s have to be" % ", ".join(built[:5])))
        from hodlib import romtiles
        from hodlib.scratch import ownrom
        roms = {str(r.get("name") or "own game") for r in man.get("needs_roms") or []   # (tiles and far backgrounds)
                if romtiles.GAMES.get(str(r.get("game")), {}).get("kind") not in ownrom.KEPT_KINDS}
        if man.get("needs_rom"):   # (enemies: from a game that is one file; not from an installed one)
            needs = ownrom.pack_needs(path)
            if {n["enemy"] for n in needs} != {str(r.get("enemy")) for r in man["needs_rom"]}:
                return "the enemies in its file can't be read: it is damaged, or made with newer tools"
            roms |= {ownrom.game_name(n["label"]) for n in needs if n["kind"] not in ownrom.KEPT_KINDS}
        roms |= {n.label for n in map(ownrom.need_of, self.mods_rom_enemies(man, mods)) if n.kind not in ownrom.KEPT_KINDS}
        if roms:
            return "its pictures come from the installed folder of your own %s, and this app can only take a game that is one file" % " and ".join(sorted(roms))
        needs = [m["uuid"] for m in man.get("needs_mods") or [] if isinstance(m, dict) and isinstance(m.get("uuid"), str)]
        unfit = self.unfit(mods) if needs else {}
        for u in needs:
            if u in unfit:
                return "it needs the mod %s, which can't run on this device" % unfit[u]
        return ""

    def mods_rom_enemies(self, man, mods=None):
        """The own sections of the enemies a chapter takes from mods that are drawn from the player's ROM: the chapter only names them (its needs_rom
        has none of these). [] while the mod isn't here: that is said when it goes in (mod_enemies). mods: as never."""
        from hodlib import customenemies
        want = {customenemies.mod_base_parts(b) for b in man.get("custom_enemy_bases") or [] if customenemies.is_mod_base(b)}
        if not want:
            return []
        import phone_games
        ids = {mod for mod, _name in want}
        return [own for m in (self.ml.HODMODS.list(self.cfg) if mods is None else mods) if m["id"] in ids
                for name, _title, own in phone_games.enemies(m) if (m["id"], name) in want]

    def roms(self, path, man, mods=None):
        """The games whose copy a chapter's enemies, tiles or background need and that aren't here: [(label, [ownrom.Need])], the first one first.
        mods: as never."""
        from hodlib.scratch import ownrom
        out, here = {}, {}
        for own in ([n["own"] for n in ownrom.pack_needs(path)] if man.get("needs_rom") else []) + self.mods_rom_enemies(man, mods):
            game, need = own["rom"]["game"], ownrom.need_of(own)
            out.setdefault(game, (need.label, []))[1].append(need)
            here[game] = here.get(game, True) and ownrom.ready(own)
        for game, recipes in self.tiles(path).items() if man.get("needs_roms") else []:
            need = ownrom.tiles_need(game, recipes)
            out.setdefault(game, (need.label, []))[1].append(need)
            here[game] = here.get(game, True) and bool(ownrom.kept_for(need))
        return [v for game, v in sorted(out.items()) if not here[game]]

    @staticmethod
    def tiles(path):
        """{game: [the recipes of a chapter's tiles and far background]} (hodlib/romtiles.py)."""
        from hodlib import romtiles, ziputil
        with ziputil.SafeZip(path, max_read=64 << 20) as z:
            info = romtiles.read_info(z.read("package/" + romtiles.PACKAGE_FILE))
        out = {}
        for r in list(info["tilesets"].values()) + ([info["far"]] if info["far"] else []):
            out.setdefault(r["game"], []).append(r)
        return out

    def never_music(self, man):
        """Why a soundtrack can't be made on a phone, or "": its game is a whole folder, and the app hands over one file."""
        from hodlib import dumps, romsound
        source = romsound.ROMS.get((man.get("rom") or {}).get("code"), {}).get("source") if man.get("soundtrack") else None
        return ("its music is made from the installed folder of %s, and only a PC can do that" % man["rom"]["name"]
                if source in dumps.FOLDER_KINDS else "")

    def needs(self, man, mods):
        """The mods that have to be on for a chapter: [{"id", "uuid", "title"}] ("" for what isn't known)."""
        from hodlib import builtinmods, kinds, levelrefs
        titles, out = {m["id"]: m["title"] for m in mods}, {}
        own = builtinmods.built_in(self.cfg["exe"])   # (part of the game: nothing to turn on)
        for h in man.get("needs_hodmods") or []:
            h = levelrefs.folded_id(h)
            h = kinds.NEED_ALIASES.get(h, h)
            if builtinmods.IDS.get(h) not in own:
                out[h] = {"id": h, "uuid": "", "title": titles.get(h, h)}
        for m in man.get("needs_mods") or []:
            if isinstance(m, dict) and m.get("added") is True and isinstance(m.get("uuid"), str):
                out[m["uuid"]] = {"id": "", "uuid": m["uuid"], "title": str(m.get("name") or "a mod players add")[:80]}
        return list(out.values())

    def note(self, man, mods):
        """The game's start is refused until these are on."""
        on = {m["id"] for m in mods if m.get("enabled")} | {m.get("uuid") for m in mods if m.get("enabled")}
        off = [n["title"] for n in self.needs(man, mods) if (n["id"] or n["uuid"]) not in on]
        return "It needs %s: turn %s on under Mods." % (" and ".join(off), "it" if len(off) == 1 else "them") if off else ""

    # ------------------------------------------------------------ in and out
    def mod_enemies(self, man):
        """The enemies a chapter takes from mods, ready to go in with it: on a PC turning the mod on makes them, here that would
        wait for the next prepare. The mod may be off: the game's start asks for it (note)."""
        from hodlib import cotmkit, customenemies
        bases = [b for b in man.get("custom_enemy_bases") or [] if customenemies.is_mod_base(b)]
        if not bases:
            return
        want = {m["uuid"]: str(m.get("name") or "a mod players add")[:80] for m in man.get("needs_mods") or []
                if isinstance(m, dict) and m.get("added") is True and isinstance(m.get("uuid"), str)}
        theirs = {customenemies.mod_base_parts(b)[0] for b in bases}   # (by id: a mod that comes with the app isn't in needs_mods as added)
        mods, stack = self.ml.HODMODS.scan(self.cfg)

        def read(rel):
            data = stack.original(rel)
            if data is None:
                raise OSError("the game's %s is missing" % rel)
            return data
        for m in mods:
            spec = cotmkit.spec_of(m["patch"].m, m.get("builtin"), m.get("kit_names")) if (
                want.pop(m.get("uuid"), None) or m["id"] in theirs) and m.get("patch") else None
            if spec:
                import phone_games
                asked = phone_games.need(self.ml, dict(m, resources=m["patch"].m.get("resources")))
                if asked and asked["required"]:
                    raise ContentError("it has enemies of the mod %s, and %s" % (m["title"], phone_games.words(asked)))
                try:
                    cotmkit.build_kit(self.ml.HODMODS.resources_of(m["patch"]), read, m["version"], spec=spec, mod_files=getattr(m["patch"], "files", None))
                except (OSError, ValueError) as e:
                    raise ContentError("the enemies of the mod %s could not be made (%s)" % (m["title"], e)) from None
        for b in bases:
            try:
                customenemies.read_mod_enemy(b, need_module=False)
            except customenemies.CustomEnemyError as e:   # (want: the mods it needs that aren't here, for enemies or for items)
                raise ContentError("it has enemies of a mod that isn't here. Add %s first" % " and ".join(sorted(want.values())) if want else str(e)) from None

    def number(self, wanted, own):
        """The chapter number of a new install: the one asked for (a list's) or its own when free, else the first free one."""
        ml = self.ml
        taken = {s["chapter"] for p in ml.packages(self.cfg) if (p["mod"] or {}).get("loader_id") != own for s in p["stages"]}
        from hodlib import chapterpack
        for n in ([wanted] if wanted else []) + list(range(ml.RESERVED + 1, ml.top_chapter() + 1)):
            if ml.RESERVED < n <= ml.top_chapter() and n not in taken and n != chapterpack.EDITOR_CHAPTER:
                return n
        raise ContentError("there is no free chapter number left: take a chapter out first")

    def put(self, kind, entry, wanted=None):
        """Install a listed entry -> (its chapter number or None, warnings)."""
        if "package" in entry:
            raise ContentError(NO_FILE)
        ml, at = self.ml, self.installed(kind).get(entry["id"])
        if kind == "chapter":
            man = self.manifest(kind, entry["path"])
            why = self.never(entry["path"], man)
            if why:
                raise ContentError(why)
            roms = self.roms(entry["path"], man)
            if roms:
                raise ContentError("it is made with your own copy of %s: choose that file first" % roms[0][0])
            from hodlib import gamelinks, ziputil
            with ziputil.SafeZip(entry["path"]) as z:
                links = gamelinks.read(z)
                _room(self.cfg["content_root"], sum(i.file_size for i in z.infolist()) + (links.size() if links else 0), man["title"])
            self.mod_enemies(man)
            now = at["stages"][0]["chapter"] if at and at["stages"] else None
            chapter = self.number(now or wanted or entry.get("wanted"), entry["id"])
            notes = ml.install(entry["id"], chapter, at["package"] if at else None)["warnings"]
            # (the app's game finds a stage's music in any package order: fork stagelist.cpp)
            order = set(ml.order_warnings(ml.packages(self.cfg)))
            self.waits(entry, False)
            return chapter, [n for n in notes if n not in order]
        man = self.manifest(kind, entry["path"])
        if self.never_music(man):
            raise ContentError(self.never_music(man))
        if man.get("soundtrack") and not ml._soundtrack_made(entry):
            raise ContentError("its music has to be made first, from your own copy of %s" % man["rom"]["name"])
        src = ml._music_src(entry)
        size = os.path.getsize(src)
        _memory(size, man["title"])
        _room(self.cfg["content_root"], size, man["title"])
        try:
            notes = ml.music_install(entry["id"])["warnings"]
            self.out(entry, False)
            return None, notes
        except ValueError as e:
            if "no official DLC header" in str(e) or "unpacks its DLC at its first start" in str(e):
                raise ContentError(MUSIC_NO_DLC) from None
            raise

    def waits(self, entry, on, wanted=None):
        """Whether a chapter is still to go into the game (its ROM isn't chosen yet, or it is just being put in: a process that Android ends then
        leaves the mark, and adding the file again puts it in), and the number a list asked for."""
        if on or any("waits" in e for e in self.entries("chapter") if e["id"] == entry["id"]):
            self.store("chapter", [dict({k: v for k, v in e.items() if k not in ("waits", "wanted")}, **(dict({"waits": True}, **({"wanted": wanted} if wanted else {})) if on else {}))
                                   if e["id"] == entry["id"] else e for e in self.entries("chapter")])

    def take_out(self, kind, entry):
        at = entry.get("package") or self.installed(kind).get(entry["id"])
        if at and at["kind"] == "editor":
            return self.ml.uninstall_editor_level(at["package"], at["name"])
        if at and kind == "chapter":
            self.ml.uninstall_package(at["package"], None if "package" in entry else "must")   # (its file gone: a new one is made first)
        elif at:
            self.ml.music_uninstall(at["package"])
        return bool(at)

    def drop(self, kind, entry):
        if "package" in entry:
            self.take_out(kind, entry)
            return
        (self.ml.forget if kind == "chapter" else self.ml.music_forget)(entry["id"], True)

    # ------------------------------------------------------------ adding
    def add_pack(self, kind, path, name, move, wanted=None, listed=False, into=False):
        """A chapter or music pack: a new one goes on the list and into the game, another version of a listed one takes its
        place (same chapter number; one the player has out of the game stays out). One that can't go in leaves everything as it was. listed: it comes in a mod list, which
        never replaces what is here. into: a chapter the player has out of the game goes in too."""
        ml = self.ml
        if kind == "music":
            _memory(os.path.getsize(path), name)
        man = self.manifest(kind, path)
        title = man["title"]
        why = self.never(path, man) if kind == "chapter" else self.never_music(man)
        if why:
            raise Unfit("%s can't be used here: %s" % (title, why))
        uuid = ml._pack_uuid(man, path) if kind == "chapter" else man.get("uuid") or ""
        old = next((e for e in self.entries(kind) if uuid and self.uuid_of(kind, e["path"]) == uuid), None)
        # (one that came in with a save zip: the file makes it one of the list, in the place it has in the game)
        guest = None if old else next((e for e in self.strangers(kind) if uuid and str((e["package"]["mod"] or {}).get("uuid") or "").lower() == uuid.lower()
                                       and e["package"]["kind"] != "editor"), None)
        if (old or guest) and listed:
            return "%s is here already: it stays as it is." % (old or guest)["title"]
        stem = os.path.splitext(name)[0]
        dest = ml._free_chapter_path(stem) if kind == "chapter" else ml._music_dest(stem)
        if move:
            os.replace(path, dest)
        else:
            _room(os.path.dirname(dest), os.path.getsize(path), title)
        undo, inside = None, self.installed(kind)
        before, off = self.entries(kind), bool(old) and not into and not old.get("waits") and old["id"] not in self.installed(kind)
        if off and kind == "music" and man.get("soundtrack") and not old.get("out") and not ml._soundtrack_made(old):
            off = False   # (it was never in the game, because its music isn't made yet: the player took nothing out)
        try:
            if not move:
                shutil.copyfile(path, dest)
            if old:   # (its id stays, and with it its number; the old file goes once the new one is in the game)
                # (replaces: until it is, for a process that Android ends meanwhile: recover)
                self.store(kind, [dict(e, path=dest, copied=True, title=title, replaces=old) if e["id"] == old["id"] else e for e in before])
                entry = next(e for e in self.entries(kind) if e["id"] == old["id"])
            else:
                entry = ml.track(dest, True) if kind == "chapter" else ml._music_entry(dest, True)
                if guest:
                    undo = self.adopt(guest["package"], entry["id"])
            if kind == "chapter" and not off:
                self.waits(entry, True, wanted or entry.get("wanted"))
            if kind == "music" and off:
                self.out(entry, True)
            if kind == "music" and man.get("soundtrack") and not ml._soundtrack_made(entry):
                chapter, notes = None, None   # (on the list; the game keeps the version it has)
            elif kind == "chapter" and self.roms(dest, man):
                chapter, notes = None, None   # (the same: its enemies wait for the player's ROM)
            else:
                chapter, notes = self.put(kind, entry, wanted)   # (also one that stays out: only this tells that it can go in)
        except BaseException:
            now = next((e for e in self.entries(kind) if e["path"] == dest), None)
            if undo:   # (the game keeps the one it has)
                undo()
            elif now and not old and not guest and now["id"] not in inside:   # (it may have failed after its package was put in place)
                self.take_out(kind, now)
            self.store(kind, before)
            if os.path.exists(dest):
                os.remove(dest)
            raise
        if old:
            self.replaced(kind, old["id"])
        if notes is None and kind == "chapter":
            return "%s was %s. It is made with your own copy of %s: choose that file under Chapters." % (
                title, "updated" if old or guest else "added", " and ".join(label for label, _owns in self.roms(dest, man)))
        if notes is None and self.music_here(man):   # (as the PC does: made at once from the copy that is here)
            try:
                text = self.make_music(entry, not off)
                return "%s %s" % ("%s was %s." % (title, "updated" if old else "added"), text)
            except Stopped:
                return "%s was added. Stopped: under Music it has a button that makes its music." % title
            except Exception as ex:  # noqa: BLE001  (it is on the list; its button makes it another time)
                return "%s was added, but its music could not be made: %s." % (title, said(ex))
        if notes is None:
            return "%s was added. Its music is made from your own copy of %s: choose that file under Music." % (title, man["rom"]["name"])
        if off:
            self.take_out(kind, entry)
            if kind == "music":
                self.out(entry, True)
            return "%s was updated. It is out of the game, as before." % title
        text = "%s was %s%s." % (title, "updated" if old or guest else "added", " as chapter %d" % chapter if chapter else "")
        need = self.note(man, ml.HODMODS.list(self.cfg)) if kind == "chapter" else ""
        return " ".join([text] + ([need] if need else []) + [n[:1].upper() + n[1:] + "." for n in notes])

    def replaced(self, kind, entry_id):
        """The new version of an entry is in: the old one's file goes."""
        entries = self.entries(kind)
        old = next((e.pop("replaces", None) for e in entries if e["id"] == entry_id), None) or {}
        self.store(kind, entries)
        if old.get("copied") and os.path.exists(old["path"]) and old["path"] not in {e["path"] for e in entries}:
            os.remove(old["path"])

    def recover(self):
        """An update that was cut off: the new version stays when it is the one in the game, else the old one is back."""
        from modloader import modlist
        for kind in ("chapter", "music"):
            for e in self.entries(kind):
                if kind == "chapter" and e.get("waits") and not e.get("replaces"):   # (put in, and ended before the mark was gone?)
                    at = self.installed(kind).get(e["id"])
                    try:
                        if at and at["mod"].get("pack_sha256") == modlist.pack_hash(e["path"]):
                            self.waits(e, False)
                    except (ValueError, OSError):
                        pass
                if not e.get("replaces"):
                    continue
                at, new = self.installed(kind).get(e["id"]), False
                try:
                    new = bool(at) and at["mod"].get("pack_sha256") == modlist.pack_hash(self.ml._music_src(e) if kind == "music" else e["path"])
                except (ValueError, OSError):
                    pass
                if new or not os.path.exists(e["replaces"]["path"]):
                    self.replaced(kind, e["id"])
                    continue
                self.store(kind, [e["replaces"] if x["id"] == e["id"] else x for x in self.entries(kind)])
                if os.path.exists(e["path"]):
                    os.remove(e["path"])

    def add_list(self, path, folder, step):
        """What a .hodlist holds: its chapters at the list's numbers where those are free, its mods off as any added mod. What
        is here already stays: taking things out for a list is left to the player."""
        from modloader import modlist
        from hodlib import chapterpack
        lst, _members = modlist.read(path)
        here = {m["id"] for m in self.ml.HODMODS.list(self.cfg)}
        held = [("mod", g["title"], g["file"], None) for g in lst["game_mods"] if g["file"]] + \
            [("chapter", c["title"], c["file"], c["chapter"]) for c in lst["chapters"] if c["file"]]   # (a chapter may have enemies of a mod)
        if not held:
            raise ContentError(NO_FILES)
        ids = [g["id"] for g in lst["game_mods"] if g["file"]] + [None] * len(lst["chapters"])
        texts, bad = [], []
        for n, (kind, title, member, chapter) in enumerate(held):
            if os.path.exists(os.path.join(folder, STOP)):
                bad.append("Stopped: %s and what comes after it in the list was not added." % title)
                break
            step(title)
            if kind == "mod" and ids[n] in here:
                texts.append("%s is here already: it stays as it is." % title)
                continue
            part = os.path.join(folder, "tmp", "listed%d%s" % (n, os.path.splitext(member)[1]))
            try:
                with modlist.ziputil.SafeZip(path) as z:
                    _room(folder, z.getinfo(member).file_size, title)
                modlist.member_to(path, member, part, chapterpack.MAX_BYTES)
                texts.append(self.add_mod(part) if kind == "mod" else self.add_pack(kind, part, title + ".hodchapter", True, chapter, True))
            except Exception as e:  # noqa: BLE001  (one that can't be here doesn't keep the others out)
                bad.append(said(e, title))
            finally:
                if os.path.exists(part):
                    os.remove(part)
        if not texts:
            raise ContentError("\n".join(bad))
        return "\n".join(texts + bad)

    def add_host(self, path, folder, step):
        """What this player lacks of a room's host, as the PC's Import adds it (modloader.check_list says what that is, listed_chapter
        and listed_mod look at each file): the host's version takes the place of another one here. -> (text, whether to keep the list:
        something could go in another time)."""
        from hodlib import chapterpack
        from modloader import modlist
        ml = self.ml
        report, (lst, _members) = ml.check_list(path), modlist.read(path)
        lst, _part_of_game = ml._without_built_in(self.cfg, lst)   # (as check_list reads it: its rows are paired with these)
        todo = [("mod", g) for g, r in zip(lst["game_mods"], report["game_mods"]) if r["status"] == "in-file"] + \
            [("chapter", c) for c, r in zip(lst["chapters"], report["chapters"]) if r["status"] == "in-file"]   # (it may have enemies of a mod)
        texts, bad, keep = [], [], False
        for n, (kind, one) in enumerate(todo):
            title = one["title"]
            if os.path.exists(os.path.join(folder, STOP)):
                bad.append("Stopped: %s and what comes after it was not added." % title)
                keep = True
                break
            step(n, len(todo), title)
            part = os.path.join(folder, "tmp", "host%d" % n, one["id"] + ".hodmod" if kind == "mod" else "chapter.hodchapter")
            try:
                os.makedirs(os.path.dirname(part), exist_ok=True)
                with modlist.ziputil.SafeZip(path) as z:
                    _room(folder, z.getinfo(one["file"]).file_size, title)
                if kind == "mod":
                    data = ml.listed_mod(path, one)
                    with open(part, "wb") as f:
                        f.write(data)
                    texts.append(self.add_mod(part))
                else:
                    ml.listed_chapter(path, one, lst["settings_in_hashes"], part)
                    u = self.uuid_of("chapter", part)
                    if u != one["uuid"] and any(self.uuid_of("chapter", e["path"]) == u for e in self.entries("chapter")):
                        raise ContentError("%s in the list is another chapter than it says" % title)   # (it would replace one unannounced)
                    texts.append(self.add_pack("chapter", part, title + chapterpack.EXT, True, one["chapter"], into=True))
            except Exception as e:  # noqa: BLE001  (one that can't be here doesn't keep the others out)
                bad.append(said(e, title))
                keep = keep or not isinstance(e, Unfit)
            finally:
                shutil.rmtree(os.path.dirname(part), ignore_errors=True)
        lacking = [r["title"] for r in report["chapters"] + report["game_mods"] if r["status"] in ("missing", "other-version")]
        if lacking:
            bad.append("The host's files don't have: %s." % ", ".join(lacking[:5]))
        out = [r["title"] for r in report["chapters"] if r.get("out")]
        if out:
            texts.append("The host plays with %s, which you have but not in the game: put it in under Mods." % " and ".join(out[:5]))
        return "\n".join(bad + texts) or "You have everything the host sent already.", keep

    def add(self, path, name, folder, move, step=lambda what: None):
        """One file -> what to tell the player."""
        kind = kind_of(path, name)
        if kind == "mod":
            return self.add_mod(path)
        if kind in ("chapter", "music"):
            return self.add_pack(kind, path, name, move)
        if kind == "list":
            return self.add_list(path, folder, step)
        if kind == "profile":
            p = self.ml.PROFILES.import_file(path)
            old = next((q["name"] for q in self.ml.PROFILES.read()["profiles"] if q["name"] != p["name"] and re.fullmatch(re.escape(q["name"]) + r" \(\d+\)", p["name"], re.I) and q["mods"] == p["mods"]), None)
            if old:   # ("Add all" of a folder, once more)
                self.ml.PROFILES.delete(p["name"])
                return "The profile %s is here already." % old
            return "The profile %s was added. Switch to it under Mods, Mod profiles." % p["name"]
        raise ContentError("%s can't be added: %s" % (name, NOT_HERE.get(kind, "it is no mod, chapter or music pack")))

    # ------------------------------------------------------------ a soundtrack from the player's own game
    def music_need(self, man):
        from hodlib.scratch import ownrom
        return ownrom.music_need(man["rom"]["code"], man["rom"]["name"])

    def music_here(self, man):
        """Whether the copy a soundtrack is made from is kept already."""
        from hodlib.scratch import ownrom
        return bool(ownrom.kept_for(self.music_need(man)))

    def music_progress(self, done, whole, title):
        """Told between two tracks: for the page, and Stop counts."""
        at = os.path.join(self.ml.DATA, PROGRESS)
        if os.path.exists(os.path.join(self.ml.DATA, STOP)):
            raise Stopped()
        with open(at + ".new", "w", encoding="utf-8") as f:
            json.dump({"done": done, "whole": whole, "what": title or ""}, f)
        os.replace(at + ".new", at)

    def take_music(self, entry, path, copied, stop):
        """Asked at a soundtrack: its music, from this file (kept from then on) or from the copy kept already; then whatever else waited for that
        game. Stopped or failed before this music is made: a copy that is new goes again. -> what to tell the player"""
        from hodlib.scratch import ownrom
        man = self.manifest("music", entry["path"])
        if not man.get("soundtrack"):
            raise ContentError("that music pack needs no game of yours")
        try:
            fresh = self.keep([self.music_need(man)], path, copied, stop) if path else None
        except ValueError:
            if stop():
                raise Stopped() from None
            raise
        try:
            said_ = [self.make_music(entry)]
        except BaseException:
            if fresh and not self.ml._soundtrack_made(self.find(entry["id"])[1]):   # (made, but it can't go into the game yet: the copy has done its work)
                ownrom.drop_kept(fresh)
            raise
        more, bad = self.rest_of_copy(lambda what: self.music_progress(0, 1, what), stop)
        return "\n".join(bad + said_ + more)

    def rest_of_copy(self, tell, stop, entry=None):
        """What a copy that was just kept does for: the mods' files, the chapters that wait (this one first) and the soundtracks. -> (what to tell,
        what went wrong). The mods come before the chapters: one with an enemy of a mod goes in only when that mod has its files. Stopped at the
        mods, the chapters still go in."""
        import phone_games
        from hodlib import resrecipes
        made, wrong, music, worse, stopped = [], [], [], [], False
        try:
            made, wrong = phone_games.fill_all(self.ml, self.cfg, tell, stop)
        except (Stopped, resrecipes.Stopped):
            stopped = True
        said_, bad = self.put_waiting(entry)
        try:
            if not stopped:
                music, worse = self.make_waiting()
        except Stopped:
            stopped = True
        return said_ + made + music + ["Stopped: what else is made from this copy has a button for it."] * stopped, bad + wrong + worse

    def out(self, entry, on):
        """Whether the player has a music pack out of the game: a soundtrack that is made by itself later stays out then."""
        self.store("music", [dict({k: v for k, v in e.items() if k != "out"}, **({"out": True} if on else {})) if e["id"] == entry["id"] else e
                             for e in self.entries("music")])

    def make_waiting(self):
        """The soundtracks on the list whose copy is kept and whose music isn't made yet. -> (what to tell, what went wrong)"""
        said_, bad = [], []
        for e in self.entries("music"):
            try:
                man = self.manifest("music", e["path"])
                if man.get("soundtrack") and not self.never_music(man) and not self.ml._soundtrack_made(e) and self.music_here(man):
                    said_.append(self.make_music(e, not e.get("out")))
            except Stopped:
                raise
            except Exception as ex:  # noqa: BLE001  (one that can't be made doesn't keep the others out)
                bad.append(said(ex, e["title"]))
        return said_, bad

    def make_music(self, entry, into=True):
        """From the kept copy. into: it also goes into the game."""
        from hodlib import musicpack
        from hodlib.scratch import ownrom
        ml = self.ml
        man = musicpack.read_manifest(entry["path"])
        rom = ownrom.kept_for(self.music_need(man))
        if not rom:
            raise ContentError("your copy of %s is not here any more: choose the file again" % man["rom"]["name"])
        out = os.path.join(ml.MUSIC_DIR, "rendered", entry["id"] + musicpack.EXT)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        _room(os.path.dirname(out), sum(t["bytes"] for t in man["tracks"]), man["title"])
        source = ml._file_sha(entry["path"])
        _man, notes = musicpack.render_recipe_pack(entry["path"], rom, out, self.music_progress)
        self.store("music", [dict(e, rendered=out, rendered_from=source, render_notes=notes) if e["id"] == entry["id"] else e
                             for e in self.entries("music")])
        _chapter, more = self.put("music", self.find(entry["id"])[1]) if into else (None, [])
        return " ".join(["%s is ready." % man["title"]] + [n[:1].upper() + n[1:] + "." for n in notes + more])

    # ------------------------------------------------------------ what is made from the player's own game
    def keep(self, needs, path, progress, cancel):
        """The file becomes the kept copy for these needs. -> its game's code when there was none before, else None"""
        from hodlib.scratch import ownrom
        if needs:
            try:   # (unpacked here, or moved: that needs room only on another disk part)
                with zipfile.ZipFile(path) as z:
                    size = max([i.file_size for i in z.infolist()] or [0])
            except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError):
                size = 0 if os.stat(path).st_dev == os.stat(self.ml.DATA).st_dev else os.path.getsize(path)
            _room(self.ml.DATA, size, "your copy")
            before = ownrom.kept_roms()
            code = ownrom.keep(needs, path, progress, cancel)
            return None if code in before else code
        return None

    def take_rom(self, entry, path, progress, cancel, tell):
        """The file is the copy this chapter waits for: it is kept, and what waited for it goes into the game -> what to tell the player."""
        roms = self.roms(entry["path"], self.manifest("chapter", entry["path"]))
        self.keep(roms[0][1] if roms else [], path, progress, cancel)
        said_, bad = self.rest_of_copy(tell, cancel, entry)
        return "\n".join(bad + said_)

    def take_for_mod(self, mod_id, source, path, progress, cancel, tell):
        """The same, asked at a mod. path: None when the copy is kept already. Stopped or failed before the mod has its files: a copy that is new goes again."""
        import phone_games
        from hodlib.scratch import ownrom
        mod = next((m for m in self.ml.HODMODS.list(self.cfg) if m["id"] == mod_id), None)
        foes = phone_games.enemy_needs(mod, source) if mod else []
        needs = foes or [n for _res, s, n in phone_games._lacks(self.ml, mod) if s["id"] == source][:1] if mod else []
        if mod and not needs:   # (asked for again after Android ended the app: the files were made meanwhile, or none is lacking)
            return "%s has that file now." % mod.get("title", mod_id)
        if not needs:
            raise ContentError("that mod is not in the list any more")
        fresh = self.keep(needs, path, progress, cancel) if path else None
        try:
            # (enemies: nothing to make now, each level with one takes what it needs when it goes in)
            text = "%s has your copy of %s now." % (mod["title"], needs[0].label) if foes and path else phone_games.fill(self.ml, self.cfg, mod, tell, cancel)
            if not text:
                raise ContentError("that copy is not here any more: choose the file again")
        except BaseException:
            if fresh:
                ownrom.drop_kept(fresh)
            raise
        from hodlib import resrecipes
        said_, bad = [text], []
        try:
            made, bad = phone_games.fill_all(self.ml, self.cfg, tell, cancel)
            said_ += made
            more, wrong = self.put_waiting()
            said_, bad = said_ + more, bad + wrong
            made, wrong = self.make_waiting()
            said_, bad = said_ + made, bad + wrong
        except (Stopped, resrecipes.Stopped):
            said_.append("Stopped: what else is made from this copy has a button for it.")
        return "\n".join(bad + said_)

    def put_waiting(self, entry=None):
        """The chapters that wait for a copy go into the game when it is here, this one first. -> (what to tell, what went wrong)"""
        said_, bad = [], []
        for e in ([entry] if entry else []) + [e for e in self.entries("chapter") if e.get("waits") and not (entry and e["id"] == entry["id"])]:
            try:
                more = self.roms(e["path"], self.manifest("chapter", e["path"]))
                if more and e is not entry:
                    continue
                if more:   # (one chapter with things of two games)
                    said_.append("%s needs your own copy of %s too." % (e["title"], more[0][0]))
                    continue
                chapter, notes = self.put("chapter", self.find(e["id"])[1])
                said_ += ["%s is in the game%s." % (e["title"], " as chapter %d" % chapter if chapter else "")] + [n[:1].upper() + n[1:] + "." for n in notes]
            except Exception as ex:  # noqa: BLE001  (the copy is here; one chapter that can't go in doesn't keep the others out)
                bad.append(said(ex, e["title"]))
        return said_, bad

    def drop_rom(self, game):
        from hodlib.scratch import ownrom
        name = next((r["name"] for r in self.kept() if r["game"] == game), None)
        if not name or not ownrom.drop_kept(game):
            raise ContentError("that copy is not here any more")
        from hodlib import enemy_made
        enemy_made.clear()   # (what was made from it)
        return "Your copy of %s was removed from this app. Chapters that are in the game and mods that have their files keep them; to put a chapter in again you choose the file again." % name

    def kept(self):
        """The copies kept here: [{"game", "name", "bytes"}]."""
        from hodlib import gamelibrary, romart, romtiles
        from hodlib.scratch import ownrom
        return [{"game": g, "name": str((romart.ROMS.get(g) or romtiles.GAMES.get(g) or {}).get("name") or gamelibrary._game(g)["label"]), "bytes": n} for g, n in ownrom.kept_roms().items()]

    # ------------------------------------------------------------ for the screen
    def shown(self):
        chapters, music, mods = [], [], self.ml.HODMODS.list(self.cfg)
        inside = self.installed("chapter")
        for e in self.entries("chapter"):
            row = {"id": e["id"], "title": e.get("title") or os.path.basename(e["path"]), "author": "", "chapter": 0,
                   "on": e["id"] in inside, "problem": "", "needs": [], "rom": ""}
            if row["on"] and inside[e["id"]]["stages"]:
                row["chapter"] = inside[e["id"]]["stages"][0]["chapter"]
            try:
                man = self.manifest("chapter", e["path"])
                row.update(title=man["title"], author=str(man.get("author") or "")[:60], problem=self.never(e["path"], man, mods),
                           needs=self.needs(man, mods))
                if not row["problem"] and (not row["on"] or e.get("waits")):   # (one in the game has its enemies: they are made when it goes in)
                    row["rom"] = next((label for label, _owns in self.roms(e["path"], man, mods)), "")
                    if row["on"] and not row["rom"] and (man.get("needs_rom") or man.get("needs_roms") or self.mods_rom_enemies(man, mods)):   # (its copy is here, but putting it in was cut off or failed: the game has the older version)
                        row["problem"] = "the game still has its older version: turn it off and on again"
            except (ValueError, OSError) as ex:
                row["problem"] = "its file can't be read (%s)" % ex
            chapters.append(row)
        for e in self.strangers("chapter"):
            p = e["package"]
            row = {"id": e["id"], "title": e["title"], "author": str((p["mod"] or {}).get("author") or "")[:60], "chapter": p["stages"][0]["chapter"] if p["stages"] else 0,
                   "on": True, "problem": self.whole(p), "needs": [], "rom": "", "unlisted": True}
            if p["kind"] == "editor":   # (no file of its own could take its place)
                row["editor"] = True
            try:
                row["needs"] = self.needs(p["mod"] or {}, mods)
            except (ValueError, TypeError, AttributeError):   # (damaged: the start says what it lacks)
                pass
            chapters.append(row)
        for row in chapters:   # (two levels of one number: only a save zip brings that about, and the game shows one of them)
            twin = next((r["title"] for r in chapters if r is not row and r["chapter"] and r["chapter"] == row["chapter"]), None)
            if twin and row.get("unlisted") and not row["problem"]:
                row["problem"] = "%s has the same chapter number: remove one of the two" % twin
        inside = self.installed("music")
        for e in self.entries("music"):
            row = {"id": e["id"], "title": e.get("title") or os.path.basename(e["path"]), "tracks": 0, "on": e["id"] in inside,
                   "problem": "", "rom": ""}
            try:
                man = self.manifest("music", e["path"])
                row.update(title=man["title"], tracks=len(man["tracks"]), problem=self.never_music(man))
                if not row["problem"] and man.get("soundtrack") and not self.ml._soundtrack_made(e):
                    row["rom"], row["here"] = man["rom"]["name"], self.music_here(man)
            except (ValueError, OSError) as ex:
                row["problem"] = "its file can't be read (%s)" % ex
            music.append(row)
        for e in self.strangers("music"):
            tracks = (e["package"]["mod"] or {}).get("tracks")
            music.append({"id": e["id"], "title": e["title"], "tracks": len(tracks) if isinstance(tracks, list) else 0, "on": True,
                          "problem": self.whole(e["package"]), "rom": "", "unlisted": True})
        chapters.sort(key=lambda r: (not r["on"], r["chapter"], r["title"].lower()))
        return {"chapters": chapters, "music": music, "roms": self.kept()}

    def sweep(self):
        """What an adding that was cut off left: updates half done, and files that are on no list."""
        from hodlib import enemy_made
        from hodlib.scratch import ownrom
        data = self.ml.DATA
        ownrom.sweep_kept()
        enemy_made.sweep()
        self.recover()
        for folder, kind, ext in ((os.path.join(data, "mods"), "chapter", ".hodchapter"), (self.ml.MUSIC_DIR, "music", ".hodmusic")):
            if glob.glob(os.path.join(glob.escape(data), ("mods" if kind == "chapter" else "music") + ".json.*bad*")):
                continue   # (the list was damaged and set aside: its files are all that is left)
            listed = {os.path.basename(e["path"]) for e in self.entries(kind)}
            for f in os.listdir(folder) if os.path.isdir(folder) else []:
                if f.endswith(ext) and f not in listed:
                    os.remove(os.path.join(folder, f))


def said(e, name=""):
    """An error in words for the player."""
    if isinstance(e, OSError) and e.errno == errno.ENOSPC:
        text = "the space on this device ran out"
    elif isinstance(e, MemoryError):
        text = "it needs more memory than is free now: close other apps and try again"
    elif isinstance(e, (ContentError, ValueError)) or type(e).__module__.split(".")[0] in ("hodlib", "modloader", "phone", "phone_missing"):
        text = str(e) or type(e).__name__
    else:
        traceback.print_exc()
        text = "something went wrong (%s: %s)" % (type(e).__name__, e)
    return text if not name or name in text else "%s: %s" % (name, text)


def _delete(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _add_many(content, data, files):
    """Every file is tried; stopped between two of them, what is in stays and the rest is not touched."""
    good, bad, stopped = [], [], False
    last = [0.0]

    def step(done, what):
        if time.monotonic() - last[0] > 0.3:
            last[0] = time.monotonic()
            with open(os.path.join(data, PROGRESS + ".new"), "w", encoding="utf-8") as f:
                json.dump({"done": done, "whole": len(files), "what": what}, f)
            os.replace(os.path.join(data, PROGRESS + ".new"), os.path.join(data, PROGRESS))
    try:
        def later(one):   # (the mods first, then lists, which may hold some: a chapter may have enemies of one)
            try:
                return {"mod": 0, "list": 1}.get(kind_of(str(one["path"]), str(one["name"])), 2)
            except OSError:   # (said when its turn comes)
                return 2
        order = sorted(files, key=later) if len(files) > 1 else files
        for n, one in enumerate(order):
            path, name = str(one["path"]), os.path.basename(str(one["name"]))
            if os.path.exists(os.path.join(data, STOP)):
                stopped = True
                break
            step(n, name)
            try:
                good.append(content.add(path, name, data, True, lambda what, n=n: step(n, what)))
                write_shown(content, data)   # (also when Android ends this process before the last one)
            except Exception as e:  # noqa: BLE001  (the others go on)
                bad.append(said(e, name))
            finally:
                _delete(path)
    finally:
        for one in files:
            _delete(str(one["path"]))
    lines = bad + good if len(files) > 1 else good + bad
    if len(files) > 1:
        lines.insert(0, "%d of %d files added%s." % (len(good), len(files), ", then stopped: add the others again to go on" if stopped else ""))
    elif stopped:
        lines = ["Stopped: nothing was added."]
    return {"ok": bool(good) or stopped, "text": "\n".join(lines)}


def write_shown(content, data, shown=None):
    """shown: content.shown(), where the caller has it."""
    path = os.path.join(data, SHOWN)
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        json.dump(content.shown() if shown is None else shown, f, indent=1)
    os.replace(path + ".new", path)


def run(content, data, command, argument):
    """The answer as a dict; raises with words for the player. The app prepares again before the next start (phone.py marks it)."""
    ml, last = content.ml, [0.0]

    def stop():
        return os.path.exists(os.path.join(data, STOP))

    def copied(done, whole, _name):
        if time.monotonic() - last[0] > 0.3:
            last[0] = time.monotonic()
            with open(os.path.join(data, PROGRESS + ".new"), "w", encoding="utf-8") as f:
                json.dump({"done": 0, "whole": 1, "part": done >> 10, "parts": whole >> 10, "what": "your copy"}, f)
            os.replace(os.path.join(data, PROGRESS + ".new"), os.path.join(data, PROGRESS))
    was, ml._IN_SYNC[0] = ml._IN_SYNC[0], True   # (the mods' own packages are the next prepare's work, not each install's)
    try:
        content.sweep()
        if command == "add_many":
            return _add_many(content, data, json.loads(argument)["files"])
        if command == "add":
            return {"text": content.add(argument, os.path.basename(argument), data, False)}
        if command == "add_host":
            path = os.path.join(data, HOST_FILES)
            if not os.path.isfile(path):
                raise ContentError("the host's files are not here any more: get them again in the room")

            def step(done, whole, what):
                with open(os.path.join(data, PROGRESS + ".new"), "w", encoding="utf-8") as f:
                    json.dump({"done": done, "whole": whole, "what": what}, f)
                os.replace(os.path.join(data, PROGRESS + ".new"), os.path.join(data, PROGRESS))
                write_shown(content, data)   # (also when Android ends this process before the last one)
            text, keep = content.add_host(path, data, step)
            if not keep:
                _delete(path)
            return {"text": text + ("\nThe host's files stay here: add them again to go on, or delete them." if keep else ""), "kept": keep}
        if command == "own_music":
            out = [e for e in content.entries("music") + content.strangers("music") if content.take_out("music", e)]
            for e in out:
                content.out(e, True)
            return {"text": "The game plays its own music again." if out else "No music pack is on: the game plays its own music."}
        if command == "make_music":
            asked = json.loads(argument)
            path = str(asked.get("path") or "")
            try:
                entry = content.find(str(asked["id"]))[1]
                if "package" in entry:
                    raise ContentError(NO_FILE)
                return {"text": content.take_music(entry, path, copied, stop)}
            except Stopped:
                return {"text": "Stopped. Choose the file again to make the music." if path else "Stopped: its music is not made yet."}
            finally:
                if path:
                    _delete(path)
        if command == "take_rom":
            asked = json.loads(argument)
            path = str(asked.get("path") or "")
            from hodlib import resrecipes

            def tell(what):
                with open(os.path.join(data, PROGRESS + ".new"), "w", encoding="utf-8") as f:
                    json.dump({"done": 0, "whole": 1, "what": what}, f)
                os.replace(os.path.join(data, PROGRESS + ".new"), os.path.join(data, PROGRESS))
            try:
                if asked.get("mod"):
                    return {"text": content.take_for_mod(str(asked["mod"]), str(asked.get("source")), path or None, copied, stop, tell)}
                kind, entry = content.find(str(asked["id"]))
                if kind != "chapter" or "package" in entry:
                    raise ContentError("that needs no file of yours")
                return {"text": content.take_rom(entry, path, copied, stop, tell)}
            except resrecipes.Stopped:
                return {"text": "Stopped. Choose the file again to go on."}
            except ValueError as e:
                if stop():
                    return {"text": "Stopped. Choose the file again to go on."}
                raise ContentError(str(e)[:1].upper() + str(e)[1:] + ".") from None
            finally:
                if path:
                    _delete(path)
        if command == "drop_rom":
            return {"text": content.drop_rom(argument)}
        kind, entry = content.find(argument)
        if command == "take_out":
            content.take_out(kind, entry)
            if "package" not in entry:
                content.waits(entry, False) if kind == "chapter" else content.out(entry, True)
            return {"text": "%s is out of the game." % entry["title"]}
        if command == "drop":
            content.drop(kind, entry)
            return {"text": "%s was removed." % entry["title"]}
        chapter, notes = content.put(kind, entry)
        return {"text": " ".join(["%s is in the game%s." % (entry["title"], " as chapter %d" % chapter if chapter else "")] +
                                 [n[:1].upper() + n[1:] + "." for n in notes])}
    finally:
        ml._IN_SYNC[0] = was
        _delete(os.path.join(data, PROGRESS))
        _delete(os.path.join(data, STOP))
