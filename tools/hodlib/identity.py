"""Stable identity: the UUID rules every tool shares (docs/research/UUID_IDENTITY_DESIGN.md §1, §2, §4, §5, §9).

Code keys everything by UUID, never by name: a name (title, mod id, item id, enemy name) is display text only, so a
rename breaks nothing. Game numbers (item index, chapter, package, enemy record, character) are per-install
placements kept against the UUID by their own allocators; this module owns the shared rules and the catalog.

  NS_HOD                    the project namespace for name-based (v5) UUIDs. Fixed for ever: never change it.
  mint()                    a new random UUID (v4): every new thing a tool creates.
  parse(v) / is_uuid(v)     read a UUID (upper case and braces accepted, canonical lower-case 36-char form back).
  compact(u) / short(u)     32 hex (folder names, log lines) / first 8 hex (messages, details panes).
  migrate_*(...)            the v5 UUID of a thing made before UUIDs (§1's last column, §9). Computed once, then
                            written into the file or frozen in the catalog; never recomputed from a name after that.
  official(kind, number)    the computed key of official content (never written into a file).
  ref / read_ref / fork     {"uuid", "name"} references and "forked_from".
  duplicates / check_unique / name_clashes
                            one UUID twice (refused inside a file; versions of one thing when installed), one name with
                            two UUIDs (§12 D1: a second mod with an installed mod's id and another UUID is refused).
  Catalog                   loader_data/identity.json: "known" (every UUID this install has seen, never dropped),
                            "frozen" (migration UUIDs of files the tools don't rewrite, by the file's sha256) and the
                            sections other pieces own ("numbers"), kept as they are.

v5 name rules (§2, §9.1): a name is a "/"-separated path. Every part but the last is a fixed word or an id and may
not be empty or contain "/"; the last part (an author, an item id, a name) may contain anything. A mod's author is
normalised (Unicode NFC, runs of white space -> one space, ends trimmed, lower case; empty when absent) so versions of
one author's mod agree; every other part is used exactly as written. A child is hashed under its parent's UUID:
v5(mod uuid, "item/glyph/refectio").

  .venv/Scripts/python.exe -I tools/hodlib/identity.py --migrate <file.hodmod | hodmod.json | file.hodmusic>
  .venv/Scripts/python.exe -I tools/hodlib/identity.py --mint
"""
import json
import os
import re
import shutil
import sys
import time
import unicodedata
import uuid
import zipfile

NS_HOD = uuid.UUID("e3aba805-1edb-410a-894d-fca76d81b2ad")

CATALOG_VERSION = 1

# Legacy name ids (§12 D5, user 2026-11-29: "It needs to change to UUIDs, all mods do. Have legacy support for only the
# next release."): files and references without UUIDs (a mod's id as a reference, "mod:<id>/<enemy>", {"item": name},
# a .hodmod or .hodmusic without "uuid") are read in the next release after 0.5.5-SUPERALPHA only, as migration input.
# Set this False in the release after it: name-based migration and legacy lookups then refuse. UUIDs already computed
# (written into files, frozen in the catalog) stay valid for ever.
LEGACY_NAMES = True
LEGACY_UNTIL = "the next release after 0.5.5"
_HEX_RE = re.compile(r"^[0-9a-f]{32}\Z")
_SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
_WORD_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}\Z")   # a kind word: "glyph", "martial-art", "enemy_record"


class IdentityError(ValueError):
    pass


def legacy_allowed():
    return LEGACY_NAMES


def no_uuid_note(what, many=False):
    """The warning shown where the player sees it (the Mod Loader, the editor, the Music tab) for a thing that still
    loads without a uuid, through the legacy path (user 2026-12-06: "Warn for now"). `what`: 'The music pack "X"', ...;
    many: `what` names more than one."""
    return ("%s %s no uuid: a later release may stop loading %s. To fix %s, re-save, or run `identity.py --migrate`"
            % ((what, "have", "them", "them") if many else (what, "has", "it", "it")))


def _legacy(what):
    if not LEGACY_NAMES:
        raise IdentityError("%s has no uuid: it was made for an older version (files without UUIDs were read until %s)"
                            % (what, LEGACY_UNTIL))


# ------------------------------------------------------------------ the text form
def _uuid_of(v):
    """A uuid.UUID from a UUID or its text, or None when it isn't one we accept (RFC 4122 variant, not nil/max)."""
    if isinstance(v, uuid.UUID):
        u = v
    elif isinstance(v, str):
        s = v.strip()
        if s.startswith("{") and s.endswith("}"):
            s = s[1:-1]
        if len(s) != 36 or s[8] != "-" or s[13] != "-" or s[18] != "-" or s[23] != "-":
            return None
        h = s.replace("-", "").lower()
        if not _HEX_RE.match(h):
            return None
        u = uuid.UUID(hex=h)
    else:
        return None
    if u.variant != uuid.RFC_4122 or not 1 <= (u.version or 0) <= 8:
        return None
    return u


def parse(v, what="uuid"):
    """The canonical text (lower case, 36 chars) of a UUID given as text (any case, optional braces) or uuid.UUID.
    IdentityError when it isn't one."""
    u = _uuid_of(v)
    if u is None:
        raise IdentityError("%s is not a UUID (%s)" % (what, _show(v)))
    return str(u)


def is_uuid(v):
    return _uuid_of(v) is not None


def from_compact(v, what="uuid"):
    """The canonical text of a 32-hex compact UUID (a folder name's), or IdentityError."""
    if isinstance(v, str) and _HEX_RE.match(v.strip().lower()):
        h = v.strip().lower()
        return parse("%s-%s-%s-%s-%s" % (h[:8], h[8:12], h[12:16], h[16:20], h[20:]), what)
    raise IdentityError("%s is not a compact UUID (%s)" % (what, _show(v)))


def compact(u):
    """32 hex, no hyphens: folder names (<uuid32>-SAVES) and log lines."""
    return parse(u).replace("-", "")


def short(u):
    """The first 8 hex: how a UUID is named in messages and shown in details panes (§5, §12 D4)."""
    return parse(u)[:8]


def _show(v):
    s = repr(v)
    return s if len(s) <= 60 else s[:57] + "..."


# ------------------------------------------------------------------ new ones and migration ones
def mint():
    """A new random UUID (v4, the OS's random source): every new thing a tool creates, and every copy."""
    return str(uuid.uuid4())


def normalise_author(author):
    """The author part of a mod's migration name: NFC, white space runs -> one space, trimmed, lower case; "" when
    absent."""
    if author is None:
        return ""
    if not isinstance(author, str):
        raise IdentityError("author is text (%s)" % _show(author))
    return " ".join(unicodedata.normalize("NFC", author).split()).lower()


def _name(parts, what):
    """The "/" path of a v5 name. Every part but the last: non-empty text without "/"; the last: any text."""
    for i, p in enumerate(parts):
        if not isinstance(p, str):
            raise IdentityError("%s: name part %d is not text (%s)" % (what, i + 1, _show(p)))
        if i < len(parts) - 1 and (not p or "/" in p):
            raise IdentityError("%s: name part %d is empty or has a \"/\" (%s)" % (what, i + 1, _show(p)))
    return "/".join(parts)


def _v5(parent, parts, what):
    ns = NS_HOD if parent is None else uuid.UUID(parse(parent, what + " parent"))
    try:
        return str(uuid.uuid5(ns, _name(parts, what)))
    except UnicodeEncodeError:
        raise IdentityError("%s: the name has text that isn't Unicode (a lone surrogate)" % what) from None


def _kind_word(kind, what):
    if not isinstance(kind, str) or not _WORD_RE.match(kind):
        raise IdentityError("%s: kind is a lower-case word (%s)" % (what, _show(kind)))
    return kind


def _sha(v, what):
    s = v.strip().lower() if isinstance(v, str) else None
    if s is None or not _SHA_RE.match(s):
        raise IdentityError("%s is a sha256 (64 hex) (%s)" % (what, _show(v)))
    return s


def migrate_hodmod(mod_id, author=None):
    """A .hodmod without a uuid: v5(NS_HOD, "hodmod/<id>/<author>") (§9.1). Legacy (LEGACY_NAMES)."""
    _legacy("mod %s" % _show(mod_id))
    return _v5(None, ["hodmod", mod_id, normalise_author(author)], "mod %s" % _show(mod_id))


def migrate_child(parent, path, name):
    """A part of a thing without its own uuid: v5(parent uuid, "<path>/<name>"). `path` is the fixed kind path
    ("item/glyph", "character", "enemy", "package", "martial-art"), `name` the part's id or name. Legacy
    (LEGACY_NAMES)."""
    _legacy("%s %s" % (path, _show(name)))
    parts = path.split("/") if isinstance(path, str) else [path]
    return _v5(parent, parts + [name], "%s %s" % (path, _show(name)))


def migrate_item(mod_uuid, kind, item_id):
    """An item_slots entry: v5(mod uuid, "item/<kind>/<item id>")."""
    return migrate_child(mod_uuid, "item/" + _kind_word(kind, "item"), item_id)


def migrate_entry(mod_uuid, kind, entry_id):
    """A registry kind that isn't an item (martial art, weapon skill, familiar, card): v5(mod uuid, "<kind>/<id>")."""
    return migrate_child(mod_uuid, _kind_word(kind, "entry"), entry_id)


def migrate_character(mod_uuid, name):
    return migrate_child(mod_uuid, "character", name)


def migrate_mod_enemy(mod_uuid, name):
    """An enemy a game mod offers to levels (mod:<mod id>/<enemy>)."""
    return migrate_child(mod_uuid, "enemy", name)


def migrate_package(mod_uuid, package_id):
    """A content package a mod carries (packages[])."""
    return migrate_child(mod_uuid, "package", package_id)


def migrate_level_enemy(level_uuid, local_id):
    """A level's custom_enemies[] entry: v5(level uuid, "enemy/<local id>")."""
    return migrate_child(level_uuid, "enemy", local_id)


def same_as(c):
    """The uuid a level's custom enemy (or its installed entry) shares with an enemy of another level: its "same_as",
    {"uuid", "name"} or the uuid alone, canonical; None without one (or with a damaged one). Its author said so in the Level
    Editor, so OpenHoD counts the two together (docs/research/OPENHOD_UUID_CONTENT.md 6.6)."""
    v = c.get("same_as") if isinstance(c, dict) else None
    v = v.get("uuid") if isinstance(v, dict) else v
    return parse(v) if is_uuid(v) else None


def level_enemy_uuid(level_uuid, c):
    """What a level's custom enemy is: the enemy of another level it is the same as, else v5(level uuid, "enemy/<local id>")
    (migrate_level_enemy's value without its legacy switch: a level enemy's uuid always comes from its level's, it is no
    name id, so it stays after LEGACY_NAMES goes off)."""
    return same_as(c) or _v5(level_uuid, ["enemy", c["id"]], "custom enemy")


def migrate_hodmusic(pack_id):
    """A .hodmusic without a uuid: v5(NS_HOD, "hodmusic/<id>") (the id is already random). Legacy (LEGACY_NAMES)."""
    _legacy("music pack %s" % _show(pack_id))
    return _v5(None, ["hodmusic", pack_id], "music pack")


def migrate_hodchapter(pack_sha256):
    """A .hodchapter without a uuid: v5(NS_HOD, "hodchapter/<pack_sha256>") (modlist's pack hash: equal on every PC)."""
    return _v5(None, ["hodchapter", _sha(pack_sha256, "pack_sha256")], "chapter pack")


def migrate_hodlevel(project_sha256):
    """A share pack without a uuid: v5(NS_HOD, "hodlevel/<sha256 of the project file inside>")."""
    return _v5(None, ["hodlevel", _sha(project_sha256, "project sha256")], "share pack")


def migrate_hodenemy(enemy_sha256):
    """A .hodenemy from an export pack without a uuid: v5(NS_HOD, "hodenemy/<sha256 of the pack's enemy file>")."""
    return _v5(None, ["hodenemy", _sha(enemy_sha256, "enemy file sha256")], "library enemy")


def host_item(character_uuid, k):
    """An item of a host character's own weapon table (recipes._host_table_row: k = 0 its weapon, 1.. its utility
    rows): v5(character uuid, "host-item/<k>"). Not legacy: the item has no uuid of its own anywhere else (a raw
    table row), and OpenHoD declares it by this (forkchars.host_items, T-recomp-fork-uuid-char-seatless T-9)."""
    if isinstance(k, bool) or not isinstance(k, int) or k < 0:
        raise IdentityError("host item: k is a whole number (%s)" % _show(k))
    return _v5(character_uuid, ["host-item", str(k)], "host item %d" % k)


def official(kind, number):
    """The computed key of official content (base game, official DLC): v5(NS_HOD, "official/<kind>/<number>"). Used
    only where one key shape is handy (the catalog, a log); never written into a file: a file names
    {"official": kind, "number": n}."""
    if isinstance(number, bool) or not isinstance(number, int) or number < 0:
        raise IdentityError("official %s: number is a whole number (%s)" % (kind, _show(number)))
    return _v5(None, ["official", _kind_word(kind, "official"), str(number)], "official")


# ------------------------------------------------------------------ references and copies
def ref(u, name=""):
    """{"uuid", "name"}: how one thing names another (§5). Code matches on uuid only; name is for messages."""
    return {"uuid": parse(u), "name": name if isinstance(name, str) else ""}


def read_ref(v, what="reference"):
    """(uuid, name) from a {"uuid", "name"} reference; IdentityError when the uuid is missing or isn't one."""
    if not isinstance(v, dict) or "uuid" not in v:
        raise IdentityError("%s names a uuid" % what)
    n = v.get("name")
    return parse(v["uuid"], what + " uuid"), n if isinstance(n, str) else ""


def fork(u, name=""):
    """A copy ("Save as copy", "Duplicate", "Fork"): (its new uuid, its "forked_from" value). forked_from is shown in
    details; never used to match."""
    return mint(), ref(u, name)


# ------------------------------------------------------------------ duplicates
def duplicates(pairs):
    """{uuid: [labels]} for each UUID given more than once in (uuid, label) pairs (in the order given). Inside one
    file that is refused; between files it is a copy (§12 D3) or versions of one thing (only one installs)."""
    seen = {}
    for u, label in pairs:
        seen.setdefault(parse(u, "uuid of %s" % label), []).append(label)
    return {u: ls for u, ls in seen.items() if len(ls) > 1}


def check_unique(pairs, what):
    """IdentityError naming the entries when two of them have one UUID (entries inside one file, §2)."""
    d = duplicates(pairs)
    if d:
        u, ls = next(iter(d.items()))
        raise IdentityError("%s: %s have one uuid (%s)%s" % (what, " and ".join(map(str, ls)), short(u),
                                                             "" if len(d) == 1 else " (and %d more)" % (len(d) - 1)))


def name_clashes(records):
    """[(name, [label of each UUID])] for each name given with more than one UUID in (name, uuid, label) records: two
    different things that picked one name. (§12 D1: a mod whose id an installed mod with another UUID has is
    refused, naming both.) The first label of each UUID is kept."""
    by = {}
    for name, u, label in records:
        by.setdefault(name, {}).setdefault(parse(u, "uuid of %s" % label), label)
    return [(n, list(us.values())) for n, us in by.items() if len(us) > 1]


# ------------------------------------------------------------------ the catalog
def _today():
    return time.strftime("%Y-%m-%d", time.gmtime())


def _version_value(v):
    return v if (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, str) and len(v) <= 64) else None


class Catalog:
    """loader_data/identity.json (§4). "known": {uuid: {"kind", "name", "owner", "migrated", "first_seen",
    "last_version"}}: every UUID this install has seen; entries are never dropped, so a message can name a thing that
    is gone. "frozen": {file sha256: {entry path: uuid}}: migration UUIDs of files the tools don't rewrite (entry path
    "" is the file's own thing, else the child's v5 path, e.g. "item/glyph/refectio"). Other top-level sections
    ("numbers", owned by the registries) are kept as they are.

    Several tools may load and save it (the Mod Loader, the editor): save() merges with the file under a lock, so
    no tool's entries are lost. Within one process the object isn't thread-safe: one thread at a time uses it. Scans
    call see() and don't save."""

    def __init__(self):
        self.path = None
        self.known = {}
        self.frozen = {}
        self.other = {}        # top-level sections this module doesn't own, kept as read
        self._other_base = {}  # them as loaded (save() takes disk's for those not changed here)
        self.problem = None    # why the file on disk couldn't be used (save() then keeps a .damaged copy of it)
        self.newer = False     # the file is a newer tool's: save() refuses rather than overwrite it
        self.dropped = 0       # entries of the file that weren't valid and were left out (save() keeps a copy)

    # ---------------------------------------------------------- file
    @classmethod
    def load(cls, path):
        """The catalog in `path`; an empty one when there is none. A damaged file (not JSON, not a catalog) gives an
        empty catalog with .problem set: the next save keeps the file as a .damaged copy first. A newer tool's file
        gives an empty catalog with .problem and .newer set: save() refuses (nothing is overwritten). A file that
        exists but can't be read (locked by another program) is an IdentityError: never taken for an empty one. Windows
        also refuses the read for a moment while another tool swaps the file, so a refused one is tried for 2 s."""
        c = cls()
        c.path = path
        for attempt in range(40):              # (as _save_locked's replace)
            try:
                with open(path, "rb") as f:
                    raw = f.read()
                break
            except FileNotFoundError:
                return c
            except OSError as e:
                if attempt == 39 or not isinstance(e, PermissionError) or os.path.isdir(path):
                    raise IdentityError("%s can't be read (%s)" % (path, e))
            time.sleep(0.05)
        try:
            d = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, RecursionError) as e:
            c.problem = "is damaged (%s)" % e
            return c
        ver = d.get("version") if isinstance(d, dict) else None
        if isinstance(ver, bool) or ver != CATALOG_VERSION:
            c.newer = isinstance(ver, int) and not isinstance(ver, bool) and ver > CATALOG_VERSION
            c.problem = "was written by a newer version of the tools" if c.newer else "is not an identity catalog"
            return c
        c._read_known(d.get("known"))
        c._read_frozen(d.get("frozen"))
        c.other = {k: v for k, v in d.items() if k not in ("version", "known", "frozen")}
        c._other_base = json.loads(json.dumps(c.other))
        return c

    def _read_known(self, known):
        if not isinstance(known, dict):
            self.dropped += known is not None
            return
        for k, e in known.items():
            u = _uuid_of(k)
            if u is None or not isinstance(e, dict) or not isinstance(e.get("kind"), str) or not e["kind"] or \
                    str(u) in self.known:
                self.dropped += 1
                continue
            owner = _uuid_of(e.get("owner")) if e.get("owner") is not None else None
            if e.get("owner") is not None and (owner is None or owner == u):
                self.dropped += 1
                continue
            ent = dict(e)      # (keys of a newer tool are kept)
            ent.update({"kind": e["kind"], "name": e["name"] if isinstance(e.get("name"), str) else "",
                        "owner": str(owner) if owner else None, "migrated": e.get("migrated") is True,
                        "first_seen": e["first_seen"] if isinstance(e.get("first_seen"), str) else "",
                        "last_version": _version_value(e.get("last_version"))})
            if "legacy_id" in ent and not (isinstance(ent["legacy_id"], str) and ent["legacy_id"]):
                del ent["legacy_id"]
            self.known[str(u)] = ent

    def _read_frozen(self, frozen):
        if not isinstance(frozen, dict):
            self.dropped += frozen is not None
            return
        for sha, entries in frozen.items():
            s = sha.lower() if isinstance(sha, str) else None
            if s is None or not _SHA_RE.match(s) or not isinstance(entries, dict):
                self.dropped += 1
                continue
            out = self.frozen.setdefault(s, {})
            for p, u in entries.items():
                uu = _uuid_of(u)
                if not isinstance(p, str) or uu is None or p in out:
                    self.dropped += 1
                    continue
                out[p] = str(uu)
            if not out:
                del self.frozen[s]

    def to_json(self):
        d = {"version": CATALOG_VERSION}
        d.update({k: v for k, v in self.other.items()})
        d["known"] = {u: self.known[u] for u in sorted(self.known)}
        d["frozen"] = {s: dict(sorted(self.frozen[s].items())) for s in sorted(self.frozen)}
        return d

    def save(self, path=None):
        """Write the catalog, merged with what is on disk now (another tool may have saved since this one loaded):
        under a lock, the file is read again; its known entries this catalog doesn't have are taken in (entries are
        never dropped), its frozen UUIDs win (frozen first means never recomputed), and each other section
        ("numbers") this catalog didn't change since it loaded is taken from disk. A section both changed is this
        catalog's whole: change such a section with Catalog.update instead. Then an atomic replace (temp file + os.replace). A damaged file, or one with entries that
        were left out, is first copied to <name>.damaged-<time> beside it, so nothing in it is lost. A newer tool's
        file is never overwritten, and one that can't be read is never replaced (IdentityError)."""
        path = path or self.path
        if not path:
            raise IdentityError("the catalog has no file to save to")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with _FileLock(path + ".lock"):
            self._save_locked(path)

    @classmethod
    def update(cls, path, fn):
        """Load, change and save under one lock: fn(catalog) runs on the file as it is now, so no other tool's save
        can come between. The way to change a section two tools both change (the registries' "numbers"). Returns
        the saved catalog."""
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with _FileLock(path + ".lock"):
            c = cls.load(path)
            if c.newer:
                raise IdentityError("%s was written by a newer version of the tools: not overwritten" % path)
            fn(c)
            c._save_locked(path)
        return c

    def _save_locked(self, path):
        disk = Catalog.load(path)              # (raises when it exists but can't be read)
        if disk.newer:
            raise IdentityError("%s was written by a newer version of the tools: not overwritten" % path)
        if (disk.problem or disk.dropped) and os.path.exists(path):
            stamp = time.strftime("%Y%m%d-%H%M%S")
            keep = "%s.damaged-%s" % (path, stamp)
            n = 1
            while os.path.exists(keep):
                n += 1
                keep = "%s.damaged-%s-%d" % (path, stamp, n)
            shutil.copy2(path, keep)
        same_file = self.path and os.path.abspath(self.path) == os.path.abspath(path)
        base = self._other_base if same_file else {}
        for u, e in disk.known.items():
            self.known.setdefault(u, e)
        for sha, ents in disk.frozen.items():
            mine = self.frozen.setdefault(sha, {})
            for p, u in ents.items():
                mine[p] = u                    # (frozen on disk first: it wins, it may be in references already)
        for k, v in disk.other.items():
            if k not in self.other or (k in base and self.other[k] == base[k]):
                self.other[k] = v
        tmp = path + ".%s.tmp" % uuid.uuid4().hex[:6]
        try:
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(self.to_json(), f, indent=1, ensure_ascii=False)
                f.write("\n")
            for attempt in range(40):          # (Windows refuses the replace while a reader has the file open)
                try:
                    os.replace(tmp, path)
                    break
                except PermissionError:
                    if attempt == 39:
                        raise
                    time.sleep(0.05)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        self.path = path
        self.newer = False
        self.problem, self.dropped = None, 0
        self._other_base = json.loads(json.dumps(self.other))

    # ---------------------------------------------------------- known
    def see(self, u, kind, name="", owner=None, migrated=None, version=None, when=None, legacy_id=None):
        """Record that this install has seen `u` as a `kind` named `name` (owned by `owner`, e.g. an item's mod).
        A new UUID is added; a known one keeps its first_seen and takes the latest name, owner, migrated and version
        given (a rename or a new version of the same thing; "" / None leave a field as it is). Returns "new",
        "changed" or "same". IdentityError when the UUID is already known as another kind (a UUID copied onto a
        different thing), or owns itself. `legacy_id` is the old name id other files may still reference it by
        (a mod's id, "<mod id>/<item id>"): kept for resolve_legacy(), never used as a key."""
        u = parse(u)
        if not isinstance(kind, str) or not kind:
            raise IdentityError("kind is a word (%s)" % _show(kind))
        owner = parse(owner, "owner") if owner is not None else None
        if owner == u:
            raise IdentityError("%s %s can't own itself" % (kind, short(u)))
        name = name if isinstance(name, str) else ""
        version = _version_value(version)
        legacy_id = legacy_id if isinstance(legacy_id, str) and legacy_id else None
        e = self.known.get(u)
        if e is None:
            self.known[u] = {"kind": kind, "name": name, "owner": owner, "migrated": migrated is True,
                             "first_seen": when or _today(), "last_version": version}
            if legacy_id:
                self.known[u]["legacy_id"] = legacy_id
            return "new"
        if e["kind"] != kind:
            raise IdentityError("uuid %s is %s \"%s\" here, not %s \"%s\": it was copied onto another thing" % (
                short(u), e["kind"], e["name"] or "?", kind, name or "?"))
        new = dict(e, name=name or e["name"], owner=owner if owner is not None else e["owner"],
                   migrated=e["migrated"] if migrated is None else migrated is True,
                   last_version=version if version is not None else e["last_version"])
        if legacy_id:
            new["legacy_id"] = legacy_id
        if new == e:
            return "same"
        self.known[u] = new
        return "changed"

    def get(self, u):
        e = self.known.get(_canon(u))
        return dict(e) if e else None

    def __contains__(self, u):
        return _canon(u) in self.known

    def kind(self, u):
        e = self.known.get(_canon(u))
        return e["kind"] if e else None

    def name(self, u):
        e = self.known.get(_canon(u))
        return e["name"] if e else None

    def owner(self, u):
        """The UUID of the thing that owns `u` (an item's mod, a custom enemy's level), or None. Never a key's
        prefix."""
        e = self.known.get(_canon(u))
        return e["owner"] if e else None

    def root_owner(self, u):
        """The top of `u`'s owner chain (the mod of an item of a package of the mod), or `u` itself (canonical);
        None when `u` isn't a UUID."""
        cur, seen = _canon(u), set()
        while cur and cur not in seen:
            seen.add(cur)
            nxt = self.owner(cur)
            if not nxt:
                break
            cur = nxt
        return cur

    def owned(self, owner, kind=None):
        """The UUIDs `owner` owns directly (of one kind, when given), sorted."""
        o = _canon(owner)
        if o is None:          # (None never means "everything without an owner")
            return []
        return sorted(u for u, e in self.known.items() if e["owner"] == o and (kind is None or e["kind"] == kind))

    def message_name(self, u, ref_name=None):
        """How a message names a thing that may be gone (§5): the name the reference carries, else the catalog's
        latest name, else the short UUID."""
        if isinstance(ref_name, str) and ref_name.strip():
            return ref_name
        return self.name(u) or short(u)

    def resolve_legacy(self, kind, legacy_id, among=None):
        """The UUID a legacy name reference means (a level's needs_hodmods "collision-shapes", an item's
        "<mod id>/<item id>"): the one known `kind` recorded with that legacy_id, or None. IdentityError when two
        different things share it (names both), or once LEGACY_NAMES is off (§12 D5). Migration input only: the
        caller writes the UUID back and never looks the name up again. `among` (UUIDs, e.g. the installed mods)
        narrows the search to those."""
        _legacy("%s %s" % (kind, _show(legacy_id)))
        pool = None if among is None else {_canon(x) for x in among}
        hits = sorted(u for u, e in self.known.items() if e["kind"] == kind and e.get("legacy_id") == legacy_id and
                      (pool is None or u in pool))
        if len(hits) > 1:
            raise IdentityError("%s %s is two different things here: %s" % (kind, _show(legacy_id), " and ".join(
                "\"%s\" (%s)" % (self.known[u]["name"] or "?", short(u)) for u in hits)))
        return hits[0] if hits else None

    # ---------------------------------------------------------- frozen
    def frozen_uuid(self, file_sha256, path=""):
        return self.frozen.get(_sha(file_sha256, "file sha256"), {}).get(path)

    def freeze(self, file_sha256, path, u):
        """Freeze `u` as the migration UUID of `path` in that file. One already frozen there wins (frozen means never
        recomputed) and is returned."""
        if not isinstance(path, str):
            raise IdentityError("entry path is text (%s)" % _show(path))
        ent = self.frozen.setdefault(_sha(file_sha256, "file sha256"), {})
        return ent.setdefault(path, parse(u))

    def migrated(self, file_sha256, path, compute):
        """The migration UUID of `path` in that file: the frozen one, else compute() frozen now."""
        got = self.frozen_uuid(file_sha256, path)
        return got if got else self.freeze(file_sha256, path, compute())


class _FileLock:
    """An exclusive OS lock on a lock file beside the catalog, held through an open handle (msvcrt.locking on
    Windows, fcntl.flock elsewhere). The file itself stays; the OS drops the lock when the holder closes it or dies,
    so a crashed tool never leaves the catalog locked and no lock is ever taken over. Waits up to `wait` s, then
    IdentityError."""

    def __init__(self, path, wait=10.0):
        self.path, self.wait, self.fd = path, wait, None

    def __enter__(self):
        end = time.time() + self.wait
        while True:
            fd = None
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_RDWR)
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.fd = fd
                return self
            except OSError as e:
                if fd is not None:
                    os.close(fd)
                if time.time() > end:
                    raise IdentityError("%s is held by another program: try again (%s)" % (self.path, e)) from None
                time.sleep(0.05)

    def __exit__(self, *exc):
        fd, self.fd = self.fd, None
        if fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        finally:
            os.close(fd)               # (closing drops the lock in any case)


def _canon(u):
    x = _uuid_of(u)
    return str(x) if x else None


# ------------------------------------------------------------------ --migrate
def _read_json_member(path, member):
    with zipfile.ZipFile(path) as z:   # (not ziputil: this file also runs alone, --migrate)
        if z.getinfo(member).compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):   # (the others inflate past what is asked for)
            raise IdentityError("%s in %s uses a compression these tools don't read (re-pack the zip)" % (member, path))
        with z.open(member) as f:
            data = f.read((1 << 20) + 1)
    if len(data) > 1 << 20:
        raise IdentityError("%s in %s is over 1 MB" % (member, path))
    return json.loads(data.decode("utf-8"))


def hodmod_uuids(m):
    """[(what, uuid, "stored" | "migrated")] for a .hodmod manifest: the mod, each item_slots entry and each package.
    A stored uuid is used as it is (and must parse); a missing one gets its migration UUID (children under the mod's
    uuid, stored or migrated). IdentityError when a stored one doesn't parse or two entries have one uuid."""
    if not isinstance(m, dict) or not isinstance(m.get("id"), str) or not m["id"]:
        raise IdentityError("not a .hodmod manifest (no id)")
    rows = []
    if m.get("uuid") is not None:
        mod = parse(m["uuid"], "the mod's uuid")
        rows.append(("mod %s" % m["id"], mod, "stored"))
    else:
        mod = migrate_hodmod(m["id"], m.get("author"))
        rows.append(("mod %s" % m["id"], mod, "migrated"))
    for i, it in enumerate(m.get("item_slots") or []):
        if not isinstance(it, dict):
            raise IdentityError("item_slots entry %d is not an object" % (i + 1))
        what = "item %s/%s" % (it.get("kind"), it.get("id"))
        if it.get("uuid") is not None:
            rows.append((what, parse(it["uuid"], what + " uuid"), "stored"))
        else:
            rows.append((what, migrate_item(mod, it.get("kind"), it.get("id")), "migrated"))
    for i, p in enumerate(m.get("packages") or []):
        if not isinstance(p, dict):
            raise IdentityError("packages entry %d is not an object" % (i + 1))
        what = "package %s" % p.get("id")
        if p.get("uuid") is not None:
            rows.append((what, parse(p["uuid"], what + " uuid"), "stored"))
        else:
            rows.append((what, migrate_package(mod, p.get("id")), "migrated"))
    check_unique([(u, w) for w, u, _s in rows], "the mod")
    return rows


def migrate_file(path):
    """The rows hodmod_uuids gives (or one row for a .hodmusic) for a file on disk."""
    low = path.lower()
    if low.endswith(".hodmusic"):
        man = _read_json_member(path, "manifest.json")
        if not isinstance(man, dict):
            raise IdentityError("%s: manifest.json is not an object" % path)
        what = "music pack %s" % man.get("id")
        if man.get("uuid") is not None:
            return [(what, parse(man["uuid"], what + " uuid"), "stored")]
        return [(what, migrate_hodmusic(man.get("id")), "migrated")]
    if low.endswith(".json"):
        with open(path, encoding="utf-8") as f:
            return hodmod_uuids(json.load(f))
    return hodmod_uuids(_read_json_member(path, "hodmod.json"))


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    for stream in (sys.stdout, sys.stderr):   # (an id in any script on a console that can't show it)
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if argv == ["--mint"]:
        print(mint())
        return 0
    if len(argv) == 2 and argv[0] == "--migrate":
        try:
            rows = migrate_file(argv[1])
        except Exception as e:  # noqa: BLE001  (a hand-made file can be wrong in any way: a message, not a traceback)
            print("error: %s" % e, file=sys.stderr)
            return 1
        for what, u, how in rows:
            print("%s  %-9s %s" % (u, how, what))
        if any(how == "migrated" for _w, _u, how in rows):
            print("(write the migrated ones into the manifest as \"uuid\" to keep them when the mod changes)")
        return 0
    print("usage: identity.py --migrate <file.hodmod | hodmod.json | file.hodmusic>\n"
          "       identity.py --mint", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
