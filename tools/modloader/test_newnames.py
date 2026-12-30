"""OpenHoD's new names (hodlib/newnames.py, T-recomp-fork-exe-openhod): an install from before 1.0.0 (harmonyrecomp.exe, its settings
and its saves) becomes OpenHoD.exe with OpenHoD.toml through an update, once, with the old files kept; Roll back goes the way back; the
Mod Loader's saved paths follow; versions compare as they should. Everything in a temp folder with a made-up Documents.
  py -3 -I tools/modloader/test_newnames.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
tmp = tempfile.mkdtemp(prefix="newnames_")
os.environ["HOD_LOADER_DATA"] = os.path.join(tmp, "loader_data")
os.environ["HOD_PATHS_JSON"] = os.path.join(tmp, "paths.json")
from hodlib import buildtarget as B, gamepaths as G, newnames as N, savebackups as SB, saveplace  # noqa: E402
from modloader import forkinstall as F, gamesettings as S, instances as I, modloader as ml  # noqa: E402

bad = []
EXE, OLD = B.exe_names()
SAVE = os.path.join("B13EBABEBABEBABE", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
DLC = os.path.join("0000000000000000", "58410A7A", "00000002", "pack", "a.bin")
TOML = '[harmony]\nsave_location = "%s"\n[ui]\nfullscreen = true   # mine\n'


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        bad.append(what)


def w(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def r(path):
    with open(path, "rb") as f:
        return f.read().decode()


def build(name, version, program, features=("saves-beside",), more=()):
    d = os.path.join(tmp, name)
    data = b"MZ title.game_root " + name.encode()
    w(os.path.join(d, program), data)
    for n in ("SDL3.dll", "harmonyrecomp_dllSoma.dll") + tuple(more):
        w(os.path.join(d, n), b"%s of %s" % (n.encode(), name.encode()))
    w(os.path.join(d, "openhod.json"), json.dumps({"openhod": 1, "hodfork": 1, "version": version, "platform": B.host(), "features": list(features)}))
    return d


def install(name, old, place, record=True):
    """A copy as a player has it: made from the build `old`, played."""
    d = os.path.join(tmp, name)
    shutil.copytree(old, d)
    w(os.path.join(d, "assets", "data", "stage", "s.bin"))
    w(os.path.join(d, "logs", "harmonyrecomp_1.log"))
    if place:
        w(os.path.join(d, "harmonyrecomp.toml"), TOML % place)
    if record:
        w(os.path.join(d, F.RECORD), json.dumps({"build": old, "version": "v0.6.0-hod.4", "files": F._files(old, F.KEEP)}))
    return os.path.join(d, OLD)


def files(d):
    return sorted(n for n in os.listdir(d))


def fresh_documents(name):
    docs = os.path.join(tmp, name)
    os.makedirs(docs)
    G.user_folder = lambda: docs
    return docs


def versions():
    order = ["dev", "v0.6.0-hod.4", "v0.6.0-hod.22", "0.14.0-hod.1", "1.0.0-test.2", "1.0.0-test.24", "1.0.0", "1.0.1-test.1", "1.0.1", "1.1.0", "1.10.0"]
    keys = [B.version_key(v) for v in order]
    check(keys == sorted(keys) and len(set(keys)) == len(keys), "versions in their order: %s" % " < ".join(order))
    check(B.version_key("v1.0.0") == B.version_key("1.0") and B.version_key(None) == B.version_key(""), "v1.0.0 is 1.0")
    a, b, c = (build(n, v, p) for n, v, p in (("f_old", "v0.6.0-hod.99", OLD), ("f_test", "1.0.0-test.99", EXE), ("f_rel", "1.0.0", EXE)))
    got = [os.path.basename(x["folder"]) for x in F.find_builds([a, b, c], default_places=False)]
    check(got == ["f_rel", "f_test", "f_old"], "builds, newest first: %s" % got)


def beside(old, new):
    """The user's own install: saves beside the game."""
    docs = fresh_documents("docs_beside")
    w(os.path.join(docs, "harmonyrecomp", SAVE), b"another build's")
    exe = install("beside", old, "install")
    d = os.path.dirname(exe)
    w(os.path.join(d, "user", SAVE), b"my save")
    w(os.path.join(d, "hodmods", "mods.txt"), b"mods")
    w(os.environ["HOD_LOADER_DATA"] + "/config.json", json.dumps({"exe": exe, "content_root": os.path.join(d, "user"), "mine": 1}))
    check(ml.config()["exe"] == exe and G.game_exe(exe) == exe, "before: the old program is the game")
    keep = ml.game_running
    ml.game_running = lambda: False
    try:
        check(ml.fork_install_update({"build": new, "check": True})["order"] == "newer" and os.path.isfile(exe), "1.0.0 is newer; looking changes nothing")
        got = ml.fork_install_update({"build": new})
        now = os.path.join(d, EXE)
        check(got["exe"] == now and os.path.isfile(now) and not os.path.exists(exe), "the update puts %s in the old program's place" % EXE)
        check(r(os.path.join(d, B.CONFIG)) == TOML % "install" and r(os.path.join(d, "harmonyrecomp.toml.old")) == TOML % "install" and
              not os.path.exists(os.path.join(d, "harmonyrecomp.toml")), "the settings are in OpenHoD.toml, to the letter; the old file is kept")
        check(r(os.path.join(d, "user", SAVE)) == "my save" and r(os.path.join(d, "hodmods", "mods.txt")) == "mods" and not os.path.exists(os.path.join(docs, B.SAVES)),
              "saves beside the game and the mods stay; the other build's saves in Documents are left alone")
        check(len(got["taken"]) == 1 and "OpenHoD.toml" in got["taken"][0], "the player is told: %s" % got["taken"])
        saved = json.load(open(os.environ["HOD_LOADER_DATA"] + "/config.json"))
        check(saved == {"exe": now, "content_root": os.path.join(d, "user"), "mine": 1} and ml.config()["exe"] == now, "the Mod Loader's saved path follows")
        check(S.effective_save_folder(now) == os.path.join(d, "user") and S.config_path(now) == os.path.join(d, B.CONFIG), "saves and settings are found")
        # once: deleted settings don't come back from the old file
        os.remove(os.path.join(d, B.CONFIG))
        check(N.take_over(now) == [] and not os.path.exists(os.path.join(d, B.CONFIG)), "taken over once only")
        S.write(now, {"harmony.save_location": "install", "ui.fullscreen": False})
        # back, and forth again
        back = ml.fork_install_update({"action": "rollback"})
        check(back["exe"] == exe and os.path.isfile(exe) and not os.path.exists(now) and "note" not in back, "Roll back brings the old program back")
        text = r(os.path.join(d, "harmonyrecomp.toml"))
        check("fullscreen = false" in text and not os.path.exists(os.path.join(d, B.CONFIG)) and ml.config()["exe"] == exe,
              "with today's settings under the old name, and the Mod Loader follows")
        ml.fork_install_update({"build": new})
        check(r(os.path.join(d, B.CONFIG)) == text and ml.config()["exe"] == now and r(os.path.join(d, "user", SAVE)) == "my save", "and the update again")
    finally:
        ml.game_running = keep


def documents(old, new):
    """An install that keeps its saves in Documents."""
    docs = fresh_documents("docs_own")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"my save")
    w(os.path.join(was, DLC), b"dlc")
    w(os.path.join(was, "cache", "shaders.bin"), b"big")
    exe = install("documents", old, "documents", record=False)   # (copied by hand: no record of what the build brought)
    d = os.path.dirname(exe)
    paths = {"exe": exe, "content_root": was}
    check(S.effective_save_folder(exe) == was and G.current_paths(paths) == paths, "before: the old folder in Documents")
    F.apply_update(exe, new)
    exe2 = os.path.join(d, EXE)
    check(not os.path.exists(exe) and r(os.path.join(now, SAVE)) == "my save" and r(os.path.join(now, DLC)) == "dlc" and not os.path.exists(os.path.join(now, "cache")),
          "the saves and DLC are in Documents\\OpenHoD Saves, without the cache")
    check(r(os.path.join(was, SAVE)) == "my save" and files(docs) == sorted([B.SAVES, "harmonyrecomp"]), "the old folder stays, nothing half is left")
    check(S.effective_save_folder(exe2) == now and G.current_paths(paths) == {"exe": exe2, "content_root": now}, "the tools find the new folder, from old saved paths too")
    w(os.path.join(now, SAVE), b"played on")
    F.rollback(exe2)
    check(S.effective_save_folder(exe) == now and r(os.path.join(now, SAVE)) == "played on", "Roll back: the old program reads the saves of today")
    F.apply_update(exe, new)
    check(S.effective_save_folder(exe2) == now and r(os.path.join(now, SAVE)) == "played on", "and the new one after it")


def by_hand(old, new):
    """The new program beside the old settings, before anything was taken over: the tools and the game see the same files."""
    docs = fresh_documents("docs_hand")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"s")
    exe = install("hand", old, "documents")
    d = os.path.dirname(exe)
    os.rename(exe, os.path.join(d, EXE))
    exe = os.path.join(d, EXE)
    check(S.config_path(exe) == os.path.join(d, "harmonyrecomp.toml") and S.effective_save_folder(exe) == was, "until then the old settings and saves are used")
    S.write(exe, {"ui.fullscreen": False})
    real = shutil.copytree
    shutil.copytree = lambda *a, **k: (_ for _ in ()).throw(OSError("the drive is full"))
    try:
        said = ""
        try:
            N.take_over(exe)
        except OSError as e:
            said = str(e)
    finally:
        shutil.copytree = real
    check("full" in said and S.effective_save_folder(exe) == was and files(docs) == ["harmonyrecomp"], "no room: the old saves are used on")
    check(len(N.take_over(exe)) == 1 and S.effective_save_folder(exe) == now and "fullscreen = false" in r(os.path.join(d, B.CONFIG)), "the next start does it")
    # a download unzipped over the old folder: the old program still lies there
    w(os.path.join(d, OLD), b"MZ old")
    check(G.game_exe(os.path.join(d, OLD)) == exe and G.game_exe(exe) == exe, "both programs in one folder: OpenHoD.exe is the game")
    os.remove(os.path.join(d, OLD))
    # an older program beside it keeps the old names
    older = install("older", old, "documents")
    check(N.take_over(older) == [] and S.config_path(older).endswith("harmonyrecomp.toml") and S.effective_save_folder(older) == was, "an older copy keeps its own names")
    # instances
    folder = I.prepare(os.path.join(tmp, "data"), 2, exe, now, False)
    check(os.path.isfile(os.path.join(folder, B.CONFIG)) and "--app.config_file=" + os.path.join(folder, B.CONFIG) in I.start_cmd([exe], folder), "an instance has OpenHoD.toml")


def game_in_documents(old, new):
    """The game itself in Documents\\OpenHoD, other files in the save folder, and a save folder named by its path."""
    docs = fresh_documents("docs_game")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"my save")
    exe = install(os.path.join("docs_game", "OpenHoD"), old, "documents")
    F.apply_update(exe, new)
    exe = os.path.join(docs, "OpenHoD", EXE)
    check(os.path.isfile(exe) and S.effective_save_folder(exe) == now and r(os.path.join(now, SAVE)) == "my save" and
          files(docs) == ["OpenHoD", B.SAVES, "harmonyrecomp"], "the game in Documents\\OpenHoD: the saves have a folder of their own beside it")
    shutil.rmtree(os.path.join(docs, "OpenHoD"))
    check(r(os.path.join(now, SAVE)) == "my save", "that copy deleted: the saves are still there")
    for p in (now, was, os.path.join(now, "OpenHoD")):
        said = ""
        try:
            F._check_dest(p if p != now else os.path.join(now, "new"), [])
        except F.InstallError as e:
            said = str(e)
        check("folder for saves" in said or "not empty" in said, "no copy of the game goes into %s" % os.path.relpath(p, docs))
    for name in B.OLD_SAVES:   # (a copy with its saves between its own files: the saves are taken, the game is not)
        docs = fresh_documents("docs_mixed_" + name)
        now, both = os.path.join(docs, B.SAVES), os.path.join(docs, name)
        exe = install(os.path.join("docs_mixed_" + name, name), old, "documents")
        w(os.path.join(both, SAVE), b"my save")
        w(os.path.join(both, "hodmods", "numbers.json"), b"n")
        w(os.path.join(tmp, "mixed_" + name, EXE), b"MZ")
        w(os.path.join(tmp, "mixed_" + name, "openhod.json"), json.dumps({"openhod": 1, "features": ["saves-beside"]}))
        w(os.path.join(tmp, "mixed_" + name, B.CONFIG), TOML % "documents")
        fresh = os.path.join(tmp, "mixed_" + name, EXE)
        check(len(N.take_over(fresh)) == 1 and S.effective_save_folder(fresh) == now and files(now) == ["B13EBABEBABEBABE", "hodmods"] and
              r(os.path.join(now, SAVE)) == "my save" and os.path.isfile(exe) and r(os.path.join(both, SAVE)) == "my save",
              "the game and saves in Documents\\%s: the saves alone are copied" % name)
    docs = fresh_documents("docs_junk")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"my save")
    w(os.path.join(now, "download.zip"), b"zip")
    exe = install("junk", old, "documents")
    got = F.apply_update(exe, new)
    exe = os.path.join(os.path.dirname(exe), EXE)
    check(S.effective_save_folder(exe) == was and "other files are in" in got.get("note", "") and "your saves could not" in got["note"] and files(now) == ["download.zip"],
          "other files in the new folder: the old saves are used on, and it is said: %s" % got.get("note"))
    docs = fresh_documents("docs_named")
    was = os.path.join(docs, "harmonyrecomp")
    w(os.path.join(was, SAVE), b"my save")
    exe = install("named", old, was.replace("\\", "/"))
    F.apply_update(exe, new)
    exe = os.path.join(os.path.dirname(exe), EXE)
    check(S.effective_save_folder(exe) == was and N.take_over(exe) == [] and files(docs) == ["harmonyrecomp"], "a save folder named by its path stays")


def two_copies(old, new):
    """Two copies with their saves in Documents: the one updated later doesn't get the other's saves."""
    docs = fresh_documents("docs_two")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"first day")
    exe, first = install("two_later", old, "documents"), install("two_first", old, "documents")
    F.apply_update(first, new)
    check(r(os.path.join(now, SAVE)) == "first day", "the first copy has its saves in the new folder")
    w(os.path.join(was, SAVE), b"weeks later")
    got = F.apply_update(exe, new)
    exe = os.path.join(os.path.dirname(exe), EXE)
    check(S.effective_save_folder(exe) == was and r(os.path.join(was, SAVE)) == "weeks later" and "goes on with its saves" in got.get("note", ""),
          "the other goes on with its own, and says so: %s" % got.get("note"))
    check(r(os.path.join(now, SAVE)) == "first day" and S.effective_save_folder(os.path.join(tmp, "two_first", EXE)) == now, "the first one's are as they were")
    check("fullscreen = true   # mine" in r(os.path.join(tmp, "two_later", B.CONFIG)), "its other settings came along")


def new_copy(new):
    """A new copy with Documents chosen takes the older game's saves at once, not at its first start."""
    docs = fresh_documents("docs_new")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"my save")
    w(os.path.join(tmp, "gd", "data", "stage", "s.bin"))
    got = F.install(new, os.path.join(tmp, "new_copy"), os.path.join(tmp, "gd"), save_location="documents")
    check(r(os.path.join(now, SAVE)) == "my save" and r(os.path.join(was, SAVE)) == "my save" and S.effective_save_folder(got["exe"]) == now and
          any("were copied to" in n for n in got["notes"]), "a new copy with Documents: the saves are there before its first start")


def dlc_first(new):
    """DLC that HoD Tools unpacks before the first start doesn't make a folder look as if it had saves."""
    docs = fresh_documents("docs_dlc")
    was, mine = os.path.join(docs, "harmonyrecomp"), os.path.join(tmp, "dlc_copy", "user")
    w(os.path.join(was, SAVE), b"my save")
    w(os.path.join(was, DLC), b"older game's")
    exe = F.install(new, os.path.join(tmp, "dlc_copy"), os.path.join(tmp, "gd"), save_location="install")["exe"]
    placed = os.path.join(mine, DLC.replace("pack", "placed"))
    w(placed, b"placed")
    w(os.path.join(mine, DLC), b"placed too")
    check(saveplace.only_dlc(mine) and F.other_saves(exe) == was, "beside the game with DLC alone: the saves in Documents are still offered")
    S.copy_saves(was, mine)
    check(r(os.path.join(mine, SAVE)) == "my save" and r(placed) == "placed" and files(os.path.dirname(mine)).count("user") == 1 and
          not [n for n in files(os.path.dirname(mine)) if n.startswith("user.")] and r(os.path.join(was, SAVE)) == "my save", "and copied: the DLC stays")
    check(not saveplace.only_dlc(mine) and F.other_saves(exe) is None, "with a save in it nothing is offered any more")
    # Documents, and the old saves can't be taken over: the DLC doesn't go into the older game's folder
    docs = fresh_documents("docs_dlc2")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"my save")
    w(os.path.join(now, "download.zip"), b"z")
    exe = F.install(new, os.path.join(tmp, "dlc_copy2"), os.path.join(tmp, "gd"), save_location="documents")["exe"]
    check(S.effective_save_folder(exe) == was and F.place_dlc(exe) == "", "no DLC: nothing is said")
    os.remove(os.path.join(now, "download.zip"))
    check(len(N.take_over(exe)) == 1 and S.effective_save_folder(exe) == now, "the next start takes the saves over")


def chosen_saves(new):
    """Saves chosen by hand for a new copy with Documents, where the older game has only DLC: they go to the new folder, with that DLC."""
    docs = fresh_documents("docs_chosen")
    was, now, mine = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES), os.path.join(tmp, "chosen")
    w(os.path.join(was, DLC), b"dlc")
    w(os.path.join(mine, SAVE), b"chosen")
    F.install(new, os.path.join(tmp, "chosen_copy"), os.path.join(tmp, "gd"), save_location="documents", old_saves=mine)
    check(r(os.path.join(now, SAVE)) == "chosen" and r(os.path.join(now, DLC)) == "dlc" and files(was) == ["0000000000000000"] and r(os.path.join(mine, SAVE)) == "chosen",
          "saves chosen by hand go to the new folder; the older game's stays as it is")


def put_back(old, new):
    """The save as it was before the Level Editor's Play goes where that game's saves are now, and never into another copy's folder."""
    name = os.path.dirname(SAVE).replace("\\", "/")
    found = lambda root: [(name, os.path.join(root, os.path.dirname(SAVE)))] if os.path.isfile(os.path.join(root, SAVE)) else []

    class Mods:   # (HODMODS.backup_saves)
        def backup_saves(self, cfg, why):
            d = os.path.join(SB.folder(data), "before_play")
            shutil.copytree(cfg["content_root"], d)
            return d

    for what in ("moved", "other"):
        docs, data = fresh_documents("docs_play_" + what), os.path.join(tmp, "play_" + what)
        was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
        w(os.path.join(was, SAVE), b"mine")
        exe = install("play_copy_" + what, old, "documents")
        if what == "other":
            w(os.path.join(now, SAVE), b"another copy's")
        SB.play_begin(Mods(), {"exe": exe, "content_root": was}, data, found(was))
        w(os.path.join(was, SAVE), b"what the test level did")
        F.apply_update(exe, new)   # (the taking over, before the save was put back)
        if what == "moved":
            check(r(os.path.join(now, SAVE)) == "what the test level did", "an update before the put-back takes the test's save along")
        real, G.detect = G.detect, lambda: {"content_root": now}   # (the game chosen in the Mod Loader now)
        try:
            got = SB.play_restore(data, found, late=False)
        finally:
            G.detect = real
        if what == "moved":
            check(got and got["restored"] and r(os.path.join(now, SAVE)) == "mine", "a Play during which the saves moved: put back where they are now")
        else:
            check(got and r(os.path.join(was, SAVE)) == "mine" and r(os.path.join(now, SAVE)) == "another copy's", "another copy chosen meanwhile: its save is left alone, the right one put back")


def play_first(old, new):
    """HoD Tools puts a Play's waiting save back before it updates a copy, so the taking over takes the right one."""
    docs, data = fresh_documents("docs_first"), ml.DATA
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    name = os.path.dirname(SAVE).replace("\\", "/")
    w(os.path.join(was, SAVE), b"mine")
    exe = install("play_first", old, "documents")
    w(os.environ["HOD_LOADER_DATA"] + "/config.json", json.dumps({"exe": exe, "content_root": was}))
    backup = os.path.join(SB.folder(data), "before_play")
    w(os.path.join(backup, SAVE), b"mine")
    w(os.path.join(SB.folder(data), SB.PENDING), json.dumps({"id": "p", "backup": backup, "content_root": was, "folders": [name], "pid": 1, "time": 0, "mod_data": []}))
    w(os.path.join(was, SAVE), b"what the test level did")
    keep, ml.game_running = ml.game_running, lambda: False
    try:
        ml.fork_install_update({"build": new, "check": True})
        check(r(os.path.join(was, SAVE)) == "what the test level did", "looking for an update changes nothing")
        ml.fork_install_update({"build": new})
    finally:
        ml.game_running = keep
    check(r(os.path.join(now, SAVE)) == "mine" and r(os.path.join(was, SAVE)) == "mine" and not SB.play_pending(data), "a waiting save is put back before the update takes the saves over")


def documents_later(new):
    """Documents chosen later in Game settings, with the player's saves copied along, while the older game has saves there."""
    for blocked in (False, True):
        docs = fresh_documents("docs_later_%d" % blocked)
        was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
        w(os.path.join(was, SAVE), b"older game's")
        exe = F.install(new, os.path.join(tmp, "later_%d" % blocked), os.path.join(tmp, "gd"), save_location="install")["exe"]
        mine = os.path.join(os.path.dirname(exe), "user")
        w(os.path.join(mine, SAVE), b"mine")
        if blocked:
            w(os.path.join(now, "download.zip"), b"z")
        w(os.environ["HOD_LOADER_DATA"] + "/config.json", json.dumps({"exe": exe, "content_root": mine}))
        keep, ml.game_running = ml.game_running, lambda: False
        try:
            note = ml.game_settings_save({"harmony.save_location": "documents"}, copy_saves=True)["note"]
        finally:
            ml.game_running = keep
        root = json.load(open(os.environ["HOD_LOADER_DATA"] + "/config.json"))["content_root"]
        if blocked:
            check("not copied" in note and S.effective_save_folder(exe) == was == root and r(os.path.join(was, SAVE)) == "older game's" and r(os.path.join(mine, SAVE)) == "mine",
                  "they can't be copied: said, nothing changed: %s" % note)
        else:
            check("copied to" in note and r(os.path.join(now, SAVE)) == "mine" and S.effective_save_folder(exe) == now == root and N.take_over(exe) == [] and
                  r(os.path.join(was, SAVE)) == "older game's", "the player's own saves count, not the older game's: %s" % note)


def documents_later_elsewhere(old, new):
    """The same for an older program, and for the older game's folder typed as a path: they read that folder, so nothing goes to the new one."""
    for what, build_dir, name in (("older", old, OLD), ("path", new, EXE)):
        docs = fresh_documents("docs_elsewhere_" + what)
        was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
        w(os.path.join(was, SAVE), b"older game's")
        d = os.path.join(tmp, "elsewhere_" + what)
        shutil.copytree(build_dir, d)
        exe, mine = os.path.join(d, name), os.path.join(d, "user")
        S.write(exe, {"harmony.save_location": "install"})
        w(os.path.join(mine, SAVE), b"mine")
        w(os.environ["HOD_LOADER_DATA"] + "/config.json", json.dumps({"exe": exe, "content_root": mine}))
        keep, ml.game_running = ml.game_running, lambda: False
        try:
            note = ml.game_settings_save({"harmony.save_location": "documents" if what == "older" else was}, copy_saves=True)["note"]
        finally:
            ml.game_running = keep
        root = json.load(open(os.environ["HOD_LOADER_DATA"] + "/config.json"))["content_root"]
        check("not copied" in note and not os.path.exists(now) and os.path.normcase(root) == os.path.normcase(was) and S.effective_save_folder(exe) == was,
              "%s: the folder it reads, nothing copied elsewhere" % what)


def held(old, new):
    """A file of the fresh copy is held for a moment: the last rename is tried again."""
    docs = fresh_documents("docs_held")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    w(os.path.join(was, SAVE), b"s")
    real, tries = os.rename, []

    def rename(a, b):
        if ".part-" in a and b == now:
            tries.append(a)
            if len(tries) < 4:
                raise PermissionError("held")
        real(a, b)
    os.rename = rename
    try:
        got = N.take_saves()
    finally:
        os.rename = real
    check(got == now and len(tries) == 4 and r(os.path.join(now, SAVE)) == "s" and files(docs) == [B.SAVES, "harmonyrecomp"], "a held file: tried again until it goes")


def moved():
    """A tool that was started before an update (the Level Editor)."""
    docs = fresh_documents("docs_moved")
    was, now = os.path.join(docs, "harmonyrecomp"), os.path.join(docs, B.SAVES)
    real, G.detect = G.detect, lambda: {"content_root": now}
    try:
        check(G.saves_moved(was) == now and G.saves_moved(now) is None and G.saves_moved(os.path.join(tmp, "else")) is None and G.saves_moved(None) is None,
              "it sees that the saves have another folder now")
    finally:
        G.detect = real


def main():
    try:
        old = build("b_old", "v0.6.0-hod.4", OLD, more=("harmonyrecomp.map",))
        new = build("b_new", "1.0.0", EXE, more=("OpenHoD.map",))
        versions()
        beside(old, new)
        documents(old, new)
        by_hand(old, new)
        game_in_documents(old, new)
        two_copies(old, new)
        new_copy(new)
        dlc_first(new)
        chosen_saves(new)
        put_back(old, new)
        play_first(old, new)
        documents_later(new)
        documents_later_elsewhere(old, new)
        held(old, new)
        moved()
        check(B.is_program("x/" + EXE) and B.is_program("x/" + OLD) and not B.is_program("x/HoD Tools.exe"), "both names are the game's program")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(bad) if bad else "all checks passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
