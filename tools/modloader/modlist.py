"""Mod lists (.hodlist): one game setup, its chapters and game mods, to share, so that other players can set up the
very same and play online together.

A list names every chapter installed in the game (but the level editor's Play copy) with its package and chapter
numbers, and every game mod that is on, in order, with its options. SHA-256 hashes say which files exactly:

  pack_sha256   a .hodchapter's content: the files of its package and its header (not its manifest, not how the zip
                packs them), so the same chapter saved twice has the same hash
  game_sha256   a chapter as installed in the game: every file of its package folder but the ones the
                tools write themselves (hodlib/ownfiles.py). The same pack installed at the same numbers gives the
                same files on every computer, so this is what has to match
                (both of a chapter's hashes also count the settings only its manifest / mod.json holds: SETTINGS below;
                a chapter without any hashes as it always did)
  content_sha256  the same by what the files say, whatever PC or phone installed them (_content_sha): the layer archives'
                contents (an install packs them anew, and another zlib, as a phone's, another Python's or Linux's, makes
                other bytes of the same), JSON without its line ends, the level's enemies without what this install
                noted down. Only where it isn't game_sha256
  level_sha256  the level itself, whatever package number it is installed under (_level_pairs): content_sha256 without the
                number, stage name and chapter an install writes into the files and their names, as the game's own check
                (hodlib/stagefp.py) takes them out. This is what has to match online
  sha256        a .hodmod's content: every file in it
  set code      the setup as it must match online: every chapter (chapter, level_sha256) and the game mods that change
                online play (online "same-set"), in order, with their options. Two players with the same set code have
                the same levels at the same chapter numbers and the same game mods. Not the package numbers: one player
                can have more levels than the other

A list is JSON (hodlist.json), or a zip holding hodlist.json and files/<hash>.hodchapter, files/<hash>.hodmod: the
list with its files, so that nothing else is needed. Import finds every chapter and game mod by its hash among the
player's own (or in the list's files), plans the chapters at the same numbers and turns the same game mods on, in the
same order with the same options, and the others off; Install then makes it so (modloader.py check_list).

Lists from tools before SETTINGS (0.10.1 and older) hash without them. Every list written since says "settings_in_hashes":
true, which an older Mod Loader drops, and is compared with the full hashes; one without it is compared with the plain ones
(settings=False), since its maker's tools could not tell. A list with a chapter whose hashes aren't the plain ones is
format_version 2: an older loader would compute another hash for its file and call it damaged, so it says "newer Mod
Loader, update" instead. Every other list stays version 1, with the hashes an older loader gives it too.

Every list since content_sha256 says "contents_in_hashes": true and has two codes: "set_code" is the one an older Mod Loader works
out (by game_sha256), "content_code" the one to compare. Every list since level_sha256 says "levels_in_hashes": true too, and has
"level_code", the one to compare since then. A list is compared by the newest of the three it has (WAYS, list_way): as it was made.

UUIDs (UUID_IDENTITY_DESIGN §3, §7): the list has its own "uuid", and each chapter and game mod entry the uuid of
what it names (the level's, the mod's). They say which thing it is, never which files: the set code leaves them out,
and an older Mod Loader drops the key. A uuid that isn't one is dropped too (the entry stays, matched by its hashes).
"""
import hashlib
import io
import json
import os
import re
import shutil
import threading
import uuid
import zipfile

from hodlib import arc, bossrules, gamelinks, identity, levelscript, levelsettings, ownfiles, safejson, stagefp, titlepack, toolcaps, ziputil

FORMAT, FORMAT_VERSION = "hodlist", 1
FORMAT_SETTINGS = 2           # (a listed chapter has settings: its hashes are none an older loader computes)
FORMAT_NUMBERS = 3            # (a chapter with a number above 99, which an older loader refuses as damaged)
FORMAT_LINKS = 4              # (a file in it is a chapter that links to the game's data: an older loader works out another hash for it)
EXT = ".hodlist"
LIST_NAME = "hodlist.json"
MAX_LIST = 1 << 20            # the list itself
MAX_BUNDLE = 8 << 30          # a list with its files (also what they unpack to)
MAX_MEMBERS = 1000            # files in it (chapters and game mods)
# What is hashed that no game file holds: the level's settings (hodlib/levelsettings.py: every manifest key that changes
# play). One entry of this name ("<" and ">" are in no file name), only when there are any. LEVEL_SETTINGS_HASH.md.
SETTINGS = "<settings>"
HEX64 = re.compile(r"^[0-9a-f]{64}\Z")
MEMBER_RE = re.compile(r"^files/([0-9a-f]{64})\.(hodchapter|hodmod)\Z")
MOD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")     # (hodlib.hodmod.ID_RE)
ONLINE = ("same-set", "local-only", "safe")
WAYS = ("levels", "contents", "packed")   # (how a list's hashes and code are worked out, the newest first)
CODES = {"levels": "level_code", "contents": "content_code", "packed": "set_code"}   # (the key a list has each code under)
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"           # (no I, L, O or U: easy to read out)


class ListError(ValueError):
    pass


# ---------------------------------------------------------------- hashes (kept while a file is unchanged)
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def _cached(path, kind, fn):
    st = os.stat(path)
    key = (kind, os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
    with _CACHE_LOCK:
        if key in _CACHE:
            return _CACHE[key]
    v = fn(path)
    with _CACHE_LOCK:
        if len(_CACHE) > 50000:
            _CACHE.clear()
        _CACHE[key] = v
    return v


def _sha_stream(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(1 << 20), b""):
        h.update(b)
    return h.hexdigest()


def file_sha256(path):
    def run(p):
        with open(p, "rb") as f:
            return _sha_stream(f)
    return _cached(path, "file", run)


def entries_hash(pairs):
    """SHA-256 over (name, SHA-256 of its bytes) pairs in name order: a content hash that ignores how a zip packs."""
    h = hashlib.sha256()
    for name, digest in sorted(pairs):
        h.update(name.encode("utf-8") + b"\0" + digest.encode("ascii") + b"\n")
    return h.hexdigest()


def _entry(settings):
    d = levelsettings.digest(settings)
    return [(SETTINGS, d)] if d else []


def _pack_manifest(z):
    try:   # (as chapterpack.read_manifest reads it, which refuses what can't be read: here it has no settings)
        m = safejson.loads(z.read("manifest.json").decode("utf-8"))
        return m if isinstance(m, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _pack_extra(z):
    """What a pack's hash takes beside its package files and header: its settings, and the level's own script."""
    m = _pack_manifest(z)
    out = _entry(levelsettings.play_settings(m))
    if m.get("stage") and levelscript.manifest_script(m) and levelscript.FILE in z.namelist():
        with z.open(levelscript.FILE) as f:
            out.append((levelscript.FILE, _sha_stream(f)))
    return out


def _folder_settings(folder):
    note = bossrules.package_note(folder)
    try:   # (a file that can't be opened right now raises past _cached: never kept as "none")
        return _cached(note, "settings", lambda p: _entry(levelsettings.note_settings(p))) if note else []
    except OSError:
        return []


def settings_of(extra):
    """The settings' digest in what pack_extra / member_extra gives, None for none."""
    return dict(extra).get(SETTINGS)


def folder_settings(folder):
    """The digest of an installed package's settings, None for none."""
    return settings_of(_folder_settings(folder))


def pack_extra(path):
    """What only the full hash of a .hodchapter counts: [(name, SHA-256)] of its settings and its level script."""
    def run(p):
        with ziputil.SafeZip(p) as z:
            return _pack_extra(z)
    return _cached(path, "extra", run)


def member_extra(path, name):
    """pack_extra of a .hodchapter that a list with files holds (a list by older tools doesn't hash it)."""
    def run(p):
        try:
            with ziputil.SafeZip(p) as z, z.open(name) as f, ziputil.SafeZip(f) as inner:
                return _pack_extra(inner)
        except (zipfile.BadZipFile, OSError, RuntimeError, EOFError, KeyError):   # (its hash then says it is damaged)
            return []
    return _cached(path, "extra " + name, run)


def same_settings(path, folder):
    """Whether a .hodchapter's settings and level script are the ones its install in `folder` has."""
    with ziputil.SafeZip(path) as z:
        extra = dict(_pack_extra(z))
        script = extra.pop(levelscript.FILE, None)
        if not script and "package/" + levelscript.FILE in z.namelist():   # (a pack made from an install)
            with z.open("package/" + levelscript.FILE) as f:
                script = _sha_stream(f)
    there = os.path.join(folder, levelscript.FILE)
    return extra == dict(_folder_settings(folder)) and script == (file_sha256(there) if os.path.isfile(there) else None)


def _zip_hash(src, keep, normalise=None, extra=None):
    try:
        with ziputil.SafeZip(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src) as z:
            pairs = []
            for i in z.infolist():
                if not i.is_dir() and keep(i.filename):
                    if normalise and normalise.get(i.filename):
                        pairs.append((i.filename, hashlib.sha256(normalise[i.filename](z.read(i))).hexdigest()))
                        continue
                    with z.open(i) as f:
                        pairs.append((i.filename, _sha_stream(f)))
            if extra:
                pairs += extra(z)
    except (zipfile.BadZipFile, OSError, RuntimeError, EOFError) as e:
        raise ListError("can't read %s (%s)" % ("that file" if not isinstance(src, str) else os.path.basename(src), e))
    return entries_hash(pairs)


def _pack_part(n):
    return n.startswith("package/") or n == "package.header"


def _linked(z):
    """[(name, SHA-256)] of the files a pack leaves out because they are the game's: as if it carried them (gamelinks.py)."""
    try:
        links = gamelinks.read(z)
    except gamelinks.LinkError as e:
        raise ListError(str(e)) from None
    return links.pairs() if links else []


def holds_links(path):
    """Whether a .hodchapter links to the game's data."""
    with ziputil.SafeZip(path) as z:
        return gamelinks.NAME in z.namelist()


def pack_hash(src, settings=True):
    """The content hash of a .hodchapter (its path, or its bytes). settings=False: the plain one, without its settings and
    its level script, as a list from older tools names it and as the uuid of a pack without one is made from."""
    kind, extra = ("pack", lambda z: _linked(z) + _pack_extra(z)) if settings else ("pack-plain", _linked)
    if isinstance(src, str):
        return _cached(src, kind, lambda p: _zip_hash(p, _pack_part, extra=extra))
    return _zip_hash(src, _pack_part, extra=extra)


def _hodmod_manifest(data):
    """hodmod.json as hashed: without its made_with stamp, so restamping an unchanged mod at a new tools version keeps
    its hash (and set codes). A manifest without a stamp is hashed as it is, as before stamps existed."""
    try:
        m = json.loads(data.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return data
    if not isinstance(m, dict) or "made_with" not in m:
        return data
    m.pop("made_with")
    return json.dumps(m, indent=1).encode("utf-8")   # (as hodmod.build_patch writes it: the same bytes as an unstamped build)


def hodmod_hash(src):
    """The content hash of a .hodmod (its path, or its bytes)."""
    norm = {"hodmod.json": _hodmod_manifest}
    if isinstance(src, str):
        return _cached(src, "hodmod", lambda p: _zip_hash(p, lambda n: True, norm))
    return _zip_hash(src, lambda n: True, norm)


def folder_files(folder):
    """[(path inside the folder, with /), full path] of an installed package's game files: what a pack made from the
    folder holds (hodlib.chapterpack._write_pack leaves out the same ones)."""
    from hodlib import customenemies
    own_enemies = customenemies.has_recipe(folder)   # (files made from the player's DLC are not part of the pack)
    mod_modules = customenemies.package_mod_modules(folder) if own_enemies else None
    out = []
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, folder).replace("\\", "/")
            if ownfiles.own(folder, rel) or (own_enemies and customenemies.generated(rel, mod_modules)):
                continue
            if rel.startswith(customenemies.MODULES_DIR + "/"):
                continue   # (its enemies' libraries: each PC builds its own, _write_pack leaves them out)
            out.append((rel, full))
    return out


def _installed_sha(folder, rel, full):
    """A package file's SHA-256 as installed: a definition whose title ids the Mod Loader moved to its titles package
    (packages 64-99, hodlib/titlepack.py) is hashed with its own ids, as a pack made from the folder holds them."""
    orig = titlepack.as_installed(folder, rel)
    return file_sha256(full) if orig is None else hashlib.sha256(orig).hexdigest()


def _arc_shas(path):
    """(SHA-256 of what an .arc holds: each file's name, size and bytes, in order; [(name, SHA-256)] of its files). One that can't
    be read: (the SHA-256 of the file itself, None)."""
    def run(p):
        with open(p, "rb") as f:
            blob = f.read()
        try:
            files = arc.read_arc(blob)
        except ValueError:
            return hashlib.sha256(blob).hexdigest(), None
        h, each = hashlib.sha256(), []
        for name, data in files:
            h.update(name.encode("utf-8") + b"\0%d\n" % len(data))
            h.update(data)
            each.append((name, hashlib.sha256(data).hexdigest()))
        return h.hexdigest(), each
    return _cached(path, "arc", run)


def _content_sha(folder, rel, full, data=None):
    """A package file's SHA-256 by what it says (content_sha256 above). data: its bytes as every PC has them, where these
    aren't the file's (customenemies.shared_files)."""
    from hodlib import customenemies
    if rel.startswith("data/arc/") and rel.endswith(".arc"):
        return _arc_shas(full)[0]
    if not rel.endswith(".json"):
        return _installed_sha(folder, rel, full) if data is None else hashlib.sha256(data).hexdigest()
    if data is None:
        with open(full, "rb") as f:
            data = f.read()
    if rel == customenemies.RECIPE:
        try:
            r = safejson.loads(data.decode("utf-8"))
            r.pop("installed", None)   # (names and places this install gave its enemies: stagefp.recipe_bytes)
            data = json.dumps(r, sort_keys=True).encode("utf-8")
        except (ValueError, AttributeError, TypeError, RecursionError):
            pass
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _installed_pairs(folder, contents=False):
    """[(path, SHA-256)] of an installed chapter's files as every PC has them: without the enemy modules' names that are
    this PC's own (hodlib/customenemies.shared_files), as a pack made from the folder holds them. contents: _content_sha."""
    from hodlib import customenemies
    shared, out = customenemies.shared_files(folder), []
    for rel, full in folder_files(folder):
        name, data = shared.get(rel, (rel, None))
        out.append((name, _content_sha(folder, rel, full, data) if contents else
                    _installed_sha(folder, rel, full) if data is None else hashlib.sha256(data).hexdigest()))
    return out


def game_hash(folder, settings=True):
    """The content hash of a chapter as installed (its package folder). settings=False: the plain one (pack_hash)."""
    return entries_hash(_installed_pairs(folder) + (_folder_settings(folder) if settings else []))


def content_hash(folder, settings=True):
    """game_hash by what the files say: the same on every PC or phone that installed the same file."""
    return entries_hash(_installed_pairs(folder, True) + (_folder_settings(folder) if settings else []))


_LEVELS = {}   # ({package folder: (its files' sizes and times, _level_pairs)}: a room and the page ask again and again)


def _level_pairs(folder):
    """([(path, SHA-256)] of an installed chapter's files, whether that could be told), the files as if it were package 0, chapter 0 on every PC: stagefp's _Canon says what an
    install wrote into them. More counts here than in the game's check: every file of the level, also its pictures and sounds. A
    folder that isn't one level's, or whose definition can't be read right now: as _installed_pairs has it, never kept."""
    from hodlib import customenemies
    files = folder_files(folder)
    try:
        canon = stagefp._Canon(folder, [rel for rel, _full in files])
    except OSError:
        raise
    except Exception:  # noqa: BLE001  (a damaged file in it)
        canon = None
    if canon is None or not canon.ok:
        return _installed_pairs(folder, True), False
    shared, out = customenemies.shared_files(folder), []
    for rel, full in files:
        # (what the game's check leaves out is counted here as it is)
        name, make = canon.file(rel) or (canon.rename(rel), None)
        data = None
        if rel == ownfiles.IDS:   # (an author's: it names the level's enemies)
            data = customenemies._authors_ids(folder, canon.names)
        elif rel.startswith("data/arc/") and rel.endswith(".arc"):   # (its files' names carry the stage's)
            whole, each = _arc_shas(full)
            out.append((name, whole if each is None else hashlib.sha256("".join(
                "%s %s\n" % (os.path.basename(canon.rename(n)), sha) for n, sha in each).encode("utf-8")).hexdigest()))
            continue
        elif make:
            try:
                out.append((name, hashlib.sha256(make(rel)).hexdigest()))
                continue
            except OSError:
                raise
            except Exception:  # noqa: BLE001  (a file that isn't what its name says: counted as it is)
                pass
        if rel in shared and rel != ownfiles.IDS:
            name, data = canon.rename(shared[rel][0]), shared[rel][1]
        out.append((name, _content_sha(folder, rel, full, data)))
    return out, True


def level_hash(folder, settings=True):
    """The content hash of the level in an installed package folder, whatever package and chapter number it has there."""
    stamp = stagefp._stamp(folder)
    with _CACHE_LOCK:
        had = _LEVELS.get(folder)
    pairs, whole = (had[1], True) if had and had[0] == stamp else _level_pairs(folder)
    with _CACHE_LOCK:
        if whole:
            _LEVELS[folder] = (stamp, pairs)
    return entries_hash(pairs + (_folder_settings(folder) if settings else []))


_ROM_ART = {}   # ({package folder: (its files' sizes and times, _rom_art)})


def _rom_art(folder):
    """{path: SHA-256} of an installed chapter's files with art from the player's own ROMs, as a pack has them: without that art."""
    from hodlib import romtiles
    if not os.path.isfile(os.path.join(folder, *romtiles.PACKAGE_FILE.split("/"))):
        return {}
    key = [(rel, os.stat(full).st_size, os.stat(full).st_mtime_ns) for rel, full in folder_files(folder)]
    if _ROM_ART.get(folder, (None,))[0] != key:
        try:
            _ROM_ART[folder] = key, {rel: hashlib.sha256(b).hexdigest() for rel, b in romtiles.stripped_files(folder).items()}
        except Exception:  # noqa: BLE001  (damaged in any way: no pack can be made of it either)
            return {}
    return _ROM_ART[folder][1]


def repack_hash(folder, header, settings=True):
    """The pack hash of a .hodchapter made from an installed package folder and its header (settings: as pack_hash)."""
    art = _rom_art(folder)
    pairs = [("package/" + rel, art.get(rel, sha)) for rel, sha in _installed_pairs(folder)]
    pairs.append(("package.header", file_sha256(header)))
    return entries_hash(pairs + (_folder_settings(folder) if settings else []))


def chapter_hash(c, way="levels"):
    """The hash of a chapter (current_setup's, a list's) that tells whether two players have the same (way: WAYS)."""
    return way == "levels" and c.get("level_sha256") or way != "packed" and c.get("content_sha256") or c["game_sha256"]


def folder_hash(folder, way, settings=True):
    """chapter_hash of an installed chapter's package folder."""
    return {"levels": level_hash, "contents": content_hash, "packed": game_hash}[way](folder, settings)


def list_way(lst):
    """How a list that validate() gave is compared (WAYS)."""
    return "levels" if lst.get("levels_in_hashes") else "contents" if lst.get("contents_in_hashes") else "packed"


def set_code(chapters, game_mods, way="levels"):
    """The short code of a setup: eight letters and digits, as XXXX-XXXX. way: "contents" and "packed" as older tools work it out,
    with the package numbers."""
    canon = {"chapters": sorted(([] if way == "levels" else [int(c["package"])]) + [int(c["chapter"]), chapter_hash(c, way)] for c in chapters),
             "game_mods": [[g["sha256"], sorted([str(k), str(v)] for k, v in (g.get("options") or {}).items())]
                           for g in game_mods if g.get("online", "same-set") == "same-set"]}
    d = hashlib.sha256(json.dumps(canon, separators=(",", ":")).encode()).digest()
    n = int.from_bytes(d[:5], "big")
    s = "".join(CROCKFORD[(n >> (35 - 5 * i)) & 31] for i in range(8))
    return s[:4] + "-" + s[4:]


# ---------------------------------------------------------------- the list file
def _text(v, n):
    return " ".join(str(v if v is not None else "").split())[:n]


def _num(v, lo, hi, what):
    try:
        ok = not isinstance(v, bool) and isinstance(v, (int, float)) and int(v) == v and lo <= int(v) <= hi
    except (ValueError, OverflowError):   # (NaN, infinity)
        ok = False
    if not ok:
        raise ListError("damaged mod list (%s)" % what)
    return int(v)


def _items(lst, key):
    v = lst.get(key)
    if v is None:
        return []
    if not isinstance(v, list):
        raise ListError("damaged mod list (%s)" % key)
    return v


def _uuid(v):
    """The canonical text of a uuid on the list or an entry, else None (absent or not a UUID: dropped, never "damaged
    list"; the hashes still say which files)."""
    return identity.parse(v) if identity.is_uuid(v) else None


def validate(lst, members=None):
    """The list checked and normalised; members: the files a list with files holds (None: a list alone)."""
    if not isinstance(lst, dict) or lst.get("format") != FORMAT:
        raise ListError("not a mod list")
    fv = lst.get("format_version")
    if fv not in (FORMAT_VERSION, FORMAT_SETTINGS, FORMAT_NUMBERS, FORMAT_LINKS):
        if isinstance(fv, int) and not isinstance(fv, bool) and fv > FORMAT_LINKS:
            raise ListError("this mod list was made by a newer Mod Loader (list version %r): update the tools" % fv)
        raise ListError("not a supported mod list (list version %r)" % (fv,))
    members = set(members or ())

    def member(v, digest, ext):
        if v is None:
            return None
        if v != "files/%s%s" % (digest, ext) or v not in members:
            raise ListError("damaged mod list (it names a file it does not hold)")
        return v

    hashed = fv in (FORMAT_SETTINGS, FORMAT_NUMBERS, FORMAT_LINKS) or lst.get("settings_in_hashes") is True
    contents = hashed and lst.get("contents_in_hashes") is True
    levels = hashed and lst.get("levels_in_hashes") is True
    chapters = []
    for c in _items(lst, "chapters"):
        if not isinstance(c, dict):
            raise ListError("damaged mod list (chapters)")
        game, pack = str(c.get("game_sha256", "")), c.get("pack_sha256")
        if not HEX64.match(game) or (pack is not None and not HEX64.match(str(pack))):
            raise ListError("damaged mod list (a chapter's hash)")
        inside = str(c["content_sha256"]) if contents and c.get("content_sha256") is not None else None
        if inside is not None and not HEX64.match(inside):
            raise ListError("damaged mod list (a chapter's hash)")
        level = c.get("level_sha256") if levels else None
        if levels and not (isinstance(level, str) and HEX64.match(level)):
            raise ListError("damaged mod list (a chapter's hash)")
        chapters.append({"package": _num(c.get("package"), 1, toolcaps.LAST_NUMBER, "a package number"),
                         "chapter": _num(c.get("chapter"), 1, toolcaps.LAST_NUMBER, "a chapter number"),
                         "title": _text(c.get("title"), 80) or "?", "author": _text(c.get("author"), 60),
                         "kind": c.get("kind") if c.get("kind") in ("mod", "editor") else "mod",
                         "game_sha256": game, "pack_sha256": pack, "content_sha256": inside, "level_sha256": level, "uuid": _uuid(c.get("uuid")),
                         "file": member(c.get("file"), pack, ".hodchapter") if pack else None})
    game_mods, ids = [], set()
    for g in _items(lst, "game_mods"):
        if not isinstance(g, dict) or not isinstance(g.get("id"), str) or not MOD_ID_RE.match(g["id"]):
            raise ListError("damaged mod list (a game mod's id)")
        if g["id"] in ids:
            raise ListError("damaged mod list (%s twice)" % g["id"])
        ids.add(g["id"])
        digest = str(g.get("sha256", ""))
        if not HEX64.match(digest):
            raise ListError("damaged mod list (a game mod's hash)")
        opts = g.get("options") or {}
        if not isinstance(opts, dict) or len(opts) > 64 or \
                not all(isinstance(k, str) and isinstance(v, str) and len(k) <= 64 and len(v) <= 64 for k, v in opts.items()):
            raise ListError("damaged mod list (a game mod's options)")
        ff = g.get("files_from")   # (newer lists: the sources of its files from the maker's own games; not hashed)
        ff = [x for x in ff[:16] if isinstance(x, str) and MOD_ID_RE.match(x)] if isinstance(ff, list) else []
        game_mods.append({"id": g["id"], "title": _text(g.get("title"), 80) or g["id"], "files_from": ff,
                          "version": _num(g.get("version", 1), 1, 10 ** 6, "a game mod's version"),
                          "online": g.get("online") if g.get("online") in ONLINE else "same-set",
                          "options": dict(opts), "sha256": digest, "uuid": _uuid(g.get("uuid")),
                          "file": member(g.get("file"), digest, ".hodmod")})
    official = []
    for d in _items(lst, "official_dlc"):
        if isinstance(d, dict):
            official.append({"package": _num(d.get("package"), 1, 99, "an official DLC number"), "title": _text(d.get("title"), 80)})
    from hodlib import hodmod
    game = hodmod.neutral(lst.get("game")) if isinstance(lst.get("game"), dict) else {}   # (a list of older tools)
    game["build"] = hodmod.neutral_build(game.get("build"))
    way = list_way({"levels_in_hashes": levels, "contents_in_hashes": contents})
    code = set_code(chapters, game_mods, way)
    return {"format": FORMAT, "format_version": int(fv), "uuid": _uuid(lst.get("uuid")),
            "made": _text(lst.get("made"), 40),
            "tools": _text(lst.get("tools"), 40),
            "game": {"family": _text(game.get("family"), 20) or None, "build": _text(game.get("build"), 80) or None},   # (neutral above)
            "settings_in_hashes": hashed, "contents_in_hashes": contents, "levels_in_hashes": levels,
            "set_code": code, "code_ok": _text(lst.get(CODES[way]), 12) == code,
            "chapters": chapters, "game_mods": game_mods, "official_dlc": official,
            "notes": [_text(n, 300) for n in _items(lst, "notes") if isinstance(n, str)][:20]}


def read(path):
    """(list, members) of a .hodlist file; members: the files it holds (an empty set for a list alone)."""
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(2)
    except OSError as e:
        raise ListError("can't read the list (%s)" % e) from None
    members = set()
    if head == b"PK":
        if size > MAX_BUNDLE:
            raise ListError("the list file is too large")
        try:
            with ziputil.SafeZip(path) as z:
                infos = [i for i in z.infolist() if not i.is_dir()]
                names = {i.filename for i in infos}
                if LIST_NAME not in names:
                    raise ListError("not a mod list (no %s inside)" % LIST_NAME)
                if z.getinfo(LIST_NAME).file_size > MAX_LIST:
                    raise ListError("not a mod list (its list is too large)")
                raw = z.read(LIST_NAME)
        except (zipfile.BadZipFile, OSError, RuntimeError, EOFError) as e:
            raise ListError("damaged list file (%s)" % e) from None
        members = names - {LIST_NAME}
        if len(infos) > MAX_MEMBERS or sum(i.file_size for i in infos) > MAX_BUNDLE:   # (a small zip can unpack to a full disk)
            raise ListError("the list file holds too much (%d files and %d GB unpacked at most)" % (MAX_MEMBERS, MAX_BUNDLE >> 30))
        bad = [n for n in members if not MEMBER_RE.match(n)]
        if bad:
            raise ListError("the list holds an unexpected file: %s" % bad[0])
    else:
        if size > MAX_LIST:
            raise ListError("not a mod list (too large)")
        with open(path, "rb") as f:
            raw = f.read()
    def no_constant(name):   # (NaN and Infinity are not JSON)
        raise ValueError(name)
    try:
        lst = json.loads(raw.decode("utf-8-sig"), parse_constant=no_constant)
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise ListError("not a mod list (damaged)") from None
    return validate(lst, members), members


def member_to(path, name, dest, limit):
    """Copy one file a list holds to `dest` (at most `limit` bytes)."""
    with ziputil.SafeZip(path) as z:
        if z.getinfo(name).file_size > limit:
            raise ListError("%s in the list is too large" % name)
        with z.open(name) as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out, 1 << 20)


def write(path, lst, files=None):
    """Write a list; with files ({name in the list: source path}) it is a zip holding them."""
    data = json.dumps(lst, indent=1, ensure_ascii=False).encode("utf-8")
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:6])
    try:
        if files:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:   # (the files are zips already)
                z.writestr(LIST_NAME, data, compress_type=zipfile.ZIP_DEFLATED)
                for name, src in sorted(files.items()):
                    z.write(src, name)
        else:
            with open(tmp, "wb") as f:
                f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path
