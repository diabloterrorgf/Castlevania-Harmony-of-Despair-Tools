"""Offline test of what a level takes along to another PC: a share pack (hodlib/sharepack.py) with the music zones' own
tracks and the level's name, the item map where two PCs number the mods' items differently (hodlib/levelrefs.py
remap_items, item_map), and which save backups an install's music clean-up deletes (hodlib/savemusic.py). Every folder is
a temporary one; no game files are needed.

  .venv/Scripts/python.exe -I tools/hodlib/test_level_share_items.py
"""
import base64
import copy
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import traceback
import types
import zipfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import identity, itemslots, levelrefs, library, music, musicpack, saveconvert, savemusic, sharepack, tilesets  # noqa: E402

RESULTS = []
TOP = tempfile.mkdtemp(prefix="level_share_")


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def pc(name):
    """Another PC: every folder the share code uses, empty, under the temporary one."""
    r = os.path.join(TOP, name)
    for d in ("projects/assets", "projects/music", "exports", "tilesets", "content", "game"):
        os.makedirs(os.path.join(r, *d.split("/")))
    use(name)


def use(name):
    r = os.path.join(TOP, name)
    library.ROOT, library.GAME_DATA = r, os.path.join(r, "game")
    library.PATHS = {"exe": None, "layout": "player", "content_root": os.path.join(r, "content"), "game_data": library.GAME_DATA}
    library.CONTENT = library.CONTENT_ROOT = os.path.join(r, "content")
    sharepack.PROJECTS = os.path.join(r, "projects")
    sharepack.ASSETS = os.path.join(r, "projects", "assets")
    sharepack.MUSIC = music.ROOT = os.path.join(r, "projects", "music")
    sharepack.EXPORTS = os.path.join(r, "exports")
    tilesets.ROOT = os.path.join(r, "tilesets")


def level(name, **extra):
    w, h = 32, 16
    hit = b"".join(bytes((3 if y >= h - 2 else 0, 1)) for y in range(h) for _x in range(w))

    def mode():
        return {"players": [[200, 0xC000 | 180]], "enemies": [], "spawners": [], "gimmicks": []}
    p = {"name": name, "id": "id" + name[:8].replace(" ", ""), "uuid": identity.mint(), "format": 4, "width": w, "height": h,
         "tilesets": [], "hit": base64.b64encode(hit).decode(), "fg": "", "bg": "", "normal": mode(), "hard": mode(),
         "far": "stage00_00", "bgm": "BGM_1_1", "bgm_boss": "", "custom_enemies": []}
    p.update(extra)
    return p


def write(p):
    with open(os.path.join(sharepack.PROJECTS, p["name"] + ".json"), "w") as f:
        json.dump(p, f)


def disk(name):
    with open(os.path.join(sharepack.PROJECTS, name + ".json")) as f:
        return json.load(f)


def pack_of(p):
    write(p)
    with open(sharepack.export(p["name"]), "rb") as f:
        return f.read()


def without(pack, name):
    b = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pack)) as z, zipfile.ZipFile(b, "w") as out:
        for n in z.namelist():
            if n != name:
                out.writestr(n, z.read(n))
    return b.getvalue()


def track(cue, data=b"xwb"):
    meta = {"cue": cue, "title": cue, "file": "a.wav", "preset": "standard", "rate": 32000, "channels": 2, "seconds": 3.0,
            "loop": True, "loop_start_s": 0, "loop_end_s": 3.0, "bytes": len(data), "fits": True, "source": "wav",
            "soundfont": None, "warning": ""}
    for ext, b in ((".xsb", b"xsb" + cue.encode()), (".xwb", data), (".json", json.dumps(meta).encode())):
        with open(os.path.join(music.ROOT, cue + ext), "wb") as f:
            f.write(b)


def zone(x, cue):
    return {"x": x, "y": 64, "w": 64, "h": 64, "cue": cue}


def test_music_zones():
    print("-- a share pack brings the music zones' own tracks")
    pc("zones_a")
    for c in ("BGM_U_STAGE", "BGM_U_ZONE", "BGM_U_OTHER"):
        track(c, b"bank of " + c.encode())
    zones = [zone(64, "BGM_U_ZONE"), zone(192, "BGM_2_1"), zone(320, "BGM_U_OTHER")]
    pack = pack_of(level("Zones", bgm="BGM_U_STAGE", music_zones=zones))
    names = set(zipfile.ZipFile(io.BytesIO(pack)).namelist())
    want = {"music/%s%s" % (c, e) for c in ("BGM_U_STAGE", "BGM_U_ZONE", "BGM_U_OTHER") for e in (".xsb", ".xwb", ".json")}
    check(want <= names, "the pack holds the stage's and both zones' tracks", sorted(want - names))
    check(not any("BGM_2_1" in n for n in names), "and nothing of the game's own track")

    pc("zones_b")
    r = sharepack.import_any(pack)
    q = disk(r["project"])
    check(q["music_zones"] == zones and q["bgm"] == "BGM_U_STAGE", "imported on another PC: the zones and the stage music as they were", q["music_zones"])
    have = set(os.listdir(music.ROOT))
    check({n[6:] for n in want} <= have, "and every track is in the music library there", sorted(have))
    with open(os.path.join(music.ROOT, "BGM_U_ZONE.xwb"), "rb") as f:
        check(f.read() == b"bank of BGM_U_ZONE", "with its own sound")

    pc("zones_c")
    r = sharepack.import_any(without(pack, "music/BGM_U_ZONE.xwb"))
    q = disk(r["project"])
    check([z["cue"] for z in q["music_zones"]] == ["BGM_2_1", "BGM_U_OTHER"], "a zone whose track is incomplete in the pack is removed, the others stay", q["music_zones"])
    said = [s for s in r["skipped"] if "BGM_U_ZONE" in s]
    check(any("incomplete" in s for s in said) and any("music zone" in s for s in said), "and \"skipped\" names the track and the zone", r["skipped"])
    check(q["bgm"] == "BGM_U_STAGE" and not any(f.startswith("BGM_U_ZONE") for f in os.listdir(music.ROOT)), "the stage music is kept; nothing of the incomplete track is written")

    pc("zones_d")
    track("BGM_U_ZONE", b"another sound of that name")
    r = sharepack.import_any(pack)
    q = disk(r["project"])
    with open(os.path.join(music.ROOT, "BGM_U_ZONE.xwb"), "rb") as f:
        kept = f.read()
    check(kept == b"another sound of that name" and "BGM_U_ZONE" not in [z["cue"] for z in q["music_zones"]]
          and any("different track" in s for s in r["skipped"]), "another track of that name here is kept, and the zone doesn't play it", r["skipped"])


def test_named_tracks():
    print("-- a share pack that only names a zone's track")
    pc("named_a")
    track("BGM_U_ZONE", b"bank")
    zones = [zone(64, "BGM_U_ZONE"), zone(160, "BGM_2_1"), zone(256, "BGM_U_FROMPACK")]   # (the last: a music pack's, in no library)
    pack = pack_of(level("Named", music_zones=zones))
    for e in (".xsb", ".xwb", ".json"):   # (as the tools before 2026-12-22 wrote it: the zone's track was left out)
        pack = without(pack, "music/BGM_U_ZONE" + e)
    check(not [n for n in zipfile.ZipFile(io.BytesIO(pack)).namelist() if n.startswith("music/")], "(the pack holds no track)")

    def got(name, here=(), installed=()):
        pc(name)
        for c in here:
            track(c, b"bank")
        real = musicpack.installed_tracks
        musicpack.installed_tracks = lambda content: [{"cue": c} for c in installed] if content == library.CONTENT else []
        try:
            r = sharepack.import_any(pack)
        finally:
            musicpack.installed_tracks = real
        return [z["cue"] for z in disk(r["project"]).get("music_zones") or []], r["skipped"]
    cues, skipped = got("named_b", ["BGM_U_ZONE"], ["BGM_U_FROMPACK"])
    check(cues == ["BGM_U_ZONE", "BGM_2_1", "BGM_U_FROMPACK"] and not skipped, "a PC with both, one in its library, one in an installed music pack: every zone stays, nothing skipped", (cues, skipped))
    cues, skipped = got("named_c", [], ["bgm_u_zone"])
    check(cues == ["BGM_U_ZONE", "BGM_2_1"], "in an installed pack in other letter case: that zone stays", (cues, skipped))
    check(any("BGM_U_FROMPACK" in s for s in skipped) and not any("BGM_U_ZONE" in s for s in skipped), "and only the other one is named as skipped", skipped)
    cues, skipped = got("named_d")
    check(cues == ["BGM_2_1"], "a PC with neither: both zones are removed, the game's own track's stays", cues)
    check(all(any(c in s and "music zone" in s for s in skipped) for c in ("BGM_U_ZONE", "BGM_U_FROMPACK")), "and \"skipped\" names both", skipped)
    pc("named_e")
    with open(os.path.join(music.ROOT, "BGM_U_ZONE.xsb"), "wb") as f:   # (half a track is none)
        f.write(b"xsb")
    r = sharepack.import_any(pack)
    check([z["cue"] for z in disk(r["project"])["music_zones"]] == ["BGM_2_1"], "a library with half the track: removed too", r["skipped"])


def item_mod(u, i, item):
    it = {"uuid": item, "id": i + "-item", "kind": "spell", "text": {"en": i.upper() + " item"}, "tested_index": 40}
    return types.SimpleNamespace(uuid=u, id=i, m={"title": "Mod " + i, "item_slots": [it]})


def numbers_of(name, mods):
    """The real registry (itemslots.assign) and the real slot_numbers of a PC with these mods."""
    s = itemslots.assign({}, [(p.uuid, p.id, p.m["item_slots"]) for p in mods], {}, live=[p.uuid for p in mods])
    path = os.path.join(TOP, "item_slots_%s.json" % name)
    itemslots.save_registry(path, s.registry)
    return levelrefs.slot_numbers(mods, {p.id: {"enabled": True} for p in mods}, path)


def chest(word):
    return {"name": "treasureBox", "x": 100, "y": 100, "flags": 0, "mid": "00" * 10,
            "params": "%08x" % 0 * 4 + "%08x%08x%08x" % (word, 1000, 0)}


def gives(p):
    """The item (uuid) each chest gives, by the level's own map."""
    by = {levelrefs._word(e["kind"], e["index"]): u for u, e in (p.get("item_slots") or {}).items()}
    return [by.get(int(g["params"][32:40], 16)) for g in p["normal"]["gimmicks"]]


def saved(p, numbers):
    """What a save does (server.py): the item map made again from the words."""
    p = copy.deepcopy(p)
    p["item_slots"] = levelrefs.item_map(p, numbers)
    return p


def test_two_mods():
    print("-- two mods' items where only one is numbered here")
    ma, mc, ia, ic = (identity.mint() for _ in range(4))
    a, c = item_mod(ma, "a", ia), item_mod(mc, "c", ic)
    pc_a, pc_b = numbers_of("a", [a, c]), numbers_of("b", [c])
    check(pc_b["at"][ic] == pc_a["at"][ia] and ia not in pc_b["at"], "(the second PC gives mod c's item the number mod a's has on the first)", (pc_a["at"], pc_b["at"]))
    p = level("Chests")
    p["normal"]["gimmicks"] = [chest(levelrefs._word(*pc_a["at"][i])) for i in (ia, ic)]
    p = saved(p, pc_a)
    check(gives(p) == [ia, ic], "the first PC: two chests, two items")
    pc("items_a")
    pack = pack_of(p)
    pc("items_b")
    q = disk(sharepack.import_any(pack)["project"])
    q, _notes = levelrefs.prepare(q, pc_b, mods={}, strict=False)   # (opened)
    check(gives(q) == [ia, ic] and len(q["item_slots"]) == 2, "opened on the second PC: still two different items", gives(q))
    words = [int(g["params"][32:40], 16) for g in q["normal"]["gimmicks"]]
    check(words[1] == levelrefs._word(*pc_b["at"][ic]), "the item numbered here has this PC's number")
    check(words[0] not in {levelrefs._word(*v) for v in pc_b["at"].values()}, "the other one's word is no item's number here", hex(words[0]))
    for _ in range(3):   # (saved and opened again: it stays put)
        q = saved(q, pc_b)
        q, notes = levelrefs.prepare(q, pc_b, mods={}, strict=False)
    check(gives(q) == [ia, ic] and not notes and [int(g["params"][32:40], 16) for g in q["normal"]["gimmicks"]] == words, "saved and opened again there: nothing moves", notes)
    back, _notes = levelrefs.prepare(q, pc_a, mods={}, strict=False)
    check(gives(back) == [ia, ic] and [g["params"] for g in back["normal"]["gimmicks"]] == [g["params"] for g in p["normal"]["gimmicks"]],
          "back on the first PC: the chests are as they were made", gives(back))

    q = copy.deepcopy(p)
    levelrefs.remap_items(q, {"at": {}, "items": {}})
    check(q == p, "a PC that numbers neither keeps every word")
    both = {"at": {ia: pc_a["at"][ic], ic: pc_a["at"][ia]}, "items": {}}
    levelrefs.remap_items(q, both)
    check(gives(q) == [ia, ic] and int(q["normal"]["gimmicks"][0]["params"][32:40], 16) == levelrefs._word(*pc_a["at"][ic]), "two items that swapped numbers swap right")


def test_many_items():
    print("-- 300 different mod items in one level")
    mod, ids = identity.mint(), [identity.mint() for _ in range(300)]

    def nums(shift):
        at = {u: ("spell", 40 + (i + shift) % 300) for i, u in enumerate(ids)}
        return {"at": at, "items": {u: {"kind": "spell", "index": at[u][1], "name": "item %d" % i, "mod_uuid": mod, "mod_id": "m",
                                        "mod_title": "M", "on": True} for i, u in enumerate(ids)}}
    p = level("Many")
    p["normal"]["gimmicks"] = [chest(levelrefs._word("spell", 40 + i)) for i in range(300)]
    p = saved(p, nums(0))
    check(len(p["item_slots"]) == 300, "the map holds them all", len(p["item_slots"]))
    q, notes = levelrefs.prepare(p, nums(7), mods={}, strict=False)
    wrong = [i for i, g in enumerate(q["normal"]["gimmicks"]) if int(g["params"][32:40], 16) != levelrefs._word(*nums(7)["at"][ids[i]])]
    check(not wrong and len(notes) == 300, "a PC that numbers them otherwise: every chest gives its own item", "%d wrong, first %s" % (len(wrong), wrong[:3]))
    check(gives(q) == ids, "and the map agrees")
    half = {"at": {u: v for i, (u, v) in enumerate(nums(7)["at"].items()) if i % 2}, "items": {}}
    q, _notes = levelrefs.prepare(p, half, mods={}, strict=False)
    check(gives(q) == ids, "a PC with every second one: no two become one")
    q, _notes = levelrefs.prepare(q, nums(0), mods={}, strict=False)
    check(q["normal"]["gimmicks"] == p["normal"]["gimmicks"], "and back: as they were")


def test_copy_name():
    print("-- the name of an imported level")
    pc("name_a")
    pack = pack_of(level("X - Copy (2)"))
    pc("name_b")
    r = sharepack.import_any(pack)
    check(r["project"] == "X - Copy (2)" and not r["renamed"], "\"X - Copy (2)\" keeps its name", r)
    check(disk("X - Copy (2)")["name"] == "X - Copy (2)", "inside the file too")
    r = sharepack.import_any(pack)
    check(r["project"] != "X - Copy (2)" and sharepack.NAME_RE.match(r["project"]) and len(r["renamed"]) == 1, "imported again: a free name, said", r)
    check(len([f for f in os.listdir(sharepack.PROJECTS) if f.endswith(".json")]) == 2, "both levels are there")
    pack = pack_of(level("Bad"))
    b = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(pack)) as z, zipfile.ZipFile(b, "w") as out:
        for n in z.namelist():
            out.writestr(n, json.dumps(dict(json.loads(z.read(n)), name="..\\a/b:c")) if n == "project.json" else z.read(n))
    r = sharepack.import_any(b.getvalue())
    check(not set(r["project"]) & set("\\/:."), "a name that would leave the folder is still cleaned", r["project"])


def test_save_backups():
    print("-- the save backups an install's music clean-up deletes")
    folder = os.path.join(TOP, "save_backups")
    os.makedirs(folder)
    old = time.time() - 3600
    clears = ["savedata_20260101-000000_abcdef.dat", "savedata_20260101-000001_abcdef_clear.dat"]
    for n in clears:
        with open(os.path.join(folder, n), "wb") as f:
            f.write(b"kept")
        os.utime(os.path.join(folder, n), (old, old))
    save = os.path.join(TOP, "savedata.dat")
    real = savemusic.chapter_music
    savemusic.chapter_music = lambda d: {14: ("BGM_1_1", "", "")}
    try:
        for i in range(savemusic.BACKUPS_KEPT + 5):
            d = bytearray(savemusic.SAVE_SIZE)
            struct.pack_into(">I", d, savemusic.KEYS + 12 * 14, 0xDEAD0000 + i)
            d[savemusic.FLAGS + 3 * 14] = 1
            with open(save, "wb") as f:
                f.write(d)
            changed = savemusic.refresh(TOP, [14], folder, saves=[save])
            newest = max((os.path.join(folder, n) for n in os.listdir(folder)), key=os.path.getmtime)
            os.utime(newest, (old + 60 + i, old + 60 + i))   # (one a second: the order is by time)
    finally:
        savemusic.chapter_music = real
    left = sorted(os.listdir(folder))
    own = [n for n in left if n.endswith("_music.dat")]
    check(changed == [save] and len(own) == savemusic.BACKUPS_KEPT, "the clean-up keeps its own %d newest" % savemusic.BACKUPS_KEPT, len(own))
    keys = {struct.unpack_from(">I", open(os.path.join(folder, n), "rb").read(), savemusic.KEYS + 12 * 14)[0] & 0xFFFF for n in own}
    check(keys == set(range(5, savemusic.BACKUPS_KEPT + 5)), "the newest ones, each the save as it was before", sorted(keys))
    check(all(n in left for n in clears), "Clear Save Data's backups all stay", left[:3])


def test_openhod_music():
    """An OpenHoD save after a level's music changed: the chapter's keys go in its CHUU entry and in the stock block at
    the number OHMT gives it; every other byte stays."""
    old, new, own = savemusic.cue_key("BGM_1_1"), savemusic.cue_key("BGM_1_2"), savemusic.cue_key("BGM_1_B1")
    mine, other = identity.mint(), identity.mint()
    entry = lambda u: {"uuid": u, "high_score": [5, 6], "best_time": [700, 800], "bgm": [old, own, 0],  # noqa: E731
                       "bgm_flags": [1, 1, 0], "cleared": [1, 0], "music": other}

    def save(numbers, chuu_version=1):
        s = bytearray(savemusic.SAVE_SIZE)
        for n in (14, 20):
            struct.pack_into(">2I", s, savemusic.KEYS + 12 * n, old, own)
            s[savemusic.FLAGS + 3 * n:savemusic.FLAGS + 3 * n + 2] = b"\1\1"
        chunks = [(saveconvert.CHUU, chuu_version, 0, saveconvert.encode_chuu([entry(other), entry(mine)])), (b"ZZZZ", 1, 0, b"kept")]
        if numbers is not None:
            chunks.insert(0, (saveconvert.OHMT, 1, 0, saveconvert.encode_ohmt({"numbers": numbers})))
        return bytes(s) + saveconvert.build_area(chunks)

    def after(data, chapters=(20,)):
        p = os.path.join(TOP, "openhod.dat")
        with open(p, "wb") as f:
            f.write(data)
        changed = savemusic.refresh(TOP, list(chapters), None, saves=[p])
        with open(p, "rb") as f:
            return bool(changed), f.read()

    def look(data):
        chunks = saveconvert.split_save(data)[1]
        es = {e["uuid"]: e for t, _v, _f, d in chunks if t == saveconvert.CHUU for e in saveconvert.decode_chuu(d)}
        return es, {n: struct.unpack_from(">I", data, savemusic.KEYS + 12 * n)[0] for n in (14, 20)}
    real = savemusic.chapter_music, savemusic.chapter_uuids
    savemusic.chapter_music = lambda d: {20: ("BGM_1_2", "BGM_1_B1", ""), 40: ("BGM_1_2", "BGM_1_B1", "")}
    savemusic.chapter_uuids = lambda d: {20: mine, 40: mine}
    try:
        kind = saveconvert.KIND_CHAPTER
        before = save([(kind, 14, mine), (kind, 20, other)])   # (saved while the level was chapter 14; it is 20 now)
        changed, data = after(before)
        es, stock = look(data)
        want = dict(entry(mine), bgm=[0, own, 0], bgm_flags=[0, 1, 0])
        check(changed and es[mine] == want, "OpenHoD: the old stage track goes, boss track and records stay", es[mine])
        check(es[other] == entry(other), "OpenHoD: another chapter's entry stays")
        check(stock == {14: 0, 20: old}, "OpenHoD: the stock block by the save's own number, not today's", stock)
        diff = [i for i in range(len(before)) if before[i] != data[i]]
        check(len(data) == len(before) and len(diff) <= 10 and data.endswith(b"kept"), "OpenHoD: nothing else changes", diff)
        check(after(data) == (False, data), "OpenHoD: a second install changes nothing")
        check(look(after(save(None))[1])[1] == {14: old, 20: 0}, "OpenHoD: without a number list, today's number")
        check(look(after(save([(kind, 14, mine)]), (40,))[1])[0][mine]["bgm"][0] == 0, "OpenHoD: a chapter above 32 too")
        same = save([(kind, 14, mine)]).replace(struct.pack(">I", old), struct.pack(">I", new))
        check(after(same) == (False, same), "OpenHoD: music that is already right stays")
        for what, bad in (("cut short", before[:-3]), ("another CHUU version", save(None, 2)), ("not OpenHoD", before[:15104] + b"junk" * 9)):
            check(after(bad) == (False, bad), "OpenHoD: a save %s is left alone" % what)
    finally:
        savemusic.chapter_music, savemusic.chapter_uuids = real
    d = os.path.join(TOP, "pk", "HoDMod_20")
    os.makedirs(os.path.join(d, "data", "stage"))
    from hodlib.stage import StageDef
    with open(os.path.join(d, "data", "stage", "stage20_def.dat"), "wb") as f:
        f.write(b"x")
    with open(os.path.join(d, "mod.json"), "w") as f:
        json.dump({"uuid": mine.upper()}, f)
    parse, StageDef.parse_all = StageDef.__dict__["parse_all"], staticmethod(lambda b: [types.SimpleNamespace(chapter=20)])
    try:
        check(savemusic.chapter_uuids(os.path.join(TOP, "pk")) == {20: mine}, "an installed level's uuid by its chapter")
    finally:
        StageDef.parse_all = parse


def run(test, *a):
    """One test; an exception is a failure, and the others still run."""
    try:
        test(*a)
    except Exception:  # noqa: BLE001
        check(False, test.__name__, traceback.format_exc()[-700:])


def main():
    real = {(m, k): getattr(m, k) for m, ks in ((library, ("ROOT", "PATHS", "GAME_DATA", "CONTENT", "CONTENT_ROOT")), (music, ("ROOT",)),
            (sharepack, ("PROJECTS", "ASSETS", "MUSIC", "EXPORTS")), (tilesets, ("ROOT",))) for k in ks}
    try:
        for t in (test_music_zones, test_named_tracks, test_two_mods, test_many_items, test_copy_name, test_save_backups, test_openhod_music):
            run(t)
    finally:
        for (m, k), v in real.items():
            setattr(m, k, v)
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_level_share_items: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
