"""Mod lists (.hodlist): one game setup, its chapters and game mods, to share, so that other players can set up the
very same and play online together.

A list names every chapter installed in the game (but the level editor's Play copy) with its package and chapter
numbers, and every game mod that is on, in order, with its options. SHA-256 hashes say which files exactly:

  pack_sha256   a .hodchapter's content: the files of its package and its header (not its manifest, not how the zip
                packs them), so the same chapter saved twice has the same hash
  game_sha256   a chapter as installed in the game: every file of its package folder but the loader's and the
                editor's notes (mod.json, editor_project.json). The same pack installed at the same numbers gives the
                same files on every computer, so this is what has to match
  sha256        a .hodmod's content: every file in it
  set code      the setup as it must match online: every chapter (package, chapter, game_sha256) and the game mods
                that change online play (online "same-set"), in order, with their options. Two players with the same
                set code have the same chapters at the same numbers and the same game mods

A list is JSON (hodlist.json), or a zip holding hodlist.json and files/<hash>.hodchapter, files/<hash>.hodmod: the
list with its files, so that nothing else is needed. Import finds every chapter and game mod by its hash among the
player's own (or in the list's files), plans the chapters at the same numbers and turns the same game mods on, in the
same order with the same options, and the others off; Install then makes it so (modloader.py check_list).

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

from hodlib import identity, titlepack

FORMAT, FORMAT_VERSION = "hodlist", 1
EXT = ".hodlist"
LIST_NAME = "hodlist.json"
MAX_LIST = 1 << 20            # the list itself
MAX_BUNDLE = 8 << 30          # a list with its files
NOTES = ("mod.json", "editor_project.json")   # in a package folder: the loader's and the editor's, not the game's
HEX64 = re.compile(r"^[0-9a-f]{64}\Z")
MEMBER_RE = re.compile(r"^files/([0-9a-f]{64})\.(hodchapter|hodmod)\Z")
MOD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")     # (hodlib.hodmod.ID_RE)
ONLINE = ("same-set", "local-only", "safe")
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


def _zip_hash(src, keep, normalise=None):
    try:
        with zipfile.ZipFile(io.BytesIO(src) if isinstance(src, (bytes, bytearray)) else src) as z:
            pairs = []
            for i in z.infolist():
                if not i.is_dir() and keep(i.filename):
                    if normalise and normalise.get(i.filename):
                        pairs.append((i.filename, hashlib.sha256(normalise[i.filename](z.read(i))).hexdigest()))
                        continue
                    with z.open(i) as f:
                        pairs.append((i.filename, _sha_stream(f)))
    except (zipfile.BadZipFile, OSError, RuntimeError, EOFError) as e:
        raise ListError("can't read %s (%s)" % ("that file" if not isinstance(src, str) else os.path.basename(src), e))
    return entries_hash(pairs)


def _pack_part(n):
    return n.startswith("package/") or n == "package.header"


def pack_hash(src):
    """The content hash of a .hodchapter (its path, or its bytes)."""
    if isinstance(src, str):
        return _cached(src, "pack", lambda p: _zip_hash(p, _pack_part))
    return _zip_hash(src, _pack_part)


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
    folder holds (hodlib.chapterpack._write_pack leaves out the same notes and headers)."""
    from hodlib import customenemies
    own_enemies = customenemies.has_recipe(folder)   # (files made from the player's DLC are not part of the pack)
    out = []
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for f in sorted(files):
            full = os.path.join(root, f)
            rel = os.path.relpath(full, folder).replace("\\", "/")
            if rel in NOTES or rel == titlepack.SIDECAR or rel.endswith(".header") or                     (own_enemies and customenemies.generated(rel)):
                continue
            if any(rel.startswith("%s/%s/" % (customenemies.MODULES_DIR, p)) for p in customenemies.PRIVATE_PROFILES):
                continue   # (private modules: _write_pack leaves them out of every pack)
            out.append((rel, full))
    return out


def _installed_sha(folder, rel, full):
    """A package file's SHA-256 as installed: a definition whose title ids the Mod Loader moved to its titles package
    (packages 64-99, hodlib/titlepack.py) is hashed with its own ids, as a pack made from the folder holds them."""
    orig = titlepack.as_installed(folder, rel)
    return file_sha256(full) if orig is None else hashlib.sha256(orig).hexdigest()


def game_hash(folder):
    """The content hash of a chapter as installed (its package folder)."""
    return entries_hash((rel, _installed_sha(folder, rel, full)) for rel, full in folder_files(folder))


def repack_hash(folder, header):
    """The pack hash of a .hodchapter made from an installed package folder and its header."""
    pairs = [("package/" + rel, _installed_sha(folder, rel, full)) for rel, full in folder_files(folder)]
    pairs.append(("package.header", file_sha256(header)))
    return entries_hash(pairs)


def set_code(chapters, game_mods):
    """The short code of a setup: eight letters and digits, as XXXX-XXXX."""
    canon = {"chapters": sorted([int(c["package"]), int(c["chapter"]), c["game_sha256"]] for c in chapters),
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
    if fv != FORMAT_VERSION:
        if isinstance(fv, int) and not isinstance(fv, bool) and fv > FORMAT_VERSION:
            raise ListError("this mod list was made by a newer Mod Loader (list version %r): update the tools" % fv)
        raise ListError("not a supported mod list (list version %r)" % (fv,))
    members = set(members or ())

    def member(v, digest, ext):
        if v is None:
            return None
        if v != "files/%s%s" % (digest, ext) or v not in members:
            raise ListError("damaged mod list (it names a file it does not hold)")
        return v

    chapters = []
    for c in _items(lst, "chapters"):
        if not isinstance(c, dict):
            raise ListError("damaged mod list (chapters)")
        game, pack = str(c.get("game_sha256", "")), c.get("pack_sha256")
        if not HEX64.match(game) or (pack is not None and not HEX64.match(str(pack))):
            raise ListError("damaged mod list (a chapter's hash)")
        chapters.append({"package": _num(c.get("package"), 1, 99, "a package number"),
                         "chapter": _num(c.get("chapter"), 1, 99, "a chapter number"),
                         "title": _text(c.get("title"), 80) or "?", "author": _text(c.get("author"), 60),
                         "kind": c.get("kind") if c.get("kind") in ("mod", "editor") else "mod",
                         "game_sha256": game, "pack_sha256": pack, "uuid": _uuid(c.get("uuid")),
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
    game = lst.get("game") if isinstance(lst.get("game"), dict) else {}
    code = set_code(chapters, game_mods)
    return {"format": FORMAT, "format_version": FORMAT_VERSION, "uuid": _uuid(lst.get("uuid")),
            "made": _text(lst.get("made"), 40),
            "tools": _text(lst.get("tools"), 40),
            "game": {"family": _text(game.get("family"), 20) or None, "build": _text(game.get("build"), 80) or None},
            "set_code": code, "code_ok": _text(lst.get("set_code"), 12) == code,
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
            with zipfile.ZipFile(path) as z:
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
    with zipfile.ZipFile(path) as z:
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
