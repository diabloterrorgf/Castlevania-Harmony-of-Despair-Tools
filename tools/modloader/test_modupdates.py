"""Check for updates (modloader/modupdates.py) offline, with GitHub's answers mocked: no real network call is made
(the module's opener is replaced by one that fails the test if used). The manifest's "published" block, the latest
release against the mod's version, the request (GitHub API only, a generic User-Agent, no login, a short timeout),
offline / rate-limited / no-release messages, the asset picked, redirects only to GitHub's hosts, and Update / Roll
back through modloader.update_install / update_rollback with the game mods faked (same mod, higher version, the copy in
use backed up first, then Add). The loader's own data folder is never written (DATA swapped for a temp folder).
  .venv/Scripts/python.exe -I tools/modloader/test_modupdates.py"""
import email.message
import io
import json
import os
import shutil
import sys
import tempfile
import types
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, identity  # noqa: E402
from modloader import modupdates  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


class NoNetwork:
    def open(self, *a, **k):
        raise AssertionError("a real network call")


modupdates._opener = lambda: NoNetwork()   # (the tests make no real network call)
urllib.request.urlopen = NoNetwork().open


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Fake:
    """GitHub mocked: {url: bytes | Exception}; records every request."""

    def __init__(self, answers):
        self.answers, self.seen = answers, []

    def open(self, req, timeout=None):
        self.seen.append((req.full_url, dict(req.header_items()), timeout))
        a = self.answers.get(req.full_url)
        if a is None:
            raise urllib.error.URLError("no route")
        if isinstance(a, Exception):
            raise a
        return Answer(a)


def http_error(code, headers=None):
    h = email.message.Message()
    for k, v in (headers or {}).items():
        h[k] = v
    return urllib.error.HTTPError("https://api.github.com/x", code, "x", h, io.BytesIO(b"{}"))


REL = "https://api.github.com/repos/ann/glyphs/releases/latest"
ASSET = "https://api.github.com/repos/ann/glyphs/releases/assets/7"


def release(tag, assets=(("glyphs.hodmod", ASSET),)):
    return json.dumps({"tag_name": tag, "html_url": "https://github.com/ann/glyphs/releases/tag/" + tag,
                       "assets": [{"name": n, "url": u, "size": 10} for n, u in assets]}).encode()


def man(version=1, published=None):
    m = {"format": "hodmod", "format_version": 1, "id": "glyphs", "version": version, "title": "Glyphs", "author": "Ann",
         "uuid": identity.migrate_hodmod("glyphs", "Ann"), "needs": ["memory-patch"],
         "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"],
                     "writes": [{"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll",
                                                       "rva": "0x30F8"}, "expect": "00", "write": "01"}]}]}
    if published is not None:
        m["published"] = published
    return m


def test_manifest():
    p = hodmod.Patch(hodmod.build_patch(man(published={"github": "ann/glyphs"}), {}))
    check(p.m["published"] == {"github": "ann/glyphs", "asset": None}, "published read")
    check(hodmod.Patch(hodmod.build_patch(man(), {})).m["published"] is None, "no published: None")
    for bad in ({"github": "ann"}, {"github": "ann/../x"}, {"github": "https://github.com/a/b"},
                {"github": "a/b", "asset": "x.zip"}, {"github": "a/b", "x": 1}, "a/b", {"github": "a/.."}):
        try:
            hodmod.Patch(hodmod.build_patch(man(published=bad), {}))
            check(False, "refused: %r" % (bad,))
        except hodmod.PatchError:
            check(True, "refused: %r" % (bad,))


def test_check():
    mod = {"id": "glyphs", "version": 2, "published": {"github": "ann/glyphs", "asset": None}}
    f = Fake({REL: release("v3")})
    r = modupdates.check_one(mod, f)
    url, headers, timeout = f.seen[0]
    check(r["state"] == "update" and r["message"] == "update available: v3" and r["asset"]["api"] == ASSET
          and r["url"].endswith("/tag/v3"), "a higher tag: update available (%s)" % r["message"])
    check(url == REL and headers.get("User-agent") == modupdates.USER_AGENT and "Authorization" not in headers
          and timeout == modupdates.TIMEOUT, "GitHub API only, generic User-Agent, no login, short timeout")
    check(modupdates.check_one(mod, Fake({REL: release("2")}))["state"] == "current", "the same version: current")
    check(modupdates.check_one(mod, Fake({REL: release("beta-1")}))["state"] == "unknown", "a tag that isn't a version")
    r = modupdates.check_one(mod, Fake({REL: release("v3", (("a.hodmod", ASSET), ("b.hodmod", ASSET)))}))
    check(r["state"] == "update" and r["asset"] is None and "more than one .hodmod" in r["message"],
          "two files and no asset name: download from the page")
    r = modupdates.check_one(dict(mod, published={"github": "ann/glyphs", "asset": "b.hodmod"}),
                             Fake({REL: release("v3", (("a.hodmod", ASSET + "0"), ("b.hodmod", ASSET)))}))
    check(r["asset"] and r["asset"]["api"] == ASSET, "the named asset is picked")
    r = modupdates.check_one(mod, Fake({}))
    check(r["state"] == "error" and "offline" in r["message"], "offline: said (%s)" % r["message"])
    r = modupdates.check_one(mod, Fake({REL: http_error(403, {"X-RateLimit-Remaining": "0",
                                                              "X-RateLimit-Reset": "2000000000"})}))
    check(r["state"] == "error" and "limit" in r["message"] and "try again after" in r["message"],
          "rate-limited: said (%s)" % r["message"])
    r = modupdates.check_one(mod, Fake({REL: http_error(404)}))
    check(r["state"] == "error" and "no release" in r["message"], "no release: said")
    mods = [mod, dict(mod, id="other", version=5), {"id": "plain", "version": 1, "published": None}]
    f = Fake({REL: release("v3")})
    res = modupdates.check(mods, f)
    check(set(res) == {"glyphs", "other"} and res["other"]["state"] == "current" and len(f.seen) == 1,
          "mods without the field show nothing; one request a repository")
    off = [dict(mod, id="a", published={"github": "ann/a"}), dict(mod, id="b", published={"github": "ann/b"})]
    f = Fake({})
    res = modupdates.check(off, f)
    check(len(f.seen) == 1 and res["b"]["state"] == "error" and res["b"]["url"].endswith("ann/b/releases"),
          "offline: the other repositories are not asked")
    r = modupdates.check_one(mod, Fake({REL: json.dumps({"tag_name": "v3", "assets": 5}).encode()}))
    check(r["state"] == "update" and r["asset"] is None, "a malformed assets value is no crash")


def test_download():
    f = Fake({ASSET: b"PK..."})
    check(modupdates.download(ASSET, 100, f) == b"PK..." and f.seen[0][1].get("Accept") == "application/octet-stream",
          "the asset through the API")
    for bad in ("https://evil.example/x", "http://api.github.com/repos/a/b/releases/assets/1",
                "https://api.github.com/user"):
        try:
            modupdates.download(bad, 100, f)
            check(False, "refused: " + bad)
        except modupdates.UpdateError:
            check(True, "refused: " + bad)
    try:
        modupdates.download(ASSET, 2, f)
        check(False, "too large refused")
    except modupdates.UpdateError:
        check(True, "too large refused")
    h = modupdates._Redirects()
    req = urllib.request.Request(ASSET, headers=modupdates._headers())
    try:
        h.redirect_request(req, None, 302, "Found", {}, "https://evil.example/file")
        check(False, "a redirect elsewhere is refused")
    except modupdates.UpdateError:
        check(True, "a redirect elsewhere is refused")
    new = h.redirect_request(req, None, 302, "Found", {}, "https://objects.githubusercontent.com/f")
    check(new is not None and new.full_url.startswith("https://objects.githubusercontent.com/"),
          "a redirect to GitHub's download host is followed")


def test_install(tmp):
    from modloader import modloader as ml
    user = os.path.join(tmp, "hodmods")
    os.makedirs(user)
    v1 = hodmod.build_patch(man(1, {"github": "ann/glyphs"}), {})
    with open(os.path.join(user, "glyphs.hodmod"), "wb") as f:
        f.write(v1)
    p1 = hodmod.Patch(v1)
    state = {"version": 1}
    added = []

    def lst(cfg):
        return [{"id": "glyphs", "title": "Glyphs", "uuid": p1.uuid, "version": state["version"], "builtin": False,
                 "update": None, "file": os.path.join(user, "glyphs.hodmod"), "published": p1.m["published"]}]

    def add(data, name=""):
        p = hodmod.Patch(data)
        with open(os.path.join(user, p.id + hodmod.EXT), "wb") as f:
            f.write(data)
        state["version"] = p.m["version"]
        added.append(name)
        return {"id": p.id, "title": p.m["title"], "update": False, "name_warnings": []}

    v3 = hodmod.build_patch(man(3, {"github": "ann/glyphs"}), {})
    other = hodmod.build_patch(dict(man(4), id="glyphz", uuid=identity.mint()), {})
    saved = (ml.DATA, ml.HODMODS, ml.config, modupdates._opener)
    try:
        ml.DATA = tmp
        ml.HODMODS = types.SimpleNamespace(list=lst, add=add, frozen=lambda: None, user_dir=user)
        ml.config = lambda: {"exe": "x.exe", "content_root": "c"}
        fake = Fake({REL: release("v3"), ASSET: v3})
        modupdates._opener = lambda: fake
        r = ml.updates_check()
        check(r["results"]["glyphs"]["state"] == "update", "the route's check")
        r = ml.update_install("glyphs")
        backs = modupdates.backups(tmp, "glyphs")
        check(r["version"] == 3 and state["version"] == 3 and added == ["glyphs.hodmod"] and len(backs) == 1
              and open(backs[0], "rb").read() == v1, "Update: backed up, then added (%s)" % r)
        check(os.path.commonpath([backs[0], tmp]) == tmp, "the backup stays in the loader's data folder")
        r = ml.update_rollback("glyphs")
        with open(os.path.join(user, "glyphs.hodmod"), "rb") as f:
            check(r["version"] == 1 and f.read() == v1 and not modupdates.backups(tmp, "glyphs"),
                  "Roll back puts the copy back")
        state["version"] = 1
        fake.answers[ASSET] = other
        fake.answers[REL] = release("v4")
        try:
            ml.update_install("glyphs")
            check(False, "another mod in the release is refused")
        except modupdates.UpdateError as e:
            check("another mod" in str(e) and not modupdates.backups(tmp, "glyphs"), "another mod refused, no backup")
        fake.answers[REL] = release("v1")
        try:
            ml.update_install("glyphs")
            check(False, "no update: refused")
        except modupdates.UpdateError as e:
            check("up to date" in str(e), "no newer release: nothing downloaded (%s)" % e)
        try:
            ml.update_rollback("glyphs")
            check(False, "no backup: refused")
        except modupdates.UpdateError:
            check(True, "no backup: nothing to roll back")
    finally:
        ml.DATA, ml.HODMODS, ml.config, modupdates._opener = saved


def main():
    tmp = tempfile.mkdtemp(prefix="hodupd-")
    try:
        test_manifest()
        test_check()
        test_download()
        test_install(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("failures:", len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
