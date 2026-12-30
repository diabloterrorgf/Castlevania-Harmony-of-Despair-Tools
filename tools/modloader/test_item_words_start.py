"""Installed chapters' item words moved to the start's numbers by UUID (docs/research/ITEM_WORDS_AT_START.md,
B-tools-mod2-items-installed-chapters), outside the game: hodlib/itemwords.py on made-up set files and enemy tables,
the start's redirect rows (hodmods.Mods.add_redirects with file bytes), modloader._item_words_serve, and a real scan of
collision-shapes (format 2 Jump/Speed Boots) on the made-up Mod Loader of test_mod2check. Nothing is installed.
  .venv/Scripts/python.exe -I tools/modloader/test_item_words_start.py"""
import json
import os
import shutil
import struct
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod, itemslots, itemwords, levelrefs  # noqa: E402
from hodlib.stage import Gimmick, SetFile  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402

FAILS = []
A, B, C = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222", \
    "33333333-3333-4333-8333-333333333333"
JUMP, SPEED = "baba0f77-e5ec-4b96-bbc5-0a0252485b81", "dc63a87a-cf30-4920-bee4-ded3f0825280"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def w(kind, index):
    return itemslots.value(kind, index, "ref")


def gim(name, words):
    return Gimmick(10, 20, name, b"".join(struct.pack(">I", v) for v in words))


def set_file(words_a, words_b):
    """A set file placing A's and B's words in a setItem, a treasureBox, a searchSwitch and an attackBreakWall, plus a
    gimmick that holds the same numbers in words that are no items."""
    sf = SetFile(players=[(1, 2)])
    sf.gimmicks = [gim("setItem", [0, 0, words_a, 5, 6, words_b]),
                   gim("treasureBox", [0, 0, 0, 0, words_b, 1, words_a, 1, 0]),
                   gim("searchSwitch", [0, 0, 0, 0, words_a]),
                   gim("+attackBreakWall", [0, 0, words_b]),
                   gim("candle", [words_a, words_b])]
    return sf.serialize()


def enemy_table(*drops):
    recs = []
    for d in drops:
        r = bytearray(0x60)
        struct.pack_into(">III", r, 0x1C, *d)
        r[0x50:0x55] = b"ce_01"
        recs.append(bytes(r))
    return struct.pack(">4sII", b"ENEM", 1, len(recs)) + b"".join(recs)


def words_at(b, offsets):
    return [struct.unpack_from(">I", b, o)[0] for o in offsets]


def diff(a, b):
    return [i for i in range(len(a)) if a[i] != b[i]] if len(a) == len(b) else None


def item_map(**kv):
    return {u: {"kind": k, "index": i, "name": "x"} for u, (k, i) in kv.items()}


def test_rewrite():
    print("-- itemwords.rewrite_set / rewrite_enemies: only the item words move, every other byte stays")
    a0, b0, a1, b1 = w("consumable", 64), w("consumable", 65), w("consumable", 66), w("consumable", 67)
    raw = set_file(a0, b0)
    new = itemwords.rewrite_set(raw, {a0: a1, b0: b1})
    sf = SetFile.parse(new)
    p = [[struct.unpack_from(">I", g.params, 4 * k)[0] for k in range(len(g.params) // 4)] for g in sf.gimmicks]
    check(p[0] == [0, 0, a1, 5, 6, b1] and p[1] == [0, 0, 0, 0, b1, 1, a1, 1, 0] and p[2][4] == a1 and p[3][2] == b1,
          "setItem, treasureBox, searchSwitch and a +attackBreakWall moved (%s)" % [[hex(v) for v in x] for x in p[:4]])
    check(p[4] == [a0, b0], "a gimmick whose words are no items keeps them")
    d = diff(raw, new)
    check(d is not None and len(d) <= 7 * 4 and len(raw) == len(new), "same size, only word bytes differ (%d)" % len(d or []))
    swap = itemwords.rewrite_set(raw, {a0: b0, b0: a0})
    p = SetFile.parse(swap).gimmicks[0].params
    check(words_at(p, (8, 20)) == [b0, a0], "two items that swapped numbers swap right")
    check(itemwords.rewrite_set(raw, {w("consumable", 90): a1}) is None, "nothing placed moved: None")
    try:
        itemwords.rewrite_set(b"XXXX" + raw[4:], {a0: a1})
        check(False, "not a set file: refused")
    except ValueError:
        check(True, "not a set file: refused")
    sw = SetFile.parse(raw)
    sw.wide = True
    sw.gimmicks.append(Gimmick(70000, 30, "setItem", struct.pack(">3I", 0, 0, a0)))
    try:
        wide = sw.serialize()
    except Exception as e:  # noqa: BLE001
        wide = None
        print("     (no wide set file: %s)" % e)
    if wide:
        nw = itemwords.rewrite_set(wide, {a0: a1})
        back = SetFile.parse(nw)
        check(back.gimmicks[-1].x == SetFile.parse(wide).gimmicks[-1].x and nw[len(wide) - 24:] == wide[-24:] and words_at(back.gimmicks[-1].params, (8,)) == [a1] and len(nw) == len(wide),
              "a wide set file: its far gimmick's word moved, its table kept")
    et = enemy_table((a0, 0, b0), (w("weapon", 3), a0, 0))
    ne = itemwords.rewrite_enemies(et, {a0: a1, b0: b1})
    check(words_at(ne, (12 + 0x1C, 12 + 0x20, 12 + 0x24, 12 + 0x60 + 0x1C, 12 + 0x60 + 0x20)) ==
          [a1, 0, b1, w("weapon", 3), a1] and len(diff(et, ne)) <= 12, "enemy drops common/rare/soul moved, stock kept")
    check(itemwords.rewrite_enemies(et, {w("consumable", 90): a1}) is None, "an enemy table with nothing moved: None")


def make_install(tmp):
    """content root with an editor install, a Mod Loader install, a chapter without map and an official package."""
    a0, b0 = w("consumable", 64), w("consumable", 65)
    root = os.path.join(tmp, "content")
    ed = os.path.join(root, "HoDEditor_23")
    put(os.path.join(ed, "data", "stage", "stage23_00_set.dat"), set_file(a0, b0))
    put(os.path.join(ed, "data", "stage", "stage23_00_set_hard.dat"), set_file(a0, 0))
    put(os.path.join(ed, "data", "stage", "stage23_def.dat"), b"DEF")
    put(os.path.join(ed, "data", "enemy", "EnemyParam23.dat"), enemy_table((a0, 0, 0)))
    put(os.path.join(ed, "editor_project.json"), json.dumps(
        {"item_slots": item_map(**{A: ("consumable", 64), B: ("consumable", 65)})}).encode())
    md = os.path.join(root, "HoDMod_24")
    put(os.path.join(md, "data", "stage", "stage24_00_set.dat"), set_file(b0, a0))
    put(os.path.join(md, "data", "stage", "survival_set.dat"), set_file(b0, 0))
    nm = os.path.join(root, "HoDMod_25")
    put(os.path.join(nm, "data", "stage", "stage25_00_set.dat"), set_file(a0, b0))
    off = os.path.join(root, "official")
    put(os.path.join(off, "data", "stage", "x_set.dat"), set_file(a0, b0))
    pkgs = [{"folder": ed, "name": "HoDEditor_23", "kind": "editor", "title": "Ed", "mod": None},
            {"folder": md, "name": "HoDMod_24", "kind": "mod", "title": "Pack",
             "mod": {"item_slots": item_map(**{A: ("consumable", 64), B: ("consumable", 65)})}},
            {"folder": nm, "name": "HoDMod_25", "kind": "mod", "title": "Old", "mod": {}},
            {"folder": off, "name": "official", "kind": "official", "title": "DLC", "mod": None}]
    return root, pkgs


def snapshot(root):
    out = {}
    for d, _s, fs in os.walk(root):
        for f in fs:
            with open(os.path.join(d, f), "rb") as fh:
                out[os.path.join(d, f)] = fh.read()
    return out


def test_plan():
    print("-- itemwords.plan: the installed chapters' files whose words moved, by each chapter's map")
    tmp = tempfile.mkdtemp(prefix="itemwords_")
    try:
        root, pkgs = make_install(tmp)
        before = snapshot(root)
        at = {A: ("consumable", 66), B: ("consumable", 67), C: ("consumable", 64)}
        extra, notes = itemwords.plan(pkgs, at)
        check(set(extra) == {"content:HoDEditor_23/data/stage/stage23_00_set.dat",
                             "content:HoDEditor_23/data/stage/stage23_00_set_hard.dat",
                             "content:HoDEditor_23/data/enemy/EnemyParam23.dat",
                             "content:HoDMod_24/data/stage/stage24_00_set.dat",
                             "content:HoDMod_24/data/stage/survival_set.dat"} and not notes,
              "the editor install's and the pack's set files, survival and enemy table; no map or official: none (%s)"
              % sorted(extra))
        p = SetFile.parse(extra["content:HoDMod_24/data/stage/stage24_00_set.dat"]).gimmicks[0].params
        check(words_at(p, (8, 20)) == [w("consumable", 67), w("consumable", 66)], "the pack's words by its own map")
        check(snapshot(root) == before, "the install is not written")
        check(itemwords.plan(pkgs, {A: ("consumable", 64), B: ("consumable", 65)}) == ({}, []), "nothing moved: no rows")
        ex2, _n = itemwords.plan(pkgs, {B: ("consumable", 64)})   # (A's mod off: A keeps its word; B moves onto 64)
        p = SetFile.parse(ex2["content:HoDEditor_23/data/stage/stage23_00_set.dat"]).gimmicks[0].params
        check(words_at(p, (8, 20)) == [w("consumable", 64), w("consumable", 64)],
              "an item this start doesn't number keeps its word (spec §5)")
        ex3, n3 = itemwords.plan(pkgs, at, taken=["CONTENT:HoDMod_24/data/stage/stage24_00_set.dat"])
        check("content:HoDMod_24/data/stage/stage24_00_set.dat" not in ex3 and any("game mod serves" in n for n in n3),
              "a file a game mod serves already: left, with a note")
        put(os.path.join(root, "HoDMod_24", "data", "stage", "stage24_00_set.dat"), b"SSD*" + b"\0" * 12 +
            struct.pack(">2I", 0x20, 0x40) + b"\0" * 8 + struct.pack(">H", 0x3FFF) + b"\0" * 30)
        ex4, n4 = itemwords.plan(pkgs, at)
        check("content:HoDMod_24/data/stage/stage24_00_set.dat" not in ex4 and any("keeps its item numbers" in n for n in n4)
              and "content:HoDMod_24/data/stage/survival_set.dat" in ex4, "a damaged set file: a note, the rest served")
        put(os.path.join(root, "HoDEditor_23", "editor_project.json"), b"{bad")
        check(not any(k.startswith("content:HoDEditor_23/") for k in itemwords.plan(pkgs, at)[0]),
              "an unreadable editor_project.json: no map, nothing moved")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_add_redirects_bytes():
    print("-- hodmods.Mods.add_redirects with file bytes (the items' rows) after the roster's")
    tmp = tempfile.mkdtemp(prefix="itemwords_redir_")
    try:
        built, dlc = os.path.join(tmp, "built"), os.path.join(tmp, "dlc")
        src = os.path.join(tmp, "src.bin")
        put(src, b"abc")
        obj = types.SimpleNamespace(built=built, start_redirects=None)
        hodmods.Mods.add_redirects(obj, {"content:P_21/data/x.opd": (src, None)}, None, dlc)
        table = hodmods.Mods.add_redirects(obj, {"content:HoDMod_24/data/stage/s_set.dat": b"NEW"}, None, dlc,
                                           label="an installed chapter's items", sub="items", what="items")
        txt = open(table, encoding="utf-8").read().splitlines()
        got = dict(ln.split("\t", 1) for ln in txt if "\t" in ln)
        check(set(got) == {"content:P_21/data/x.opd", "content:HoDMod_24/data/stage/s_set.dat"} and
              got["content:HoDMod_24/data/stage/s_set.dat"].startswith(os.path.join(os.path.dirname(table), "items")) and
              open(got["content:HoDMod_24/data/stage/s_set.dat"], "rb").read() == b"NEW" and
              open(got["content:P_21/data/x.opd"], "rb").read() == b"abc",
              "the roster's row and the items' row in one table, the bytes in its items folder (%s)" % got)
        try:
            hodmods.Mods.add_redirects(obj, {"content:HoDMod_24/data/stage/s_set.dat": b"X"}, None, dlc,
                                       label="an installed chapter's items", sub="items")
            check(False, "a path named twice: refused")
        except hodmod.PatchError as e:
            check("an installed chapter's items serves" in str(e), "a path named twice: refused (%s)" % e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_serve():
    print("-- modloader._item_words_serve: rows on an OpenHoD build that serves content rows, never a stop")
    tmp = tempfile.mkdtemp(prefix="itemwords_serve_")
    H = ml.HODMODS
    names = ("start_item_at", "start_redirects", "fork_serves_content", "built", "_game_data")
    saved = {k: H.__dict__.get(k) for k in names}
    old_pk, old_mk = ml.packages, ml.marketplace
    try:
        root, pkgs = make_install(tmp)
        ml.packages, ml.marketplace = (lambda cfg: pkgs), (lambda cfg: root)
        H.built, H._game_data = os.path.join(tmp, "built"), (lambda cfg: None)
        H.start_redirects = None
        H.start_item_at = {A: ("consumable", 66), B: ("consumable", 67)}
        H.fork_serves_content = lambda cfg: False
        check(ml._item_words_serve({}) == [] and H.start_redirects is None, "not a content-rows build: nothing")
        H.fork_serves_content = lambda cfg: True
        notes = ml._item_words_serve({})
        txt = open(H.start_redirects, encoding="utf-8").read().splitlines() if H.start_redirects else []
        rows = [ln.split("\t", 1)[0] for ln in txt if "\t" in ln]
        check(not notes and len(rows) == 5 and all(r.startswith("content:HoD") for r in rows),
              "five rows served (%s)" % rows)
        H.start_item_at = None
        H.start_redirects = None
        check(ml._item_words_serve({}) == [] and H.start_redirects is None, "no numbering this start: nothing")
    finally:
        ml.packages, ml.marketplace = old_pk, old_mk
        for k, v in saved.items():
            if v is None:
                H.__dict__.pop(k, None)
            else:
                setattr(H, k, v)
        shutil.rmtree(tmp, ignore_errors=True)


def test_real_scan():
    print("-- a real scan: collision-shapes' format 2 boots numbered anew, a chapter placed at the format 1 numbers")
    sys.path.insert(0, os.path.join(TOOLS, "hodlib"))
    try:
        import test_mod2check as t
        from hodlib import mod2check
    except ImportError as e:
        check(False, "test_mod2check: %s" % e)
        return
    mod2check.TOOLS_READY = True
    t.fake_images()
    with open(os.path.join(TOOLS, "modloader", "mods", "collision-shapes.hodmod"), "rb") as f:
        elef = f.read()
    tmp = tempfile.mkdtemp(prefix="itemwords_scan_")
    try:
        class All(frozenset):
            def __contains__(self, x):
                return True
        ld = t.Loader(tmp, feats=All())
        put(os.path.join(ld.dir, "collision-shapes.hodmod"), elef)
        ld.store["hodmods.json"]["collision-shapes"] = {"enabled": True, "order": 0}
        put(os.path.join(tmp, "data", itemslots.REGISTRY_FILE),
            json.dumps({"version": 2, "consumable": {JUMP: 64, SPEED: 65}}).encode())
        _mods, stack = ld.scan()
        at = dict(stack.slots.at)
        jw, sw = levelrefs._word(*at[JUMP]), levelrefs._word(*at[SPEED])
        check(at.get(JUMP) and at.get(SPEED) and (jw, sw) != (w("consumable", 64), w("consumable", 65)),
              "the start numbers the boots apart from the registry's 64/65 (%s, %s)" % (at.get(JUMP), at.get(SPEED)))
        folder = os.path.join(tmp, "content", "HoDMod_30")
        put(os.path.join(folder, "data", "stage", "stage30_00_set.dat"), set_file(w("consumable", 64), w("consumable", 65)))
        pk = [{"folder": folder, "name": "HoDMod_30", "kind": "mod", "title": "Boots",
               "mod": {"item_slots": item_map(**{JUMP: ("consumable", 64), SPEED: ("consumable", 65)})}}]
        extra, _n = itemwords.plan(pk, at)
        p = SetFile.parse(extra.get("content:HoDMod_30/data/stage/stage30_00_set.dat", b"SSD*")).gimmicks[0].params \
            if extra else b""
        check(bool(p) and words_at(p, (8, 20)) == [jw, sw], "the chapter's boots served at this start's numbers")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_rewrite()
    test_plan()
    test_add_redirects_bytes()
    test_serve()
    test_real_scan()
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
