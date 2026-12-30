"""The mods that come with the tools, by identity (Dana's request 1, 2026-12-02): which .hodmod files the tools ship, so
the Mod Loader can tell the shipped file from a newer version a player added (an update of a built-in mod) or a file
copied over the shipped one by hand.

tools/modloader/mods/shipped.json (RECORD, written by tools/make_hodmods.py with every built-in it builds):

  {"format": 1, "mods": {"<mod id>": {"uuid": "<mod uuid>", "version": 7, "privileged": ["needs:code-patch", ...]}}}

"privileged" lists what the shipped version does that only the mods that come with the tools may do (privileged()): the
loader functions that change the game's program code, a player character with game file changes next to its package,
its own player module, pins and built-in character UUIDs, character entries without a host, enemy kit recipes other
than module-clone, shot modules outside those rules, and package files made as native code (nathan-module and the
like), and each of its code writes ("code-write:<digest>" of the write's target, expect and values: an update with
code-patch may make only the shipped version's writes, never others). An update keeps the built-in's identity, so it keeps the built-in's rules, but never more than the shipped
version does: no compiled mod code comes back through an update (the user's rule, 2026-12-01).

An update (update_problem) has the shipped uuid and id and a higher version, and nothing privileged the shipped version
doesn't have. A file in the tools' mods folder is the shipped one when it has the shipped uuid and id and the shipped
version; with a higher version it is an update copied in by hand (the same rules); anything else there is refused. With
no record (an older tools folder, the suites' own folders) every file there is the tools' own, as before."""
import json
import os

from . import aotcache, charseats, cotmkit, hodmod, musiczones, playerhost, stagetime

RECORD = "shipped.json"
FORMAT = 1

# Dana's five CVHDmods ports, which the tools shipped from 0.5.0 to 0.6.1 and no longer ship (the user, 2026-12-02: Dana
# maintains them at github.com/DanaCrysalis/CVHDmods; our fixes go to her as pull requests). A player adds Dana's own
# release file in the Mod Loader. A file with one of these ids and its uuid (an added one, or one an older tools version
# left in the tools' mods folder) keeps the rules of the tools' own mods it had, capped by the powers of the last
# version the tools shipped (below, as shipped.json had them): never more, so no compiled mod code and no code write
# that version didn't make (former_problem). Its identity (id, uuid, item numbers, save data) is unchanged. A version of
# Dana's that needs another power needs a change here (a pull request to these tools).
FORMER = {
    "cotm-enemies": {"uuid": "df6aba9f-4ba9-5eed-968b-bc070f0fe895", "version": 4, "privileged": [
        "enemy-kit", "kit-recipe:cotm-bomber-art", "kit-recipe:cotm-cerberus-art", "kit-recipe:cotm-voice-banks",
        "kit-recipe:cotm-worm-art"]},
    "familiars": {"uuid": "8c2f6b14-9eed-5c18-b1d1-76cce0d910d0", "version": 8, "privileged": []},
    "glyphs": {"uuid": "9e10c84c-f890-58aa-b863-e1243c9c6b46", "version": 9, "privileged": [
        "code-write:3804a66bb41671c0", "code-write:59d1418d1654c1b5", "code-write:a30cb3e5402cfabb",
        "code-write:ae7897d2a197d52a", "code-write:e62a867c9557bf42", "needs:code-patch"]},
    "nathan": {"uuid": "bdfa65ec-5776-56e0-aff3-5faf57048e5b", "version": 9, "privileged": []},
    "shield-rod": {"uuid": "f1e44835-7d51-5ac2-8150-fc467dbe4b53", "version": 7, "privileged": []},
}
DANA_AUTHOR = "Dana (danacrysalis)"

# Built-in game mods folded into another (the user, 2026-12-06): Custom time limit and Music zones are part of Enhanced
# Level Editor Features. A copy of one (left in the tools' folder by an older tools version, or added by a player) is
# left out quietly, and adding one says where it went; chapters and lists that name them mean that mod
# (levelrefs.FOLDED_IDS / FOLDED_UUIDS).
FOLDED = {stagetime.LEGACY_ID: {"uuid": stagetime.LEGACY_UUID, "into": stagetime.MOD_ID},
          musiczones.LEGACY_ID: {"uuid": musiczones.LEGACY_UUID, "into": musiczones.MOD_ID}}
FOLDED_INTO = "Enhanced Level Editor Features"


def is_folded(mod_id, uuid):
    """A built-in game mod folded into another (FOLDED), by its id and uuid."""
    e = FOLDED.get(mod_id)
    return bool(e) and e["uuid"] == uuid


def is_former(mod_id, uuid):
    """One of Dana's mods the tools no longer ship, by its id and uuid (FORMER)."""
    e = FORMER.get(mod_id)
    return bool(e) and e["uuid"] == uuid


def added_copies(added_dir=None):
    """The copies of Dana's mods (FORMER) players added in the Mod Loader, by their manifests' id and uuid -> [paths]
    (the editor's readers count them as the tools' own, as the Mod Loader does)."""
    from . import ziputil
    if added_dir is None:
        from . import library
        added_dir = os.path.join(library.ROOT, "tools", "modloader", "loader_data", "hodmods")
    out = []
    for mid in sorted(FORMER):
        path = os.path.join(added_dir, mid + ".hodmod")
        try:
            with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:
                m = json.loads(f.read(4 << 20).decode("utf-8"))
        except Exception:  # noqa: BLE001  (not there, or damaged: none)
            continue
        if not (isinstance(m, dict) and m.get("id") == mid and is_former(mid, m.get("uuid"))):
            continue
        try:   # (as the Mod Loader: a copy with more powers than FORMER is an ordinary added mod, not the tools' own)
            if former_problem(hodmod.Patch(path).m) is None:
                out.append(path)
        except Exception:  # noqa: BLE001  (a file the Mod Loader can't read either)
            continue
    return out


def former_problem(m, title=""):
    """Why a parsed manifest with a FORMER id doesn't get the tools' own mods' rules, or None (FORMER: its uuid, and
    nothing privileged the last shipped version didn't have)."""
    e = FORMER[m["id"]]
    title = title or m.get("title") or m["id"]
    if m["uuid"] != e["uuid"]:
        return ("%s has the id of one of Dana's mods (%s) and another uuid: it is a different mod, and two mods can't "
                "share an id" % (title, m["id"]))
    extra = sorted(set(privileged(m)) - set(e["privileged"]))
    if extra:
        return ("%s does what the version these tools last shipped (version %d) didn't, which only the tools' own mods "
                "may do (%s): these tools can't use it (never compiled mod code or code changes that version didn't "
                "make; a new power needs an update of the tools)" % (title, e["version"], ", ".join(extra)))
    return None
CODE = {"code-patch", "stage-time", "survival-arena"} | (set(hodmod.FEATURES) - {"behaviour"})   # (the loader functions
# only the tools' own mods may use: hodmods.Mods.CODE)
NATIVE_MAKES = ("nathan-module", "cotm-enemy-modules")   # (package / kit kinds that build compiled mod code)


def privileged(m):
    """What a parsed manifest (hodmod.Patch.m) does that only the mods that come with the tools may do -> sorted list
    of strings (the module doc). Every `not builtin` rule of hodmods.Mods.scan / char_seats and cotmkit.spec_of has an
    entry here, so an update can't use one its shipped version doesn't."""
    out = {"needs:" + n for n in set(m.get("needs") or []) & CODE}
    if m.get("character"):
        out.add("character")
    if cotmkit.added_shots_problem(m):
        out.add("shots")
    kit = m.get("enemy_kit")
    if kit:   # (any kit: the tools' own mods' kits skip the added-kit checks, cotmkit.spec_of / kit_claim_problem: the
        out.add("enemy-kit")   # CotM modules' names and reserved slots, the official templates)
        out |= {"kit-recipe:" + r["kind"] for r in kit.get("recipes") or [] if r.get("kind") != "module-clone"}
    elif m.get("id") == cotmkit.MOD_ID:   # (cotmkit.spec_of: the built-in CotM kit from its constants, native)
        out.add("kit:constants")
    for sp in m.get("packages") or []:
        pm = sp.get(playerhost.KEY)
        if pm is not None:
            out.add("player-module:%s" % (pm.get("code") or "") if isinstance(pm, dict) else "player-module")
        for rel, r in (sp.get("make") or {}).items():
            if r.get("kind") in NATIVE_MAKES or rel.lower().endswith(aotcache.NATIVE_EXTS) and \
                    r.get("kind") != "module-clone":   # (module-clone shots: any mod's, cotmkit.added_shots_problem)
                out.add("native-make:" + str(r.get("kind")))
    for g in m.get("groups") or []:   # (each code write by what it does: an update with code-patch makes only the
        for w in g.get("writes") or []:   # shipped version's own writes, never others: review 2026-12-02)
            out.add("code-write:" + _write_digest(w))
    hosted = {h["uuid"] for h in hodmod.host_characters(m)}
    for c in m.get("characters") or []:
        if c.get("pin") is not None:
            out.add("pin:%s:%s" % (c["uuid"], c["pin"]))
        if c["uuid"] in charseats.BUILTIN:
            out.add("builtin-character:" + c["uuid"])
        if c["uuid"] not in hosted:
            out.add("bare-character:" + c["uuid"])
    return sorted(out)


def _plain(v):
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _write_digest(w):
    """A parsed code write (a group's write: its target, expect and values, without its id and text) -> 16 hex digits."""
    import hashlib
    key = {k: _plain(w.get(k)) for k in ("target", "expect", "values")}
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def entry(m):
    """A parsed manifest's record entry."""
    return {"uuid": m["uuid"], "version": m["version"], "privileged": privileged(m)}


def load(folder):
    """The record in a tools mods folder -> {mod id: entry}, or None when there is none (every file there is the tools'
    own: the module doc). A record that can't be read counts as none (it is the tools' own file, as the code is)."""
    try:
        with open(os.path.join(folder, RECORD), encoding="utf-8") as f:
            r = json.load(f)
    except (OSError, ValueError):
        return None
    mods = r.get("mods") if isinstance(r, dict) else None
    if not isinstance(mods, dict):
        return None
    return {k: v for k, v in mods.items() if isinstance(k, str) and isinstance(v, dict) and isinstance(v.get("uuid"), str)
            and isinstance(v.get("version"), int) and isinstance(v.get("privileged"), list)}


def note(folder, m):
    """Record a built mod as shipped (make_hodmods.py, after writing its file)."""
    path = os.path.join(folder, RECORD)
    try:
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
        if not isinstance(r, dict) or not isinstance(r.get("mods"), dict):
            raise ValueError
    except (OSError, ValueError):
        r = {"format": FORMAT, "mods": {}}
    r["mods"][m["id"]] = entry(m)
    r["mods"] = dict(sorted(r["mods"].items()))
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(r, f, indent=1)
        f.write("\n")
    os.replace(path + ".tmp", path)


def update_problem(m, shipped, title="", higher=True):
    """Why a parsed manifest is not an update of the shipped mod with its id (shipped: that mod's record entry), or None.
    higher: its version must be higher than the shipped one (else: equal or higher, a file in the tools' own folder)."""
    title = title or m.get("title") or m["id"]
    if m["uuid"] != shipped["uuid"]:
        return ("%s has the id of a mod that comes with the tools (%s) and another uuid: it is a different mod, and two "
                "mods can't share an id" % (title, m["id"]))
    if m["version"] < shipped["version"] or (higher and m["version"] == shipped["version"]):
        return ("%s comes with the tools already (version %d; this one is version %d): an update of a mod that comes "
                "with the tools must have a higher version" % (title, shipped["version"], m["version"]))
    extra = sorted(set(privileged(m)) - set(shipped["privileged"]))
    if extra:
        return ("%s is an update of a mod that comes with the tools, but it does what the version these tools ship "
                "doesn't, which only the tools' own mods may do (%s): an update keeps the shipped version's powers, never "
                "more (no compiled mod code comes through an update)" % (title, ", ".join(extra)))
    return None
