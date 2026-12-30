"""What phone_extras.py gives the Android app (mod profiles, overlaps, newer versions, the order of the characters, music of chapters above
32), on the PC as test_phone.py does it: the archive the app carries, a made-up app folder, one Python. GitHub is never asked: its answers
are made here, as the app's page (ModFetch.java) writes them down.

  py -3 -I tools/modloader/test_phone_extras.py [--game GAME-DATA] [--dlc FOLDER] [--stamp openhod.json] [--part lists|updates]
Needs numpy and Pillow, as the app has them. Skips when the game's files are not in this checkout or the main one."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]   # tools first: "modloader" is the package
import test_phone as T  # noqa: E402
import test_phone_content as C  # noqa: E402
import phone_tools  # noqa: E402

check = T.check
REPO, LATEST = "someone/plodders", "https://api.github.com/repos/%s/releases/latest"
FILE = "https://api.github.com/repos/someone/plodders/releases/assets/7"


def main():
    top = T.main_checkout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    ap.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    ap.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train24m", "openhod.json"))
    ap.add_argument("--part", choices=("lists", "updates"), help="one half (each about 40 seconds); both without it")
    a = ap.parse_args()
    if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(a.stamp)):
        print("skip: the game's files or an OpenHoD build are not in this checkout")
        return 0
    os.environ.setdefault("HOD_PATHS_JSON", os.path.join(top, "paths.json"))   # (only for the chapter made here)
    with tempfile.TemporaryDirectory(prefix="phonex_") as tmp:
        T.tell_letters_apart(tmp)
        tools, app, made = os.path.join(tmp, "tools_unpacked"), os.path.join(tmp, "app"), os.path.join(tmp, "made")
        os.makedirs(made)
        phone_tools.make(os.path.join(tmp, "tools.zip"))
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(tools)
        T.app_folder(app, a.game, a.dlc, a.stamp)
        phone = T.Phone(app, tools, python=("-I",))

        def ask(command, **req):
            return phone(command, json.dumps(req))
        try:
            one, two = mods(made, phone)
            if a.part != "updates":
                profiles(made, app, phone, ask)
                overlaps(app, phone, ask)
                order(app, phone, ask)
                music(made, app, phone, ask)
            if a.part != "lists":
                updates(made, app, phone, ask, one, two)
        finally:
            phone.close()
        if T.FAILS:
            with open(phone.log, encoding="utf-8") as f:
                print(f.read()[-6000:])
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


def data(app, name):
    path = os.path.join(app, "modloader", name)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def clean(app):
    """As after a prepare: nothing changed since."""
    path = os.path.join(app, "modloader", "changed")
    if os.path.exists(path):
        os.remove(path)
    return lambda: os.path.exists(path)


def mods(made, phone):
    """Two versions of a script mod that says where it is published, a second mod with the same item, and an art-free third."""
    with zipfile.ZipFile(os.path.join(T.ROOT, "examples", "silly_soma_item", "example-prismatic-plodders.hodmod")) as z:
        m, files = json.loads(z.read("hodmod.json")), {n: z.read(n) for n in z.namelist() if n != "hodmod.json"}
    m = dict(m, id="plodders", title="Plodders", version=2, published={"github": REPO})
    one = T.hodmod(os.path.join(made, "one.hodmod"), m, files)
    two = T.hodmod(os.path.join(made, "two.hodmod"), dict(m, version=3), files)
    twin = T.hodmod(os.path.join(made, "twin.hodmod"), dict(m, id="twin", title="Twin", uuid="0b0e0000-0000-4000-8000-0000000000aa", published=None), files)
    lone = T.hodmod(os.path.join(made, "lone.hodmod"), {
        "format": "hodmod", "format_version": 2, "id": "lone", "uuid": "0b0e0000-0000-4000-8000-0000000000bb", "version": 1, "title": "Lone", "summary": "x",
        "author": "test", "published": {"github": "someone/gone"}, "items": [{
            "id": "boots", "uuid": "0b0e0000-0000-4000-8000-0000000000bc", "kind": "armor", "copy_of": "game:armor/sandals", "name": "Boots", "description": "x"}]})
    for p in (one, twin, lone):
        r = phone("add", p)
        check(r["ok"], "added: %s" % r["text"])
    return one, two


def on(phone):
    return [m["id"] for m in phone("list")["mods"] if m["on"]]


def profiles(made, app, phone, ask):
    check(ask("profiles")["profiles"] == [], "no profiles yet")
    phone.turn(plodders=True)
    r = ask("profiles", do="save", name="First")
    check(r["ok"] and [(p["name"], p["matches"], [m["id"] for m in p["mods"]]) for p in r["profiles"]] == [("First", True, ["plodders"])], "the mods that are on are saved")
    check(data(app, "profiles.json")["profiles"][0]["mods"][0]["uuid"] == "af8888ca-2086-4b1d-977c-7a2f187f4747", "in the PC's own file")
    r = ask("profiles", do="save", name="First")
    check(not r["ok"] and "First" in r["text"], "never over another one unasked: %s" % r["text"])
    phone.turn(plodders=False, lone=True)
    check(ask("profiles", do="save", name="Second")["ok"], "a second one")
    changed = clean(app)
    r = ask("profiles", do="switch", name="First")
    check(r["ok"] and on(phone) == ["plodders"] and r["current"] == "First" and changed(), "switched: only its mod is on, prepared again before the start")
    check(not any(p["name"] == "Second" and p["matches"] for p in r["profiles"]), "the other one doesn't match now")
    r = ask("profiles", do="switch", name="Nobody")
    check(not r["ok"] and on(phone) == ["plodders"], "an unknown one changes nothing")
    out = os.path.join(made, "first.hodprofile")
    check(ask("profiles", do="export", name="First", path=out)["ok"], "saved as a file")
    from modloader import profiles as P
    kept = {}
    pc = P.Profiles(lambda n, d: json.loads(json.dumps(kept.get(n, d))), lambda n, v: kept.__setitem__(n, v))   # (as the PC reads it)
    check([m["id"] for m in pc.import_file(out)["mods"]] == ["plodders"], "a PC takes the file")
    r = ask("profiles", do="import", path=out)
    check(r["ok"] and len(r["profiles"]) == 3, "and the app takes it under a free name: %s" % r["text"])
    third = next(p["name"] for p in r["profiles"] if p["name"] not in ("First", "Second"))
    check(ask("profiles", do="rename", name=third, new="Third")["ok"] and ask("profiles", do="duplicate", name="Third")["ok"], "renamed and copied")
    r = ask("profiles", do="delete", name="Third")
    check(r["ok"] and "Third" not in [p["name"] for p in r["profiles"]] and on(phone) == ["plodders"], "deleted; the mods stay")
    copy = shutil.copy(out, os.path.join(made, "chosen-0.hodprofile"))
    r = phone("add_many", json.dumps({"files": [{"path": copy, "name": "first.hodprofile"}]}))
    check(r["ok"] and "here already" in r["text"], "Add files knows one that is here: %s" % r["text"])
    with open(out, encoding="utf-8") as f, open(copy, "w", encoding="utf-8") as g:
        json.dump(dict(json.load(f), name="Fresh"), g)
    r = phone("add_many", json.dumps({"files": [{"path": copy, "name": "fresh.hodprofile"}]}))
    check(r["ok"] and "Mod profiles" in r["text"], "and takes a new one: %s" % r["text"])
    # a mod no phone can run, and one that isn't here
    old = os.path.join(T.ROOT, "examples", "mod_enemies", "example-mod-enemies.hodmod")
    doc = json.load(open(out, encoding="utf-8"))
    why = next((m["problem"] for m in phone("add", old)["mods"] if m["id"] == "example-mod-enemies"), None)
    doc["mods"] += [dict(doc["mods"][0], id="example-mod-enemies", uuid="", title="Enemies"), dict(doc["mods"][0], id="nowhere", uuid="", title="Nowhere")]
    with open(out, "w", encoding="utf-8") as f:
        json.dump(dict(doc, name="Mixed"), f)
    r = ask("profiles", do="import", path=out)
    check("Nowhere" in r["text"], "said what isn't here: %s" % r["text"])
    r = ask("profiles", do="switch", name="Mixed")
    check(r["ok"] and "Nowhere" in r["text"] and ("example-mod-enemies" in on(phone)) == (why is None), "switched: %s (%s)" % (r["text"], why))
    phone("remove", "example-mod-enemies")
    ask("profiles", do="switch", name="First")


def overlaps(app, phone, ask):
    r = ask("overlaps")
    check(r["ok"] and r["pairs"] == [] and r["notes"] == [], "one mod is on: nothing collides")
    phone.turn(twin=True)
    changed = clean(app)
    r = ask("overlaps")
    check(r["ok"] and [p["titles"] for p in r["pairs"]] == [["Plodders", "Twin"]] and r["refused"] == 1 and r["notes"] == [], "the same item in two mods: %s" % r["pairs"])
    check(not changed(), "looking changes nothing")
    phone.turn(twin=False)


def order(app, phone, ask):
    r = ask("char_order")
    uuids = [c["uuid"] for c in r["characters"]]
    check(r["ok"] and r["order"] == [] and len(uuids) == 11 and r["characters"][0]["name"] == "Soma Cruz", "the game's own order at first")
    changed = clean(app)
    r = ask("char_order", order=uuids[::-1])
    check(r["order"] == uuids[::-1] and data(app, "char_order.json")["order"] == uuids[::-1] and changed(), "stored in the PC's own file")
    check(phone("prepare")["ok"], "prepared")
    with open(os.path.join(app, "hodmods", "characters.json"), encoding="utf-8") as f:
        text = f.read().lower()
    check(0 <= text.find(uuids[10].lower()) < text.find(uuids[0].lower()), "and the game gets it")
    check(ask("char_order", order=[])["order"] == [], "back to the game's own")


def music(made, app, phone, ask):
    from modloader import modlist
    check(ask("chapter_music")["chapters"] == [], "no chapter above 32")
    c = C.chapter(made, "high.hodchapter", "High", C.UUIDS[5])
    h = modlist.pack_hash(c)
    entry = {"package": 21, "chapter": 40, "title": "High", "game_sha256": "0" * 64, "pack_sha256": h, "file": "files/%s.hodchapter" % h}
    full = os.path.join(made, "high.hodlist")
    modlist.write(full, {"format": "hodlist", "format_version": 1, "chapters": [entry], "game_mods": [], "official_dlc": []}, {entry["file"]: c})
    r = phone("add", full)
    r = ask("chapter_music")
    check([(x["chapter"], x["title"]) for x in r["chapters"]] == [(40, "High")] and r["tracks"] and r["tracks"][0]["group"] == "Game", "a chapter 40 and the game's tracks")
    cue = r["tracks"][0]["cue"]
    r = ask("chapter_music", chapter=40, boss=cue)
    check(r["ok"] and r["chapters"][0]["picks"] == {"stage": "", "boss": cue, "extra": ""}, "a pick is stored: %s" % r["text"])
    with open(os.path.join(app, "OpenHoD", "hodmods", "_chapters", "music.json"), encoding="utf-8") as f:
        check(json.load(f)["chapters"]["40"]["boss"] == cue, "in the file the game reads")
    check(not ask("chapter_music", chapter=41, boss=cue)["ok"] and not ask("chapter_music", chapter=12, boss=cue)["ok"], "no other chapter")
    check(ask("chapter_music", chapter=40, boss="")["chapters"][0]["picks"]["boss"] == "", "the level's own again")


def updates(made, app, phone, ask, one, two):
    r = ask("updates")
    check([(m["id"], m["version"], m["published"], m["backups"]) for m in r["versions"]] == [("plodders", 2, True, 0), ("lone", 1, True, 0)]
          or sorted(m["id"] for m in r["versions"]) == ["lone", "plodders"], "the mods that say where they are published: %s" % r["versions"])
    from modloader import modupdates
    check(sorted(a["url"] for a in r["ask"]) == sorted(LATEST % x for x in (REPO, "someone/gone")) and r["hosts"] == list(modupdates.DOWNLOAD_HOSTS)
          and all({k.lower(): v for k, v in a["headers"].items()}["user-agent"] == modupdates.USER_AGENT for a in r["ask"]), "what the PC would ask, with its words")
    path = os.path.join(made, "answers.json")

    def answers(**more):
        size = os.path.getsize(two)
        release = {"tag_name": "v3", "html_url": "https://github.com/%s/releases/tag/v3" % REPO, "assets": [{"name": "plodders.hodmod", "url": FILE, "size": size}]}
        a = {LATEST % REPO: {"status": 200, "headers": {}, "body": json.dumps(release)}, LATEST % "someone/gone": {"status": 404, "headers": {}}}
        a.update(more.pop("also", {}))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(a, f)
    changed = clean(app)
    answers()
    r = ask("updates_read", answers=path)
    got = r["results"]
    check(r["ok"] and got["plodders"]["state"] == "update" and got["lone"]["state"] == "error" and "no release" in got["lone"]["message"], "compared: %s" % r["text"])
    check(not changed(), "looking changes nothing")
    answers(also={LATEST % REPO: {"status": 403, "headers": {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1900000000"}}})
    r = ask("updates_read", answers=path)
    check(all("limit" in x["message"] for x in r["results"].values() if x["state"] == "error" and x is r["results"]["plodders"]), "GitHub's limit is said as on a PC")
    answers(also={LATEST % REPO: {"elsewhere": "https://evil.example/x"}})
    check("evil.example" in ask("updates_read", answers=path)["results"]["plodders"]["message"], "sent somewhere else: refused with the PC's words")
    answers(also={LATEST % REPO: {"error": "no network"}})
    check("can't be reached" in ask("updates_read", answers=path)["results"]["plodders"]["message"], "no network: said")

    answers()
    r = ask("update_get", id="plodders", answers=path)
    check(r["ok"] and r["get"]["url"] == FILE and {k.lower(): v for k, v in r["get"]["headers"].items()}["accept"] == "application/octet-stream" and r["size"] == os.path.getsize(two),
          "the file to download")
    check(not ask("update_get", id="lone", answers=path)["ok"], "none for a mod without a newer version")
    body = json.dumps({"tag_name": "v3", "assets": [{"name": "x.hodmod", "url": "https://evil.example/repos/x", "size": 5}]})
    answers(also={LATEST % REPO: {"status": 200, "headers": {}, "body": body}})
    r = ask("update_get", id="plodders", answers=path)
    check(not r["ok"] and "not a GitHub release file" in r["text"], "an address that is no GitHub file: refused")

    def put(file, status=200):
        answers(also={FILE: {"status": status, "headers": {}, "file": file} if status == 200 else {"status": status, "headers": {}}})
        return ask("update_put", id="plodders", answers=path)

    def version():
        return next(m["version"] for m in ask("updates")["versions"] if m["id"] == "plodders")
    broken = os.path.join(made, "half.hodmod")
    with open(two, "rb") as f, open(broken, "wb") as g:
        g.write(f.read()[:500])
    for file, what in ((broken, "a half file"), (one, "the version that is there"), (os.path.join(made, "twin.hodmod"), "another mod")):
        r = put(file)
        check(not r["ok"] and version() == 2 and "went wrong" not in r["text"], "%s: refused, the old one stays: %s" % (what, r["text"]))
    r = put(two, 500)
    check(not r["ok"] and version() == 2, "GitHub answers with an error: %s" % r["text"])
    check([m["backups"] for m in ask("updates")["versions"] if m["id"] == "plodders"] == [0], "and no backup is left by those")
    changed = clean(app)
    phone.turn(plodders=True)
    r = put(two)
    check(r["ok"] and version() == 3 and "plodders" in on(phone) and changed(), "the newer one is in, still on: %s" % r["text"])
    check(phone("prepare")["ok"], "and a start is prepared with it")
    r = ask("update_back", id="plodders")
    check(r["ok"] and version() == 2 and "plodders" in on(phone), "back to the one before: %s" % r["text"])
    check(not ask("update_back", id="plodders")["ok"], "and no further")

    # a newer version that no phone can run: the one that runs stays
    with zipfile.ZipFile(two) as z:
        m, files = json.loads(z.read("hodmod.json")), {n: z.read(n) for n in z.namelist() if n != "hodmod.json"}
    game = dict(m, resources={"sources": [{"id": "pc", "kind": "pc-game", "label": "Some PC Game", "accept": [{"id": "one", "files": {"data.win": "0" * 64}}]}],
                              "files": [{"name": "raw/pc/a.bin", "from": "pc", "get": {"path": "data.win"}, "sha256": "0" * 64}]})
    r = put(T.hodmod(os.path.join(made, "game.hodmod"), game, files))
    check(not r["ok"] and "can't be used here" in r["text"] and "Version 2 stays" in r["text"] and version() == 2 and "plodders" in on(phone), "one that can't run here: %s" % r["text"])
    check([m_["backups"] for m_ in ask("updates")["versions"] if m_["id"] == "plodders"] == [0], "and no backup of it is left")

    # one that needs the player's own copy of a game the app can take: it goes in, and what is missing is said
    rom = dict(m, resources={"sources": [{"id": "rom", "kind": "gba-rom", "label": "Some Game (USA)", "accept": [{"id": "one", "game_code": "XXXE", "sha256": "0" * 64}]}],
                             "files": [{"name": "raw/rom/a.bin", "from": "rom", "get": {"offset": 0, "size": 4}, "sha256": "0" * 64}]})
    r = put(T.hodmod(os.path.join(made, "rom.hodmod"), rom, files))
    check(r["ok"] and version() == 3 and "your own copy of Some Game" in r["text"], "one whose game is still to be chosen: %s" % r["text"])
    ask("profiles", do="save", name="With it")
    phone.turn(plodders=False)
    r = ask("profiles", do="switch", name="With it")
    check(r["ok"] and "plodders" not in on(phone) and "your own copy" in r["text"], "a profile leaves it off until then, and says why: %s" % r["text"])
    check(ask("update_back", id="plodders")["ok"] and version() == 2, "back to the one before")


if __name__ == "__main__":
    sys.exit(main())
