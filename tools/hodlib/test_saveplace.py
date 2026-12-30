"""Where OpenHoD's saves go (saveplace.py), and that nothing HoD Tools does to a copy takes them away. Folders in a temp folder;
the Documents folder is a stand-in too. The cases (save_place_cases.txt) are the game's own test's."""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import gamepaths, saveplace  # noqa: E402
from modloader import forkinstall as F, gamesettings as G  # noqa: E402

FAILS = []
TOP = tempfile.mkdtemp(prefix="saveplace_")
SAVE = os.path.join("B13EBABEBABEBABE", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
OWN, OLD = b"x" * 15104 + b"OHSV" + bytes(8), b"x" * 15104


def check(ok, what, got=""):
    print("  %s %s%s" % ("ok  " if ok else "FAIL", what, "" if ok else ": %r" % (got,)))
    if not ok:
        FAILS.append(what)


def w(path, data=b"a"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def tree(d):
    out = {}
    for base, _, names in os.walk(d):
        for n in names:
            with open(os.path.join(base, n), "rb") as f:
                out[os.path.relpath(os.path.join(base, n), d)] = f.read()
    return out


def put(root, what):
    if what in ("own", "old"):
        w(os.path.join(root, SAVE), OWN if what == "own" else OLD)
    elif what == "dlc":
        w(os.path.join(root, "0000000000000000", "58410A7A", "00000002", "pack", "a.bin"))
    elif what == "junk":
        w(os.path.join(root, "a.txt"))
    elif what == "lockednote":
        locked = os.path.join(os.path.dirname(os.path.dirname(root)), "locked", "user")
        w(locked)
        w(os.path.join(root, saveplace.NOTE), ("why\n%s\n" % locked).encode())
    elif what in ("note", "othernote"):
        top = os.path.dirname(os.path.dirname(root))
        if what == "othernote":
            os.makedirs(os.path.join(top, "other"))
        w(os.path.join(root, saveplace.NOTE), ("why\n%s\n" % os.path.join(top, "gone" if what == "note" else "other", "user")).encode())
    elif what == "empty":
        os.makedirs(root)
    elif what == "file":
        w(root)
    else:
        raise ValueError(what)


def test_cases():
    n = 0
    for line in open(os.path.join(HERE, "save_place_cases.txt"), encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        n += 1
        named, things, folder, why = (p.strip() for p in line.split("|"))
        top = os.path.join(TOP, "case%d" % n)
        exe, docs, old = os.path.join(top, "game"), os.path.join(top, "docs", "OpenHoD Saves"), os.path.join(top, "docs", "harmonyrecomp")
        os.makedirs(exe)
        things = things.split()
        for t in things:
            if ":" in t:
                put({"user": os.path.join(exe, "user"), "docs": docs, "olddocs": old, "middocs": os.path.join(top, "docs", "OpenHoD")}[t.split(":")[0]], t.split(":")[1])
        before = sorted(os.walk(top))
        keep, gamepaths.user_folder = gamepaths.user_folder, lambda: os.path.join(top, "docs")
        documents = "" if "nodocs" in things else gamepaths.own_folder(os.path.join(exe, "OpenHoD.exe"))
        gamepaths.user_folder = keep
        got = saveplace.choose("" if named == "-" else named, exe, documents, "ran" in things)
        want = {"docs": docs, "olddocs": old, "middocs": os.path.join(top, "docs", "OpenHoD")}.get(folder) or os.path.normpath(os.path.join(exe, folder))
        check(got[:2] == (want, why), " ".join(line.split()), got)
        check(sorted(os.walk(top)) == before, "case %d: nothing is left behind" % n)
    check(n >= 20, "cases read", n)
    fork = os.path.join(gamepaths.ROOT, "..", "HarmonyRecomp-sdk", "src", "tests", "save_place_cases.txt")
    fork = os.path.join(os.environ["HOD_FORK_TREE"], "src", "tests", "save_place_cases.txt") if os.environ.get("HOD_FORK_TREE") else fork
    if os.path.isfile(fork):   # (one list in two repositories)
        text = [open(p, encoding="utf-8").read() for p in (fork, os.path.join(HERE, "save_place_cases.txt"))]
        check(text[0] == text[1], "the game's list of cases is the same one")


def build(name, version, rule=True, extra=()):
    d = os.path.join(TOP, "builds", name)
    w(os.path.join(d, F.EXE), b"MZ" + name.encode())
    w(os.path.join(d, "openhod.json"), json.dumps({"openhod": 1, "version": version, "platform": F.buildtarget.host(), "mod_host_api": 2,
                                                   "features": ["saves-beside"] if rule else []}).encode())
    for n in extra:
        w(os.path.join(d, *n.split("/")), name.encode())
    return d


def game(name):
    d = os.path.join(TOP, name)
    w(os.path.join(d, "data", "stage", "a.bin"))
    w(os.path.join(d, "default.xex"))
    return d


def test_install(docs):
    print("-- a fresh install, updates and going back")
    b1 = build("b1", "1.0", extra=("old.dll", "user/builder.txt"))
    w(os.path.join(docs, SAVE), OLD)
    before = tree(docs)
    check([s["path"] for s in F.detect_old_saves()] == [docs], "the saves in Documents are offered", F.detect_old_saves())
    d = os.path.join(TOP, "OpenHoD")
    exe = F.install(b1, d, game("g1"))["exe"]
    user = os.path.join(d, "user")
    check(G.effective_save_folder(exe) == user and not os.path.exists(user), "saves are beside the game; no file of the builder's comes along")
    check(F.other_saves(exe) == docs, "not copied: offered again when the copy is chosen", F.other_saves(exe))
    d2 = os.path.join(TOP, "OpenHoD2")
    r = F.install(b1, d2, game("g2"), old_saves=docs)
    check(tree(os.path.join(d2, "user")) == before and tree(docs) == before, "copied when asked for; the old ones are as they were", r["notes"])
    check(F.other_saves(r["exe"]) is None, "and not offered again")
    r = F.install(b1, os.path.join(TOP, "OpenHoD3"), game("g3"), save_location="documents", old_saves=docs)
    check("your saves in %s are used" % docs in r["notes"] and tree(docs) == before, "Documents chosen: used where they are", r["notes"])
    # an update, a second one, going back: the user folder is never in it, also when a build brings a folder of that name
    w(os.path.join(user, SAVE), OWN)
    w(os.path.join(user, "hodmods", "mine.txt"), b"mine")
    mine = tree(user)
    # the saves of the OpenHoD in use come first, then those in Documents; a new copy gets the ones chosen
    said = F.detect_old_saves(exe)
    check([(s["path"], s["documents"]) for s in said] == [(user, False), (docs, True)], "an OpenHoD in use: its saves first, then Documents", said)
    new = F.install(b1, os.path.join(TOP, "OpenHoD4"), game("g4"), old_saves=said[0]["path"], old_exe=exe)
    check(tree(os.path.join(TOP, "OpenHoD4", "user")) == mine and tree(user) == mine, "a new copy goes on with them; the old ones stay", new["notes"])
    empty = F.install(b1, os.path.join(TOP, "OpenHoD5"), game("g5"))["exe"]
    check([s["path"] for s in F.detect_old_saves(empty)] == [docs], "one that was never played offers none of its own", F.detect_old_saves(empty))
    w(os.path.join(TOP, "OpenHoD5", "user", "0000000000000000", "58410A7A", "00000002", "level"), b"level")
    said = [s["path"] for s in F.detect_old_saves(empty)]
    check(said[0] == docs and not F.detect_old_saves(empty)[1]["saves"] and F.documents_used(), "one that holds only a mod's levels: real saves come first", said)
    b2 = build("b2", "1.1", extra=("new.dll", "user/builder.txt", "user/" + SAVE.replace(os.sep, "/")))
    F.apply_update(exe, b2)
    check(tree(user) == mine and os.path.isfile(os.path.join(d, "new.dll")), "an update leaves the saves alone", sorted(tree(user)))
    w(os.path.join(user, SAVE), OWN + b"later")
    later = tree(user)
    F.rollback(exe)
    check(tree(user) == later and os.path.isfile(os.path.join(d, "old.dll")), "Roll back leaves the later saves alone")
    F.apply_update(exe, b2)
    m = F._backups(d)[0]["manifest"]
    bdir = os.path.join(d, F.BACKUPS, m["stamp"])
    w(os.path.join(bdir, "files", "user", *SAVE.split(os.sep)), b"stale")
    rel = "user/" + SAVE.replace(os.sep, "/")
    m.update(replaced=m["replaced"] + [rel], added=m["added"] + ["user/hodmods/mine.txt"])
    m.pop("sizes")
    w(os.path.join(bdir, "manifest.json"), json.dumps(m).encode())
    F.rollback(exe)
    check(tree(user) == later, "a manifest that names saves changes none of them", sorted(tree(user)))
    # an update that fails in the middle
    put_ = F._put

    def breaks(src, dst):
        if dst.endswith("new.dll"):
            raise OSError("full")
        return put_(src, dst)
    F._put = breaks
    try:
        F.apply_update(exe, b2)
        check(False, "the update should have failed")
    except OSError:
        check(tree(user) == later, "an update that fails leaves the saves alone")
    finally:
        F._put = put_
    # installing onto a copy with saves is refused
    try:
        F.install(b2, d, game("g4"))
        check(False, "an install over a copy is refused")
    except F.InstallError:
        check(tree(user) == later, "an install over a copy is refused, its saves stay")
    # saves in a folder of another name inside the copy
    G.write(exe, {"harmony.save_location": "my saves"})
    w(os.path.join(d, "my saves", SAVE), OWN)
    b3 = build("b3", "1.2", extra=("my saves/" + SAVE.replace(os.sep, "/"),))
    F.apply_update(exe, b3)
    check(tree(os.path.join(d, "my saves")) == {SAVE: OWN}, "so do saves in another folder inside the copy")


def test_older(docs):
    print("-- a copy from before the rule")
    d = os.path.join(TOP, "older")
    exe = F.install(build("o1", "0.9", rule=False), d, game("g5"))["exe"]
    os.remove(os.path.join(d, gamepaths.GAME_CONFIG))
    check(G.effective_save_folder(exe) == docs, "no settings file: in Documents")
    F.apply_update(exe, build("o2", "1.0"))
    check(G.effective_save_folder(exe) == docs and 'save_location = "documents"' in open(os.path.join(d, gamepaths.GAME_CONFIG), encoding="utf-8").read(),
          "the update writes the place down, so the saves stay in sight")
    G.write(exe, {"harmony.save_location": None})
    w(os.path.join(docs, SAVE), OLD)
    check(G.effective_save_folder(exe) == os.path.join(d, "user"), "a new build put over it by hand, another build's save in Documents")
    check(G.keep_save_place(exe, docs) and G.effective_save_folder(exe) == docs, "but not once these tools have had its saves there")
    check(not G.keep_save_place(exe, docs), "a place that is named stays")
    G.write(exe, {"harmony.save_location": None})
    w(os.path.join(docs, saveplace.NOTE), ("why\n%s\n" % os.path.join(d, "user")).encode())
    check(not G.keep_save_place(exe, docs) and G.save_place(exe)[:2] == (docs, "kept"), "found there by the rule: nothing is written, so a later copy beside the game counts")
    os.remove(os.path.join(docs, saveplace.NOTE))
    G.write(exe, {"harmony.save_location": "Documents"})
    check('save_location = "documents"' in open(os.path.join(d, gamepaths.GAME_CONFIG), encoding="utf-8").read(), "Documents typed with a capital letter is that place")
    G.write(exe, {"harmony.save_location": None})
    w(os.path.join(d, "user", SAVE), OWN)
    check(not G.keep_save_place(exe, docs) and G.effective_save_folder(exe) == os.path.join(d, "user"), "saves made beside the game since are not left behind")
    shutil.rmtree(os.path.join(d, "user"))
    w(os.path.join(docs, SAVE), OWN)
    check(G.save_place(exe)[1] == "kept", "a save of OpenHoD in Documents: it stays there")


def test_candidates(docs):
    print("-- where the tools look")
    d = os.path.join(TOP, "cands")
    exe = F.install(build("c1", "1.0"), d, game("g6"))["exe"]
    w(os.path.join(docs, "0000000000000000", "58410A7A", "00000002", "p", "a"))
    got = [c["path"] for c in gamepaths.content_candidates(exe)]
    check(got == [os.path.join(d, "user")], "only this copy's folder, not another build's DLC in Documents", got)
    v = G.read(exe)
    check(v["save_in_game"] and v["save_why"] == "named", "the page knows the saves are in the game's folder", v["save_folder"])
    w(os.path.join(d, "user"))   # (a file in its place: nothing can be written there)
    v = G.read(exe)
    check((v["save_folder"], v["save_why"], v["save_wanted"]) == (docs, "notwritable", os.path.join(d, "user")), "not writable: Documents, with the reason", v["save_folder"])


def main():
    docs_top = os.path.join(TOP, "Documents")
    docs = os.path.join(docs_top, "OpenHoD Saves")
    real, gamepaths.user_folder = gamepaths.user_folder, lambda: docs_top   # (never the player's own)
    try:
        test_cases()
        for t in (test_install, test_older, test_candidates):
            shutil.rmtree(docs, ignore_errors=True)
            t(docs)
    finally:
        gamepaths.user_folder = real
        shutil.rmtree(TOP, ignore_errors=True)
    print("test_saveplace: %d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
