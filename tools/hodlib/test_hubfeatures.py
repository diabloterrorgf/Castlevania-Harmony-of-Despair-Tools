"""The HoD proxy's feature hub from the Mod Loader's side, outside the game: a mod names a hub feature (refectio,
arma-custos) with its settings, the settings are checked, written as the file the proxy reads, two mods with other
settings for one feature are refused, and the loader tells a proxy build with the hub from one without. Nothing is
installed and the game is never started.
  .venv/Scripts/python.exe -I tools/hodlib/test_hubfeatures.py"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import enemyproxy, hodmod  # noqa: E402
from hodlib import hubfixture  # noqa: E402  (the retired compiled hub features, for the generic hub checks)
hubfixture.install()
from modloader import hodmods  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


REFECTIO = {"glyph_index": 8, "ticks": 20, "tick_seconds": 1.0}
CUSTOS = {"glyph_index": 9, "seconds": 60, "str_level1": 10, "str_max": 25, "missing_hp_bonus": 1.5,
          "custos_pair_multiplier": 1.5, "custos_item_a": 188, "custos_item_b": 189, "mastery_every_seconds": 1.5}


def manifest(feats, needs=None):
    return {"format": "hodmod", "format_version": 1, "id": "glyph-test", "uuid": "11111111-1111-4111-8111-111111111111", "version": 1, "title": "Glyph test",
            "summary": "test only", "needs": needs or [f["id"] for f in feats], "features": feats}


def parse(feats, needs=None):
    return hodmod.Patch(hodmod.build_patch(manifest(feats, needs), {}))


def main():
    p = parse([{"id": "refectio", "families": ["harmonyrecomp"], "settings": REFECTIO},
               {"id": "arma-custos", "families": ["harmonyrecomp"], "settings": CUSTOS}])
    fs = {f["id"]: f for f in p.m["features"]}
    check(fs["refectio"]["settings"] == REFECTIO and isinstance(fs["refectio"]["settings"]["ticks"], int),
          "refectio's settings parse as given")
    check(fs["arma-custos"]["settings"]["custos_item_b"] == 189, "arma-custos's settings parse as given")
    check(hodmod.hub_settings("arma-custos", {k: CUSTOS[k] for k in ("glyph_index", "seconds", "str_level1", "str_max")})
          == {"glyph_index": 9, "seconds": 60.0, "str_level1": 10.0, "str_max": 25.0}, "optional settings may be left out")
    w = lambda s: (lambda: parse([{"id": "refectio", "families": ["harmonyrecomp"], "settings": s}]))  # noqa: E731
    raises(w(None), "a hub feature without settings refused", "settings")
    raises(w(dict(REFECTIO, ticks=0)), "ticks 0 refused", "ticks")
    raises(w(dict(REFECTIO, ticks=2.5)), "a fractional tick count refused", "whole number")
    raises(w(dict(REFECTIO, glyph_index=True)), "a true/false value refused", "glyph_index")
    raises(w(dict(REFECTIO, tick_seconds="1")), "a text value refused", "tick_seconds")
    raises(w(dict(REFECTIO, tick_seconds=float("nan"))), "NaN refused", "tick_seconds")
    raises(w({"glyph_index": 8, "ticks": 20}), "a missing required setting refused", "tick_seconds")
    raises(w(dict(REFECTIO, colour=3)), "an unknown setting refused", "unknown setting")
    raises(lambda: parse([{"id": "collision-shapes", "families": ["harmonyrecomp"], "settings": {"a": 1}}]),
           "settings on a feature that takes none refused", "takes no settings")
    raises(lambda: parse([{"id": "refectio", "families": ["harmonyrecomp"], "settings": REFECTIO}], needs=["memory-patch"]),
           "a feature must be in needs", "needs")

    text = hodmod.hub_settings_text("refectio", REFECTIO)
    lines = [x for x in text.splitlines() if x and not x.startswith("#")]
    check(lines == ["glyph_index 8", "ticks 20", "tick_seconds 1.0"], "the settings file has one 'key value' per line")
    odd = hodmod.hub_settings_text("refectio", {"glyph_index": 8, "ticks": 20, "tick_seconds": 0.1 + 0.2})
    check("tick_seconds 0.3" in odd.splitlines(), "a number is written as plain decimals (no exponent or long tail)")
    check(hodmod._plain_number(0.05) == "0.05" and hodmod._plain_number(600) == "600.0", "plain decimals")

    # the loader's side: which proxy runs it, one settings file per feature, other settings refused
    mods = hodmods.Mods.__new__(hodmods.Mods)
    scratch = tempfile.mkdtemp(prefix="hubfeat_")
    old = enemyproxy.PROXY
    try:
        fake = os.path.join(scratch, "dxgi.dll")
        for what, body, want in (("a proxy without the hub runs neither", b"MZ release build", set()),
                                 ("a dev proxy with the hub runs both", b"MZ\0HOD_FEATURES\0refectio\0arma-custos\0",
                                  {"refectio", "arma-custos"}),
                                 ("a hub without arma-custos runs refectio only", b"MZ\0HOD_FEATURES\0refectio\0",
                                  {"refectio"})):
            with open(fake, "wb") as f:
                f.write(body + b"\0" * len(what))   # (another size: read again)
            enemyproxy.PROXY = fake
            got = {i for i in ("refectio", "arma-custos", "collision-shapes") if hodmods.Mods.hub_ready(i)}
            check(got == want, "%s (%s)" % (what, sorted(got)))
        plan = {"check": {"plan": {"features": ["refectio", "arma-custos"]}}}
        act = [dict(plan, title="A", patch=p)]
        st = hodmods.Mods.hub_settings(act, ["refectio"])
        check(st == {"refectio": REFECTIO}, "the start's settings are the mod's")
        q = parse([{"id": "refectio", "families": ["harmonyrecomp"], "settings": dict(REFECTIO, ticks=10)}])
        try:
            hodmods.Mods.hub_settings(act + [dict(plan, title="B", patch=q)], ["refectio"])
            check(False, "two mods with other settings for one feature refused")
        except hodmod.PatchError as e:
            check("A and B" in str(e), "two mods with other settings for one feature refused (%s)" % e)
        check(hodmods.Mods.hub_settings(act + [dict(plan, title="C", patch=p)], ["refectio"]) == st,
              "two mods with the same settings are fine")
        other = {"check": {"plan": {"features": []}}, "title": "D", "patch": q}   # (its refectio is for another game)
        check(hodmods.Mods.hub_settings(act + [other], ["refectio"]) == st,
              "a mod whose feature is for another game's build doesn't clash")
        mods.built = os.path.join(scratch, "loader_data", "built")
        os.makedirs(os.path.join(scratch, "loader_data", "features", "arma-custos"))
        root = mods.write_feature_data(st)
        check(open(os.path.join(root, "refectio", "refectio.txt"), encoding="utf-8").read() == text,
              "the settings file is written where the proxy looks (<data>/refectio/refectio.txt)")
        check(not os.path.exists(os.path.join(root, "arma-custos")), "a feature not in this start loses its folder")
    finally:
        enemyproxy.PROXY = old
        shutil.rmtree(scratch, ignore_errors=True)

    proxy_notes()
    rom_only_art()
    print()
    print("%d failure(s)" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


def rom_only_art():
    """A mod's details without its optional ROM name the sprites made only from it (Glyphs' Arma Custos: no art at
    all, the proxy draws nothing: PLAYER_LOG_2026-12-02.md)."""
    glyphs = os.path.join(os.path.dirname(HERE), "dana_mods", "glyphs.hodmod")
    if not os.path.isfile(glyphs):
        return print("skip rom_only_art (no tools/dana_mods/glyphs.hodmod)")
    pm = hodmod.Patch(glyphs)
    gen = [o for o in pm.m["overlays"] if ("res.ooe", "absent") in o["if"]]
    rdy = [o for o in pm.m["overlays"] if ("res.ooe", "ready") in o["if"]]
    say = lambda plan: " ".join(t for t in hodmods.Mods.describe(pm, plan) if "Ecclesia" in t)
    t = say({"modules": [], "early": [], "overlays": gen})
    check("p_acx00.opd has no art at all" in t and "p_rfx00" not in t, "no ROM: the ROM-only sprite named (%s)" % t)
    t = say({"modules": [], "early": [], "overlays": rdy})
    check(t and "no art" not in t, "the ROM given: no such words (%s)" % t)
    check("no art" not in say(None), "no plan (no game): no such words")


def proxy_notes():
    """The proxy's warnings at the game's last start (hodproxy.log) shown with the mods whose features they name."""
    H = hodmods.Mods
    tmp = tempfile.mkdtemp(prefix="hodpnote_")
    try:
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        open(exe, "wb").close()
        check(H.proxy_note(exe, ["nathan-dss"]) is None, "no log: no note")
        os.makedirs(os.path.join(tmp, "hodmods"))
        log = os.path.join(tmp, "hodmods", "hodproxy.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("hodproxy 2 (dxgi.dll proxy)\n"
                    "features: warning: nathan-dss: sub_8244CA98 differs from HarmonyRecomp v0.6.0's (game update?): hooked anyway\n"
                    "features: warning: nathan-dss: sub_8244CA98 differs from HarmonyRecomp v0.6.0's (game update?): hooked anyway\n"
                    "features: shield-rod off (sub_82450658 is not a function of the exe here)\n"
                    "features: on (card-icon: 6 hooks; self-check passed)\n")
        n = H.proxy_note(exe, ["nathan-dss", "card-icon"])
        check(n and "nathan-dss (sub_8244CA98 differs" in n and "may not work" in n and n.count("sub_8244CA98") == 1
              and "card-icon" not in n and "could not run" not in n, "a warned feature: said once (%s)" % n)
        for b in ("harmonyrecomp-v0.6.0", "harmonyrecomp-v0.6.0-2d977c2"):   # (HarmonyRecomp v0.6.0 itself, a Setup build compiled on
            #   another PC: no "install v0.6.0" advice, the log asked for instead)
            n = H.proxy_note(exe, ["nathan-dss", "card-icon"], build=b)
            check(n and "compiled differently" in n and "hodproxy.log" in n and "install v0.6.0" not in n
                  and "nathan-dss (sub_8244CA98 differs" in n and n.count("sub_8244CA98") == 1,
                  "a warned feature on %s: the Setup wording (%s)" % (b, n))
        n = H.proxy_note(exe, ["nathan-dss"], build="harmonyrecomp-v0.6.0-no-title-update")
        check(n and "ran with warnings" in n and "compiled differently" not in n, "another build: the old wording (%s)" % n)
        with open(log, encoding="utf-8") as f:   # (the guest check, PLAYER_LOG_2026-12-02.md 1.7: the boot's info line
            #   is no note; a warning that the game's own code differs gets the old wording even on v0.6.0)
            keep_log = f.read()
        with open(log, "w", encoding="utf-8") as f:
            f.write("hodproxy 2 (dxgi.dll proxy)\n"
                    "features: 1 of 57 checked game functions are compiled differently from the tools' reference build of "
                    "HarmonyRecomp v0.6.0 (normal for HarmonyRecomp's Setup, which compiles the game on each PC): hooked anyway; "
                    "the game's own code is checked at its first call\n"
                    "features: on (nathan-dss: 6 hooks; self-check passed)\n"
                    "features: game code: all 6 hooked functions are HarmonyRecomp v0.6.0's (title update 2)\n")
        check(H.proxy_note(exe, ["nathan-dss"], build="harmonyrecomp-v0.6.0") is None, "the boot's info line: no note")
        with open(log, "a", encoding="utf-8") as f:
            f.write("features: warning: nathan-dss: sub_8244CA98: the game's own code is not HarmonyRecomp v0.6.0's with title "
                    "update 2 (another game version?): hooked anyway\n")
        n = H.proxy_note(exe, ["nathan-dss"], build="harmonyrecomp-v0.6.0")
        check(n and "ran with warnings" in n and "compiled differently" not in n and "title update 2" in n
              and n.count("sub_8244CA98") == 1, "the game's own code differs: the old wording (%s)" % n)
        with open(log, "w", encoding="utf-8") as f:
            f.write(keep_log)
        n = H.proxy_note(exe, ["shield-rod"])
        check(n and "could not run: shield-rod (sub_82450658" in n and "may not work" not in n, "a feature left off (%s)" % n)
        check(H.proxy_note(exe, ["familiars", "card-icon"]) is None, "features the proxy said nothing about: no note")
        check(H.proxy_note(None, ["nathan-dss"]) is None and H.proxy_note(exe, []) is None, "no game, or no features: no note")
        keep_proxy = enemyproxy.PROXY
        try:   # (a log older than these tools' proxy: an older proxy's, e.g. 0.5.0's "off" lines after an update)
            enemyproxy.PROXY = os.path.join(tmp, "dxgi.dll")
            open(enemyproxy.PROXY, "wb").close()
            os.utime(log, (os.path.getmtime(enemyproxy.PROXY) - 60,) * 2)
            check(H.proxy_note(exe, ["nathan-dss"]) is None, "a log from before these tools' proxy: no note")
            os.utime(log, None)
            os.utime(enemyproxy.PROXY, (os.path.getmtime(log) - 60,) * 2)
            check(H.proxy_note(exe, ["nathan-dss"]) is not None, "… one written after it: the note")
        finally:
            enemyproxy.PROXY = keep_proxy
        with open(log, "a", encoding="utf-8") as f:
            f.write("collshapes: warning: sub_823C2D80 differs from HarmonyRecomp v0.6.0's (game update?): the self-check decides\n")
        n = H.proxy_note(exe, ["collision-shapes"])
        check(n and "collision-shapes (sub_823C2D80 differs" in n and "may not work" in n, "Extended collision's warning (%s)" % n)
        with open(log, "a", encoding="utf-8") as f:
            f.write("collshapes: off (the self-check failed: floor probe)\n")
        n = H.proxy_note(exe, ["collision-shapes"])
        check(n and "could not run: collision-shapes (the self-check failed" in n, "Extended collision off (%s)" % n)
        with open(log, "w", encoding="utf-8") as f:
            f.write("features: off (self-check failed: stub)\n")
        n = H.proxy_note(exe, ["nathan-dss"])
        check(n and "could not run: nathan-dss (self-check failed: stub)" in n, "the whole hub off: said for a hub feature (%s)" % n)
        check(H.proxy_note(exe, ["collision-shapes"]) is None, "… not for Extended collision (not in the hub)")
        with open(log, "w", encoding="utf-8") as f:
            f.write("features: on (nathan-dss: 22 hooks)\n")
        check(H.proxy_note(exe, ["nathan-dss"]) is None, "the next start without warnings: the note goes")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
