"""The HoD Mods tab's editing side (hodlib/modview.py is the read-only viewer it builds on).

Opening a mod in the tab makes a DRAFT: a copy of its files held in memory. Every edit changes the draft only; the mod
it came from (built in, added in the Mod Loader, or a file on this PC) is never touched. "Save as" checks the draft with
the Mod Loader's own reader (hodmod.Patch) and writes a new .hodmod, never into the tools' mods folder or the Mod Loader's
added-mods folder (the Mod Loader installs a mod from a file: Game mods -> Add), and keeps a backup of a file it replaces.

GET  /api/modview/templates                  the starters for a new mod
GET  /api/modview/draft?id=                  {dirty, origin, saved, default_dir}
POST /api/modview/edit/open     {src}                 -> {src: "d:<id>", ...}   a draft of that mod
POST /api/modview/edit/new      {template}            -> {src: "d:<id>"}        a draft of a starter
POST /api/modview/edit/put      {id, name, text | data}   add or replace a file (text: UTF-8; data: base64)
POST /api/modview/edit/delete   {id, name}            a file, or a folder with everything in it
POST /api/modview/edit/rename   {id, from, to}        a file or a folder
POST /api/modview/edit/meta     {id, title, mod_id, version, author, summary}   hodmod.json's header fields
POST /api/modview/edit/check    {id}                  -> {ok, error, warnings}
POST /api/modview/edit/save     {id, path}            -> {path, backup, bytes}  (path: a .hodmod file, or just a name)
POST /api/modview/edit/discard  {id}
"""
import base64
import datetime
import io
import json
import os
import re
import threading
import zipfile
import zlib

from hodlib import hodmod, identity, modview

ROOT = os.path.dirname(modview.TOOLS)
DEFAULT_DIR = os.path.join(ROOT, "work", "my_hodmods")
MAX_DRAFTS = 16
MAX_UNPACKED = 128 << 20
MAX_NAME = 200
NAME_OK = re.compile(r"^[\w .()+@,=\[\]-]+\Z")

_DRAFTS = {}                     # id -> Draft, oldest first
_LOCK = threading.RLock()


class EditError(modview.ViewError):
    pass


class Draft:
    def __init__(self, files, origin, path=""):
        self.files = files           # name -> bytes
        self.origin = origin         # the source it was copied from ("new" for a starter)
        self.path = path             # the file on this PC it came from ("p:" sources), or ""
        self.saved = ""              # where "Save as" last wrote it
        self.dirty = False
        self._zip = None
        self.mod_uuid, self.mod_id, self.item_uuids = _identity_of(files)   # (the mod it was copied from: Save as)

    def touch(self):
        self.dirty = True
        self._zip = None

    def total(self):
        return sum(len(v) for v in self.files.values())

    def zip_bytes(self):
        if self._zip is None:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                for name in sorted(self.files, key=lambda n: (n != "hodmod.json", n)):
                    z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), self.files[name], zipfile.ZIP_DEFLATED)
            self._zip = buf.getvalue()
        return self._zip


def _identity_of(files):
    """(mod uuid, mod id, [stored item uuids]) of a mod's files ("", "", [] for what can't be read)."""
    try:
        m = json.loads(files["hodmod.json"].decode("utf-8-sig"))
    except (KeyError, ValueError, UnicodeDecodeError):
        return "", "", []
    if not isinstance(m, dict):
        return "", "", []
    items = m.get("item_slots") if isinstance(m.get("item_slots"), list) else []
    return (str(m.get("uuid") or ""), str(m.get("id") or ""),
            [str(it["uuid"]) for it in items if isinstance(it, dict) and isinstance(it.get("uuid"), str) and it["uuid"]])


def _fork_items(d):
    """A copy of another mod (its id or uuid changed from the mod the draft was opened from) gets its own item UUIDs:
    two mods with one item UUID can't both be on (itemslots.assign). Each item UUID still the original's is replaced
    with a new one in every text file of the draft (hodmod.json, scripts, data files). A copy whose id changed but
    whose uuid didn't gets a new mod uuid too (the Mod Loader refuses one uuid under two ids). Same id and uuid: a new
    version of the same mod, which keeps its items' UUIDs (a save's items keep their numbers)."""
    if not d.mod_uuid or d.origin == "new":   # (a starter: its uuids were minted for it)
        return False
    m = _manifest_of(d)
    if not isinstance(m, dict) or (str(m.get("uuid") or "") == d.mod_uuid and str(m.get("id") or "") == d.mod_id):
        return False
    new = {}
    if str(m.get("uuid") or "") == d.mod_uuid:
        new[d.mod_uuid] = identity.mint()
    items = m.get("item_slots") if isinstance(m.get("item_slots"), list) else []
    for it in items:
        if isinstance(it, dict) and it.get("uuid") in d.item_uuids:
            new.setdefault(it["uuid"], identity.mint())
    if not new:
        return False
    for name, data in list(d.files.items()):
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        changed = text
        for old, fresh in new.items():
            changed = re.sub(re.escape(old), fresh, changed, flags=re.I)
        if changed != text:
            d.files[name] = changed.encode("utf-8")
    d.touch()
    return True


def _draft(did):
    with _LOCK:
        d = _DRAFTS.get(str(did))
    if not d:
        raise EditError("that draft is gone: open the mod again")
    return d


def draft_zip_bytes(did):
    return _draft(did).zip_bytes()


def _register(d):
    did = os.urandom(6).hex()
    with _LOCK:
        _DRAFTS[did] = d
        while len(_DRAFTS) > MAX_DRAFTS:
            _DRAFTS.pop(next(iter(_DRAFTS)))
    return did


def open_draft(src):
    z = modview._open(src)
    files, total = {}, 0
    for i in z.infolist():
        if i.filename.endswith("/"):
            continue
        total += i.file_size
        if total > MAX_UNPACKED:
            raise EditError("that mod is too large to edit here")
        files[i.filename] = modview._read(z, i.filename, i.file_size)[0]
    path = ""
    if src.startswith("p:"):
        path = modview._path_of(src)
    d = Draft(files, src, path)
    return {"src": "d:" + _register(d), "files": len(files), "origin": src}


# ------------------------------------------------------------------ starters

LUA_MAIN = """-- {title}: a behaviour script (the HoD proxy's behaviour engine runs it next to the game).
-- Docs: docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md and docs/HODMOD_REFERENCE_FOR_AI.md (10.3).
-- Settings from files/behaviour/settings.json:
local SETTINGS = hod.data("settings")

-- The global tick runs every frame with no player (p == nil); the per-player ones carry the player.
local seconds = 0
hod.on("tick", function(p, dt)
  if p == nil then
    seconds = seconds + dt
  end
end)
"""

TEMPLATES = {
    "lua": {"title": "Lua behaviour script", "summary": "A behaviour mod with one Lua script and a settings file: the smallest "
            "mod the Mod Loader can install that does something in the game."},
    "bare": {"title": "Bare mod (an empty script)",
             "summary": "The same mod with an empty script: add your own files and edit hodmod.json by hand. (A mod must "
                        "do something the Mod Loader knows, so even this one has a script entry.)"},
}


def _manifest(template):
    m = {"format": "hodmod", "format_version": 1, "id": "my-mod", "version": 1, "title": "My mod",
         "summary": "What this mod does, in a sentence or two.", "author": "", "online": "same-set",
         "needs": ["behaviour"], "uuid": identity.mint(),
         "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                       "data": {"settings": "files/behaviour/settings.json"}}}
    return m


def new_draft(template):
    if template not in TEMPLATES:
        raise EditError("unknown starter")
    m = _manifest(template)
    files = {"hodmod.json": (json.dumps(m, indent=1) + "\n").encode("utf-8"),
             "files/behaviour/main.lua": (LUA_MAIN.format(title=m["title"]) if template == "lua" else
                                          "-- Your script. hod.on(\"tick\", function(p, dt) end)\n").encode("utf-8"),
             "files/behaviour/settings.json": b"{}\n"}
    d = Draft(files, "new")
    d.dirty = True
    return {"src": "d:" + _register(d), "files": len(files), "origin": "new"}


# ------------------------------------------------------------------ editing

def _clean(name, what="name"):
    name = str(name or "")
    if (not name or len(name) > MAX_NAME or name.startswith("/") or name.endswith("/") or "\\" in name or ":" in name
            or any(p in ("", ".", "..") for p in name.split("/")) or not all(NAME_OK.match(p) for p in name.split("/"))):
        raise EditError("%s: use letters, digits, spaces and . _ - ( ) in folders and file names, with / between them" % what)
    return name


def _clash(d, name):
    """A new file name may not sit inside a file or have a file's name as its folder."""
    parts = name.split("/")
    for i in range(1, len(parts)):
        if "/".join(parts[:i]) in d.files:
            raise EditError("%s is a file, not a folder" % "/".join(parts[:i]))
    if any(n.startswith(name + "/") for n in d.files):
        raise EditError("%s is a folder" % name)


def put(did, name, data):
    d = _draft(did)
    name = _clean(name)
    if len(data) > MAX_UNPACKED or d.total() - len(d.files.get(name, b"")) + len(data) > MAX_UNPACKED:
        raise EditError("the mod would be too large")
    if name == "hodmod.json":
        try:
            m = json.loads(data.decode("utf-8-sig"))
            if not isinstance(m, dict):
                raise ValueError
        except (ValueError, UnicodeDecodeError):
            raise EditError("hodmod.json must stay a JSON object (the text has a mistake)")
    _clash(d, name)
    with _LOCK:
        d.files[name] = bytes(data)
        d.touch()
    return {"name": name, "size": len(data)}


def delete(did, name):
    d = _draft(did)
    name = str(name or "")
    with _LOCK:
        hit = [n for n in d.files if n == name or n.startswith(name.rstrip("/") + "/")]
        if not hit:
            raise EditError("no such file or folder")
        if "hodmod.json" in hit:
            raise EditError("hodmod.json is the mod itself and can't be removed")
        for n in hit:
            del d.files[n]
        d.touch()
    return {"removed": len(hit)}


def rename(did, old, new):
    d = _draft(did)
    old, new = str(old or "").rstrip("/"), _clean(new, "new name")
    with _LOCK:
        hit = [n for n in d.files if n == old or n.startswith(old + "/")]
        if not hit:
            raise EditError("no such file or folder")
        if "hodmod.json" in hit or new == "hodmod.json":
            raise EditError("hodmod.json can't be renamed")
        if new == old or new.startswith(old + "/"):
            raise EditError("pick another name")
        moved = {n: new + n[len(old):] for n in hit}
        rest = {n: v for n, v in d.files.items() if n not in moved}
        for t in moved.values():
            if t in rest or any(r.startswith(t + "/") for r in rest):
                raise EditError("%s is there already" % t)
            parts = t.split("/")
            if any("/".join(parts[:i]) in rest for i in range(1, len(parts))):
                raise EditError("a file is in the way of %s" % t)
        d.files = {**rest, **{t: d.files[n] for n, t in moved.items()}}
        d.touch()
    return {"moved": len(hit), "to": new}


def _manifest_of(d):
    try:
        return json.loads(d.files["hodmod.json"].decode("utf-8-sig"))
    except (KeyError, ValueError, UnicodeDecodeError):
        raise EditError("hodmod.json is missing or has a mistake: fix its text first")


def set_meta(did, req):
    d = _draft(did)
    m = _manifest_of(d)
    if not isinstance(m, dict):
        raise EditError("hodmod.json is not a JSON object")
    for key, field in (("title", "title"), ("mod_id", "id"), ("author", "author"), ("summary", "summary")):
        if key in req:
            m[field] = str(req[key])[:2000]
    if "version" in req:
        try:
            m["version"] = int(req["version"])
        except (TypeError, ValueError):
            raise EditError("version is a whole number")
    with _LOCK:
        d.files["hodmod.json"] = (json.dumps(m, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
        d.touch()
    return {"ok": True}


def check(did):
    """The Mod Loader's own reader on the draft: {ok, error, warnings}."""
    d = _draft(did)
    warnings = []
    try:
        m = _manifest_of(d)
        p = hodmod.Patch(d.zip_bytes())
    except (hodmod.PatchError, EditError) as e:
        return {"ok": False, "error": str(e), "warnings": warnings}
    except (ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:   # (a reader that chokes on a made-up mod)
        return {"ok": False, "error": "can't be read: %s" % e, "warnings": warnings}
    if not m.get("uuid"):
        warnings.append("No uuid: the Mod Loader will give this mod one when it is added (an older mod style).")
    if not str(m.get("author") or "").strip():
        warnings.append("No author is set.")
    for n, v in d.files.items():
        if n.lower().endswith(".lua") and len(v) > (1 << 20):
            warnings.append("%s is over the 1 MB script limit." % n)
    return {"ok": True, "error": "", "warnings": warnings, "id": p.id}


def _inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:
        return False


def target_path(path, mod_id):
    """The file Save as writes: a bare name goes in the default folder; a folder gets <id>.hodmod."""
    path = str(path or "").strip().strip('"')
    if not path:
        path = mod_id + hodmod.EXT
    if os.path.isdir(path):
        path = os.path.join(path, mod_id + hodmod.EXT)
    if not os.path.dirname(path):
        path = os.path.join(DEFAULT_DIR, path)
    if not path.lower().endswith(hodmod.EXT):
        path += hodmod.EXT
    path = os.path.abspath(path)
    return path


def save(did, path):
    d = _draft(did)
    with _LOCK:
        try:
            _fork_items(d)
        except EditError:   # (a hodmod.json that can't be read: check says so)
            pass
    res = check(did)
    if not res["ok"]:
        raise EditError("Not saved: the Mod Loader would refuse this mod. %s" % res["error"])
    path = target_path(path, res["id"])
    if "\0" in path:   # (refused before any folder is made: a bad name must leave nothing behind)
        raise EditError("Not saved: the file name holds a character Windows can't use")
    for folder, why in ((modview.MODS_DIR, "the mods that come with the tools"),
                        (modview.USER_DIR, "the mods added in the Mod Loader"),
                        (os.path.dirname(modview.USER_DIR), "the Mod Loader's data")):
        if _inside(path, folder):
            raise EditError("Not saved: that folder holds %s and is never written here. Save it somewhere else (then add it "
                            "in the Mod Loader: Game mods, Add…)." % why)
    folder = os.path.dirname(path)
    if os.path.exists(folder) and not os.path.isdir(folder):
        raise EditError("%s is not a folder" % folder)
    data = d.zip_bytes()
    if len(data) > hodmod.MAX_ZIP:
        raise EditError("the mod is over the %d MB a .hodmod may be" % (hodmod.MAX_ZIP >> 20))
    backup = ""
    try:
        os.makedirs(folder, exist_ok=True)
        if os.path.isdir(path):
            raise EditError("%s is a folder" % path)
        if os.path.isfile(path):   # (a file of the player's own: kept as a backup beside it)
            backup = path + ".bak-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            with open(path, "rb") as src, open(backup, "wb") as dst:
                dst.write(src.read())
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError as e:
        raise EditError("Not saved: %s" % e)
    with _LOCK:
        d.saved, d.dirty = path, False
    return {"path": path, "backup": backup, "bytes": len(data), "warnings": res["warnings"]}


def discard(did):
    with _LOCK:
        _DRAFTS.pop(str(did), None)
    return {"ok": True}


def status(did):
    d = _draft(did)
    return {"dirty": d.dirty, "origin": d.origin, "saved": d.saved, "default_dir": DEFAULT_DIR, "path": d.path}


# ------------------------------------------------------------------ HTTP

def handle_get(h, url, q):
    if url.path == "/api/modview/templates":
        modview._json(h, {"templates": [{"id": k, **v} for k, v in TEMPLATES.items()], "default_dir": DEFAULT_DIR})
        return True
    if url.path == "/api/modview/draft":
        try:
            modview._json(h, status((q.get("id") or [""])[0]))
        except modview.ViewError as e:
            modview._json(h, {"error": str(e)}, 404)
        return True
    return False


def handle_post(h, url, body):
    p = url.path
    if not p.startswith("/api/modview/edit/"):
        return False
    try:
        req = json.loads(body or b"{}")
        if not isinstance(req, dict):
            raise ValueError
        op, did = p[len("/api/modview/edit/"):], req.get("id")
        if op == "open":
            out = open_draft(str(req.get("src") or ""))
        elif op == "new":
            out = new_draft(str(req.get("template") or ""))
        elif op == "put":
            if "data" in req:
                data = base64.b64decode(str(req["data"]), validate=False)
            else:
                data = str(req.get("text", "")).encode("utf-8")
            out = put(did, req.get("name"), data)
        elif op == "delete":
            out = delete(did, req.get("name"))
        elif op == "rename":
            out = rename(did, req.get("from"), req.get("to"))
        elif op == "meta":
            out = set_meta(did, req)
        elif op == "check":
            out = check(did)
        elif op == "save":
            out = save(did, req.get("path"))
        elif op == "discard":
            out = discard(did)
        else:
            h.send_error(404)
            return True
        modview._json(h, out)
    except modview.ViewError as e:
        modview._json(h, {"error": str(e)}, 400)
    except (ValueError, TypeError):
        modview._json(h, {"error": "bad request"}, 400)
    except (OSError, zipfile.BadZipFile, zlib.error, KeyError) as e:   # (a file that vanished or a damaged zip)
        modview._json(h, {"error": "can't do that: %s" % e}, 400)
    return True
