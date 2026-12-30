"""What the PC Mod Loader has beside the lists of mods, chapters and music, in OpenHoD's Android app (phone.py's commands below;
T-loader-android-pc-extras). The work and the files are the PC's own: profiles.py, conflicts.py, modupdates.py, the character order and
hodlib/chaptermusic.py, all through modloader.py. ARGUMENT is JSON, each answer has "text" and what the page shows.

  profiles     {"do": "list"} or save {name, replace}, switch, rename {name, new}, duplicate, delete {name}, import {path}, export
               {name, path} -> {"profiles", "current"}
  overlaps     -> {"pairs", "refused", "notes"}: which mods that are on, and which music packs, change the same things
  char_order   {} or {"order": [uuid]} -> {"order", "characters"}
  chapter_music  {} or {"chapter", "stage" | "boss" | "extra": cue} -> {"chapters", "tracks", "problem"}
  updates      -> {"versions": [{"id", "title", "version", "published", "backups", "shipped"}], "ask": [{"url", "headers"}], "hosts", "most"}
  updates_read {"answers": FILE} -> {"results": {id: modupdates.check_one's}}
  update_get   {"id", "answers"} -> {"get": {"url", "headers"}, "size", "most", "hosts"}: the file to download
  update_put   {"id", "answers"}: the downloaded file goes in, in place of the version that is there
  update_back  {"id"}: the version before the last update

The app's Python has no encrypted connections. So the page fetches (ModFetch.java), only when the player presses the button, and modupdates.py
asks for it and judges it as on a PC: _Written stands for its opener. ANSWERS holds {url: {"status", "headers", "body" or "file"} or
{"error"} or {"elsewhere": address}}."""
import contextlib
import email.message
import io
import json
import os
import shutil
import urllib.error

from hodlib import hodmod
from modloader import conflicts, modupdates

COMMANDS = ("profiles", "overlaps", "char_order", "chapter_music", "updates", "updates_read", "update_get", "update_put", "update_back")
CHANGES = ("update_put", "update_back")   # (the mods are prepared again before the next start; a profile's switch says it itself)
SPARE = 50 << 20   # (left free beside a download)


class ExtrasError(ValueError):
    """Said to the player as it is."""


class _Noted:
    """An opener that asks nobody and notes what would be asked."""

    def __init__(self):
        self.asked = []

    def open(self, request, timeout=None):
        self.asked.append({"url": request.full_url, "headers": dict(request.header_items())})
        raise urllib.error.HTTPError(request.full_url, 404, "", email.message.Message(), None)   # (any other error would end the list)


class _Written:
    """An opener whose answers the page has fetched."""

    def __init__(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                self.answers = json.load(f)
        except (OSError, ValueError):
            self.answers = None
        if not isinstance(self.answers, dict):
            raise ExtrasError("GitHub's answers are not here any more: look for newer versions again")

    def open(self, request, timeout=None):
        a = self.answers.get(request.full_url)
        if not isinstance(a, dict):
            raise urllib.error.URLError("not asked")
        if a.get("elsewhere"):   # (the rule and its words are modupdates.py's)
            modupdates._Redirects().redirect_request(request, None, 302, "", email.message.Message(), str(a["elsewhere"]))
            raise modupdates.UpdateError("GitHub sent the download on too often: not followed")
        if a.get("error"):
            raise urllib.error.URLError(str(a["error"]))
        head = email.message.Message()
        for k, v in (a.get("headers") or {}).items():
            head[str(k)] = str(v)
        if a.get("status") != 200:
            raise urllib.error.HTTPError(request.full_url, int(a.get("status") or 0), "", head, None)
        return open(a["file"], "rb") if a.get("file") else io.BytesIO(str(a.get("body") or "").encode("utf-8"))


@contextlib.contextmanager
def _opener(one):
    """modupdates.py asks this one instead of the network."""
    was, modupdates._opener = modupdates._opener, lambda: one
    try:
        yield one
    finally:
        modupdates._opener = was


@contextlib.contextmanager
def _as_here(ml, cant):
    """modloader.py's functions while they run on a device: a mod no phone can run, or whose game is still to be chosen, counts as one that can't be on, and the mods' own
    packages are the next prepare's work."""
    was, listed = ml._IN_SYNC[0], ml._listed

    def ours(cfg):
        return [dict(m, status="incompatible", reason=why) if why else m for m in listed(cfg) for why in [cant(m)]]
    ml._IN_SYNC[0], ml._listed = True, ours
    try:
        yield
    finally:
        ml._IN_SYNC[0], ml._listed = was, listed


def _req(argument):
    req = json.loads(argument or "{}")
    if not isinstance(req, dict):
        raise ExtrasError("not a request")
    return req


def _sentences(notes):
    return [n[:1].upper() + n[1:] + ("" if n.endswith(".") else ".") for n in map(str, notes) if n]


# ---------------------------------------------------------------- profiles
def _profiles(ml, cfg, req, changed, lacking):
    do, name, text = req.get("do") or "list", str(req.get("name") or ""), ""
    if do == "switch":
        changed()
        r = ml.profiles_api("switch", req)
        on = sum(m["state"] == "here" for m in r["mods"])
        text = "\n".join(["Now on: %s, %d mod%s." % (r["name"], on, "" if on == 1 else "s")] + _sentences(r["notes"]) +
                         ["%s needs %s, which is off now: the game can't start before you turn it on, or take the chapter out." % (t, " and ".join(off))
                          for t, off in lacking()])
    elif do == "import":
        r = ml.profiles_api("import", req)
        here = [m["title"] for m in r["mods"] if m["state"] == "missing"]
        text = "The profile %s was added. Switch to it to use it.%s" % (r["name"], " Not on this device: %s." % ", ".join(here) if here else "")
    elif do == "export":
        ml.profiles_api("export", req)
        text = "The profile %s was saved as a file." % name
    elif do != "list":
        ml.profiles_api(do, req)
        text = {"save": "Saved: the mods that are on now, with their order and options.", "rename": "Renamed.", "duplicate": "Copied.",
                "delete": "The profile %s was deleted. The mods stay as they are." % name}.get(do, "")
    now = ml.profiles_api("list", {})
    return {"text": text, "profiles": now["profiles"], "current": now["current"]}


# ---------------------------------------------------------------- the rest
def _overlaps(ml, cfg):
    mods, stack = ml.HODMODS.scan(cfg)
    o = conflicts.overlaps([m for m in mods if not m.get("built_in")], stack, ml.music_state(cfg, ml.packages(cfg)))
    return dict(o, text="")


def _char_order(ml, req):
    order = req.get("order")
    v = ml.char_order_view(order if isinstance(order, list) else None)
    text = "" if not isinstance(order, list) else "The game's own order again, from the next start." if not v["order"] else "Saved. It counts from the next start."
    return {"text": text, "order": v["order"], "characters": v["characters"]}


def _chapter_music(ml, cfg, req):
    text = ""
    if req.get("chapter") is not None:
        r = ml.chapter_music_set(dict(req, chapter=int(req["chapter"])))
        text = " ".join(["Chapter %d: saved. It counts from the next start%s." % (
            r["chapter"], ", before the game's own music menu" if any(r["picks"].values()) else "")] + _sentences(r["warnings"]))
    s = ml.chapter_music_state(cfg)
    return {"text": text, "chapters": s["chapters"], "tracks": s["tracks"], "problem": s["problem"]}


# ---------------------------------------------------------------- newer versions of mods
def _hosts():
    return list(modupdates.DOWNLOAD_HOSTS)


def _updates(ml, cfg):
    mods = [m for m in ml._listed(cfg) if not m.get("broken")]
    with _opener(_Noted()) as noted:
        found = modupdates.check(mods)
    rows = [dict({"id": m["id"], "title": m["title"], "version": m.get("version"), "published": m["id"] in found}, **ml._rollback_info(m)) for m in mods]
    return {"text": "", "versions": [r for r in rows if r["published"] or r["backups"] or r["shipped"]],
            "ask": noted.asked, "hosts": _hosts(), "most": modupdates.MAX_ANSWER}


def _read(ml, req):
    with _opener(_Written(str(req["answers"]))):
        r = ml.updates_check()
    new = sum(x["state"] == "update" for x in r["results"].values())
    bad = sum(x["state"] in ("error", "unknown") for x in r["results"].values())
    text = "%d newer version%s." % (new, "" if new == 1 else "s") if new else "" if bad else "Everything is up to date."
    return {"text": text, "results": r["results"]}


def _get(ml, req):
    """The file to download for a mod. Its address is asked of modupdates.py, which refuses one that is no release file."""
    _cfg, m = ml._published_mod(str(req["id"]))
    with _opener(_Written(str(req["answers"]))):
        r = modupdates.check_one(m)
    asset = r.get("asset") or {}
    if r["state"] != "update" or not asset.get("api"):
        raise modupdates.UpdateError("%s: %s" % (m["title"], r["message"]))
    with _opener(_Noted()) as noted:
        try:
            modupdates.download(asset["api"], hodmod.MAX_ZIP)
        except modupdates.UpdateError:
            if not noted.asked:
                raise
    size = asset.get("size")
    size = size if isinstance(size, int) and not isinstance(size, bool) and size > 0 else 0
    if size > hodmod.MAX_ZIP:
        raise ExtrasError("the release file is too large for a game mod")
    short = size + SPARE - shutil.disk_usage(ml.DATA).free
    if short > 0:
        raise ExtrasError("there is not enough space: %d MB more are needed on this device" % ((short >> 20) + 1))
    return {"text": "", "get": noted.asked[0], "size": size, "most": hodmod.MAX_ZIP, "hosts": _hosts()}


def _put(ml, req, never, cant):
    """The update, checked and put in place as on a PC. One that no phone can run goes out again: the version that ran stays."""
    mod_id = str(req["id"])
    _cfg, before = ml._published_mod(mod_id)
    with _opener(_Written(str(req["answers"]))):
        r = ml.update_install(mod_id)
    _cfg, now = ml._published_mod(mod_id)
    why = never(now)
    if why and not never(before):
        if before.get("builtin") and not before.get("update"):   # (the app's own version ran: no older backup takes its place)
            ml.HODMODS.remove_update(_cfg, mod_id)
        else:
            ml.update_rollback(mod_id)
        raise ExtrasError("version %d of %s can't be used here: %s. Version %s stays" % (r["version"], now["title"], why, before.get("version")))
    why = cant(now)   # (its game's copy is still to be chosen: said, and the page Mods has the button)
    return {"text": "%s is version %d now. %s" % (now["title"], r["version"], why[:1].upper() + why[1:] + "." if why else "It counts from the next start.")}


def _back(ml, req, never):
    mod_id = str(req["id"])
    r = ml.update_rollback(mod_id)
    _cfg, now = ml._published_mod(mod_id)
    why = never(now)
    return {"text": "\n".join(["%s is version %s again." % (now["title"], now.get("version"))] + _sentences(r["notes"]) +
                              (["This version can't be used here: %s. Turn it off." % why] if why and now.get("enabled") else []))}


def run(ml, cfg, command, argument, never, cant, lacking, changed):
    """The answer as a dict; raises with words for the player. never(mod): why no phone can run it, or None. cant(mod): the same, or that a file of the player's is missing. lacking(): the chapters in
    the game that need a mod which is off now. changed(): the app prepares again before the next start."""
    req = _req(argument)
    with _as_here(ml, cant):
        if command in CHANGES:
            changed()
        if command == "profiles":
            return _profiles(ml, cfg, req, changed, lacking)
        if command == "overlaps":
            return _overlaps(ml, cfg)
        if command == "char_order":
            if isinstance(req.get("order"), list):
                changed()   # (the start writes the order for the game)
            return _char_order(ml, req)
        if command == "chapter_music":
            return _chapter_music(ml, cfg, req)   # (the game reads its file itself)
        if command == "updates":
            return _updates(ml, cfg)
        if command == "updates_read":
            return _read(ml, req)
        if command == "update_get":
            return _get(ml, req)
        return _put(ml, req, never, cant) if command == "update_put" else _back(ml, req, never)
