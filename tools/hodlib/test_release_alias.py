"""A mod that lists a Wrexxial release by its tag name ("wrexxial-v0.6.0", as Wrexxial's Setup names its build) fits
the tools' hash-known build of that same release ("wrexxial-v0.6.0-2d977c2", compiled from the v0.6.0 tag's commit),
and the other way round; any other build is still refused (B-loader-release-build-alias). Offline: the game's
identification is faked, no game is needed. Run: py -3 -I tools/hodlib/test_release_alias.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import hodmod  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


LUA = b'hod.on("stage_start", function() end)\n'
FILES = {"files/behaviour/m.lua": LUA}


def patch(builds):
    """A behaviour-only mod (run by the HoD proxy, no exe writes), shaped like Rusty v2's manifest."""
    m = {"format": "hodmod", "format_version": 1, "id": "alias-test", "uuid": "11111111-1111-4111-8111-1111111111a1",
         "version": 2, "title": "Alias test", "online": "safe", "needs": ["behaviour"],
         "behaviour": {"api": 1, "families": ["wrexxial"], "scripts": [{"id": "m", "lua": "files/behaviour/m.lua"}]},
         "builds": [{"name": n, "family": "wrexxial", "tested": t} for n, t in builds]}
    return hodmod.Patch(hodmod.build_patch(m, FILES))


def status(p, build):
    keep = hodmod.identify
    tmp = tempfile.mkdtemp(prefix="hodalias_")
    try:
        hodmod.identify = lambda path: {"family": "wrexxial", "build": build, "sha256": "0" * 64, "path": path}
        return hodmod.check(p, os.path.join(tmp, "harmonyrecomp.exe"), game_data=tmp, packages_root=tmp)
    finally:
        hodmod.identify = keep
        os.rmdir(tmp)


def main():
    check(hodmod.release_alias("wrexxial-v0.6.0-2d977c2") == "wrexxial-v0.6.0", "known build -> its release tag name")
    check(hodmod.release_alias("wrexxial-v0.6.0") == "wrexxial-v0.6.0-2d977c2", "release tag name -> the known build")
    check(hodmod.release_alias("wrexxial-v0.5.1") == "wrexxial-v0.5.1-f966936", "other releases too (v0.5.1)")
    check(hodmod.release_alias("wrexxial-v0.6.0-no-title-update") is None, "no title update: a build of its own")
    check(hodmod.release_alias("wrexxial-v0.7.0") is None and hodmod.release_alias(None) is None, "unknown: no alias")

    rusty = patch([("wrexxial-v0.6.0", False)])   # (Rusty v2: only the release's tag name)
    r = status(rusty, "wrexxial-v0.6.0-2d977c2")
    check(r["status"] == "compatible" and not r.get("tested"), "Rusty v2's list on the 2d977c2 build: %s (%s)" % (
        r["status"], r["reason"]))
    r = status(rusty, "wrexxial-v0.6.0")
    check(r["status"] == "compatible", "...on a Setup build of v0.6.0: %s" % r["status"])
    for other in ("wrexxial-v0.5.1-f966936", "wrexxial-v0.6.0-no-title-update", "wrexxial-v0.7.0"):
        r = status(rusty, other)
        check(r["status"] == "incompatible", "...on %s: still refused (%s: %s)" % (other, r["status"], r["reason"]))

    nathan = patch([("wrexxial-v0.6.0-2d977c2", True)])   # (the other way: only the known build's name, tested)
    r = status(nathan, "wrexxial-v0.6.0")
    check(r["status"] == "compatible" and r.get("tested") is True, "known-build list on a Setup v0.6.0: %s tested=%s" % (
        r["status"], r.get("tested")))
    r = status(nathan, "wrexxial-v0.5.1")
    check(r["status"] == "incompatible", "...on v0.5.1: still refused (%s)" % r["status"])

    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
