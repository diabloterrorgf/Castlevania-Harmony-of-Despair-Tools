"""The Android app's save zip on the PC and back (hodlib/phonesaves.py, modloader.look_phone_save, import_phone_save, export_phone_save). The zips are
made and taken by the app's own code (SaveZip.java, SaveChange.java, compiled with the JDK; without one that part is left out and said so),
and one is in the form of apps before 1.0.0. The progress is compared to the byte. No game, no device; every folder is a temporary one.

  .venv/Scripts/python.exe -I tools/modloader/test_save_from_phone.py
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [TOOLS, HERE, os.path.join(TOOLS, "recompfork")]
from hodlib import chapterpack, identity, modstores, phonesaves, saveconvert, saveremap  # noqa: E402
from modloader import modloader as ml, test_start_faults as F  # noqa: E402

PHONE, PC = phonesaves.PHONE_XUID, "E0300000ABCDEF01"
SAVE = "58410A7A/00000001/dchd_savedata/savedata.dat"
MOD, OTHER, GONE = (identity.mint() for _ in range(3))
ITEMS = [identity.mint() for _ in range(3)]
NOW = int(time.time()) // 2 * 2 - 7200
DAY = 86400
RESULTS = []


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def put(path, data, at=NOW):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    os.utime(path, (at, at))
    return path


def read(path):
    with open(path, "rb") as f:
        return f.read()


def tree(folder):
    return {os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/"): read(os.path.join(d, n)) for d, _, names in os.walk(folder) for n in names}


def save(fill, items=()):
    """A save with its own progress; with items of mods one of OpenHoD's."""
    b = bytearray(saveremap.SAVE_SIZE)
    b[100:140] = bytes([fill]) * 40
    for i in range(64):
        b[saveremap.HIGH_SCORE + 4 * i:saveremap.HIGH_SCORE + 4 * i + 4] = b"\xff" * 4
        b[saveremap.BEST_TIME + 4 * i:saveremap.BEST_TIME + 4 * i + 4] = (600000).to_bytes(4, "big")
    return saveconvert.with_items(bytes(b), items) if items else bytes(b)


def store(n):
    return modstores.encode({"level": n}, "mod", 1, 1, written="2026-12-28T00:00:00Z")


def u32(u):
    return modstores.uuid32(u)


class App:
    """The app's folder on the device, and its own code on the PC."""
    java = classes = None

    def __init__(self, top):
        self.files, self.saves = top, os.path.join(top, "OpenHoD")

    @classmethod
    def compile(cls, tmp):
        import test_android_settings as A
        if not glob.glob(r"C:\Program Files\Java\jdk-*"):
            return False
        bin_, cls.classes = A.jdk(), os.path.join(tmp, "classes")
        folder = os.path.join(TOOLS, "recompfork", "android", "java", "dev", "openhod", "app")
        subprocess.run([os.path.join(bin_, "javac.exe"), "-encoding", "UTF-8", "--release", "11", "-nowarn", "-d", cls.classes] + [os.path.join(folder, n + ".java") for n in A.PLAIN] +
                       [os.path.join(TOOLS, "recompfork", "android", "test", "SettingsTest.java")], check=True, capture_output=True)
        cls.java = os.path.join(bin_, "java.exe")
        return True

    def do(self, *args):
        r = subprocess.run([self.java, "-cp", self.classes, "dev.openhod.app.SettingsTest", "saves", self.files, *args], capture_output=True, encoding="utf-8")
        if r.returncode:
            raise RuntimeError(r.stderr)
        return r.stdout

    def play(self, fill, items, at=NOW):
        """What a phone's save folder holds after some play: the save, a mod's own, numbers, records, levels, music, a DLC, the cache."""
        put(os.path.join(self.saves, PHONE, SAVE), save(fill, items), at)
        put(os.path.join(self.saves, "hodmods", u32(MOD) + "-SAVES", PHONE, "store.json"), store(fill), at)
        put(os.path.join(self.saves, "hodmods", u32(MOD) + "-SAVES", "owner.json"), json.dumps({"uuid": MOD, "name": "Shield Rod", "id": "rod"}).encode(), at)
        put(os.path.join(self.saves, "hodmods", "store.lock"), b"")
        shared = os.path.join(self.saves, "0" * 16, "58410A7A")
        for name, n, title in (("HoDMod_12", 12, "My Cave"), ("HoDMusic_45", 45, "Songs"), ("HoDGameMod_42", 42, "Rod"), ("DLC5", 5, None)):
            put(os.path.join(shared, "00000002", name, "000info", "package%02d.dat" % n), b"PackageInfo\r\n")
            put(os.path.join(shared, "Headers", "00000002", name + ".header"), bytes(332))
            if title:
                put(os.path.join(shared, "00000002", name, "mod.json"), json.dumps({"title": title}).encode())
        put(os.path.join(self.saves, "cache", "x.bin"), b"cache")


class Pc(F.Site):
    def __init__(self, fill=1, at=NOW - DAY):
        super().__init__()
        self.save = put(os.path.join(self.content, PC, SAVE), save(fill), at)
        self.mods = os.path.join(self.content, "hodmods")

    def store(self, mod, fill, name):
        put(os.path.join(self.mods, u32(mod) + "-SAVES", PC, "store.json"), store(fill))
        put(os.path.join(self.mods, u32(mod) + "-SAVES", "owner.json"), json.dumps({"uuid": mod, "name": name, "id": "x"}).encode())

    def stores(self):
        return {k: v for k, v in tree(self.mods).items() if k.endswith("store.json")}


def refused(fn):
    try:
        fn()
    except chapterpack.PackError as e:
        return str(e)
    return ""


def test_phone_to_pc(tmp):
    """Export saves on the phone, Import a save on the PC"""
    app = App(os.path.join(tmp, "app1"))
    app.play(7, ITEMS)
    z = os.path.join(tmp, "from phone.zip")
    if app.java:
        check(app.do("export", z).isdigit(), "the app's own code makes the zip")
    else:
        phonesaves.export(app.saves, os.path.join(app.saves, PHONE, SAVE), PHONE, z)
        with zipfile.ZipFile(z, "a") as f:
            for k, b in tree(app.saves).items():
                if k.startswith("0" * 16):
                    f.writestr("OpenHoD/" + k, b)
    pc = Pc()
    pc.store(MOD, 1, "Shield Rod")
    pc.store(OTHER, 5, "Other Mod")
    before = tree(pc.content)
    r = ml.look_phone_save(pc.save, z)
    check(r["phone"] and [s["xuid"] for s in r["saves"]] == [PHONE] and r["stores"] == [{"xuid": PHONE, "name": "Shield Rod"}], "it is known as the phone's: whose save, which mods' own", r)
    one = r["saves"][0]
    check("last saved " + time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW)) in one["text"] and "NEWER" not in one["text"], "how new it is", one["text"])
    check(any("3 things" in x for x in one["lines"]), "the items of a mod this PC doesn't have are told", one["lines"])
    about = "\n".join(r["about"])
    check("My Cave" in about and "Songs" in about and "Rod" in about and "DLC" in about and about.count("Not brought in") == 4, "levels, music, mods' packages and DLC are named, none is dropped without a word", about)
    check(tree(pc.content) == before, "looking changes nothing")
    r = ml.import_phone_save(pc.save, z)
    check(read(pc.save) == read(os.path.join(app.saves, PHONE, SAVE)), "the same progress to the byte")
    check(r["backup"] and read(r["backup"]) == before["%s/%s" % (PC, SAVE)], "a copy of the save that was here is kept", r)
    now = pc.stores()
    check(now["%s-SAVES/%s/store.json" % (u32(MOD), PC)] == store(7) and now["%s-SAVES/%s/store.json" % (u32(OTHER), PC)] == store(5) and len(now) == 2,
          "the mod's own save is the phone's, another mod's stays", sorted(now))
    said = " ".join(r["notes"])
    check(r["stores"] == 1 and "Shield Rod" in said and "left as it is here: the own save data of Other Mod" in said, "both are told", said)
    backs = glob.glob(os.path.join(glob.escape(os.path.join(pc.mods, "_backups")), "*.zip"))
    check(len(backs) == 1 and backs[0] in said, "with the copy of the one it replaced", said)
    names = " ".join(tree(pc.content))
    check("My Cave" not in names and "HoDMod_12" not in names and PHONE not in names, "nothing else came in")
    left = glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), "hodphone_*"))
    check(not left, "no unpacked copy stays", left)
    return app, pc


def test_back(tmp, app, pc):
    """Export for a phone on the PC, Bring saves in on the phone"""
    put(pc.save, save(9, ITEMS[:2]), NOW + 600)                      # (played on, on the PC)
    pc.store(OTHER, 6, "Other Mod")
    put(os.path.join(pc.mods, "_chapters", PC, "chapters.json"), saveconvert.chapters_json_text(PC, {}).encode())
    put(os.path.join(pc.mods, u32(OTHER) + "-SAVES", "E0300000ABCDEF99", "store.json"), store(3))      # (another player's)
    z = os.path.join(tmp, "for phone.zip")
    r = ml.export_phone_save(pc.save, z)
    with zipfile.ZipFile(z) as f:
        names = f.namelist()
        times = {i.filename: i.date_time for i in f.infolist()}
        ch = json.loads(f.read("OpenHoD/hodmods/_chapters/%s/chapters.json" % PHONE))
    check(r["files"] == len(names) - 1 and phonesaves.TIMES in names and not any(PC in n or "E0300000ABCDEF99" in n or "0" * 16 in n or "_backups" in n for n in names),
          "only this player's, under the number the phone plays with", names)
    check(ch["xuid"] == PHONE and times["OpenHoD/%s/%s" % (PHONE, SAVE)] == time.localtime(NOW + 600)[:6], "with the time it was saved at")
    if app.java:
        q = app.do("bring", z, "ask")
        check("The ones in the zip are newer" in q, "the app asks and knows which is newer", q)
        check(app.do("bring", z, "replace").isdigit() and read(os.path.join(app.saves, PHONE, SAVE)) == read(pc.save), "on the phone: the same progress to the byte")
        got = {k: v for k, v in tree(os.path.join(app.saves, "hodmods")).items() if k.endswith("store.json")}
        check(got == {"%s-SAVES/%s/store.json" % (u32(MOD), PHONE): store(7), "%s-SAVES/%s/store.json" % (u32(OTHER), PHONE): store(6)}, "and the mods' own saves", sorted(got))
        z2 = os.path.join(tmp, "round.zip")
        app.do("export", z2)
        ml.import_phone_save(pc.save, z2)
        check(read(pc.save) == save(9, ITEMS[:2]), "and once more to the PC: unchanged")
    whole = Pc(4)
    ml.import_phone_save(whole.save, z)
    check(read(whole.save) == save(9, ITEMS[:2]), "another PC takes that zip, too")


def test_older_apps(tmp):
    """zips of apps before 1.0.0, one in a folder, HoD Tools' own game zip"""
    for what, top, times, extra in (("harmonyrecomp, no times", "harmonyrecomp/", False, {}), ("in a folder of its own", "my phone/OpenHoD/", True, {}),
                                    ("with the game", "OpenHoD/", True, {"assets/default.xex": b"x", "assets/data/stage/a": b"x"})):
        z, pc = os.path.join(tmp, "old.zip"), Pc(1, NOW + 60)
        with zipfile.ZipFile(z, "w") as f:
            if times:
                f.writestr("openhod_saves.txt", "")
            f.writestr(zipfile.ZipInfo(top + PHONE + "/" + SAVE, time.localtime(NOW)[:6]), save(8, ITEMS))
            f.writestr(top + "cache/shaders.bin", b"x")
            for k, b in extra.items():
                f.writestr(k, b)
        r = ml.look_phone_save(pc.save, z)
        text = r["saves"][0]["text"]
        check("NEWER" in text and ("or earlier" in text) == (not times), what + ": how new it is, and that yours is newer", text)
        check(bool(extra) == any("the game's own files" in a for a in r["about"]), "  the game's files are named when there are any", r["about"])
        ml.import_phone_save(pc.save, z)
        check(read(pc.save) == save(8, ITEMS), "  and in")
        at = os.path.getmtime(pc.save)
        check(abs(at - NOW) < 3 if times else at > NOW + 600, "  it counts as saved %s" % ("when the zip says" if times else "now: the zip doesn't say when"), at - NOW)


def test_more(tmp):
    """two players, mods' saves alone, a damaged one, other files"""
    real = ml.config
    z, pc = os.path.join(tmp, "two.zip"), Pc()
    with zipfile.ZipFile(z, "w") as f:
        for x, fill, at in ((PHONE, 2, NOW), ("E0300000ABCDEF55", 3, NOW - DAY)):
            f.writestr(zipfile.ZipInfo("OpenHoD/%s/%s" % (x, SAVE), time.localtime(at)[:6]), save(fill))
            f.writestr("OpenHoD/hodmods/%s-SAVES/%s/store.json" % (u32(MOD), x), store(fill))
    check([s["xuid"] for s in ml.look_phone_save(pc.save, z)["saves"]] == [PHONE, "E0300000ABCDEF55"], "two players: the newest first")
    ml.import_phone_save(pc.save, z, "E0300000ABCDEF55")
    check(read(pc.save) == save(3) and list(pc.stores().values()) == [store(3)], "the one that was picked, with their mods' saves")
    check("no save of that player" in refused(lambda: ml.import_phone_save(pc.save, z, "E030000000000000")), "a player who isn't in it")
    z = os.path.join(tmp, "stores.zip")
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("OpenHoD/hodmods/%s-SAVES/%s/store.json" % (u32(GONE), PHONE), store(4))
    was = read(pc.save)
    r = ml.import_phone_save(pc.save, z)
    check(ml.look_phone_save(pc.save, z)["saves"] == [] and r["stores"] == 1 and read(pc.save) == was and store(4) in pc.stores().values(), "mods' saves without a game save", r)
    z = os.path.join(tmp, "bad.zip")
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("OpenHoD/%s/%s" % (PHONE, SAVE), save(6)[:9000])
        f.writestr("OpenHoD/hodmods/%s-SAVES/%s/store.json" % (u32(MOD), PHONE), store(9))
    before = tree(pc.content)
    check("could not be imported" in refused(lambda: ml.import_phone_save(pc.save, z)) and tree(pc.content) == before, "a cut-off save: refused, nothing is changed")
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("OpenHoD/%s/%s" % (PHONE, SAVE), save(6))
        f.writestr("OpenHoD/hodmods/%s-SAVES/%s/store.json" % (u32(MOD), PHONE), b"damaged")
        f.writestr("OpenHoD/hodmods/../../evil.txt", b"x")
    r = ml.import_phone_save(pc.save, z)
    check(read(pc.save) == save(6) and any("can't be read and was left out" in n for n in r["notes"]), "a mod's damaged save is left out and named, the rest comes in", r["notes"])
    with zipfile.ZipFile(z, "a") as f:
        f.writestr("OpenHoD/hodmods/%s-SAVES/%s.old-20261201-120000/store.json" % (u32(GONE), PHONE), store(1))
    about = " ".join(ml.look_phone_save(pc.save, z)["about"])
    check("set aside on the phone" in about, "a mod's save that was set aside there is named", about)
    old, new = Pc(5), Pc(1)                                          # (a save of the old format with its record of numbers and a level above 32)
    os.remove(old.save)
    put(old.save, save(5))
    level = identity.mint()
    saveremap.write_snapshot(os.path.join(old.mods, "_profiles", PC, "numbers.json"), {"chapter": {level: 40}}, saveremap.sha256(save(5)))
    rec = {"cleared": [1, 0], "high_score": [777, -1], "best_time": [5000, 600000]}
    put(os.path.join(old.mods, "_chapters", PC, "chapters.json"), saveconvert.chapters_json_text(PC, {40: rec}).encode())
    s = os.path.join(tmp, "stock.zip")
    ml.config = lambda: old.cfg
    ml.export_phone_save(old.save, s)
    with zipfile.ZipFile(s) as f:
        check({"OpenHoD/hodmods/_profiles/%s/numbers.json" % PHONE, "OpenHoD/hodmods/_chapters/%s/chapters.json" % PHONE} <= set(f.namelist()), "a save of the old format: its records go along")
    ml.config = lambda: new.cfg
    ml.import_phone_save(new.save, s)
    back = os.path.join(tmp, "x.hodsave")
    saveremap.export_save(new.save, PC, os.path.join(tmp, "xd"), back)
    data, nums = saveremap.read_bundle(back)
    kept = [e for t, _v, _f, d in saveconvert.split_save(data)[1] or [] if t == saveconvert.CHUU for e in saveconvert.decode_chuu(d) if e["uuid"] == level] or \
        [r for n, r in saveconvert.read_chapters_json(os.path.join(new.mods, "_chapters", PC, "chapters.json")).items() if (nums or {}).get("chapter", {}).get(level) == n]
    check(data[100:140] == bytes([5]) * 40 and len(kept) == 1 and kept[0]["high_score"][0] == 777, "  and its progress and the level's record are here", (kept, nums))
    ml.config = lambda: pc.cfg
    h = os.path.join(tmp, "a.hodsave")
    ml.export_save(pc.save, h)
    check(ml.look_phone_save(pc.save, h) == {"phone": False} and ml.look_phone_save(pc.save, pc.save) == {"phone": False}, "a .hodsave and a savedata.dat go the usual way")
    cut = os.path.join(tmp, "cut.zip")
    put(cut, read(z)[:200])
    check(ml.look_phone_save(pc.save, cut) == {"phone": False} and "could not be imported" in refused(lambda: ml.import_save(pc.save, cut)), "a zip that isn't whole is refused")
    ml.game_running = lambda: True
    try:
        check("close the game" in refused(lambda: ml.import_phone_save(pc.save, z)), "not while the game runs")
    finally:
        ml.game_running = lambda: False
        ml.config = real


def test_newer(tmp):
    """a zip that is imported late: both sides still know which save is newer"""
    app, pc = App(os.path.join(tmp, "late")), Pc(1, NOW - DAY)
    z, z2, out = (os.path.join(tmp, n) for n in ("late1.zip", "late2.zip", "late3.zip"))
    app.play(2, ITEMS)
    phonesaves.export(app.saves, os.path.join(app.saves, PHONE, SAVE), PHONE, z)
    ml.import_phone_save(pc.save, z)                                     # (now, hours after it was saved)
    app.play(3, ITEMS, NOW + 1800)                                       # (meanwhile played on, on the phone)
    phonesaves.export(app.saves, os.path.join(app.saves, PHONE, SAVE), PHONE, z2)
    text = ml.look_phone_save(pc.save, z2)["saves"][0]["text"]
    check("NEWER" not in text and "Yours here: " + time.strftime("%Y-%m-%d %H:%M", time.localtime(NOW)) in text, "the PC: the phone's is the newer one", text)
    ml.export_phone_save(pc.save, out)
    if app.java:
        q = app.do("bring", out, "ask")
        check("THE SAVES ON THIS DEVICE ARE NEWER" in q, "the app: its own is the newer one", q)


def test_way_back(tmp):
    """back to the PC's own save after a phone import, as the notes say"""
    app, pc = App(os.path.join(tmp, "wrong")), Pc(1, NOW - DAY)
    at = os.path.getmtime(pc.save)
    app.play(4, ITEMS)
    pc.store(MOD, 9, "Shield Rod")
    was, z = tree(pc.content), os.path.join(tmp, "wrong.zip")
    phonesaves.export(app.saves, os.path.join(app.saves, PHONE, SAVE), PHONE, z)
    r = ml.import_phone_save(pc.save, z)
    note = next((n for n in r["notes"] if n.startswith("What was here of them: ")), "")
    check(note.endswith(".zip. To have it back: Mod save data, Import, and choose that file."), "the note says how", note)
    copy = note.removeprefix("What was here of them: ").split(". To have it back")[0]
    plan = ml.stores_api("import_plan", {"from": copy, "xuid": PC})["plan"]
    check([(p["uuid32"], p["name"], p["replaces"]) for p in plan] == [(u32(MOD), "Shield Rod", True)], "Import knows what it is", plan)
    ml.stores_api("import", {"from": copy, "xuid": PC, "replace": True})
    ml.import_save(pc.save, r["backup"])
    now = tree(pc.content)
    check(all(now.get(k) == v for k, v in was.items()), "the save and the mod's own are as they were", [k for k, v in was.items() if now.get(k) != v])
    check(abs(os.path.getmtime(pc.save) - at) < 3 and "NEWER" not in ml.look_phone_save(pc.save, z)["saves"][0]["text"],
          "it is as old as it was: the phone's stays the newer one", (at, os.path.getmtime(pc.save)))
    # another PC's .hodsave says when it was saved; one that doesn't (0.10.1), or says a time to come: now
    from hodlib import saveremap
    made = os.path.join(tmp, "of.hodsave")
    saveremap.export_save(pc.save, PC, os.path.join(tmp, "of-data"), made)
    for told, want in ((None, at), ("no", time.time()), (time.time() + DAY, time.time()), (True, time.time()), (float("nan"), time.time())):
        src = made
        if told is not None:
            src = os.path.join(tmp, "of2.hodsave")
            with zipfile.ZipFile(made) as a, zipfile.ZipFile(src, "w") as b:
                for n in a.namelist():
                    b.writestr(n, a.read(n) if n != "hodsave.json" else json.dumps({"version": 1, "saved": told}))
        ml.import_save(pc.save, src)
        check(abs(os.path.getmtime(pc.save) - want) < 60, "a .hodsave that says %s" % ("its time" if told is None else told), os.path.getmtime(pc.save) - want)


def main():
    tmp = tempfile.mkdtemp(prefix="phone_save_")
    shutil.rmtree(F.TOP, ignore_errors=True)
    F.TOP = os.path.join(tmp, "pcs")
    ml.game_running = lambda: False
    modstores.game_running = lambda running=None: False
    try:
        if not App.compile(tmp):
            print("SKIPPED: no JDK in C:\\Program Files\\Java: the zips are not made and taken by the app's own code")
        both = ()
        for t in (test_phone_to_pc, test_back, test_older_apps, test_more, test_newer, test_way_back):
            print("-- " + t.__doc__)
            try:
                got = t(tmp, *(both if t is test_back else ()))
                both = got or both
            except Exception:  # noqa: BLE001
                check(False, t.__name__, traceback.format_exc()[-1200:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_save_from_phone: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
