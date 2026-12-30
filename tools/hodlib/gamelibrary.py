"""Your games: the player's own copies of other games (ROMs, discs, PC games), linked once for every part of HoD Tools.

Settings > Your games (modloader/static/yourgames.js) shows and changes the list; everything that asks for a game file looks here
first and links what the player chooses there. A link is the file's path and what it was recognised as: no game is copied, none
is changed, and nothing leaves this PC. A place that uses a link still makes its own checks: the list only says where a file is.

  <loader data>/game_library.json   (gamepaths.loader_data(): in the tools' folder)
  {"format": "hod-game-library", "version": 1, "notice": "" | "shown" (the first-launch notice), "folders": [searched ones],
   "files": [{"id": artbrowse's source id, "path", "kind": a hodlib/dumps kind, "label", "size", "mtime_ns",
              "games": [{"code", "label", "exact": true | false | null}] | null (not looked at yet), "how": "chosen" | "found"}]}

games: what the file holds (a Double Pack and a Steam collection several; [] a file a reader opens and no table knows: Art & Sounds
takes those too). code: the game code in a GBA or DS ROM's header, the reader tables' code for the others, a PS1 disc's boot file
as SLUS_00067. exact: whether it is byte for byte the release the tables name (null: they name no hash). The list's order is the
order of linking: the file chosen last wins, a found one never wins over a chosen one (path_for).

The four lists kept before this one (rom_sources.json, art_browser.json, music_roms.json, the music drafts' roms.json) are read in
when there is no game_library.json yet, and stay as they are.
"""
import hashlib
import json
import os
import re
import threading
import time

from . import dumps

NAME = "game_library.json"
TESTS = "HOD_TEST_GAME_LIBRARY"   # (a folder: the tests that run the real servers have their list there, never in the player's)
FORMAT, VERSION = "hod-game-library", 1
DATA = None            # (None: gamepaths.loader_data(); the Mod Loader's own folder when it is another, and the tests')
MAX_FILES, MAX_FOLDERS, MAX_LIST = 500, 16, 4 << 20
MAX_ENTRIES, MAX_DEPTH = 20000, 12     # (a search stops there and says so)
REGIONS = {"E": "USA", "P": "Europe", "J": "Japan", "K": "Korea"}
BOOT_RE = re.compile(r"(S[CL][A-Z]{2})_(\d{3})\.(\d{2})\Z", re.I)
CARTS, DISCS, PC = "Handhelds and consoles", "Discs", "PC games"

# (id, name, group, the codes its files can have: all that begin with one of these)
FAMILIES = (
    ("cotm", "Castlevania: Circle of the Moon", CARTS, ("AAM",)),
    ("hodis", "Castlevania: Harmony of Dissonance", CARTS, ("ACH",)),
    ("aos", "Castlevania: Aria of Sorrow", CARTS, ("A2C",)),
    ("doublepack", "Castlevania Double Pack", CARTS, ("BXK",)),
    ("dos", "Castlevania: Dawn of Sorrow", CARTS, ("ACV",)),
    ("por", "Castlevania: Portrait of Ruin", CARTS, ("ACB",)),
    ("ooe", "Castlevania: Order of Ecclesia", CARTS, ("YR9",)),
    ("cv1", "Castlevania (NES)", CARTS, ("NES-CV1",)),
    ("cv2", "Castlevania II: Simon's Quest (NES)", CARTS, ("NES-CV2",)),
    ("cv3", "Castlevania III: Dracula's Curse (NES)", CARTS, ("NES-CV3",)),
    ("oos", "Castlevania: Order of Shadows (phone game)", CARTS, ("OOS-J2ME",)),
    ("sotn", "Castlevania: Symphony of the Night (PlayStation)", DISCS, ("SLUS_00067", "SLPM_86023", "SLPM_87328", "SLES_00524", "SCPS_45")),
    ("rusty", "Rusty (PC-98)", DISCS, ("PC98-RUSTY",)),
    ("cotmoon", "Bloodstained: Curse of the Moon", PC, ("COTM-STEAM",)),
    ("cotmoon2", "Bloodstained: Curse of the Moon 2", PC, ("COTM2-STEAM",)),
    ("csplus", "Cave Story+", PC, ("CSPLUS-STEAM",)),
    ("servants", "Gal Guardians: Servants of the Dark", PC, ("GGSD-STEAM",)),
    ("gestalt", "Gestalt: Steam & Cinder", PC, ("GESTALT-STEAM",)),
    ("purge", "Grim Guardians: Demon Purge", PC, ("GGDP-STEAM",)),
    ("lamulana", "La-Mulana", PC, ("LAMULANA-STEAM",)),
    ("lamulana2", "La-Mulana 2", PC, ("LAMULANA2-STEAM",)),
    ("rks", "Rosenkreuzstilette", PC, ("RKS-STEAM",)),
    ("rksf", "Rosenkreuzstilette Freudenstachel", PC, ("RKSF-STEAM",)),
    ("lunanights", "Touhou Luna Nights", PC, ("LUNANIGHTS-STEAM",)),
)
USES = ("Enemies", "Art and sounds", "Music", "Characters", "Level tiles")
_BY_EXT = {".gba": ("gba-rom",), ".nds": ("nds-rom",), ".nes": ("nes-rom",), ".hdi": ("pc98-hdi",), ".nhd": ("pc98-hdi",),
           ".jar": ("j2me-jar",), ".iso": ("ps1-disc",), ".bin": ("ps1-disc",), ".cue": ("ps1-disc",), ".chd": ("ps1-disc",),
           ".exe": ("gba-rom", "nds-rom", "nes-rom", "dxlib-game", "png-game", "pc-game", "inti-game")}
_PACKED = (".7z", ".rar")
_NAMED = re.compile(r"castlevania|dracula|akumajou|rusty|aria of sorrow|symphony of the night|order of ecclesia|circle of the moon", re.I)
_OWN_GAME = re.compile(r"harmony of despair", re.I)   # (HoD itself: Set up OpenHoD's business)


class LibraryError(ValueError):
    """What is wrong with a file or a request, for the player."""


def _need(cond, what):
    if not cond:
        raise LibraryError(what)


# ------------------------------------------------------------------------------------------------ what a file is

def _table():
    from . import artbrowse
    return artbrowse.games_table()


def family_of(code):
    return next((f for f in FAMILIES if code and code.startswith(f[3])), None)


def _runs(code, table_code):
    """Whether a file with this code runs the table entry's recipes (a Double Pack's two entries, a European ROM that keeps
    the USA one's offsets)."""
    from . import gba_art
    return code == table_code or code in [gba_art.header(c) for c in gba_art.codes(table_code)]


_ENEMY_GAMES = {"sig": None, "codes": ()}


def _enemy_codes():
    """The game codes the Enemy Maker's tables take."""
    from .scratch import ownrom
    sig = []
    for tid, path in ownrom.tables():
        try:
            sig.append((path, os.stat(path).st_mtime_ns))
        except OSError:
            pass
    if _ENEMY_GAMES["sig"] != sig:
        codes = []
        for path, _t in sig:
            try:
                codes += [a.get("game_code") for a in ownrom.load_table(path)["accept"]]
            except (ownrom.RomError, OSError, ValueError, KeyError, TypeError):   # (the Enemy Maker's window says what is wrong)
                continue
        _ENEMY_GAMES.update(sig=sig, codes=tuple(codes))
    return _ENEMY_GAMES["codes"]


def uses_of(code):
    """What HoD Tools uses a file with this code for: some of USES."""
    from . import romart, rommusic, romsound, romtiles
    from charhost import romchar
    kinds = {k for ks in rommusic.FORMATS.values() for k in ks}
    has = {"Enemies": code in _enemy_codes(),
           "Art and sounds": any(_runs(code, c) for c in _table()),
           "Music": code in romsound.ROMS and romsound.ROMS[code]["source"] in kinds,
           "Characters": code in romart.ROMS and code[:3] in romchar.GAMES,
           "Level tiles": code in romtiles.GAMES}
    return [u for u in USES if has[u]]


_ROM_ONLY = ("Enemies", "Characters", "Level tiles")   # (these read a ROM file, never a Steam collection)


def is_collection(e):
    """Whether a list entry is a Steam collection's game.exe, picked for the GBA, DS or NES games in it."""
    return e["kind"] in dumps.COLLECTION_KINDS and e["path"].lower().endswith(".exe")


_HELD = {}   # ((path, kind, size and time): sha256 of each GBA or NES ROM in a collection)


def _held(path, kind):
    key = (path, kind, tuple(_stamp(path) or ()))
    if key not in _HELD:
        out = set()
        try:
            d = dumps.open_dump(path, kind)
            try:
                for m in d.candidates():
                    if getattr(m, "content_sha256", None):
                        out.add(m.content_sha256().lower())
                    m.close()
            finally:
                d.close()
        except (dumps.DumpError, OSError):
            return set()
        _HELD[key] = out
    return _HELD[key]


def file_uses(e, code):
    """uses_of() a game in the linked file e."""
    return [u for u in uses_of(code) if not (u in _ROM_ONLY and is_collection(e))]


def release_of(code):
    """"USA", "Japan", ... of a code, "" when the code doesn't say."""
    fam = family_of(code)
    if not fam:
        return ""
    if fam[0] == "sotn":
        return {"SLUS": "USA", "SLES": "Europe"}.get(code[:4], "Japan")
    if len(code) == 4:
        return REGIONS.get(code[3], code)
    return "USA" if code.endswith("-USA") else ""


def _pc_codes():
    """The PC games by what tells them: ({kind: {program's name: code}}, {Inti program's sha256: code})."""
    from . import cavestory_lamulana as cslm, dxlib, inti, pcgames
    by_name = {(g["kind"], g["name"]): c for c, g in _table().items()}
    exe = {"png-game": {n: c for n, (_name, c) in cslm.GAMES.items()}}
    for kind, games in (("dxlib-game", dxlib.GAMES), ("pc-game", pcgames.GAMES)):
        exe[kind] = {n: by_name[(kind, name)] for n, name in games.items() if (kind, name) in by_name}
    return exe, {sha: by_name[("inti-game", name)] for sha, name in inti.GAMES.items() if ("inti-game", name) in by_name}


def _game(code, exact=None, label=None):
    fam = family_of(code)
    rel = release_of(code)
    return {"code": code, "label": label or ((fam[1] + (", " + rel if rel else "")) if fam else code), "exact": exact}


def _gba_exact(code, sha1):
    from . import gba_art
    pins = [gba_art.pin(c) for c in gba_art.RELEASES if gba_art.header(c) == code]
    return (sha1 in pins) if pins else None


def _whole_sha1(d):
    h = hashlib.sha1()
    for at in range(0, d.size, 1 << 20):
        h.update(d.read_range(at, min(1 << 20, d.size - at)))
    return h.hexdigest()


def _games_in(d, kind):
    if getattr(d, "collection", False):
        out = []
        for m in d.candidates():
            try:
                code = getattr(m, "game_code", "")
                if code and code not in [g["code"] for g in out]:
                    out.append(_game(code, True, getattr(m, "label", None)))
            finally:
                m.close()
        return out
    if kind == "ps1-disc":
        boot = next((m for m in (BOOT_RE.match(r["name"]) for r in d._list(d.root).values() if not r["dir"]) if m), None)
        code = "%s_%s%s" % boot.groups() if boot else d.volume_id
        return [_game(code.upper())] if family_of(code.upper()) else []
    if kind == "pc98-hdi":
        from . import artbrowse
        return [_game(c) for c in artbrowse.pinned_codes(d, kind)]
    if kind in dumps.FOLDER_KINDS:
        code = _pc_codes()[0].get(kind, {}).get(d.exe.lower())
        return [_game(code)] if code else []
    code = getattr(d, "game_code", "")
    if not family_of(code):
        return []
    exact = _gba_exact(code, _whole_sha1(d)) if kind == "gba-rom" else True if kind == "nes-rom" else \
        (d.build != "other") if kind == "j2me-jar" else None
    return [_game(code, exact)]


def _inti(path):
    """An Inti Creates game by its program alone: its files open only once its keys were found."""
    from . import inti
    folder = os.path.dirname(os.path.abspath(path))
    if not any(os.path.isdir(os.path.join(folder, *p)) for p in inti.DATA_FOLDERS) or os.path.getsize(path) > inti.MAX_FILE:
        return None
    code = _pc_codes()[1].get(inti.program_sha256(path))
    return {"kind": "inti-game", "label": os.path.basename(path), "games": [_game(code, True)]} if code else None


def _zip_kinds(path):
    """The kinds a zip's members say it can be."""
    import zipfile
    try:
        n = dumps._zip_counts(path)
        if n and (n[0] > dumps.MAX_ZIP_MEMBERS or n[1] > dumps.MAX_ZIP_DIRECTORY):
            return []
        with zipfile.ZipFile(path) as z:
            exts = [os.path.splitext(i.filename)[1].lower() for i in z.infolist() if not i.is_dir() and not dumps._apple_double(i.filename)]
    except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError) as e:
        raise LibraryError("this zip can't be read (%s)" % e) from None
    return list(dict.fromkeys(k for x in exts if x != ".exe" for k in _BY_EXT.get(x, ())))


def kinds_of(path):
    """The dump kinds the file at `path` can be, by its name (a zip: by its members' names)."""
    ext = os.path.splitext(path)[1].lower()
    _need(ext not in _PACKED, "this is packed as %s, which HoD Tools can't look into: unpack it first (or pack it as .zip)" % ext)
    return _zip_kinds(path) if ext == ".zip" else list(_BY_EXT.get(ext, ()))


def identify(path, kind=None, temp_dir=None, cancel=None):
    """{"kind", "label", "games"} of the file at `path` (kind: read it as that only). LibraryError: it can't be read."""
    _need(isinstance(path, str) and path and os.path.isfile(path), "there is no file there")
    kinds = [kind] if kind else kinds_of(path)
    _need(kinds, "HoD Tools reads no game from a file like this")
    if "inti-game" in kinds:
        try:
            got = _inti(path)
        except OSError as e:
            raise LibraryError("can't read the file (%s)" % e) from None
        if got:
            return got
    why, first = None, None
    for k in kinds:
        try:
            d = dumps.open_dump(path, k, temp_dir, cancel=cancel)
        except dumps.DumpError as e:
            why = why or str(e)
            continue
        try:
            got = {"kind": k, "label": str(getattr(d, "label", "") or os.path.basename(path))[:300], "games": _games_in(d, k)}
        except (dumps.DumpError, OSError, IndexError, KeyError) as e:
            why = why or str(e)
            continue
        finally:
            d.close()
        if got["games"]:
            return got
        first = first or got
    if first:
        return first
    if os.path.splitext(path)[1].lower() == ".exe" and not kind:
        why = "this isn't the program of a PC game HoD Tools reads"
    raise LibraryError(why or "it can't be read")


# ------------------------------------------------------------------------------------------------ the list

def file_id(kind, path):
    return hashlib.sha1(("%s|%s" % (kind, os.path.normcase(os.path.abspath(path)))).encode("utf-8")).hexdigest()[:12]


def _stamp(path):
    try:
        st = os.stat(path)
        return [st.st_size, st.st_mtime_ns]
    except OSError:
        return None


_LOCK = threading.RLock()
SEEN_SECONDS = 4.0
_SEEN, _FAILED, _LATER, _LOOKING = {}, set(), set(), {}   # (per list folder; _FAILED: (file id, size and time) that couldn't be looked at)


def _looking(key):
    with _LOCK:
        return _LOOKING.setdefault(key, threading.Lock())


class Library:
    """The list in one loader data folder (of(): the tools' own)."""

    def __init__(self, folder):
        self.folder = os.path.abspath(folder)
        self.path = os.path.join(self.folder, NAME)

    # -------------------------------------------------------- the file
    def _blank(self):
        return {"format": FORMAT, "version": VERSION, "notice": "", "folders": [], "files": []}

    def _read(self):
        """The list, or None when there is none yet. A damaged one is set aside (inside the lock only: _change)."""
        for k in range(20):
            try:
                with open(self.path, "rb") as f:
                    raw = f.read(MAX_LIST + 1)
                break
            except FileNotFoundError:
                return None
            except OSError as e:   # (another program holds it for a moment)
                if k == 19:
                    raise LibraryError("%s can't be read (%s): another program may hold it; try again" % (self.path, e)) from None
                time.sleep(0.05)
        try:
            _need(len(raw) <= MAX_LIST, "too large")
            v = json.loads(raw.decode("utf-8"))
            _need(isinstance(v, dict) and v.get("format") == FORMAT and isinstance(v.get("files"), list), "not a list of games")
        except (ValueError, RecursionError):
            raise _Damaged() from None
        out = self._blank()
        out["notice"] = "shown" if v.get("notice") == "shown" else ""
        out["folders"] = [f for f in v.get("folders") or [] if isinstance(f, str)][:MAX_FOLDERS] if isinstance(v.get("folders"), list) else []
        if v.get("damaged"):
            out["damaged"] = str(v["damaged"])
        for e in v["files"][:MAX_FILES]:
            if not (isinstance(e, dict) and isinstance(e.get("path"), str) and e.get("kind") in dumps.KINDS):
                continue
            games = e.get("games")
            if games is not None:
                games = [{"code": g["code"], "label": str(g.get("label") or g["code"]), "exact": g.get("exact") if g.get("exact") in (True, False) else None}
                         for g in games if isinstance(g, dict) and isinstance(g.get("code"), str)] if isinstance(games, list) else None
            out["files"].append({"id": file_id(e["kind"], e["path"]), "path": e["path"], "kind": e["kind"], "label": str(e.get("label") or ""),
                                 "size": e.get("size"), "mtime_ns": e.get("mtime_ns"), "games": games,
                                 "how": "found" if e.get("how") == "found" else "chosen"})
        return out

    def _write(self, v):
        os.makedirs(self.folder, exist_ok=True)
        tmp = "%s.%d-%d.tmp" % (self.path, os.getpid(), threading.get_ident())
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(v, f, indent=1, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())   # (on the disk before it takes the old list's place: a power cut never costs the links)
            for k in range(20):
                try:
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    if k == 19:
                        raise
                    time.sleep(0.05)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def _change(self, fn):
        """fn(list) under the lock the level editor's and the Mod Loader's servers share; written when it was changed."""
        from . import identity
        os.makedirs(self.folder, exist_ok=True)
        with _LOCK:
            try:
                with identity._FileLock(self.path + ".lock"):
                    new = False
                    try:
                        v = self._read()
                    except _Damaged:   # (kept beside it; the old lists aren't read in again: links removed since would come back)
                        n = 1
                        while os.path.exists("%s.damaged-%d" % (self.path, n)):
                            n += 1
                        os.replace(self.path, "%s.damaged-%d" % (self.path, n))
                        v, new = dict(self._blank(), notice="shown", damaged="%s.damaged-%d" % (NAME, n)), True
                    if v is None:
                        v, new = self._old_lists(), True
                    before = json.dumps(v, sort_keys=True)
                    out = fn(v)
                    if new or json.dumps(v, sort_keys=True) != before:
                        self._write(v)
                    return out
            except identity.IdentityError as e:
                raise LibraryError(str(e)) from None

    def load(self):
        try:
            v = self._read()
        except _Damaged:
            v = None
        return v if v is not None else self._change(lambda x: json.loads(json.dumps(x)))

    def _old_lists(self):
        """A first list out of the four kept before (their files stay as they are)."""
        from . import gamepaths, musicpack, romtiles
        v = self._blank()
        table = _table()

        def old(path):
            try:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                return d if isinstance(d, dict) else {}
            except (OSError, ValueError):
                return {}

        def add(kind, path, label=""):
            if kind in dumps.KINDS and isinstance(path, str) and path and len(v["files"]) < MAX_FILES:
                e = self._entry(kind, path, label, None, "chosen")
                if e["id"] not in [x["id"] for x in v["files"]]:
                    v["files"].append(e)
                return e
            return None
        srcs = old(os.path.join(self.folder, "art_browser.json")).get("sources")
        for s in srcs if isinstance(srcs, list) else []:
            if isinstance(s, dict):
                add(s.get("kind"), s.get("path"), str(s.get("label") or ""))
        # (by the folder itself: the compiled program names its own with Windows' short names)
        own = gamepaths.same_file(self.folder, default_folder()) and not os.environ.get(TESTS)
        for p in dict.fromkeys(([romtiles.SOURCES, musicpack.ROMS_FILE] if own else []) + [   # (those two were in the tools' own folders)
                os.path.join(self.folder, n) for n in ("rom_sources.json", "music_roms.json", "roms.json")]):
            for code, path in old(p).items():
                g = table.get(code)
                if g and isinstance(path, str) and path:
                    new = add(g["kind"], path)
                    if new is not None:   # (what it is was found out when it was chosen: not looked at again now)
                        x, st = next(x for x in v["files"] if x["id"] == new["id"]), _stamp(path) or [None, None]
                        if _header(code) not in [y["code"] for y in x["games"] or []]:
                            x.update(games=(x["games"] or []) + [_game(_header(code))], size=st[0], mtime_ns=st[1])
        return v

    @staticmethod
    def _entry(kind, path, label, games, how):
        path = os.path.abspath(path)
        st = _stamp(path) if games is not None else None
        return {"id": file_id(kind, path), "path": path, "kind": kind, "label": label, "size": st[0] if st else None,
                "mtime_ns": st[1] if st else None, "games": games, "how": how}

    # -------------------------------------------------------- links
    def _temp(self):
        return os.path.join(self.folder, "dump-temp")

    def link(self, path, kind=None, how="chosen", got=None):
        """The file linked (recognised first): its entry. Chosen again, it is the one used from now on."""
        got = got or identify(path, kind, self._temp())
        e = self._entry(got["kind"], path, got["label"], got["games"], how)

        def put(v):
            old = next((x for x in v["files"] if x["id"] == e["id"]), None)
            if old and how == "found":   # (a search never takes a choice back)
                old.update({k: e[k] for k in ("label", "size", "mtime_ns", "games")})
                return dict(old)
            rest = [x for x in v["files"] if x["id"] != e["id"]]
            _need(len(rest) < MAX_FILES, "at most %d files can be linked: remove one first" % MAX_FILES)
            v["files"] = rest + [e]
            return dict(e)
        return self._change(put)

    def link_quietly(self, path, kind=None, code=None):
        """link() for a place that has already taken the file (as the game `code`): whatever goes wrong here is not its problem."""
        got = None
        try:
            try:
                got = identify(path, kind, self._temp())
            except LibraryError:
                if not (code and kind and os.path.isfile(path)):
                    raise
            if code and kind and not (got and got["games"]):
                got = {"kind": kind, "label": os.path.basename(path), "games": [_game(_header(code))]}
            return self.link(path, kind, got=got)
        except (LibraryError, dumps.DumpError, OSError, ValueError) as e:
            print("your games: %s was not linked (%s)" % (path, e))
            return None

    def unlink(self, fid):
        def drop(v):
            keep = [x for x in v["files"] if x["id"] != fid]
            _need(len(keep) != len(v["files"]), "that file is not in the list")
            v["files"] = keep
        self._change(drop)

    def files(self, look=True):
        """The entries, those never looked at or changed since recognised again. look False (a page's state, which is asked for every
        few seconds): nothing is opened here; such entries are looked at in the background, and what was seen a moment ago will do."""
        key = os.path.normcase(self.folder)
        if not look:
            got = _SEEN.get(key)
            if got and got[0] == _stamp(self.path) and time.monotonic() - got[1] < SEEN_SECONDS:
                return json.loads(got[2])
        fs, todo = self._stamped()
        if todo and look:
            with _looking(key):   # (one look at a time in this process: the second finds the first one's)
                fs, todo = self._stamped()
                fs = self._look(fs, todo)
        elif todo:
            self._look_later(key)
        if not look:
            _SEEN[key] = (_stamp(self.path), time.monotonic(), json.dumps(fs))
        return fs

    def _stamped(self):
        """(the entries with "missing", [(entry, its size and time)] of those to look at)."""
        fs, todo = self.load()["files"], []
        for e in fs:
            st = _stamp(e["path"])
            e["missing"] = st is None or not os.path.isfile(e["path"])
            if st is not None and (e["games"] is None or st != [e["size"], e["mtime_ns"]]) and (e["id"], tuple(st)) not in _FAILED:
                todo.append((e, st))
        return fs, todo

    def _look(self, fs, todo):
        fresh = {}
        for e, st in todo:
            try:
                got = identify(e["path"], e["kind"], self._temp())
            except LibraryError as ex:
                try:   # (another game under the old name: not what was linked any more)
                    other = identify(e["path"], None, self._temp())
                except Exception:  # noqa: BLE001
                    other = None
                if other and other["kind"] != e["kind"]:
                    fresh[e["id"]] = {"label": other["label"], "games": [], "size": st[0], "mtime_ns": st[1]}
                else:
                    print("your games: %s could not be looked at (%s)" % (e["path"], ex))
                    _FAILED.add((e["id"], tuple(st)))
                continue
            except Exception as ex:  # noqa: BLE001  (held by another program, a full disk, an odd file: what was known stays, and the
                #                      next run of the tools looks again)
                print("your games: %s could not be looked at (%s)" % (e["path"], ex))
                _FAILED.add((e["id"], tuple(st)))
                continue
            fresh[e["id"]] = {"label": got["label"], "games": got["games"], "size": st[0], "mtime_ns": st[1]}
        if fresh:
            def put(x):
                for e in x["files"]:
                    e.update(fresh.get(e["id"], {}))
            self._change(put)
            for e in fs:
                e.update(fresh.get(e["id"], {}))
        return fs

    def _look_later(self, key):
        with _LOCK:
            if key in _LATER:
                return
            _LATER.add(key)

        def run():
            try:
                self.files()
            except (LibraryError, OSError) as e:
                print("your games: %s" % e)
            finally:
                with _LOCK:
                    _LATER.discard(key)
        threading.Thread(target=run, daemon=True).start()

    @staticmethod
    def _rank(files, code):
        """The files that hold a game code, the one to use first: there, a ROM file before a
        Steam collection, chosen, the one chosen last (found ones: an original first)."""
        out = []
        for i, e in enumerate(files):
            g = next((g for g in e["games"] or [] if g["code"] == code), None)
            if g:
                found = e["how"] != "chosen"
                out.append(((e["missing"], is_collection(e), found, found and g["exact"] is False, -i), e))
        return [e for _k, e in sorted(out, key=lambda x: x[0])]

    def paths_for(self, kinds, collections=True, look=True, gone=False):
        """{code: the linked file to use} for {code: kind or None} (a table's code, or a header's). collections False: no Steam
        collection's game.exe. gone: with where a file was when every one linked is gone."""
        from . import gba_art
        files, out = self.files(look), {}
        for code, kind in kinds.items():
            r = [e for e in self._rank(files, gba_art.header(code)) if (kind is None or e["kind"] == kind) and
                 (collections or not e["path"].lower().endswith(".exe"))]
            if r and (gone or not r[0]["missing"]):
                out[code] = r[0]["path"]
        return out

    def path_for(self, code, kind=None, collections=True):
        """The linked file to use for a game code, "" without one that is still there."""
        return self.paths_for({code: kind}, collections).get(code, "")

    def rom_files(self, codes, kind, files=None):
        """What is linked of a game for a place that reads only its own ROM file (or disc, or PC game): (the entries it may take, the one to
        use first in front; why every other one won't do: [("gone" | "collection" | "release", entry)]). codes: accept_codes(); files: those of
        files(), when the caller has them."""
        from . import gba_art
        files, fit, rest = self.files() if files is None else files, [], []
        for code in dict.fromkeys(codes):
            for e in self._rank(files, gba_art.header(code)) if code else [e for e in reversed(files) if e["games"]]:
                if e["kind"] == kind and e not in fit:
                    fit.append(e)
        fams = {f[0] for f in map(family_of, codes) if f}
        for e in files:
            if e not in fit and any((family_of(g["code"]) or ("",))[0] in fams for g in e["games"] or []):
                rest.append(("gone" if e["missing"] else "collection" if is_collection(e) else "release", e))
        rest += [("gone" if e["missing"] else "collection", e) for e in fit if e["missing"] or is_collection(e)]
        return [e for e in fit if not e["missing"] and not is_collection(e)], rest

    def gone_for(self, code):
        """Where the file of a game was, when every one linked is gone ("" otherwise)."""
        p = self.paths_for({code: None}, gone=True).get(code, "")
        return p if p and not os.path.isfile(p) else ""

    @staticmethod
    def accept_codes(source):
        """The codes a mod's resources source takes, one per accept entry ("" when the entry names none): a disc's by its boot file."""
        out = []
        for a in source["accept"]:
            boot = next((m for m in (BOOT_RE.match(p.split("/")[-1]) for p in a.get("files") or {}) if m), None)
            c = "%s_%s%s" % boot.groups() if boot else str(a.get("volume_id" if source["kind"] == "ps1-disc" else "game_code") or "")
            out.append(c.upper())
        return out

    def match(self, source):
        """The linked files a mod's resources source (hodlib/resources.py, parsed) may take, the likeliest first. Whether it
        does is found when it is taken."""
        kind, out = source["kind"], []
        want = self.accept_codes(source)
        whole = {str(a.get("sha256") or "").lower() for a in source["accept"]}   # (a collection's ROM may differ from the cartridge's)
        for e in reversed(self.files()):
            if e["missing"] or e["kind"] != kind:
                continue
            codes = [g["code"] for g in e["games"] or []]
            if (any(c in want for c in codes) or (codes and "" in want)) and \
                    ("" in whole or not is_collection(e) or whole & _held(e["path"], kind)):
                out.append((not any(c in want for c in codes), is_collection(e), e["how"] != "chosen", e["path"]))
        return [x[-1] for x in sorted(out, key=lambda x: x[:-1])]

    # -------------------------------------------------------- the notice, the folders
    def notice_due(self):
        return self.load()["notice"] != "shown"

    def notice_shown(self):
        self._change(lambda v: v.update(notice="shown"))

    def add_folder(self, folder):
        def put(v):
            keep = [f for f in v["folders"] if os.path.normcase(f) != os.path.normcase(folder)]
            v["folders"] = (keep + [folder])[-MAX_FOLDERS:]
        self._change(put)

    def forget_folder(self, folder):
        self._change(lambda v: v.update(folders=[f for f in v["folders"] if os.path.normcase(f) != os.path.normcase(folder)]))

    # -------------------------------------------------------- what the page shows
    def view(self, mods=()):
        """{groups: [{name, games: [{id, name, uses, reads, mods, files, state}]}], other, folders, damaged}. mods: [(title, [game codes])] of
        the mods that take files from other games. state: linked | moved | version | none."""
        from . import gba_art
        files, v = self.files(), self.load()
        known = {}
        for c in list(_table()) + [c for _t, cs in mods for c in cs]:
            f = family_of(c)
            if f:
                known.setdefault(f[0], []).append(c)
        rows, seen = {}, set()
        for fid, name, group, _pre in FAMILIES:
            codes = known.get(fid, [])
            named = sorted({t for t, cs in mods if any(family_of(c) and family_of(c)[0] == fid for c in cs)})
            taken = {c for _t, cs in mods for c in cs}
            links, unfit = [], set()
            for e in files:
                here = [g for g in e["games"] or [] if family_of(g["code"]) and family_of(g["code"])[0] == fid]
                if not here:
                    continue
                seen.add(e["id"])
                uses = [u for u in USES if any(u in file_uses(e, g["code"]) for g in here)]
                if is_collection(e) and not e["missing"]:
                    unfit.update(u for g in here for u in uses_of(g["code"]) if u not in uses)
                links.append({"id": e["id"], "path": e["path"], "file": os.path.basename(e["path"]), "missing": e["missing"], "how": e["how"],
                              "release": ", ".join(dict.fromkeys(release_of(g["code"]) for g in here if release_of(g["code"]))),
                              "changed": any(g["exact"] is False for g in here), "uses": uses,
                              "usable": bool(uses) or any(g["code"] in taken for g in here)})
            links.sort(key=lambda x: (x["missing"], not x["usable"], x["how"] != "chosen"))
            state = "none" if not links else "moved" if all(x["missing"] for x in links) else \
                "linked" if any(x["usable"] and not x["missing"] for x in links) else "version"
            every = set()
            for c in codes:
                every.update(uses_of(_header(c)))
            here = {u for x in links if not x["missing"] for u in x["uses"]}
            lacks = {u: [release_of(_header(c)) for c in codes if u in uses_of(_header(c))] for u in USES if u in every - here}
            rows.setdefault(group, []).append({"lacks": [{"use": u, "releases": list(dict.fromkeys(x for x in rs if x)), "rom": u in unfit} for u, rs in lacks.items()]
                                               if state == "linked" else [],
                "id": fid, "name": name, "uses": [u for u in USES if u in every], "mods": named, "files": links, "state": state,
                "reads": [r for r in REGIONS.values() if r in {release_of(_header(x)) for c in codes for x in gba_art.codes(c)}]})
        other = [{"id": e["id"], "path": e["path"], "file": os.path.basename(e["path"]), "label": e["label"], "missing": e["missing"]}
                 for e in files if e["id"] not in seen]
        return {"groups": [{"name": g, "games": rows[g]} for g in (CARTS, DISCS, PC)], "other": other,
                "folders": [{"path": f, "missing": not os.path.isdir(f)} for f in v["folders"]], "damaged": v.get("damaged", "")}


class _Damaged(Exception):
    pass


def _header(code):
    from . import gba_art
    return gba_art.header(code)


def default_folder():
    from . import gamepaths
    return DATA or os.environ.get(TESTS) or gamepaths.loader_data()


def of(folder=None):
    from . import gamepaths
    if folder and os.environ.get(TESTS) and os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(gamepaths.loader_data())):
        folder = os.environ[TESTS]
    return Library(folder or default_folder())


# ------------------------------------------------------------------------------------------------ searching a folder

class Search:
    """One search of the folder the player named, in the background: view() is how it goes, stop() ends it. It only tells what it
    found; link() links what the player then says. also: game codes a mod of the player's takes that no part of the tools uses."""

    def __init__(self, library, folder, also=()):
        _need(isinstance(folder, str) and folder and os.path.isdir(folder), "there is no folder there")
        self.lib, self.folder, self.also, self.got = library, os.path.abspath(folder), set(also), {}
        self.stopped, self.lock = threading.Event(), threading.Lock()
        self.st = {"state": "running", "folder": self.folder, "looked": 0, "now": "", "found": [], "wrong": [], "unread": [], "same": [], "had": [], "linked": None,
                   "cut": "", "error": ""}

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def stop(self):
        self.stopped.set()

    def view(self):
        with self.lock:
            return json.loads(json.dumps(self.st))

    def link(self, paths):
        """Link the found files the player left ticked; -> how many."""
        _need(self.view()["state"] != "running", "the search is still running")
        n = 0
        for p in paths:
            got = self.got.get(p)
            _need(got, "that file is not among those found")
            self.lib.link(p, got["kind"], "found", got)
            n += 1
        self._set(linked=n)
        return n

    def _walk(self):
        n, todo = 0, [(self.folder, 0)]
        while todo:
            at, depth = todo.pop()
            try:
                with os.scandir(at) as it:
                    entries = sorted(it, key=lambda e: e.name.lower())
            except OSError:
                continue
            files, dirs = [], []
            for e in entries:
                n += 1
                if n > MAX_ENTRIES:
                    self._set(cut="It looked at the first %d files and folders: search a smaller folder for the rest." % MAX_ENTRIES)
                    yield files
                    return
                try:
                    if e.is_symlink() or getattr(e, "is_junction", lambda: False)() or (os.name == "nt" and e.stat(follow_symlinks=False).st_file_attributes & 0x400):
                        continue
                    (dirs if e.is_dir() else files).append(e.path)
                except OSError:
                    continue
            yield files
            if depth < MAX_DEPTH:
                todo += [(d, depth + 1) for d in reversed(dirs)]
            elif dirs:
                self._set(cut="Folders more than %d levels down were left out." % MAX_DEPTH)

    def _set(self, **kw):
        with self.lock:
            self.st.update(kw)

    def _say(self, what, path, text):
        with self.lock:
            if len(self.st[what]) < 200:
                self.st[what].append({"file": os.path.basename(path), "path": path, "text": text})

    def run(self):
        try:
            names = {n for g in _pc_codes()[0].values() for n in g}
            have = {}
            self.old = {os.path.normcase(e["path"]) for e in self.lib.files()}
            for files in self._walk():
                cue = any(f.lower().endswith(".cue") for f in files)
                for p in files:
                    if self.stopped.is_set():
                        self._set(state="stopped", now="")
                        return
                    ext = os.path.splitext(p)[1].lower()
                    if ext in _PACKED:
                        if _NAMED.search(os.path.basename(p)) and not _OWN_GAME.search(os.path.basename(p)):
                            self._say("unread", p, "packed as %s: unpack it first" % ext)
                        continue
                    if ext != ".zip" and ext not in _BY_EXT or (ext == ".bin" and cue):
                        continue
                    if ext == ".exe" and os.path.basename(p).lower() not in names and not self._exe(p):
                        continue
                    with self.lock:
                        self.st["looked"] += 1
                        self.st["now"] = os.path.basename(p)
                    try:
                        self._look(p, have)
                    except LibraryError:   # (the list itself can't be written: said once, not for each file)
                        raise
                    except Exception as e:  # noqa: BLE001  (one odd file never ends the search)
                        self._say("unread", p, "it can't be read (%s)" % (str(e) or type(e).__name__))
            self.lib.add_folder(self.folder)
            self._set(state="done", now="")
        except Exception as e:  # noqa: BLE001  (the page shows it; never left "running")
            import traceback
            traceback.print_exc()
            self._set(state="error", error=str(e) or type(e).__name__, now="")

    @staticmethod
    def _exe(p):
        """A program that is worth opening: a Steam collection's, or one with an Inti Creates game's data beside it."""
        from . import inti, m2collection
        try:
            if m2collection.is_collection(p):
                return True
            folder = os.path.dirname(p)
            return any(os.path.isdir(os.path.join(folder, *x)) for x in inti.DATA_FOLDERS)
        except (OSError, ValueError):
            return False

    def _look(self, p, have):
        named = _NAMED.search(os.path.basename(p)) and not _OWN_GAME.search(os.path.basename(p))
        try:
            kinds = kinds_of(p)
            if not kinds:   # (a zip of something else)
                return
            if p.lower().endswith(".zip") and "ps1-disc" in kinds:
                got = _zipped_disc(p)
            else:
                got = identify(p, None, self.lib._temp(), self.stopped.is_set)
        except (LibraryError, dumps.DumpError, OSError) as e:
            if named and not self.stopped.is_set():
                self._say("unread", p, str(e))
            return
        if not got["games"]:
            if named:
                self._say("wrong", p, "a version HoD Tools doesn't know: it reads the USA ones, Castlevania only as Rev A" if got["kind"] == "nes-rom"
                          else "a game or a version HoD Tools doesn't use")
            return
        codes = [g["code"] for g in got["games"]]
        text = ", ".join(g["label"] for g in got["games"])
        if not any(uses_of(c) or c in self.also for c in codes):
            self._say("wrong", p, text + ": no part of HoD Tools uses this version")
            return
        changed = any(g["exact"] is False for g in got["games"])
        twin = have.get(tuple(codes))
        if twin and not (twin[1] and not changed):
            self._say("same", p, "%s: another copy of %s" % (text, os.path.basename(twin[0])))
            return
        have[tuple(codes)] = (p, changed)
        if os.path.normcase(p) in self.old:
            self._say("had", p, text)
            return
        self.got[p] = got
        self._say("found", p, text + (" (not the original file: some things may not work)" if changed else ""))


def _zipped_disc(path):
    """identify() of a disc inside a zip from its first sectors: the whole disc is never unpacked for a search."""
    import zipfile
    try:
        with zipfile.ZipFile(path) as z:
            info, _cue = dumps._choose_member(z, "ps1-disc")
            _need(os.path.splitext(info.filename)[1].lower() != ".chd", "a .chd inside a zip: take it out of the zip first")
            with dumps._zip_member(z, info, dumps.MAX_DISC_MEMBER, info.filename) as f:
                head = f.read(2352 * 64)
    except (zipfile.BadZipFile, NotImplementedError, EOFError) as e:
        raise LibraryError("this zip can't be read (%s)" % e) from None
    for stride, off in ((2048, 0), (2352, 24), (2352, 16)):
        user = lambda n: head[n * stride + off:n * stride + off + 2048]  # noqa: E731,B023
        pvd = user(16)
        if len(pvd) == 2048 and dumps._is_pvd(pvd):
            code = pvd[40:72].decode("ascii", "replace").strip()
            root = dumps.Ps1Disc._record(pvd, 156)
            data = user(root["lba"]) if root else b""
            m = re.search(rb"(S[CL][A-Z]{2})_(\d{3})\.(\d{2})", data)
            if m:
                code = "%s_%s%s" % tuple(x.decode() for x in m.groups())
            return {"kind": "ps1-disc", "label": "a PS1 disc (%s)" % (code or "no volume id"), "games": [_game(code.upper())] if family_of(code.upper()) else []}
    raise LibraryError("not a PlayStation disc")


_SEARCH = {"job": None}


def search(folder, library=None, also=()):
    with _LOCK:
        j = _SEARCH["job"]
        _need(not (j and j.view()["state"] == "running"), "a search is running already: stop it first")
        _SEARCH["job"] = Search(library or of(), folder, also).start()
        return _SEARCH["job"].view()


def search_view():
    j = _SEARCH["job"]
    return j.view() if j else None


def search_link(paths):
    j = _SEARCH["job"]
    _need(j is not None, "search a folder first")
    return j.link(paths)


def search_stop():
    if _SEARCH["job"]:
        _SEARCH["job"].stop()
