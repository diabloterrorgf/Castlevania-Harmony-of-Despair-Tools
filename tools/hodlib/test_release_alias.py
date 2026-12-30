"""A mod that lists an older release by its tag name ("harmonyrecomp-v0.6.0", as HarmonyRecomp's Setup names its build) fits
the tools' hash-known build of that same release ("harmonyrecomp-v0.6.0-2d977c2", compiled from the v0.6.0 tag's commit),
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
         "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "m", "lua": "files/behaviour/m.lua"}]},
         "builds": [{"name": n, "family": "harmonyrecomp", "tested": t} for n, t in builds]}
    return hodmod.Patch(hodmod.build_patch(m, FILES))


def status(p, build):
    keep = hodmod.identify
    tmp = tempfile.mkdtemp(prefix="hodalias_")
    try:
        hodmod.identify = lambda path: {"family": "harmonyrecomp", "build": build, "sha256": "0" * 64, "path": path}
        return hodmod.check(p, os.path.join(tmp, "harmonyrecomp.exe"), game_data=tmp, packages_root=tmp)
    finally:
        hodmod.identify = keep
        os.rmdir(tmp)


def main():
    check(hodmod.release_alias("harmonyrecomp-v0.6.0-2d977c2") == "harmonyrecomp-v0.6.0", "known build -> its release tag name")
    check(hodmod.release_alias("harmonyrecomp-v0.6.0") == "harmonyrecomp-v0.6.0-2d977c2", "release tag name -> the known build")
    check(hodmod.release_alias("harmonyrecomp-v0.5.1") == "harmonyrecomp-v0.5.1-f966936", "other releases too (v0.5.1)")
    check(hodmod.release_alias("harmonyrecomp-v0.6.0-no-title-update") is None, "no title update: a build of its own")
    check(hodmod.release_alias("harmonyrecomp-v0.7.0") is None and hodmod.release_alias(None) is None, "unknown: no alias")

    rusty = patch([("harmonyrecomp-v0.6.0", False)])   # (Rusty v2: only the release's tag name)
    r = status(rusty, "harmonyrecomp-v0.6.0-2d977c2")
    check(r["status"] == "compatible" and not r.get("tested"), "Rusty v2's list on the 2d977c2 build: %s (%s)" % (
        r["status"], r["reason"]))
    r = status(rusty, "harmonyrecomp-v0.6.0")
    check(r["status"] == "compatible", "...on a Setup build of v0.6.0: %s" % r["status"])
    for other in ("harmonyrecomp-v0.5.1-f966936", "harmonyrecomp-v0.6.0-no-title-update", "harmonyrecomp-v0.7.0"):
        r = status(rusty, other)
        check(r["status"] == "incompatible", "...on %s: still refused (%s: %s)" % (other, r["status"], r["reason"]))

    nathan = patch([("harmonyrecomp-v0.6.0-2d977c2", True)])   # (the other way: only the known build's name, tested)
    r = status(nathan, "harmonyrecomp-v0.6.0")
    check(r["status"] == "compatible" and r.get("tested") is True, "known-build list on a Setup v0.6.0: %s tested=%s" % (
        r["status"], r.get("tested")))
    r = status(nathan, "harmonyrecomp-v0.5.1")
    check(r["status"] == "incompatible", "...on v0.5.1: still refused (%s)" % r["status"])

    # a mod from before December 2026: its word for the older PC build is read as today's
    old = hodmod.OLD_WORD
    m = {"format": "hodmod", "format_version": 1, "id": "old-word", "uuid": "11111111-1111-4111-8111-1111111111a2", "version": 1,
         "title": old, "online": "safe", "needs": ["behaviour", "code-patch"],
         "behaviour": {"api": 1, "families": [old], "scripts": [{"id": "m", "lua": "files/behaviour/m.lua"}]},
         "builds": [{"name": old + "-v0.6.0", "family": old, "tested": True}, {"name": "my own build", "family": "dojutsu"}],
         "groups": [{"id": "g", "when": "early", "families": [old, "dojutsu"], "writes": [
             {"id": "w", "what": "x", "target": {"kind": "host-rva", "rva": {old + "-v0.6.0": "0x2000"}}, "expect": "00", "write": "01"}]}]}
    keep = repr(m)
    p = hodmod.parse_manifest(m, {"files/behaviour/m.lua"})
    check(repr(m) == keep, "the mod's own manifest is not changed")
    check([(b["name"], b["family"]) for b in p["builds"]] == [("harmonyrecomp-v0.6.0", "harmonyrecomp"), ("my own build", "dojutsu")],
          "builds: %s" % p["builds"])
    check(p["behaviour"]["families"] == ["harmonyrecomp"] and p["groups"][0]["families"] == ["harmonyrecomp", "dojutsu"], "families")
    check(list(p["groups"][0]["writes"][0]["target"]["rva"]) == ["harmonyrecomp-v0.6.0"], "the builds an address is for")
    check(p["title"] == old, "a title stays the author's")
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
