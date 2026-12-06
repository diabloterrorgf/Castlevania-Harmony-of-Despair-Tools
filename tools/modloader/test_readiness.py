"""Offline test: importing a mod list (the Mod Loader's Import, and Online's Match the host's setup) for game mods that
need files from the player's own games, and what a room's host is told of it (readiness.py). Nothing starts the game
or Steam: the Mod Loader's check_list runs on stand-in mods, the room on test_steamtunnel's fake Steam.

  .venv/Scripts/python.exe -I tools/modloader/test_readiness.py
"""
import json
import os
import shutil
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import readiness as rd  # noqa: E402
from modloader import modlist  # noqa: E402
from modloader import steamtunnel as st  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


H = {k: (c * 64) for k, c in (("cotm", "a"), ("trip", "b"), ("bad", "c"), ("opt", "d"), ("kit", "e"))}


# ---------------------------------------------------------------- readiness.py on its own
def test_readiness():
    rep = {"game_mods": [
        {"id": "cotm", "local": "cotm", "title": "CotM enemies", "status": "needs-files",
         "sources": ["Castlevania: Circle of the Moon (GBA ROM)"]},
        {"id": "x", "local": "x", "title": "X", "status": "needs-files", "sources": ["Y"], "declined": True},
        {"id": "bad", "local": "bad", "title": "Bad", "status": "unusable", "why": "it can't be on in your game: z"},
        {"id": "ok", "title": "Ok", "status": "have"}, {"id": "gone", "title": "Gone", "status": "missing"}]}
    cant = rd.cant_from_report(rep)
    check([c["kind"] for c in cant] == ["files", "no-files", "unusable"], "readiness: needs files / don't have / can't run")
    check(cant[0]["detail"] == "Castlevania: Circle of the Moon (GBA ROM)", "readiness: names the game the files come from")
    full = {"chapters": [{"title": "Lost Chapter", "status": "missing"}, {"title": "Here", "status": "installed"}],
            "game_mods": rep["game_mods"] + [{"id": "v", "title": "Vers", "status": "other-version"}]}
    rows = rd.rows_from_report(full)
    check(rows == [["Lost Chapter", "missing"], ["CotM enemies", "setup"], ["X", "setup"], ["Bad", "setup"],
                   ["Gone", "missing"], ["Vers", "version"]], "readiness: room rows by name (missing / setup / version)")
    back = rd.decode(rd.encode("ABCD-EFGH", rows))
    lines = rd.room_lines(back, "ABCD-EFGH")
    check(back and back["set"] == "ABCD-EFGH" and lines == ["missing: Lost Chapter, Gone",
          "not fully configured for play: CotM enemies, X, Bad", "a different version of Vers"],
          "readiness: the room's words: names only, no reasons")
    check(not any("Circle" in t or "own" in t for t in lines), "readiness: never why (no file or game names)")
    check(rd.room_lines(back, "ZZZZ-ZZZZ") is None, "readiness: checked against an older host setup: unknown")
    check(rd.room_lines(rd.decode(rd.encode("ABCD-EFGH", [])), "ABCD-EFGH") == [], "readiness: has it all: []")
    for bad in ("", "{", "[]", '{"v":2,"rows":[]}', '{"v":1,"rows":[[1]]}', '{"v":1,"rows":"x"}', "9" * 10000,
                '{"v":1,"set":"A","rows":[["t","evil"]],"more":-3}'):
        d = rd.decode(bad)
        check(d is None or (d["rows"] == [] and d["more"] == 0), "readiness: malformed member data is ignored (%r)" % bad[:20])
    text = rd.encode("ABCD-EFGH", [["T" * 200, "missing"]] * 100)
    d = rd.decode(text)
    check(len(text.encode()) <= rd.READY_MAX and d["rows"] and len(d["rows"]) + d["more"] == 100 and
          rd.room_lines(d, "ABCD-EFGH")[-1].startswith("and "), "readiness: kept under its size, says how many more")
    check("not chosen yet" in rd.player_line(cant[0]) and "don't have" in rd.player_line(cant[1]),
          "readiness: the player's words")


# ---------------------------------------------------------------- modlist: files_from is kept, never in the set code
def test_modlist():
    g = {"id": "cotm", "title": "C", "version": 1, "online": "same-set", "options": {"a": "1"}, "sha256": H["cotm"]}
    base = {"format": "hodlist", "format_version": 1, "game_mods": [g]}
    a = modlist.validate(base)
    b = modlist.validate(dict(base, game_mods=[dict(g, files_from=["gba", "BAD ID", 5, "opt-disc"])]))
    check(a["game_mods"][0]["files_from"] == [] and b["game_mods"][0]["files_from"] == ["gba", "opt-disc"],
          "modlist: files_from read (bad entries dropped; an older list has none)")
    check(a["set_code"] == b["set_code"], "modlist: files_from is not part of the set code")


# ---------------------------------------------------------------- check_list on stand-in mods
class Patch:
    def __init__(self, opts):
        self.opts = opts   # {option id: default}

    def option_values(self, given):
        return {k: (given or {}).get(k, d) for k, d in self.opts.items()}


def src(sid, label, required, state):
    return {"id": sid, "label": label, "required": required, "state": state}


def mod(mid, status, sources=None, enabled=False, reason=""):
    return {"id": mid, "title": mid.upper(), "version": 1, "builtin": False, "enabled": enabled, "status": status,
            "reason": reason, "file": mid + ".hodmod", "patch": Patch({"speed": "1", "mode": "a"}), "chosen": {},
            "resources": {"ready": status != "needs-files", "sources": sources} if sources is not None else None}


class FakeMods:
    def __init__(self, mods):
        self.mods = mods

    def list(self, cfg):
        return self.mods

    def patch_of(self, mid):
        return next((m["patch"] for m in self.mods if m["id"] == mid), None)

    def resources_of(self, p):
        return next((m["resources"] for m in self.mods if m["patch"] is p), None)


def test_check_list(tmp):
    from modloader import modloader as ml
    saved = {k: getattr(ml, k) for k in ("_need_configured", "state", "packages", "HODMODS", "current_setup", "_game_id")}
    hh = modlist.hodmod_hash
    cotm_need = [src("gba", "Castlevania: Circle of the Moon (GBA ROM)", True, "missing")]
    mods = [mod("cotm", "needs-files", cotm_need, reason="needs files from your own Castlevania: Circle of the Moon "
                                                          "(GBA ROM): choose them in its settings (the gear)"),
            mod("trip", "compatible"),
            mod("opt", "compatible", [src("main", "Main disc", True, "ready"), src("extra", "Extra disc", False, "missing")]),
            mod("kit", "needs-clone-building", reason="needs clone building"),
            mod("bad", "incompatible", reason="it changes the game's program code")]
    lst = {"format": "hodlist", "format_version": 1, "tools": "", "game_mods": [
        {"id": i, "title": i.upper(), "version": 1, "sha256": H[i], "options": {"speed": "3"},
         **({"files_from": ["main", "extra"]} if i == "opt" else {})} for i in ("cotm", "trip", "opt", "kit", "bad")]}
    path = os.path.join(tmp, "l.hodlist")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(lst, f)
    try:
        ml._need_configured = lambda: {"exe": "", "content_root": ""}
        ml.state = lambda: {"mods": []}
        ml.packages = lambda cfg: []
        ml.HODMODS = FakeMods(mods)
        ml.current_setup = lambda cfg: ([], [], [], [])
        ml._game_id = lambda cfg: {"family": None, "build": None}
        modlist.hodmod_hash = lambda f: H[f.split(".")[0]] if isinstance(f, str) else hh(f)
        ml._DECLINED.clear()
        r = ml.check_list(path)
        by = {g["id"]: g for g in r["game_mods"]}
        check(by["cotm"]["status"] == "needs-files" and by["cotm"]["local"] == "cotm" and
              by["cotm"]["sources"] == ["Castlevania: Circle of the Moon (GBA ROM)"],
              "check_list: a mod needing the player's own files is offered its file step (not just 'can't be on')")
        hm = r["plan"]["hm"]
        check(not hm["on"]["cotm"] and hm["opts"]["cotm"] == {"speed": "3", "mode": "a"},
              "check_list: it stays off until its files are there, set with the list's options")
        check(hm["on"]["trip"] and hm["opts"]["trip"] == {"speed": "3", "mode": "a"},
              "check_list: a mod the player has goes on with the list's options")
        check(by["opt"]["status"] == "have" and by["opt"]["optional"] == ["Extra disc"],
              "check_list: optional files the list's maker gave a mod are offered (only those the player lacks)")
        check(by["kit"]["status"] == "unusable" and by["bad"]["status"] == "unusable", "check_list: others can't be on")
        check([c["kind"] for c in r["cant"]] == ["files", "unusable", "unusable"] and r["cant"][0]["text"],
              "check_list: what the player can't use, with its words")
        check(not r["complete"], "check_list: not complete while a mod lacks its files")
        ml.set_declined("cotm", True)
        r = ml.check_list(path)
        by = {g["id"]: g for g in r["game_mods"]}
        check(by["cotm"]["declined"] and r["cant"][0]["kind"] == "no-files", "check_list: 'I don't have it' is told")
        try:
            ml.set_declined("trip", True)
            check(False, "set_declined: only for a mod that takes files from other games")
        except ml.hodmod.PatchError:
            check(True, "set_declined: only for a mod that takes files from other games")
        mods[0].update(status="compatible", resources={"ready": True, "sources": [dict(cotm_need[0], state="ready")]})
        r = ml.check_list(path)
        by = {g["id"]: g for g in r["game_mods"]}
        check(by["cotm"]["status"] == "have" and r["plan"]["hm"]["on"]["cotm"] and "cotm" not in ml._DECLINED and
              r["plan"]["hm"]["opts"]["cotm"]["speed"] == "3",
              "check_list: once its files are there it goes on as listed (and 'don't have' is forgotten)")
        check(r["plan"]["hm"]["order"][:3] == ["cotm", "trip", "opt"], "check_list: in the list's order")
        # (a list from tools before 2026-12-06 names Custom time limit / Music zones: Enhanced Level Editor Features)
        from hodlib import levelrefs, stagetime
        elef = dict(mod("collision-shapes", "compatible"), uuid=levelrefs.ELEF_UUID, builtin=True, chosen={"speed": "2"})
        ml.HODMODS = FakeMods(mods + [elef])
        modlist.hodmod_hash = lambda f: ("ef" * 32 if f == "collision-shapes.hodmod" else H[f.split(".")[0]])             if isinstance(f, str) else hh(f)
        old = {"format": "hodlist", "format_version": 1, "tools": "0.8.1", "game_mods": [
            {"id": "time-limit", "title": "Custom time limit", "version": 1, "sha256": "ab" * 32, "options": {},
             "uuid": stagetime.LEGACY_UUID},
            {"id": "music-zones", "title": "Music zones", "version": 3, "sha256": "cd" * 32, "options": {}}]}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(old, f)
        r = ml.check_list(path)
        by = {g["id"]: g for g in r["game_mods"]}
        check(all(by[i]["status"] == "have" and by[i]["local"] == "collision-shapes" for i in ("time-limit", "music-zones"))
              and r["plan"]["hm"]["on"]["collision-shapes"] and r["plan"]["hm"]["opts"]["collision-shapes"]["speed"] == "2",
              "check_list: an older list's Custom time limit / Music zones (by uuid, or by id): Enhanced Level Editor "
              "Features on, as set here")
        ml.HODMODS = FakeMods(mods)
        r = ml.check_list(path)
        check(all(g["status"] == "missing" for g in r["game_mods"]), "check_list: ... and missing without it")
        ml.HODMODS = FakeMods(mods + [dict(elef, status="incompatible", reason="no")])
        r = ml.check_list(path)
        check(all(g["status"] == "unusable" for g in r["game_mods"]), "check_list: ... can't be on: unusable")
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)
        modlist.hodmod_hash = hh


# ---------------------------------------------------------------- UUIDs in mod lists (UUID_IDENTITY_DESIGN §7, C3)
U = {k: "%s-0000-4000-8000-%012d" % (c * 8, i) for i, (k, c) in enumerate(
    (("list", "1"), ("lvl", "2"), ("trip", "3"), ("ren", "4"), ("other", "5"), ("new", "6")))}


def test_modlist_uuid():
    g = {"id": "trip", "title": "T", "version": 1, "sha256": H["trip"], "uuid": U["trip"].upper()}
    c = {"package": 20, "chapter": 12, "title": "L", "game_sha256": H["cotm"], "pack_sha256": H["opt"], "uuid": U["lvl"]}
    base = {"format": "hodlist", "format_version": 1, "uuid": "{%s}" % U["list"], "chapters": [c], "game_mods": [g]}
    v = modlist.validate(base)
    check(v["uuid"] == U["list"] and v["chapters"][0]["uuid"] == U["lvl"] and v["game_mods"][0]["uuid"] == U["trip"],
          "modlist: the list's and each entry's uuid kept (canonical text)")
    old = modlist.validate({"format": "hodlist", "format_version": 1, "chapters": [dict(c, uuid=None)],
                            "game_mods": [{k: x for k, x in g.items() if k != "uuid"}]})
    check(old["uuid"] is None and old["chapters"][0]["uuid"] is None and old["game_mods"][0]["uuid"] is None,
          "modlist: an older list has none")
    check(v["set_code"] == old["set_code"], "modlist: uuids are not part of the set code")
    for bad in ("nope", 5, [], {"a": 1}, "00000000-0000-0000-0000-000000000000", True):
        try:
            b = modlist.validate(dict(base, uuid=bad, chapters=[dict(c, uuid=bad)], game_mods=[dict(g, uuid=bad)]))
            ok = b["uuid"] is None and b["chapters"][0]["uuid"] is None and b["game_mods"][0]["uuid"] is None and \
                len(b["chapters"]) == 1 and len(b["game_mods"]) == 1
        except modlist.ListError:
            ok = False
        check(ok, "modlist: a malformed uuid (%r) is dropped, the entry kept, never 'damaged list'" % (bad,))


def test_check_list_uuid(tmp):
    from modloader import modloader as ml
    saved = {k: getattr(ml, k) for k in ("_need_configured", "state", "packages", "HODMODS", "current_setup", "_game_id")}
    hh, ph = modlist.hodmod_hash, modlist.pack_hash
    PH = {"mine.hodchapter": "1" * 64, "old.hodchapter": "2" * 64}   # (the player's chapter files' pack hashes)

    def gmod(mid, u, sha):
        return dict(mod(mid, "compatible"), uuid=u, file=sha)
    mods = [gmod("trip", U["trip"], "t_old"), gmod("renamed", U["ren"], "r_old"), gmod("same-id", U["other"], "s_old")]
    lst = {"format": "hodlist", "format_version": 1, "tools": "", "uuid": U["list"], "chapters": [
        {"package": 21, "chapter": 13, "title": "Moved Level", "game_sha256": "a" * 64, "pack_sha256": "9" * 64,
         "uuid": U["lvl"]},
        {"package": 22, "chapter": 14, "title": "Old Level", "game_sha256": "b" * 64, "pack_sha256": "8" * 64}],
        "game_mods": [
        {"id": "trip", "title": "Trip", "version": 2, "sha256": "c" * 64, "uuid": U["trip"]},      # same uuid and id
        {"id": "ren-new", "title": "Ren", "version": 2, "sha256": "d" * 64, "uuid": U["ren"]},     # renamed here
        {"id": "same-id", "title": "S", "version": 1, "sha256": "e" * 64, "uuid": U["new"]}]}     # another mod, one id
    old_list = dict(lst, uuid=None, chapters=[], game_mods=[{"id": "same-id", "title": "S", "version": 1, "sha256": "e" * 64}])
    path, opath = os.path.join(tmp, "u.hodlist"), os.path.join(tmp, "o.hodlist")
    for p, data in ((path, lst), (opath, old_list)):
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data, f)
    st_mods = [{"id": "m1", "title": "Moved Level", "path": "mine.hodchapter", "ok": True, "exists": True,
                "uuid": U["lvl"], "installed": {"package": 30, "chapter": 20, "stages": 1}},
               {"id": "m2", "title": "Old Level", "path": "old.hodchapter", "ok": True, "exists": True, "uuid": "",
                "installed": None}]
    try:
        ml._need_configured = lambda: {"exe": "", "content_root": ""}
        ml.state = lambda: {"mods": st_mods}
        ml.packages = lambda cfg: []
        ml.HODMODS = FakeMods(mods)
        ml.current_setup = lambda cfg: ([], [], [], [])
        ml._game_id = lambda cfg: {"family": None, "build": None}
        modlist.hodmod_hash = lambda f: {"t_old": "7" * 64, "r_old": "6" * 64, "s_old": "5" * 64}[f] \
            if isinstance(f, str) else hh(f)
        modlist.pack_hash = lambda p: PH[p] if p in PH else ph(p)
        ml._DECLINED.clear()
        r = ml.check_list(path)
        ch = {c["title"]: c for c in r["chapters"]}
        check(ch["Moved Level"]["status"] == "other-version" and ch["Moved Level"]["id"] == "m1" and
              "moves from package 30, chapter 20" in ch["Moved Level"]["why"],
              "check_list: the same level by uuid in another file: another version, moved (not a second copy)")
        check({"id": "m1", "package": 21, "chapter": 13} in r["plan"]["mods"] and
              not any(o["id"] == "m1" for o in r["out"]), "check_list: planned at the listed numbers")
        check(ch["Old Level"]["status"] == "missing" and "Old Level" not in [o["title"] for o in r["out"]] and
              "another version" in ch["Old Level"]["why"],
              "check_list: an entry without a uuid: by hash, then title, as before")
        gm = {g["id"]: g for g in r["game_mods"]}
        check(gm["trip"]["status"] == "other-version" and gm["trip"]["local"] == "trip" and r["plan"]["hm"]["on"]["trip"],
              "check_list: a game mod with the same uuid in another file: another version, kept on")
        check(gm["ren-new"]["status"] == "other-version" and gm["ren-new"]["local"] == "renamed" and
              r["plan"]["hm"]["on"]["renamed"], "check_list: a game mod found by uuid under another id")
        check(gm["same-id"]["status"] == "missing" and "another mod" in gm["same-id"]["why"] and
              not r["plan"]["hm"]["on"]["same-id"], "check_list: the same id with another uuid is another mod: missing")
        check([x[1] for x in rd.rows_from_report(r)] == ["version", "missing", "version", "version", "missing"],
              "check_list: room rows from uuid matches (version / missing)")
        r = ml.check_list(opath)
        gm = {g["id"]: g for g in r["game_mods"]}
        check(gm["same-id"]["status"] == "other-version" and gm["same-id"]["local"] == "same-id",
              "check_list: an older list's game mod (no uuid): by id, as before")
        zpath = os.path.join(tmp, "z.hodlist")   # (a list with its files: Add would refuse these two, D1)
        zl = dict(lst, chapters=[], game_mods=[dict(g, file="files/%s.hodmod" % g["sha256"]) for g in lst["game_mods"][1:]])
        with zipfile.ZipFile(zpath, "w") as z:
            z.writestr("hodlist.json", json.dumps(zl))
            for g in zl["game_mods"]:
                z.writestr(g["file"], b"not read")
        r = ml.check_list(zpath, add=True)   # (FakeMods has no add: a try to add one would fail here)
        gm = {g["id"]: g for g in r["game_mods"]}
        check(gm["ren-new"]["status"] == "other-version" and gm["same-id"]["status"] == "missing" and not r["added"],
              "check_list: a listed file Add would refuse (its uuid under another id here, or its id another mod's) "
              "is not added: yours kept, or missing")
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)
        modlist.hodmod_hash, modlist.pack_hash = hh, ph


# ---------------------------------------------------------------- the room: each player tells, everyone sees
def test_room(tmp):
    from modloader import test_steamtunnel as tt
    cloud = tt.Cloud()
    hdir, gdir = os.path.join(tmp, "r_host"), os.path.join(tmp, "r_guest")
    os.makedirs(hdir)

    def export(with_files):
        p = os.path.join(hdir, "list.hodlist")
        with open(p, "wb") as f:
            f.write(b"LIST")
        return p
    reports = {"rows": [["CotM enemies", "setup"], ["Lost Chapter", "missing"]]}

    def check_fn(token):
        return {"same": False, "complete": False, "missing": 1, "titles": [], "host_code": "HOST-CODE",
                "cant": [], "rows": reports["rows"]}
    host_code = {"v": "HOST-CODE"}
    base = {"running": lambda: False, "exe": lambda: "", "toml_path": lambda: "", "launch": lambda: None}
    host = st.Online(os.path.join(tmp, "r_hd"), lambda: tt.FakeSteam(cloud, 101, "Host"),
                     dict(base, setup=lambda: (host_code["v"], {"c": [], "m": []}), export_list=export,
                          share_dir=lambda: hdir), log=lambda m: None)
    guest = st.Online(os.path.join(tmp, "r_gd"), lambda: tt.FakeSteam(cloud, 202, "Guest"),
                      dict(base, setup=lambda: ("GUEST-CODE", {"c": [], "m": []}), check_list=check_fn,
                           share_dir=lambda: gdir), log=lambda m: None)
    old = st.Online(os.path.join(tmp, "r_od"), lambda: tt.FakeSteam(cloud, 303, "Older"),
                    dict(base, setup=lambda: ("OLD-CODE", {"c": [], "m": []}), share_dir=lambda: gdir + "o"),
                    log=lambda m: None)
    for o in (host, guest, old):
        o._thread = object()
    host.host()
    host.tick()
    guest.join(st.encode_code(host.lobby))
    old.join(st.encode_code(host.lobby))
    old.check_list = None
    status = {"running": True, "signed_in": True}

    def players():
        return {p["name"]: p for p in host.state(status)["players"]}

    def run(until, secs=10.0):
        t = time.time()
        while time.time() - t < secs:
            for o in (host, guest, old):
                o.tick()
            if until():
                return True
            time.sleep(0.02)
        return False
    ok = run(lambda: players().get("Guest", {}).get("lacks"))
    p = players()
    want = ["missing: Lost Chapter", "not fully configured for play: CotM enemies"]
    check(ok and p["Guest"]["lacks"] == want, "room: the host sees what the player is missing and hasn't set up")
    seen = {x["name"]: x for x in guest.state(status)["players"]}
    check(seen["Guest"]["lacks"] == want and seen["Host"]["lacks"] is None,
          "room: every player sees it too (their own row included); the host has none")
    check(p["Older"]["lacks"] is None, "room: an older Mod Loader says nothing: no row")
    check(not any("Guest" == x["name"] for x in host.state(status)["setups"]), "room: no separate note for a player with a row")
    host_code["v"] = "NEW-CODE"   # (the host changed its setup: what was said of the old one is not shown)
    host.recheck()
    run(lambda: host.my_setup and host.my_setup[0] == "NEW-CODE", 3.0)
    check(players()["Guest"]["lacks"] is None, "room: said of an older host setup: not shown")
    host_code["v"] = "HOST-CODE"
    host.recheck()
    run(lambda: host.my_setup and host.my_setup[0] == "HOST-CODE", 3.0)
    reports["rows"] = []   # (the player chose the files and got the chapter: their next check says so)
    guest.recheck()
    guest._checked_at = float("-inf")
    ok = run(lambda: players()["Guest"]["lacks"] == [])
    check(ok, "room: once the player has it all, their row says so")
    check(any("Guest" == x["name"] for x in host.state(status)["setups"]),
          "room: an empty row (has it all) keeps the set-differs note (options, numbers, order)")
    guest.leave()
    check(guest.state(status)["room"] is None, "room: leaving forgets it")
    host.leave()
    old.leave()


# ---------------------------------------------------------------- Settings' Open in Explorer (what it opens; never run)
def test_reveal(tmp):
    from modloader import modloader as ml
    game, root = os.path.join(tmp, "g"), os.path.join(tmp, "docs")
    os.makedirs(os.path.join(game, "logs"))
    exe = os.path.join(game, "harmonyrecomp.exe")
    open(exe, "wb").close()
    save = os.path.join(root, "B13EBABEBABEBABE", ml.TITLE_ID, "00000001", "slot", "savedata.dat")
    os.makedirs(os.path.dirname(save))
    os.makedirs(os.path.join(root, "cache"))
    open(save, "wb").close()
    cfg = {"exe": exe, "content_root": root}
    check(ml.reveal_target("game", cfg) == (exe, True) and ml.reveal_target("saves", cfg) == (save, True),
          "reveal: the game's program and the save, selected")
    check(ml.reveal_target("cache", cfg) == (os.path.join(root, "cache"), False) and
          ml.reveal_target("game-logs", cfg) == (os.path.join(game, "logs"), False), "reveal: cache and game logs")

    def refused(what, c):
        try:
            ml.reveal_target(what, c)
        except ml.chapterpack.PackError as e:
            return bool(str(e))
        return False
    check(refused("saves", {"exe": exe}) and refused("game", {}) and refused("x", cfg), "reveal: says what is missing")
    shutil.rmtree(os.path.join(root, "cache"))
    check(refused("cache", cfg), "reveal: no cache folder yet: said")


def main():
    tmp = tempfile.mkdtemp(prefix="hodready_")
    try:
        test_readiness()
        test_modlist()
        test_check_list(tmp)
        test_modlist_uuid()
        test_check_list_uuid(tmp)
        test_room(tmp)
        test_reveal(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
