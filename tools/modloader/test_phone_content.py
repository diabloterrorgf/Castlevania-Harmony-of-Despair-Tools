"""Chapters and music packs in the phone's Mod Loader (phone_content.py) on the PC, as test_phone.py does it for mods: the
archive the app carries, a made-up app folder, one Python that takes the commands. The chapters and tracks are made here.

  py -3 -I tools/modloader/test_phone_content.py [--game GAME-DATA] [--dlc FOLDER] [--stamp openhod.json] [--keep FOLDER]
Needs numpy and Pillow, as the app has them. Skips when the game's files are not in this checkout or the main one."""
import argparse
import glob
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]   # tools first: "modloader" is the package
import test_phone as T  # noqa: E402
import phone_content  # noqa: E402
import phone_tools  # noqa: E402  (test_phone puts its folder on the path)

check = T.check
# As test_phone's, and "PATCH": soundtracks are "made" without a game (one short tone per track), a file that says so counts as it.
LOOP = '''import json, sys, time
sys.path.insert(0, sys.argv[1])
import phone
def patch():
    import numpy
    from hodlib import rommusic as R
    real = R.open_rom
    class Rom:
        code = "A2CE"
        name = kind = path = ""
        def __enter__(self): return self
        def __exit__(self, *a): pass
    def open_rom(path, code=None):
        with open(path, "rb") as f:
            return Rom() if f.read().endswith(b"the game") else real(path, code)
    def render_track(rom, t, p):
        time.sleep(0.3)
        n = 4410
        return {"pcm": numpy.zeros((n, t["channels"]), "<i2"), "rate": t["rate"], "channels": t["channels"], "loop_start": 0,
                "loop_length": 0, "seconds": n / t["rate"], "report": {}}
    R.open_rom, R.render_track = open_rom, render_track
KEPT = []
def patch_install():   # (an install that fails after everything was looked at; asked again: the real one is back)
    from hodlib import chapterpack
    if KEPT:
        chapterpack.install = KEPT.pop()
        return
    KEPT.append(chapterpack.install)
    def fails(*_a, **_k):
        raise chapterpack.PackError("the test lets it fail")
    chapterpack.install = fails
def patch_adopt():   # (the same for the write that makes an installed level one of the list)
    import phone_content
    if KEPT:
        phone_content.Content.adopt = KEPT.pop()
        return
    KEPT.append(phone_content.Content.adopt)
    def fails(*_a):
        raise OSError(28, "No space left on device")
    phone_content.Content.adopt = fails
for line in sys.stdin:
    line = json.loads(line)
    if line[1].startswith("PATCH"):
        {"PATCH": patch, "PATCH_INSTALL": patch_install, "PATCH_ADOPT": patch_adopt}[line[1]]()
        print("ANSWER " + json.dumps({"ok": True, "text": ""}), flush=True)
    else:
        print("ANSWER " + phone.run(*line), flush=True)
'''


def chapter(tmp, name, title, uuid, set_data=b"set", recipe=None, **manifest):
    """A .hodchapter with the least a chapter holds."""
    from hodlib import chapterpack, customenemies
    from hodlib.stage import StageDef
    top = tempfile.mkdtemp(dir=tmp)
    built = os.path.join(top, "built")
    stage = StageDef("stage31_99", "map31_99", 31, chapterpack.text_bank(31), 0, 0, 0, 0, "BGM_1_1", "")
    files = {"000info/package31.dat": b"PackageInfo\r\n", "data/stage/stage31_def.dat": stage.serialize(), "data/stage/map31_99.dds": b"dds",
             "data/stage/stage31_99_hit.hit2": b"hit", "data/stage/stage31_99_set.dat": set_data}
    if recipe:
        files[customenemies.RECIPE] = json.dumps(recipe).encode()
    for n, data in files.items():
        p = os.path.join(built, *n.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    header = os.path.join(top, "h.header")
    with open(header, "wb") as f:
        f.write(b"\0" * chapterpack.HEADER_SIZE)
    out = os.path.join(tmp, name)
    chapterpack.export_package(built, header, out, dict({"title": title, "package": 31, "stage": "stage31_99", "map": "map31_99",
                                                         "titles": {"en": title}, "author": "me", "uuid": uuid}, **manifest))
    return out


def track(cue, frames=4410):
    import numpy
    from hodlib import rommusic
    r = {"pcm": numpy.zeros((frames, 2), "<i2"), "rate": 22050, "channels": 2, "loop_start": 0, "loop_length": 0}
    return rommusic.track_bank(cue, r)


def music(tmp, name, title, uuid, cues, frames=4410):
    from hodlib import musicpack
    banks = {c: track(c, frames) for c in cues}
    out = os.path.join(tmp, name)
    musicpack.write_hodmusic(out, {"title": title, "uuid": uuid}, [
        {"cue": c, "title": c.title(), "seconds": 0.2, "rate": 22050, "channels": 2, "codec": "PCM", "loop": False} for c in cues], banks, {})
    return out


UUIDS = ["0c0e0000-0000-4000-8000-%012d" % n for n in range(20)]


def main():
    top = T.main_checkout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    ap.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    ap.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train12", "openhod.json"))
    ap.add_argument("--keep", help="leave the files made here in this folder (for the emulator)")
    ap.add_argument("--only", help="one part of the test, by its function's name")
    a = ap.parse_args()
    if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(a.stamp)):
        print("skip: the game's files or an OpenHoD build are not in this checkout")
        return 0
    T.LOOP = LOOP
    with tempfile.TemporaryDirectory(prefix="phonec_") as tmp:
        T.tell_letters_apart(tmp)
        tools = os.path.join(tmp, "tools_unpacked")
        phone_tools.make(os.path.join(tmp, "tools.zip"))
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(tools)
        app, made = os.path.join(tmp, "app"), a.keep or os.path.join(tmp, "made")
        os.makedirs(made, exist_ok=True)
        T.app_folder(app, a.game, a.dlc, a.stamp)
        phone = T.Phone(app, tools, python=("-I",))
        try:
            for part in (chapters, cut_off, many, packs, soundtrack, folder_soundtrack, others, from_a_save):
                if a.only in (None, part.__name__):
                    part(made, app, phone)
            if a.only in (None, "without_dlc"):
                without_dlc(app, phone)
        finally:
            phone.close()
        if T.FAILS:
            with open(phone.log, encoding="utf-8") as f:
                print(f.read()[-6000:])
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


class App:
    def __init__(self, app):
        self.app = app
        self.data = os.path.join(app, "modloader")
        self.packages = os.path.join(app, "OpenHoD", T.DLC, "00000002")

    def shown(self, kind="chapters"):
        with open(os.path.join(self.data, "content.json"), encoding="utf-8") as f:
            return json.load(f)[kind]

    def row(self, title, kind="chapters"):
        return next((r for r in self.shown(kind) if r["title"] == title), None)

    def folders(self, start="HoDMod_"):
        return sorted(os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(self.packages), start + "*")))

    def files(self, folder):
        p = os.path.join(self.data, folder)
        return sorted(f for f in os.listdir(p) if os.path.isfile(os.path.join(p, f))) if os.path.isdir(p) else []

    def changed(self):
        return os.path.exists(os.path.join(self.data, "changed"))

    def copies(self, *paths):
        """What the app hands over: copies of its own, with the files' real names."""
        cache = os.path.join(os.path.dirname(self.app), "cache")
        os.makedirs(cache, exist_ok=True)
        out = []
        for n, p in enumerate(paths):
            out.append({"path": shutil.copy(p, os.path.join(cache, "chosen-%d%s" % (n, os.path.splitext(p)[1]))), "name": os.path.basename(p)})
        return json.dumps({"files": out})

    def cache(self):
        return os.listdir(os.path.join(os.path.dirname(self.app), "cache"))


def chapters(made, app, phone):
    at = App(app)
    one = chapter(made, "one.hodchapter", "Castle one", UUIDS[1])
    r = phone("add", one)
    row = at.row("Castle one")
    check(r["ok"] and row and row["on"] and row["chapter"] == 12 and not row["problem"] and os.path.exists(one),
          "a chapter is added and in the game as chapter 12; the player's file stays")
    check(at.folders() and at.changed(), "its package is there, and the start is prepared again")
    r = phone("prepare")
    check(r["ok"] and not at.changed(), "the start is prepared with it")
    before = at.folders()
    r = phone("take_out", row["id"])
    check(r["ok"] and not at.folders() and at.row("Castle one")["on"] is False and at.files("mods"), "taken out: it stays on the list")
    check(phone("prepare")["ok"], "prepared without it")
    r = phone("put_in", row["id"])
    check(r["ok"] and at.folders() == before and at.row("Castle one")["chapter"] == 12, "and in again at the same number")

    two = chapter(made, "two.hodchapter", "Castle two", UUIDS[2])
    r = phone("add", two)
    check(r["ok"] and at.row("Castle two")["chapter"] == 13, "a second one takes the next number")
    newer = chapter(made, "one new.hodchapter", "Castle one, new", UUIDS[1], set_data=b"set 2")
    r = phone("add", newer)
    row2 = at.row("Castle one, new")
    folder = os.path.join(at.packages, before[0], "data", "stage")
    with open(glob.glob(os.path.join(glob.escape(folder), "*_set.dat"))[0], "rb") as f:
        now = f.read()
    check(r["ok"] and "updated" in r["text"] and row2 and row2["id"] == row["id"] and row2["chapter"] == 12 and now == b"set 2"
          and len(at.shown()) == 2 and at.files("mods") == ["one new.hodchapter", "two.hodchapter"],
          "a newer version takes the old one's place, and the old file is gone")
    r = phone("add", newer)
    check(r["ok"] and len(at.shown()) == 2 and at.row("Castle one, new")["chapter"] == 12 and len(at.files("mods")) == 2,
          "the same file again changes nothing")

    # Android ends the process in the middle of an update: before the new one is in the game, and after
    def cut_off(installed):
        path = os.path.join(at.data, "mods.json")
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
        e = next(x for x in entries if x["id"] == row["id"])
        now, other = e["path"], os.path.join(at.data, "mods", "other.hodchapter")
        shutil.copy(one, other)
        e["replaces"] = dict(e, path=other if installed else now)
        e["path"] = now if installed else other
        with open(path, "w", encoding="utf-8") as f:
            json.dump(entries, f)
        phone("take_out", at.row("Castle two")["id"])
        phone("put_in", at.row("Castle two")["id"])
        with open(path, encoding="utf-8") as f:
            e = next(x for x in json.load(f) if x["id"] == row["id"])
        return e["path"] == now and "replaces" not in e and at.files("mods") == sorted([os.path.basename(now), "two.hodchapter"])
    check(cut_off(False), "an update cut off before the new version was in: the old one is back")
    check(cut_off(True), "cut off after it: the new one stays, the old file goes")

    from hodlib.stage import SetFile
    # a copy of one of the game's own enemies has no code: the game reads its settings and its AI from baseclones.txt
    ai = {"mode": "replace", "level": "lua", "lua": 'local enemy = hod.enemy("copy")\n\nenemy.states.walk = function(me)\n  me:patrol(40)\nend\n'}
    r = phone("add", chapter(made, "copies.hodchapter", "Copies", UUIDS[15], set_data=SetFile().serialize(), recipe={"version": 1, "enemies": [
        {"id": "e1", "name": "Lua Zombie", "base": "zombi", "hp": 77, "gravity": 1.5, "ai": ai}]}))
    check(r["ok"], "a chapter with a copy of the game's Zombie: added (%s)" % r["text"])
    r = phone("prepare")
    lists = os.path.join(app, "hodmods")
    def text(name):
        p = os.path.join(lists, name)
        return open(p, encoding="utf-8").read() if os.path.isfile(p) else ""
    with open(os.path.join(app, "openhod.json"), encoding="utf-8") as f:
        runtime = json.load(f)["module_runtime"]
    check(r["ok"] and [ln for ln in text("baseclones.txt").splitlines() if ln.startswith("clone zombi.") and not ln.endswith(" -")] and
          "runtime %(file)s %(stamp)s" % runtime in text("modules.txt"), "prepared: its AI and settings are in the game's lists (%s %r %r)" % (
              r["text"], text("baseclones.txt")[:200], text("modules.txt")[:200]))
    phone("drop", at.row("Copies")["id"])
    check(phone("prepare")["ok"] and "clone zombi." not in text("baseclones.txt"), "taken out: gone from them")

    # what can't be here leaves nothing
    before = (at.shown(), at.files("mods"), at.folders())
    clone = chapter(made, "clone.hodchapter", "Clones", UUIDS[3], recipe={"version": 1, "enemies": [
        {"id": "e1", "name": "Big Bat", "base": "DLL_FCzombi", "clone": {"name": "DLL_BATxx", "image_base": "0x8A000000"}}]})
    r = phone("add", clone)
    check(not r["ok"] and "Big Bat" in r["text"] and "made by a PC" in r["text"], "an enemy with code of its own: refused, by its name")
    bad = os.path.join(made, "cut.hodchapter")
    with open(one, "rb") as f, open(bad, "wb") as g:
        g.write(f.read()[:-200])
    r = phone("add", bad)
    check(not r["ok"] and "went wrong" not in r["text"], "a file that is cut short: refused in words")
    worse = chapter(made, "one broken.hodchapter", "Castle one, broken", UUIDS[1], music_zones=[{"x": 1}], collision_shapes="x")
    with zipfile.ZipFile(worse, "a") as z:
        z.writestr("package/data/stage/stage30_01_set.dat", b"x")
    r = phone("add", worse)
    check(not r["ok"] and (at.shown(), at.files("mods"), at.folders()) == before, "a broken new version: the old one stays as it was")

    start = lambda: set(json.load(open(os.path.join(at.app, "modloader", "start.json")))["mods"])   # noqa: E731
    r = phone("prepare")
    check(r["ok"] and start() == set(), "no chapter uses the levels' extras: nothing goes into the start (%s)" % r["text"][:200])
    old = chapter(made, "old.hodchapter", "Old extras", UUIDS[4], needs_hodmods=["collision-shapes", "music-zones", "time-limit"])
    r = phone("add", old)
    row = at.row("Old extras")
    check(r["ok"] and "turn it on" not in r["text"] and row["needs"] == [], "a chapter with the level editor's extras asks for no mod")
    r = phone("prepare")
    check(r["ok"] and "0 mods" in r["text"] and start() == {"collision-shapes"}, "and they are in its start by themselves (%s)" % r["text"][:200])
    check(phone("drop", row["id"])["ok"], "it is removed")

    need = chapter(made, "needs.hodchapter", "Needs shapes", UUIDS[4], needs_hodmods=["voice-language"])
    r = phone("add", need)
    row = at.row("Needs shapes")
    check(r["ok"] and "turn it on under Mods" in r["text"] and row["needs"] and row["needs"][0]["id"] == "voice-language",
          "a chapter that needs a mod says so")
    r = phone("prepare")
    check(not r["ok"] and "Needs shapes" in r["text"], "and the start is refused while the mod is off")
    phone.turn(voice_language=True)
    check(phone("prepare")["ok"], "with it on the start is prepared")
    phone.turn(voice_language=False)
    r = phone("drop", row["id"])
    check(r["ok"] and not at.row("Needs shapes") and "needs.hodchapter" not in at.files("mods") and len(at.folders()) == 2,
          "removed: from the game, the list and the storage")
    check(not phone("drop", row["id"])["ok"], "removing it twice is refused")


def cut_off(made, app, phone):
    """Android ends the process while a new chapter goes in: it is on the list and out of the game. Adding the file again puts it in; one the player took out stays out."""
    at = App(app)
    c = chapter(made, "cut.hodchapter", "Cut off", UUIDS[16])
    phone("add_many", at.copies(c))
    row, mods = at.row("Cut off"), os.path.join(at.data, "mods.json")
    with open(mods, encoding="utf-8") as f:
        check(row["on"] and not any("waits" in e for e in json.load(f)), "a chapter that is in has no mark")
    phone("take_out", row["id"])
    r = phone("add_many", at.copies(c))
    check(r["ok"] and not at.row("Cut off")["on"] and "as before" in r["text"], "taken out by the player: added again it stays out")
    with open(mods, encoding="utf-8") as f:
        entries = json.load(f)
    with open(mods, "w", encoding="utf-8") as f:
        json.dump([dict(e, waits=True) if e["id"] == row["id"] else e for e in entries], f)
    r = phone("add_many", at.copies(c))
    check(r["ok"] and at.row("Cut off")["on"] and "as before" not in r["text"], "cut off while it went in: added again it is in the game: %s" % r["text"])
    with open(mods, encoding="utf-8") as f:
        entries = json.load(f)
    with open(mods, "w", encoding="utf-8") as f:
        json.dump([dict(e, waits=True) if e["id"] == row["id"] else e for e in entries], f)
    phone("add_many", at.copies(chapter(made, "other.hodchapter", "Another", UUIDS[17])))
    with open(mods, encoding="utf-8") as f:
        check(not any("waits" in e for e in json.load(f)) and at.row("Cut off")["on"], "ended between the game and the mark: the mark goes by itself")
    # (what was unpacked by then lies in the game's folder, and holds the space that the next one is told to be missing)
    for command, *rest in (("list",), ("prepare",), ("add_many", at.copies(chapter(made, "other.hodchapter", "Another", UUIDS[17])))):
        os.makedirs(os.path.join(at.packages, "hodmod_half", "HoDMod_40", "data"), exist_ok=True)
        with open(os.path.join(at.packages, "hodmod_half", "HoDMod_40", "data", "half.bin"), "wb") as f:
            f.write(b"x" * 1000)
        r = phone(command, *rest)
        check(r["ok"] and not [n for n in os.listdir(at.packages) if n.startswith("hodmod_")] and len(at.folders()) == sum(e["on"] for e in at.shown()), "%s: half a level that was left is gone, the whole ones stay" % command)
    phone("drop", at.row("Another")["id"])
    phone("drop", row["id"])


def many(made, app, phone):
    at = App(app)
    files = [chapter(made, "m%d.hodchapter" % n, "Many %d" % n, UUIDS[5 + n]) for n in range(3)]
    plodders = os.path.join(T.ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod")
    clone = os.path.join(made, "clone.hodchapter")
    r = phone("add_many", at.copies(files[0], clone, plodders, files[1]))
    check(r["ok"] and r["text"].startswith("3 of 4 files added.") and "clone.hodchapter" in r["text"] and at.row("Many 0") and at.row("Many 1")
          and [m["id"] for m in r["mods"]] == ["example-prismatic-plodders"] and not at.cache(), "several at once: the good ones go in, the other is named")
    check(not os.path.exists(os.path.join(at.data, "progress.json")), "no progress left behind")
    with open(os.path.join(at.data, "stop"), "w"):
        pass
    r = phone("add_many", at.copies(files[2], files[0]))
    check(r["ok"] and "stopped" in r["text"] and not at.row("Many 2") and not at.cache() and not os.path.exists(os.path.join(at.data, "stop")),
          "stopped: nothing more goes in, no copies stay")
    r = phone("add_many", at.copies(*files))
    check(r["ok"] and at.row("Many 2") and len({x["chapter"] for x in at.shown()}) == len(at.shown()) == 5, "again: it goes on, nothing twice")
    with open(os.path.join(at.data, "mods", "left over.hodchapter"), "wb") as f:
        f.write(b"half")
    for n in range(3):
        phone("drop", at.row("Many %d" % n)["id"])
    check("left over.hodchapter" not in at.files("mods"), "a file an adding left behind is cleared away")
    r = phone("remove", "example-prismatic-plodders")
    check(r["ok"], "the mod is removed")


def packs(made, app, phone):
    at = App(app)
    pack = music(made, "songs.hodmusic", "Songs", UUIDS[10], ["BGM_T_ONE", "BGM_T_TWO"])
    r = phone("add", pack)
    row = at.row("Songs", "music")
    check(r["ok"] and row and row["on"] and row["tracks"] == 2 and at.folders("HoDMusic_"), "a music pack is added and in the game")
    check(phone("prepare")["ok"], "the start is prepared with it")
    newer = music(made, "songs 2.hodmusic", "Songs", UUIDS[10], ["BGM_T_ONE", "BGM_T_TWO", "BGM_T_THREE"])
    r = phone("add", newer)
    check(r["ok"] and at.row("Songs", "music")["tracks"] == 3 and len(at.shown("music")) == 1 and len(at.folders("HoDMusic_")) == 1
          and at.files("music") == ["songs 2.hodmusic"], "a newer version takes its place")
    twin = music(made, "twin.hodmusic", "Twin", UUIDS[11], ["BGM_T_ONE"])
    r = phone("add", twin)
    check(not r["ok"] and "BGM_T_ONE" in r["text"] and len(at.shown("music")) == 1 and at.files("music") == ["songs 2.hodmusic"],
          "a pack with a track that is there already: refused, nothing stays")
    other = music(made, "other.hodmusic", "Other", UUIDS[12], ["BGM_T_FOUR"])
    phone("add", other)
    r = phone("take_out", row["id"])
    check(r["ok"] and [x["on"] for x in at.shown("music")].count(True) == 1, "one of two is switched off")
    r = phone("add", music(made, "songs 3.hodmusic", "Songs", UUIDS[10], ["BGM_T_ONE"], frames=6000))
    check(r["ok"] and "out of the game" in r["text"] and not at.row("Songs", "music")["on"] and len(at.files("music")) == 2,
          "an update of one that is off: it stays off")
    r = phone("own_music")
    check(r["ok"] and not at.folders("HoDMusic_") and len(at.shown("music")) == 2, "back to the game's own music: all out, all still listed")
    r = phone("put_in", row["id"])
    check(r["ok"] and at.row("Songs", "music")["on"], "and one on again")
    for x in at.shown("music"):
        phone("drop", x["id"])
    check(not at.shown("music") and not at.files("music") and not at.folders("HoDMusic_"), "both removed")


def from_a_save(made, app, phone):
    """Levels and music that a save zip brought: in the game, on no list, their files not here (the lists aren't in such a zip)."""
    at = App(app)

    def forget():
        for n in ("mods.json", "music.json"):
            p = os.path.join(at.data, n)
            if os.path.exists(p):
                os.remove(p)
        for d in ("mods", "music"):
            shutil.rmtree(os.path.join(at.data, d), ignore_errors=True)
    phone("list")
    for x in at.shown() + at.shown("music"):   # (what the parts before left)
        phone("drop", x["id"])
    one, two = chapter(made, "first.hodchapter", "First", UUIDS[13]), chapter(made, "second.hodchapter", "Second", UUIDS[14])
    pack = music(made, "tunes.hodmusic", "Tunes", UUIDS[15], ["BGM_T_SIX", "BGM_T_SEVEN"])
    phone("add_many", at.copies(one, two, pack))
    number, folders = at.row("First")["chapter"], at.folders() + at.folders("HoDMusic_")
    forget()
    check(phone("list")["ok"], "the app looks again")
    rows = [at.row("First"), at.row("Second"), at.row("Tunes", "music")]
    check(all(r and r["on"] and r["unlisted"] and not r["problem"] for r in rows) and rows[0]["chapter"] == number and rows[2]["tracks"] == 2 and rows[0]["author"] == "me",
          "both levels and the music are on the page, with their numbers: %s" % rows)
    check(phone("prepare")["ok"] and at.row("First") and at.folders() + at.folders("HoDMusic_") == folders, "the game starts with them, nothing is lost")
    for c in ("put_in", "make_music", "take_rom"):
        r = phone(c, rows[0]["id"] if c == "put_in" else json.dumps({"id": rows[0]["id"], "path": os.path.join(at.data, "none")}))
        check(not r["ok"] and "went wrong" not in r["text"], "%s: said in words: %s" % (c, r["text"]))
    r = phone("add_many", at.copies(one))
    check(r["ok"] and "updated" in r["text"] and at.row("First")["chapter"] == number and at.row("First")["on"] and not at.row("First").get("unlisted") and len(at.shown()) == 2,
          "its file added again: one of the list, with its number: %s" % r["text"])
    phone("take_out", at.row("First")["id"])
    check(phone("put_in", at.row("First")["id"])["ok"] and at.row("First")["on"], "off and on as any other")
    forget()
    newer = chapter(made, "first 2.hodchapter", "First", UUIDS[13], set_data=b"another set", author="somebody")
    whole = os.path.join(at.packages, next(f for f in at.folders() if json.load(open(os.path.join(at.packages, f, "mod.json"), encoding="utf-8"))["title"] == "First"))
    with open(os.path.join(whole, "mod.json"), "rb") as f:
        was = f.read()
    phone("PATCH_INSTALL")
    r = phone("add_many", at.copies(newer))
    with open(os.path.join(whole, "mod.json"), "rb") as f:
        same = f.read() == was
    check(not r["ok"] and same and at.row("First")["unlisted"] and at.row("First")["on"] and not at.files("mods"), "a new version that can't go in: the game keeps the one it has: %s" % r["text"])
    phone("PATCH_INSTALL")
    r = phone("add_many", at.copies(newer))
    check(r["ok"] and at.row("First")["author"] == "somebody" and at.row("First")["chapter"] == number and not at.row("First").get("unlisted") and len(at.folders()) == 2,
          "a newer version of it takes its place: %s" % r["text"])
    forget()
    phone("PATCH_ADOPT")
    r = phone("add_many", at.copies(newer))
    phone("PATCH_ADOPT")
    check(not r["ok"] and len(at.folders()) == 2 and at.row("First")["unlisted"] and at.row("First")["on"], "no space even for its mark: the level stays in the game: %s" % r["text"])
    louder = music(made, "tunes 2.hodmusic", "Tunes", UUIDS[15], ["BGM_T_SIX", "BGM_T_SEVEN", "BGM_T_EIGHT"])
    r = phone("add_many", at.copies(louder))
    check(r["ok"] and at.row("Tunes", "music")["tracks"] == 3 and not at.row("Tunes", "music").get("unlisted") and len(at.folders("HoDMusic_")) == 1, "the music the same: %s" % r["text"])
    forget()
    phone("list")
    header = os.path.join(os.path.dirname(at.packages), "Headers", "00000002", at.folders()[0] + ".header")
    open(header, "wb").close()
    r = phone("prepare")
    check(r["ok"] and any("was put right" in n for n in r["notes"]) and os.path.getsize(header) > 0, "an empty header is put right at the start, which says so: %s" % r["notes"])
    second = os.path.join(at.packages, next(f for f in at.folders() if json.load(open(os.path.join(at.packages, f, "mod.json"), encoding="utf-8"))["title"] == "Second"))
    os.rename(os.path.join(second, "mod.json"), os.path.join(second, "mod.away"))
    r = phone("prepare")
    broken = next((x for x in at.shown() if x["problem"]), {})
    check(not r["ok"] and broken.get("unlisted") and "not complete" in broken["problem"], "one with a file missing stops the start: the page says which: %s" % broken)
    r = phone("drop", broken.get("id", ""))
    check(r["ok"] and len(at.folders()) == 1 and phone("prepare")["ok"], "it can be removed, and the game starts")
    first = os.path.join(at.packages, at.folders()[0])   # (what an app before this one let in: another level with the same chapter number)
    number = int(first[-2:]) + 1
    twin = shutil.copytree(first, first[:-2] + "%02d" % number)
    for n in glob.glob(os.path.join(glob.escape(twin), "**", "*%s*" % first[-2:]), recursive=True):
        os.rename(n, os.path.join(os.path.dirname(n), os.path.basename(n).replace(first[-2:], "%02d" % number)))
    with open(os.path.join(twin, "mod.json"), encoding="utf-8") as f:
        info = json.load(f)
    with open(os.path.join(twin, "mod.json"), "w", encoding="utf-8") as f:
        json.dump(dict(info, title="Twin", uuid=UUIDS[16], loader_id="another", installed_package=number), f)
    r = phone("prepare")
    check(not r["ok"] and "First and Twin are both chapter" in r["text"] and "identity.txt" not in r["text"], "two levels with one chapter number: both are named: %s" % r["text"])
    r = phone("drop", next((x["id"] for x in at.shown() if x["title"] == "Twin"), ""))
    check(r["ok"] and len(at.folders()) == 1 and phone("prepare")["ok"], "one of them removed under Mods: the game starts")
    r = phone("take_out", at.row("First")["id"])
    check(r["ok"] and not at.row("First") and not at.folders(), "a level taken out is gone: %s" % r["text"])
    r = phone("own_music")
    check(r["ok"] and not at.folders("HoDMusic_") and not at.shown("music"), "back to the game's own music takes out the one from the save too")
    check(not phone("drop", "in:HoDMod_13")["ok"] and not phone("drop", "in:../../x")["ok"], "nothing else can be removed that way")


def soundtrack(made, app, phone):
    at = App(app)
    pack = os.path.join(T.ROOT, "examples", "soundtracks", "Aria of Sorrow (GBA) - soundtrack.hodmusic")
    r = phone("add", pack)
    row = (at.shown("music") or [{}])[0]
    check(r["ok"] and "Aria of Sorrow" in r["text"] and row.get("rom") and not row["on"], "a soundtrack pack waits for the player's own game")
    check(not phone("put_in", row["id"])["ok"], "it can't be switched on before")
    phone("PATCH")
    cache = os.path.join(os.path.dirname(app), "cache")
    os.makedirs(cache, exist_ok=True)
    rom = os.path.join(cache, "chosen-0.gba")

    def ask(data):
        with open(rom, "wb") as f:
            f.write(data)
        return json.dumps({"id": row["id"], "path": rom})
    r = phone("make_music", ask(b"something else"))
    check(not r["ok"] and "went wrong" not in r["text"] and not at.cache(), "another file: refused in words, no copy stays")
    with open(phone.log, encoding="utf-8", errors="replace") as f:
        check("not a GBA ROM" not in f.read(), "and the log says nothing of the file")
    game = bytearray(1 << 20)   # (a made-up ROM: its header names Aria of Sorrow)
    game[0xA0:0xAC], game[0xAC:0xB0], game[0xB2], game[-8:] = b"CASTLEVANIA2", b"A2CE", 0x96, b"the game"
    game, roms = bytes(game), os.path.join(at.data, "roms")
    asked = ask(game)
    with open(os.path.join(at.data, "stop"), "w"):
        pass
    r = phone("make_music", asked)
    check(r["ok"] and "Stopped" in r["text"] and at.shown("music")[0]["rom"] and not os.listdir(roms), "stopped: nothing is made, and no copy is kept")
    r = phone("make_music", ask(game))
    now = at.shown("music")[0]
    check(r["ok"] and now["on"] and not now["rom"] and at.folders("HoDMusic_") and not at.cache(), "its music is made and in the game")
    check([g["game"] for g in at.shown("roms")] == ["A2CE"] and os.listdir(roms) == ["A2CE.rom"], "the copy is kept for everything else")
    r = phone("take_out", row["id"])
    r = phone("put_in", row["id"])
    check(r["ok"] and at.shown("music")[0]["on"], "off and on again without the game's file")
    # another pack of that game: made by itself; stopped in between it has a button
    from hodlib import musicpack
    second = os.path.join(made, "second.hodmusic")
    with zipfile.ZipFile(pack) as z, zipfile.ZipFile(second, "w") as out:
        for n in z.namelist():
            data = z.read(n)
            if n == "manifest.json":
                m = json.loads(data)
                m.update(title="Aria again", uuid="0c0e0000-0000-4000-8000-000000000077", id="aria-again")
                data = json.dumps(m).encode()
            out.writestr(n, data)
    check(musicpack.read_manifest(second)["title"] == "Aria again", "a second soundtrack of the same game")
    phone("take_out", row["id"])   # (it has the same tracks: only one of the two can be in the game)

    def again():
        return next(m for m in at.shown("music") if m["title"] == "Aria again")
    r = phone("add_many", at.copies(second))
    check(r["ok"] and again()["on"] and not again()["rom"] and "is ready" in r["text"], "it is made from the kept copy without asking: %s" % r["text"][:200])
    phone("drop", again()["id"])
    with open(os.path.join(at.data, "stop"), "w"):   # (looked for before each track)
        pass
    r = phone("add", second)
    check(r["ok"] and not again()["on"] and again()["rom"] and again()["here"] and "Stopped" in r["text"], "stopped while it is made: it is on the list and offers its button: %s" % r["text"])
    if os.path.exists(os.path.join(at.data, "stop")):
        os.remove(os.path.join(at.data, "stop"))
    r = phone("add_many", at.copies(second))
    check(r["ok"] and again()["on"] and not again()["rom"], "its file added again: made and in the game, the player never took it out: %s" % r["text"][:200])
    phone("take_out", again()["id"])
    r = phone("add_many", at.copies(second))
    check(r["ok"] and not again()["on"] and not again()["rom"], "one that the player took out stays out when its file is added again")
    r = phone("add_many", at.copies(second))
    check(r["ok"] and not again()["on"], "and the next time, too")
    phone("drop", again()["id"])
    with open(os.path.join(at.data, "stop"), "w"):
        pass
    phone("add", second)
    if os.path.exists(os.path.join(at.data, "stop")):
        os.remove(os.path.join(at.data, "stop"))
    r = phone("make_music", json.dumps({"id": again()["id"]}))
    check(r["ok"] and again()["on"] and not again()["rom"], "and that makes it, with no file chosen: %s" % r["text"][:200])
    # taken out by the player, then a newer version of it without the copy here: made with the next one that is chosen, but it stays out
    phone("take_out", again()["id"])
    phone("drop_rom", "A2CE")
    with zipfile.ZipFile(second, "a") as z:
        z.comment = b"a newer version"
    r = phone("add_many", at.copies(second))
    check(r["ok"] and again()["rom"] and not again()["on"], "a newer version of one that is out waits for the file")
    phone("put_in", row["id"])
    r = phone("make_music", ask(game))
    check(r["ok"] and at.row(row["title"], "music")["on"] and not again()["rom"] and not again()["on"], "the file chosen at another one: its music is made too, and it stays out: %s" % r["text"][:200])
    phone("drop", again()["id"])
    phone("drop_rom", "A2CE")
    check(not at.shown("roms") and at.shown("music")[0]["on"], "the copy is removed: the music stays")
    phone("drop", row["id"])
    check(not at.shown("music") and not glob.glob(os.path.join(glob.escape(at.data), "music", "rendered", "*")), "removed with what was made")


def folder_soundtrack(made, app, phone):
    """A soundtrack from a game that is a whole folder: refused when it is added."""
    from hodlib import dumps, romsound
    at = App(app)
    code = next(k for k, v in romsound.ROMS.items() if v["source"] in dumps.FOLDER_KINDS)
    pack = os.path.join(T.ROOT, "examples", "soundtracks", "Aria of Sorrow (GBA) - soundtrack.hodmusic")
    from hodlib import musicpack
    man, content = musicpack.read_manifest(pack), phone_content.Content(None, {}, None, {})
    man["rom"] = {"code": code, "name": romsound.ROMS[code]["name"]}
    check(man["rom"]["name"] in content.never_music(man) and not content.never_music(musicpack.read_manifest(pack)) and not at.shown("music"),
          "a soundtrack from a game that is a folder: %s" % content.never_music(man))


def others(made, app, phone):
    from modloader import modlist
    at = App(app)

    def put(name, members):
        p = os.path.join(made, name)
        with zipfile.ZipFile(p, "w") as z:
            for n, data in members.items():
                z.writestr(n, data)
        return p
    for path, word in ((put("x.hodenemy", {"enemy.json": "{}"}), "Enemy Maker"),
                       (put("x.hodlevel.zip", {"manifest.json": '{"format": "hodlevel"}'}), "Level Editor"),
                       (put("x.hodsave", {"hodsave.json": "{}"}), "Bring saves in"),
                       (put("photos.zip", {"a.txt": "x"}), "no mod")):
        r = phone("add_many", at.copies(path))
        check(not r["ok"] and word in r["text"], "%s: %s" % (os.path.basename(path), r["text"]))
    profile = os.path.join(made, "x.hodprofile")
    with open(profile, "w", encoding="utf-8") as f:
        json.dump({"format": "hodprofile"}, f)
    r = phone("add_many", at.copies(profile))
    check(not r["ok"] and "profile" in r["text"], "a profile with nothing in it: %s (a whole one: test_phone_extras.py)" % r["text"])

    # a mod list with its files, and one that only names them
    c = os.path.join(made, "m0.hodchapter")
    h = modlist.pack_hash(c)
    entry = {"package": 21, "chapter": 20, "title": "Many 0", "game_sha256": "0" * 64, "pack_sha256": h, "file": "files/%s.hodchapter" % h}
    lst = {"format": "hodlist", "format_version": 1, "chapters": [entry], "game_mods": [], "official_dlc": []}
    full = os.path.join(made, "ours.hodlist")
    modlist.write(full, lst, {entry["file"]: c})
    r = phone("add_many", at.copies(full))
    check(r["ok"] and at.row("Many 0") and at.row("Many 0")["chapter"] == 20 and at.row("Castle two"), "a list with files: its chapter at the list's number")
    phone("drop", at.row("Many 0")["id"])
    bare = os.path.join(made, "bare.hodlist")
    modlist.write(bare, dict(lst, chapters=[dict(entry, file=None)]))
    r = phone("add_many", at.copies(bare))
    check(not r["ok"] and "saved with its files" in r["text"], "a list without files: said how to get them")


def without_dlc(app, phone):
    from hodlib import gamepackages
    at = App(app)
    for x in at.shown():
        phone("drop", x["id"])
    shutil.rmtree(os.path.join(app, "OpenHoD"))
    made = tempfile.mkdtemp(dir=os.path.dirname(app))
    r = phone("add", chapter(made, "one.hodchapter", "Castle one", UUIDS[1]))
    check(r["ok"] and at.row("Castle one")["on"], "without any DLC a chapter goes in")
    check(phone("prepare")["ok"], "and the start is prepared")
    said = []
    for n in range(20):
        r = phone("add", chapter(made, "n%d.hodchapter" % n, "Number %d" % n, "0c0e0000-0000-4000-8001-%012d" % n))
        said.append(r["text"])
    numbers = {int(f[-2:]) for f in at.folders()}
    check(len(numbers) == 21 and not numbers & set(gamepackages.DLC_NAMES) and 31 not in numbers,
          "21 chapters: none has the package number of a DLC that may come later (%s)" % sorted(numbers))
    check(not any("package order" in t for t in said), "no warning about music by package order: OpenHoD finds it in any order")
    r = phone("add", music(made, "songs.hodmusic", "Songs", UUIDS[10], ["BGM_T_ONE"]))
    check(r["ok"] and at.shown("music"), "a music pack goes in too (a package header of the tools' own): %s" % r["text"])


if __name__ == "__main__":
    sys.exit(main())
