"""Update checks for game mods (.hodmod) that say where they are published: the manifest's "published" block,
{"github": "owner/repo", "asset": "file.hodmod" (optional)} (hodlib/hodmod.py parse_published).

Only when the player asks (the page's Check for updates; never in the background), the Mod Loader asks the GitHub API
for the repository's latest release, with no login, a short timeout, a generic User-Agent and nothing about the player:
  GET https://api.github.com/repos/<owner>/<repo>/releases/latest
The release's tag is the mod's version ("v3" or "3": the manifest's integer "version"); a higher one is "update
available". The release file is the asset of that name, or the release's only .hodmod.

Downloading and installing happen only when the player clicks Update: the file is fetched through the API's asset
address (Accept: application/octet-stream; GitHub answers with a redirect to its download host), must be the same mod
(its uuid and id) at a higher version, the copy in use is backed up (loader_data/hodmod_update_backups/<id>/), and the
Mod Loader then adds it with the same checks as Add (hodmods.Mods.add). Roll back puts the newest backup back.
"""
import datetime
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
USER_AGENT = "HoD-Mod-Loader-update-check"   # (generic: never the player's name or anything about this PC)
TIMEOUT = 8
MAX_ANSWER = 1 << 20
TAG_RE = re.compile(r"^[vV]?(\d{1,6})\Z")
DOWNLOAD_HOSTS = ("api.github.com", "github.com", "objects.githubusercontent.com",
                  "release-assets.githubusercontent.com")
BACKUPS = "hodmod_update_backups"
KEEP = 3   # (backups kept per mod)


class UpdateError(ValueError):
    pass


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to GitHub's own download hosts, over https."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urllib.parse.urlparse(newurl)
        if u.scheme != "https" or u.hostname not in DOWNLOAD_HOSTS:
            raise UpdateError("GitHub sent the download somewhere else (%s): not followed" % u.hostname)
        new = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new is not None and u.hostname != "api.github.com":
            new.remove_header("Authorization")
        return new


def _opener():
    return urllib.request.build_opener(_Redirects())


def _headers(accept="application/vnd.github+json"):
    return {"User-Agent": USER_AGENT, "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}


def _why(e, repo):
    """A network or HTTP error -> the player's words."""
    if isinstance(e, urllib.error.HTTPError):
        rem = e.headers.get("X-RateLimit-Remaining") if e.headers else None
        if e.code == 429 or (e.code == 403 and rem == "0"):
            reset = e.headers.get("X-RateLimit-Reset") if e.headers else None
            when = ""
            try:
                when = " (try again after %s)" % datetime.datetime.fromtimestamp(int(reset)).strftime("%H:%M")
            except (TypeError, ValueError, OverflowError, OSError):
                pass
            return "GitHub's limit for checks without a login is used up for now%s" % when
        if e.code == 404:
            return "%s has no release on GitHub (or it isn't a public repository)" % repo
        return "GitHub answered %d for %s" % (e.code, repo)
    if isinstance(e, UpdateError):
        return str(e)
    return "GitHub can't be reached (offline?): %s" % (getattr(e, "reason", None) or e)


def tag_version(tag):
    m = TAG_RE.match(str(tag or "").strip())
    return int(m.group(1)) if m else None


def pick_asset(assets, name=None):
    """The release's .hodmod: the one named, else the only one -> asset dict, or None."""
    mods = [a for a in assets or [] if isinstance(a, dict) and str(a.get("name", "")).lower().endswith(".hodmod")]
    if name:
        return next((a for a in mods if a.get("name") == name), None)
    return mods[0] if len(mods) == 1 else None


def latest(repo, opener=None, timeout=TIMEOUT):
    """The repository's latest release -> {"tag", "version", "url" (its page), "asset": {"name", "api", "size"} or
    None, "assets": [names]}. Raises UpdateError with the player's words."""
    url = "%s/repos/%s/releases/latest" % (API, repo)
    try:
        with (opener or _opener()).open(urllib.request.Request(url, headers=_headers()), timeout=timeout) as r:
            body = r.read(MAX_ANSWER + 1)
    except Exception as e:  # noqa: BLE001  (offline, refused, timed out, an HTTP error: said in words)
        err = UpdateError(_why(e, repo))
        err.stop = not (isinstance(e, urllib.error.HTTPError) and e.code not in (403, 429))   # (offline, rate limit)
        raise err from None
    if len(body) > MAX_ANSWER:
        raise UpdateError("GitHub's answer for %s is too large" % repo)
    try:
        d = json.loads(body)
    except ValueError:
        raise UpdateError("GitHub's answer for %s can't be read" % repo) from None
    if not isinstance(d, dict):
        raise UpdateError("GitHub's answer for %s can't be read" % repo)
    assets = d.get("assets") if isinstance(d.get("assets"), list) else []
    page = str(d.get("html_url") or "")
    if not page.startswith("https://github.com/"):
        page = "https://github.com/%s/releases" % repo
    return {"tag": str(d.get("tag_name") or ""), "version": tag_version(d.get("tag_name")), "url": page,
            "assets": [str(a.get("name", "")) for a in assets if isinstance(a, dict)], "raw_assets": assets}


def check_one(mod, opener=None, timeout=TIMEOUT):
    """One mod (the scan's entry, with "published" and "version") -> {"state": "update" | "current" | "unknown" |
    "error", "latest", "url", "asset", "message"}."""
    pub = mod.get("published") or {}
    repo = pub.get("github")
    try:
        rel = latest(repo, opener, timeout)
    except UpdateError as e:
        return {"state": "error", "latest": None, "url": "https://github.com/%s/releases" % repo, "asset": None,
                "message": str(e), "stop": bool(getattr(e, "stop", False))}
    a = pick_asset(rel["raw_assets"], pub.get("asset"))
    asset = {"name": a.get("name"), "api": a.get("url"), "size": a.get("size")} if a else None
    out = {"latest": rel["tag"], "url": rel["url"], "asset": asset}
    if rel["version"] is None:
        return dict(out, state="unknown", message="the latest release's tag (%s) is not a version number like v3, so "
                                                  "it can't be compared" % (rel["tag"] or "none"))
    if rel["version"] <= int(mod.get("version") or 0):
        return dict(out, state="current", message="up to date (latest release v%d)" % rel["version"])
    if not asset:
        why = ("no file named %s" % pub["asset"]) if pub.get("asset") else (
            "no .hodmod file" if not any(n.lower().endswith(".hodmod") for n in rel["assets"]) else
            "more than one .hodmod file (the mod's published.asset says which)")
        return dict(out, state="update", message="update available: v%d, but the release has %s: download it from "
                                                 "the release page" % (rel["version"], why))
    return dict(out, state="update", message="update available: v%d" % rel["version"])


def check(mods, opener=None, timeout=TIMEOUT):
    """{mod id: check_one} for every mod that says where it is published (others: nothing). One request a repository."""
    out, by_repo, stop = {}, {}, None
    for m in mods:
        if m.get("broken") or not (m.get("published") or {}).get("github"):
            continue
        key = (m["published"]["github"].lower(), m["published"].get("asset"))
        if key in by_repo:   # (the same release once: only the version differs)
            r = by_repo[key]
            if r["state"] in ("update", "current") and tag_version(r["latest"]) is not None:
                v = tag_version(r["latest"])
                r = dict(r, state="update" if v > int(m.get("version") or 0) else "current",
                         message=("update available: v%d" % v) if v > int(m.get("version") or 0) else
                         "up to date (latest release v%d)" % v)
            out[m["id"]] = dict(r)
            continue
        if stop:   # (offline or over GitHub's limit: the other repositories are not asked)
            out[m["id"]] = dict(stop, url="https://github.com/%s/releases" % m["published"]["github"])
            continue
        r = by_repo[key] = check_one(m, opener, timeout)
        out[m["id"]] = dict(r)
        if r["state"] == "error" and r.get("stop"):
            stop = r
    return out


def download(api_url, limit, opener=None, timeout=60):
    """A release asset's bytes through the GitHub API (redirected only to GitHub's download hosts) -> bytes."""
    u = urllib.parse.urlparse(str(api_url or ""))
    if u.scheme != "https" or u.hostname != "api.github.com" or not u.path.startswith("/repos/"):
        raise UpdateError("not a GitHub release file")
    req = urllib.request.Request(api_url, headers=_headers("application/octet-stream"))
    try:
        with (opener or _opener()).open(req, timeout=timeout) as r:
            data = r.read(limit + 1)
    except Exception as e:  # noqa: BLE001
        raise UpdateError(_why(e, u.path.split("/")[2] + "/" + u.path.split("/")[3])) from None
    if len(data) > limit:
        raise UpdateError("the release file is too large for a game mod")
    return data


# ---------------------------------------------------------------- backups (in the loader's own data folder)
def backup_dir(data_dir, mod_id):
    if not re.match(r"^[a-z0-9][a-z0-9-]{0,79}\Z", mod_id or ""):
        raise UpdateError("not a mod id: %r" % mod_id)
    return os.path.join(data_dir, BACKUPS, mod_id)


def backup(data_dir, mod_id, version, path):
    """A copy of the mod file in use -> its path (prune() drops the oldest beyond KEEP once the update is in)."""
    d = backup_dir(data_dir, mod_id)
    os.makedirs(d, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dst = os.path.join(d, "v%d-%s.hodmod" % (int(version or 0), stamp))
    with open(path, "rb") as f:
        data = f.read()
    with open(dst + ".tmp", "wb") as f:
        f.write(data)
    os.replace(dst + ".tmp", dst)
    return dst


def prune(data_dir, mod_id):
    for old in backups(data_dir, mod_id)[KEEP:]:
        try:
            os.remove(old)
        except OSError:
            pass


def backups(data_dir, mod_id):
    """The mod's backups, newest first."""
    d = backup_dir(data_dir, mod_id)
    if not os.path.isdir(d):
        return []
    return sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".hodmod")),
                  key=lambda p: (os.path.getmtime(p), p), reverse=True)
