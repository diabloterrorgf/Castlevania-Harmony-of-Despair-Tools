"""M4 step 1 offline tests (a from-scratch enemy described as data: ownedit.py and the enemylib "own" kind); run through
`python -m hodlib.scratch.selftest` or directly:

  python -m hodlib.scratch.selftest_m4 [test ...]     (from tools/; no names: the M4 tests)

  m4model    the own section: validate round trips, a newer version refused ("made with newer tools"), the other
             refusals; the library's own kind (validate, new, to_level, save keeps its name and address)
  m4sheet    sheet slicing: margins, spacing, columns, empty cells, a sheet too small; a frame on an empty cell refused
  m4snort    Snort described as JSON (pictures, and again as one sheet) through ownedit gives byte-identical opd / csr /
             col and XEX to m3's own build (and to the stored M3 build when it is here)
  m4package  a level with a library own enemy: build, stale check, used_slots, build_package (stage), .hodchapter format
             6, finalize; .hodenemy export and import of the store and its modules. Host libraries are stand-ins (the
             packaging never runs them); the test enemy has its own name and guest slot and is removed afterwards
  m4colours  colour loss: a part over 15 colours reduced to 15 and reported (artpack.reduced / warnings, build log)
  m4loop     (step 3) the per-animation mode table: a non-looping animation plays once and `anim_done` follows the
             exe's +40 (m3world with the exe's playback modelled); equal flags keep the M3 form (no table)
  m4gameart  a frame referencing a base's pictures builds from the files found on this PC (the folder lookup faked
             with our own art) and is refused clearly when the base game / DLC is not there; its build records the
             reference and never travels in a .hodenemy
"""
import hashlib
import io
import json
import os
import shutil
import tempfile
import zipfile

import numpy as np

from .. import library


def _tmp():
    return tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))


def snort_own(assets, name=None, stem=None, image_base=None):
    """Snort (m3) as an own section with one picture per frame, the pictures written into `assets`."""
    from PIL import Image
    from . import m3
    imgs, frames = [], []
    for i, kw in enumerate(m3.FRAMES):
        rgba, pivot, box = m3.draw_frame(**kw)
        n = "%s_f%d.png" % (stem or m3.STEM, i)
        Image.fromarray(rgba, "RGBA").save(os.path.join(assets, n))
        imgs.append(n)
        frames.append({"src": i, "pivot": list(pivot), "boxes": [list(box)]})
    return {"v": 1, "name": name or m3.NAME, "image_base": "0x%08X" % (image_base or m3.IMAGE_BASE),
            "stem": stem or m3.STEM, "images": imgs, "frames": frames,
            "anims": [{"name": n, "keys": [list(k) for k in ks], "loop": True} for n, ks in m3.ANIMS],
            "move": {"think": "ai", "gravity": True, "box": "auto", "half": m3.BOX_HALF}}


def snort_sheet_own(assets, margin=(3, 2), spacing=(2, 5), columns=4):
    """Snort with its 10 frames on one sheet (cells W x H, the given margin, spacing and columns)."""
    from PIL import Image
    from . import m3
    own = snort_own(assets)
    rows = (len(m3.FRAMES) + columns - 1) // columns
    sheet = np.zeros((margin[1] + rows * (m3.H + spacing[1]), margin[0] + columns * (m3.W + spacing[0]), 4), np.uint8)
    for i, kw in enumerate(m3.FRAMES):
        x, y = margin[0] + (i % columns) * (m3.W + spacing[0]), margin[1] + (i // columns) * (m3.H + spacing[1])
        sheet[y:y + m3.H, x:x + m3.W] = m3.draw_frame(**kw)[0]
    Image.fromarray(sheet, "RGBA").save(os.path.join(assets, "snort_sheet.png"))
    own.pop("images")
    own["sheet"] = {"image": "snort_sheet.png", "cell": [m3.W, m3.H], "count": len(m3.FRAMES), "margin": list(margin),
                    "spacing": list(spacing), "columns": None}
    return own


def _refused(fn, words):
    try:
        fn()
    except ValueError as ex:
        assert words in str(ex), "expected %r, got %r" % (words, str(ex))
        return str(ex)
    raise AssertionError("not refused (%s)" % words)


# ---------------------------------------------------------------------- m4model
def t_m4model():
    from . import m3, ownedit
    from .. import enemylib
    tmp = _tmp()
    try:
        own = snort_own(tmp)
        c = ownedit.validate(own)
        assert ownedit.validate(json.loads(json.dumps(c))) == c, "validate does not round-trip"
        assert c["move"]["box"] == "auto" and c["anims"][0]["loop"] is True and c["frames"][3]["src"] == 3
        d = ownedit.new_own("zqtst", 0x87A00000)
        assert ownedit.validate(d) == d and d["frames"] == [] and d["move"] == {"think": "idle", "gravity": False,
                                                                               "box": None, "half": None}
        _refused(lambda: ownedit.check_build(d), "no frames")
        p = dict(own, move={"think": "patrol", "gravity": True, "box": [-9, -24, 9, 1],
                            "patrol": {"speed": 50, "pauses": [0.5, 1.0], "walk": 1}})
        cp = ownedit.validate(p)
        assert cp["move"]["patrol"]["speed"] == 50.0 and ownedit.validate(cp) == cp
        n = 0

        def bad(change, words):
            nonlocal n
            o = json.loads(json.dumps(own))
            change(o)
            _refused(lambda: ownedit.validate(o), words)
            n += 1
        bad(lambda o: o.update(v=3), "made with newer tools")   # (2: a ROM block, 2026-12-05)
        bad(lambda o: o.pop("v"), "no version")
        bad(lambda o: o.update(v=True), "no version")
        bad(lambda o: o["frames"][0].update(boxes=[[0, 0, 1, 1]] * 5), "more than 4 boxes")
        bad(lambda o: o["frames"][0].update(boxes=[[5, 0, 1, 1]]), "negative size")
        bad(lambda o: o["frames"][0].update(src=10), "picture")
        bad(lambda o: o["frames"][0].update(game=1), "a picture (src) or a game frame (game)")
        bad(lambda o: o["anims"][0]["keys"].append([10, 5]), "key's frame")
        bad(lambda o: o["anims"][0]["keys"].append([1, 0]), "key's length")
        bad(lambda o: o["move"].update(gravity=False), "gravity on and a collision box")
        bad(lambda o: o["move"].update(think="idle", box=None), "gravity needs a collision box")
        bad(lambda o: o["move"].update(think="fly"), "stand still, patrol or my AI")
        bad(lambda o: o["move"].update(box=[9, -24, -9, 1]), "negative size")
        bad(lambda o: o["move"].update(box=[0, -24, 0, 1]), "l < r")
        bad(lambda o: o["move"].update(half=40), "half width")
        bad(lambda o: o.update(sheet={"image": "x.png", "cell": [8, 8], "count": 2}), "not both")
        bad(lambda o: o.update(stem="Snort!"), "sprite stem")
        bad(lambda o: o.update(name="DLL_Snort2"), "bad game name")
        bad(lambda o: o.update(image_base="0x87C00001"), "guest address")
        bad(lambda o: o["images"].__setitem__(0, "../x.png"), "picture name")
        bad(lambda o: o["frames"].append({"game": 3, "pivot": [0, 0]}), "does not list")
        bad(lambda o: o.update(**{"from": {"base": "DLL_Nobody", "pieces": []}}), "no known enemy")
        bad(lambda o: o["move"].update(think="patrol", patrol={"speed": 900}), "patrol: speed")
        bad(lambda o: o["move"].update(think="patrol", patrol={"walk": 9}), "patrol's walk animation")
        bad(lambda o: o["frames"][1].update(name="a name that is far too long"), "15 plain characters")
        # the library's own kind
        e = {"id": "zqtst", "version": 3, "kind": "own", "base": "own", "name": "Test boar", "desc": "d", "bestiary": True,
             "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0xD0001, "common_chance": 1000,
             "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11, "ai": m3.AI,
             "own": snort_own(tmp, name="DLL_ZQTST", stem="zqtst", image_base=0x87A00000)}
        v = enemylib.validate(e)
        assert v["kind"] == "own" and v["base"] == "own" and v["own"]["name"] == "DLL_ZQTST" and v["ai"]["mode"] == "replace"
        assert enemylib.validate(json.loads(json.dumps(v))) == v, "the library's validate does not round-trip"
        entry, art = enemylib.to_level(v)
        assert art is None and entry["base"] == "own" and entry["own"] == {"name": "DLL_ZQTST", "image_base": "0x87A00000"}
        assert entry["ai"] == v["ai"] and entry["library"] == {"id": "zqtst", "version": 3}
        from .. import customenemies as ce
        chk, _ = ce.check_project({"custom_enemies": [dict(entry, id="boar")]})
        assert chk[0]["own"]["image_base"] == 0x87A00000 and chk[0]["ai"] == v["ai"]
        idle = json.loads(json.dumps(v))
        idle["own"]["move"]["think"] = "patrol"
        assert "ai" not in enemylib.to_level(enemylib.validate(idle))[0], "an AI went to the level without \"my AI\""
        _refused(lambda: enemylib.validate(dict(e, own=dict(e["own"], v=3))), "made with newer tools")
        _refused(lambda: enemylib.validate(dict(e, own=dict(e["own"], name="DLL_ZQTSX"))), "of its id")
        _refused(lambda: enemylib.validate(dict(e, kind="clone")), "the base \"own\" and the kind")
        draft = enemylib.validate(dict(e, ai={"mode": "replace", "level": "script", "script": "state a:\n    nonsense 1\n"}))
        assert draft.get("ai_error") and "ai" not in enemylib.to_level(draft)[0]
        # new() and save() with a library of its own
        old_lib, old_assets = enemylib.LIB, enemylib.ASSETS
        enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), tmp
        try:
            ne = enemylib.new("own", "own", library.CONTENT, library.CONTENT)
            assert ne["kind"] == "own" and ne["own"]["name"] == enemylib.clone_name(ne["id"]) and ne["own"]["stem"] == ne["id"]
            assert int(ne["own"]["image_base"], 16) not in enemylib.used_slots() and ne["hp"] == 20
            s1 = enemylib.save(v)
            assert int(v["own"]["image_base"], 16) in enemylib.used_slots(), "used_slots misses a library own enemy"
            assert "dll_zqtst" in enemylib.build_users()
            lst = [x for x in enemylib.list_all() if x["id"] == "zqtst"][0]
            assert lst["build"]["stale"] and lst["build"]["why"] == "not built yet"
            _refused(lambda: enemylib.save(dict(s1, own=dict(s1["own"], image_base="0x87B00000"))), "keeps its kind")
        finally:
            enemylib.LIB, enemylib.ASSETS = old_lib, old_assets
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ("own section round-trips (pictures, patrol); %d refusals incl. a newer version (\"made with newer tools\"); "
            "the library's own kind: validate round-trips, to_level (AI only for \"my AI\"), a draft AI kept, new, save "
            "keeps the address, used_slots and build_users count it, list_all says \"not built yet\"" % n)


# ---------------------------------------------------------------------- m4sheet
def t_m4sheet():
    from . import ownedit
    W, H = 37, 23
    sheet = np.zeros((H, W, 4), np.uint8)
    cw, ch, (mx, my), (sx, sy) = (8, 6), None, (3, 2), (1, 2)
    cw, ch = 8, 6
    cells = []
    for i in range(12):
        col, row = i % 3, i // 3
        x, y = mx + col * (cw + sx), my + row * (ch + sy)
        if x + cw > W or y + ch > H:
            break
        if i != 5:   # cell 5 stays empty
            sheet[y:y + ch, x:x + cw] = (i * 20, 255 - i * 20, i, 255)
            sheet[y, x] = (1, 2, 3, 255)   # (a corner marks the cell's own top-left)
        cells.append(i)
    # 4 columns fit (3 + 4*9 - 1 = 38 > 37? -> (37 - 3 + 1) // 9 = 3): margins and spacing count
    out, empty = ownedit.slice_sheet(sheet, (cw, ch), 6, (mx, my), (sx, sy))
    fit = (W - mx + sx) // (cw + sx)
    assert fit == 3 and len(out) == 6 and all(c.shape == (ch, cw, 4) for c in out)
    for i, c in enumerate(out):   # cell i: column i % 3, row i // 3
        x, y = mx + (i % 3) * (cw + sx), my + (i // 3) * (ch + sy)
        assert (c == sheet[y:y + ch, x:x + cw]).all()
    exp_empty = [i for i in range(6) if not (sheet[my + (i // 3) * (ch + sy):my + (i // 3) * (ch + sy) + ch,
                                                   mx + (i % 3) * (cw + sx):mx + (i % 3) * (cw + sx) + cw, 3] > 0).any()]
    assert empty == exp_empty, (empty, exp_empty)
    out2, empty2 = ownedit.slice_sheet(sheet, (cw, ch), 4, (mx, my), (sx, sy), columns=2)
    assert all((out2[i] == sheet[my + (i // 2) * (ch + sy):my + (i // 2) * (ch + sy) + ch,
                                 mx + (i % 2) * (cw + sx):mx + (i % 2) * (cw + sx) + cw]).all() for i in range(4))
    rows = (H - my + sy) // (ch + sy)
    _refused(lambda: ownedit.slice_sheet(sheet, (cw, ch), fit * rows + 1, (mx, my), (sx, sy)), "holds %d cells" % (fit * rows))
    _refused(lambda: ownedit.slice_sheet(sheet, (cw, ch), 2, (40, 0), (0, 0)), "holds 0 cells")
    one, e1 = ownedit.slice_sheet(sheet, (W, H), 1)
    assert (one[0] == sheet).all() and e1 == []
    # a frame on an empty cell is refused when the art is made; the empty cell itself is fine unused
    from PIL import Image
    tmp = _tmp()
    try:
        Image.fromarray(sheet, "RGBA").save(os.path.join(tmp, "grid.png"))
        e = empty[0] if empty else None
        assert e is not None
        used = [i for i in range(6) if i != e]
        own = {"v": 1, "name": "DLL_ZQSHT", "image_base": "0x87A00000", "stem": "zqsht",
               "sheet": {"image": "grid.png", "cell": [cw, ch], "count": 6, "margin": [mx, my], "spacing": [sx, sy]},
               "frames": [{"src": i, "pivot": [4, 6], "boxes": [[0, 0, 8, 6]]} for i in used],
               "anims": [{"name": "idle", "keys": [[0, 10], [1, 10]]}], "move": {"think": "idle"}}
        p = ownedit.prepare(own, assets=tmp)
        assert len(p["packed"].frames) == len(used) and p["box"] is None and p["spec"].think == "idle"
        from . import artpack
        img, _ = artpack.render(p["packed"], 0)
        assert (img[..., 3] > 0).sum() == cw * ch
        own["frames"].append({"src": e, "pivot": [0, 0]})
        _refused(lambda: ownedit.prepare(own, assets=tmp), "which is empty")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ("3 columns fit a 37 px sheet with margin 3 and spacing 1; cells left to right, top to bottom, equal to the "
            "sheet's pixels; columns=2; empty cells %s found; a sheet too small refused; a sheet of one cell; a frame on "
            "an empty cell refused, an unused one fine" % empty)


# ---------------------------------------------------------------------- m4snort
def t_m4snort():
    from . import m3, ownedit
    tmp = _tmp()
    out = []
    try:
        _, m3_opd, m3_files, _ = m3.make_art()
        m3_xex = m3.build_xex()[0]
        for what, own in (("pictures", snort_own(tmp)), ("one sheet", snort_sheet_own(tmp))):
            xex, info, p = ownedit.build_xex(json.loads(json.dumps(own)), m3.AI, assets=tmp)
            assert sorted(p["files"]) == sorted(m3_files), (sorted(p["files"]), sorted(m3_files))
            diff = [k for k in m3_files if p["files"][k] != m3_files[k]]
            assert not diff, "%s: %s differ" % (what, diff)
            assert p["box"] == m3.collision_box(), (p["box"], m3.collision_box())
            assert xex == m3_xex, "%s: the XEX differs from m3's" % what
            out.append(what)
        st = os.path.join(library.ROOT, "projects", "enemymods", m3.NAME, "own")
        stored = ""
        if os.path.isdir(st):
            same = open(os.path.join(st, m3.NAME + ".xex"), "rb").read() == m3_xex and all(
                open(os.path.join(st, "sprites", k), "rb").read() == v for k, v in m3_files.items())
            assert same, "the stored M3 build differs from m3's build here"
            stored = "; equal to the stored M3 build"
        # the description SHA-256 does not depend on picture names, only their bytes
        own = snort_own(tmp)
        a = ownedit.description_sha(ownedit.validate(own), m3.AI, assets=tmp)
        shutil.copyfile(os.path.join(tmp, own["images"][0]), os.path.join(tmp, "renamed.png"))
        own2 = json.loads(json.dumps(own))
        own2["images"][0] = "renamed.png"
        assert ownedit.description_sha(ownedit.validate(own2), m3.AI, assets=tmp) == a
        own2["frames"][0]["pivot"][0] += 1
        assert ownedit.description_sha(ownedit.validate(own2), m3.AI, assets=tmp) != a
        b = ownedit.description_sha(ownedit.validate(own), dict(m3.AI, script=m3.SCRIPT.replace("0.6", "0.7")), assets=tmp)
        assert b != a
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ("Snort as JSON (%s): opd, csr, col (%d files) and XEX (%d bytes) byte-identical to m3's%s; the description "
            "SHA-256 follows picture bytes, pivots and the AI, not picture names" % (" and ".join(out), len(m3_files),
                                                                                    len(m3_xex), stored))


# ---------------------------------------------------------------------- m4package
def _fake_modules(name, ib, xex_sha, store):
    """Stand-in host libraries (packaging only: never run) with the description enemymodule.build writes."""
    from ..enemyclone import LAYOUT
    for prof in ("dojutsu", "wrexxial"):
        d = os.path.join(store, name, prof)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "harmonyrecomp_%s.dll" % name), "wb") as f:
            f.write(b"MZ stand-in host library for the M4 packaging test " + prof.encode())
        info = {"name": name, "profile": prof, "guest_path": "dll/enemy/%s.dll" % name.lower(),
                "pe_name": name.lower() + ".dll", "library": "harmonyrecomp_%s.dll" % name, "image_base": "0x%08X" % ib,
                "table_base": "0x%08X" % (ib + 0xA0000), "code_size": "0x100", "runtime_imports": {}, "layout": LAYOUT,
                "xex_sha256": xex_sha}
        with open(os.path.join(d, "%s.%s.json" % (name, prof)), "w") as f:
            json.dump(info, f, indent=1)


def t_m4package():
    from . import m3, ownedit, ownkind
    from .. import build_package, chapterpack, customenemies as ce, enemylib
    eid = "zmfrt"
    name = enemylib.clone_name(eid)
    store = ce.module_store()
    if os.path.exists(os.path.join(store, name)):
        raise AssertionError("%s is in the module store already (a test left it?)" % name)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets = enemylib.LIB, enemylib.ASSETS
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    out = []
    try:
        ib = enemylib.free_slot(library.CONTENT)
        e = {"id": eid, "version": 0, "kind": "own", "base": "own", "name": "Packbo", "desc": "A test boar.",
             "bestiary": True, "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0xD0001,
             "common_chance": 1000, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11,
             "ai": m3.AI, "own": snort_own(assets, name=name, stem=eid, image_base=ib)}
        e = enemylib.save(e)
        assert enemylib.list_all()[0]["build"]["why"] == "not built yet"
        res = ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        assert res["built"] == [] and os.path.isdir(os.path.join(store, name, "own"))
        info = ownkind.read_store(os.path.join(store, name, "own"))
        assert info["desc_sha256"] and info["game_art"] is None and info["ai_sha256"] == ownkind.ai_sha(e["ai"])
        stt = enemylib.build_state(e)
        assert stt["built"] and not stt["stale"] and stt["modules"] == [], stt
        changed = json.loads(json.dumps(e))
        changed["own"]["anims"][0]["keys"][0][1] += 1
        assert enemylib.build_state(enemylib.validate(changed))["stale"], "a changed animation did not make it stale"
        changed = json.loads(json.dumps(e))
        changed["ai"]["script"] = m3.SCRIPT.replace("0.6", "0.7")
        assert enemylib.build_state(enemylib.validate(changed))["stale"], "a changed AI did not make it stale"
        out.append("build current, stale after an animation or AI change")
        xs = info["sha256"][name + ".xex"]
        _fake_modules(name, ib, xs, store)
        assert enemylib.build_state(e)["modules"] == ["dojutsu", "wrexxial"] and not enemylib.build_state(e)["modules_stale"]
        assert ib in enemylib.used_slots(), "used_slots misses the own build"
        # a level with it (Snort's M3 test level, its enemy replaced by the library enemy)
        with open(m3.LEVEL, encoding="utf-8") as f:
            project = json.load(f)
        entry, _ = enemylib.to_level(e)
        project["custom_enemies"] = [dict(entry, id="snort")]
        dst_root = os.path.join(tmp, "pk")
        r = build_package.build(project, install=False, out_dir=dst_root)
        dst = r["path"]
        recipe = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
        re0 = recipe["enemies"][0]
        assert re0["base"] == "own" and re0["own"]["name"] == name and re0["own"]["profiles"] == ["dojutsu", "wrexxial"]
        assert re0["ai"]["mode"] == "replace"
        st = os.path.join(dst, "data", "enemy", "own", name.lower())
        assert sorted(os.listdir(os.path.join(st, "sprites"))) == ["c_%s.col" % eid, "f_%s.csr" % eid, "f_%s1.csr" % eid,
                                                                    "p_%s.opd" % eid]
        assert chapterpack.recipe_format(dst) == chapterpack.FORMAT_OWN
        pack = os.path.join(tmp, "m4.hodchapter")
        chapterpack.export_package(dst, os.path.join(dst, r["content_id"] + ".header"), pack,
                                   {"title": "M4", "package": 19, "stage": r["stage"]})
        man = chapterpack.read_manifest(pack)
        assert man["format"] == chapterpack.FORMAT_OWN and man["custom_enemies"] == 1 and not man["needs_dlc"]
        zn = zipfile.ZipFile(pack).namelist()
        assert any(n.endswith("/%s.xex" % name) for n in zn) and not any("/dll/enemy/" in n for n in zn)
        out.append(".hodchapter format %d (%d files)" % (man["format"], len(zn)))
        fin = ce.finalize(dst, 19, library.CONTENT)
        gn = ce.clone_game_name(name, 19)
        assert fin[0]["own"] and fin[0]["game_name"] == gn
        assert open(os.path.join(dst, "dll", "enemy", gn + ".dll"), "rb").read() == \
            open(os.path.join(store, name, "own", name + ".xex"), "rb").read()
        assert os.path.exists(os.path.join(dst, "data", "enemy", name, "p_%s.opd" % eid))
        out.append("finalized for package 19 as %s" % gn)
        # a level whose AI differs from the build is refused
        p2 = json.loads(json.dumps(project))
        p2["custom_enemies"][0]["ai"]["script"] = m3.SCRIPT.replace("0.6", "0.7")
        _refused(lambda: build_package.build(p2, install=False, out_dir=os.path.join(tmp, "pk2")), "build it again")
        # .hodenemy: export, then import into an empty library and store (the build travels with its modules)
        hp = enemylib.export_pack(eid, os.path.join(tmp, "exp"))
        zn = zipfile.ZipFile(hp).namelist()
        assert "own/own.json" in zn and "own/%s.xex" % name in zn and "modules/dojutsu/harmonyrecomp_%s.dll" % name in zn
        assert sum(n.startswith("assets/") for n in zn) == 10, zn
        data = open(hp, "rb").read()
        shutil.rmtree(os.path.join(store, name))
        os.remove(enemylib.path(eid))
        for f in os.listdir(assets):
            os.remove(os.path.join(assets, f))
        imp = enemylib.import_pack(data)
        assert imp["id"] == eid and any("brought its build" in n for n in imp["notes"]), imp
        assert sum("brought its module" in n for n in imp["notes"]) == 2, imp
        e2 = enemylib.load(eid)
        s2 = enemylib.build_state(e2)
        assert not s2["stale"] and s2["modules"] == ["dojutsu", "wrexxial"] and not s2["modules_stale"], s2
        imp2 = enemylib.import_pack(data)
        assert any("same content" in n for n in imp2["notes"]), imp2
        # a damaged build in a file is left out, never written
        bad = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(bad, "w") as zo:
            for n in zi.namelist():
                b = zi.read(n)
                zo.writestr(n, b[:-1] + bytes([b[-1] ^ 1]) if n == "own/%s.xex" % name else b)
        shutil.rmtree(os.path.join(store, name))
        os.remove(enemylib.path(eid))
        imp3 = enemylib.import_pack(bad.getvalue())
        assert any("damaged" in n for n in imp3["notes"]) and not os.path.exists(os.path.join(store, name, "own")), imp3
        out.append(".hodenemy: build and modules exported, imported current; a damaged build left out")
    finally:
        enemylib.LIB, enemylib.ASSETS = old_lib, old_assets
        shutil.rmtree(os.path.join(store, name), ignore_errors=True)
        for prof in ("dojutsu", "wrexxial", "xex"):
            shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, name), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    assert not os.path.exists(os.path.join(store, name))
    return "; ".join(out) + "; test enemy removed"


# ---------------------------------------------------------------------- m4gameart
def t_m4gameart():
    from . import artpack, m3, ownedit, ownkind, walker
    from .. import customenemies as ce, enemylib
    tmp = _tmp()
    out = []
    old_dir, old_folders = ce.basegame_art_dir, ce.package_folders
    try:
        # "the base game" on this PC, faked: zombi's sprite folder holds our own Snort art (no game picture is used)
        _, _, files, _ = m3.make_art()
        fake = os.path.join(tmp, "game", "zombi")
        os.makedirs(fake)
        for k, v in files.items():
            with open(os.path.join(fake, "p_zombi.opd" if k.endswith(".opd") else k), "wb") as f:
                f.write(v)
        ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "game", base)
        own = {"v": 1, "name": "DLL_ZQGAM", "image_base": "0x87A00000", "stem": "zqgam",
               "from": {"base": "zombi", "pieces": [0, 9], "game_art": True},
               "frames": [{"game": 0}, {"game": 9, "boxes": [[0, 0, 10, 10]]}],
               "anims": [{"name": "idle", "keys": [[0, 20], [1, 20]]}],
               "move": {"think": "idle", "gravity": True, "box": "auto"}}
        p = ownedit.prepare(own)
        ref, _, _, _ = m3.make_art()
        from ..sprites import Sprite
        base = Sprite(os.path.join(fake, "p_zombi.opd"))   # (the base as the game's files draw it: col precision)
        for mine, theirs in ((0, 0), (1, 9)):
            a, ao = artpack.render(p["packed"], mine)
            b, bo = base.render(theirs)
            assert ao == bo and a.shape == b.shape and (a == b).all(), "game frame %d drawn differently" % theirs
        assert p["packed"].frames[0].hitboxes == ref.frames[0].hitboxes, "a game frame's boxes did not default to its own"
        assert p["packed"].frames[1].hitboxes != ref.frames[9].hitboxes
        x, y, w, h = ref.frames[0].hitboxes[0]
        assert p["box"] == walker.box_from_hitbox((x, y, x + w, y + h)), p["box"]
        out.append("frames 0 and 9 of the base drawn from the files found, pivots and boxes as the base's")
        # its build records the reference; it never travels in a .hodenemy
        root = os.path.join(tmp, "root")
        res = ownedit.build({"name": "Gam", "own": own}, profiles=(), root=root, log=lambda m: None)
        info = ownkind.read_store(res["store"])
        assert info["game_art"] == {"base": "zombi", "pieces": [0, 9]}
        e = enemylib.validate({"id": "zqgam", "kind": "own", "base": "own", "name": "Gam", "hp": 5, "own": own})
        assert not enemylib._own_shareable_build(e), "a build with game pictures would be shared"
        old_lib, old_assets = enemylib.LIB, enemylib.ASSETS
        enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), os.path.join(tmp, "assets")
        try:
            enemylib.save(e)
            zn = zipfile.ZipFile(enemylib.export_pack("zqgam", os.path.join(tmp, "exp"))).namelist()
        finally:
            enemylib.LIB, enemylib.ASSETS = old_lib, old_assets
        assert zn == ["enemy.json"], zn
        out.append("its build records {base, pieces}; its .hodenemy holds only the reference")
        # the base game's files missing: refused clearly
        ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "nowhere", base)
        m = _refused(lambda: ownedit.prepare(own), "not found on this PC")
        assert "zombi" in m
        # a DLC base whose DLC is not installed: refused, saying which DLC
        ce.basegame_art_dir = old_dir
        ce.package_folders = lambda content_dir: {}
        own_dlc = dict(own, **{"from": {"base": "DLL_FCzombi", "pieces": [0, 9], "game_art": True}})
        m2 = _refused(lambda: ownedit.prepare(own_dlc), "which is not installed")
        assert "DLL_FCzombi" in m2 and "install it" in m2
        out.append("refused when missing: \"%s\"" % m2[:110])
        ce.package_folders = old_folders
        # the real lookup on this PC, when that DLC is here: a frame of it renders (nothing is kept)
        try:
            real = ownedit.game_frames("DLL_FCzombi", [0])
            out.append("the real Origins zombie found here (frame 0 %dx%d)" % real[0][0].shape[1::-1])
        except ownedit.OwnEditError as ex:
            out.append("real lookup: %s" % str(ex)[:60])
    finally:
        ce.basegame_art_dir, ce.package_folders = old_dir, old_folders
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


# ---------------------------------------------------------------------- m4colours
def t_m4colours():
    """Colour loss (M4 step 2): a part with more than 15 colours is reduced to 15 and reported (artpack.Packed.reduced,
    artpack.warnings, ownedit.build's log); parts within 15 colours are exact and not reported."""
    from PIL import Image
    from . import artpack, ownedit
    out = []
    # frame 0: 12 flat colours (exact); frame 1: a 160x40 picture, its left part (128 wide) a 64-colour gradient, its
    # right part (32 wide) 3 colours; frame 2: frame 0 again (a repeat: nothing new to report)
    flat = np.zeros((24, 36, 4), np.uint8)
    for i in range(12):
        flat[2:22, i * 3:i * 3 + 3] = (20 * i, 255 - 20 * i, 40, 255)
    grad = np.zeros((40, 160, 4), np.uint8)
    for x in range(128):
        grad[:, x] = (x // 2 * 4, 30, 255 - x // 2 * 4, 255)       # (64 colours)
    grad[:, 128:136] = (255, 0, 0, 255)
    grad[:, 136:150] = (0, 255, 0, 255)
    grad[:, 150:160] = (0, 0, 255, 255)
    frames = [{"image": flat, "pivot": (18, 24)}, {"image": grad, "pivot": (80, 40)}, {"image": flat, "pivot": (18, 24)}]
    pk = artpack.pack(frames)
    assert [(r["frame"], r["part"], r["colours"], r["kept"]) for r in pk.reduced] == [(1, 0, 64, 15)], pk.reduced
    assert pk.reduced[0]["rect"] == [0, 0, 128, 40], pk.reduced[0]["rect"]
    w = artpack.warnings(pk)
    assert len(w) == 1 and w[0].startswith("frame 1 had more than 15 colours (64)") and "reduced to 15" in w[0], w
    assert artpack.warnings(pk, ["idle 0", "walk 0", "idle 1"])[0].startswith("walk 0 "), "labels not used"
    out.append("64-colour part reduced to 15 and reported once")
    # exact frames come back exactly; the reduced part has 15 colours at most, each near the original
    img0, _ = artpack.render(pk, 0)
    assert (img0 == flat[2:22, 0:36]).all(), "a 12-colour frame changed"
    img1, _ = artpack.render(pk, 1)
    left = img1[:, :128, :3].reshape(-1, 3)
    assert len(np.unique(left, axis=0)) <= 15
    err = np.abs(left.astype(int) - grad[:, :128, :3].reshape(-1, 3).astype(int)).max()
    assert err <= 24, "reduction too far off (%d)" % err
    assert (img1[:, 128:] == grad[:, 128:]).all(), "the 3-colour part of a reduced frame changed"
    for r, cols in pk.rows.items():
        assert len(cols) == 16
    out.append("exact parts unchanged, reduced part within %d of the original per channel" % err)
    # two parts over 15 colours in one frame: one warning, both parts listed
    two = np.zeros((20, 200, 4), np.uint8)
    for x in range(200):
        two[:, x] = (x, 255 - x, (x * 7) % 256, 255)
    pk2 = artpack.pack([{"image": two, "pivot": (0, 0)}])
    assert [r["part"] for r in pk2.reduced] == [0, 1] and len(artpack.warnings(pk2)) == 1 and "2 parts" in artpack.warnings(pk2)[0]
    # no loss: nothing reported
    assert artpack.pack([{"image": flat, "pivot": (0, 0)}]).reduced == []
    out.append("two parts: one warning; within 15: none")
    # through ownedit: a build logs the warning and returns it
    tmp = _tmp()
    try:
        assets = os.path.join(tmp, "assets")
        os.makedirs(assets)
        Image.fromarray(flat, "RGBA").save(os.path.join(assets, "zqcol_0.png"))
        Image.fromarray(grad, "RGBA").save(os.path.join(assets, "zqcol_1.png"))
        own = {"v": 1, "name": "DLL_ZQCOL", "image_base": "0x87A00000", "stem": "zqcol",
               "images": ["zqcol_0.png", "zqcol_1.png"],
               "frames": [{"src": 0, "pivot": [18, 24]}, {"src": 1, "pivot": [80, 40]}],
               "anims": [{"name": "idle", "keys": [[0, 10], [1, 10]]}], "move": {"think": "idle"}}
        p = ownedit.prepare(own, assets=assets)
        assert [r["frame"] for r in p["packed"].reduced] == [1]
        logs = []
        res = ownedit.build({"name": "Col", "own": own}, profiles=(), assets=assets, root=os.path.join(tmp, "root"),
                            log=logs.append, check_stems=False)
        assert res["warnings"] == artpack.warnings(p["packed"]) and any("more than 15 colours" in m for m in logs), logs
        out.append("ownedit.build logs and returns it")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


# ---------------------------------------------------------------------- m4review
def t_m4review():
    """M4 step 1 review fixes: Infinity / huge numbers refused; a damaged store own.json gives a "damaged" build state
    (list_all never fails); portrait.dds recorded and checked (a build without the record: unchecked); build states
    cached; .hodenemy import: a non-dict sha256, a changed portrait or another stem's sprite name is a damaged build,
    an enemy using game art never takes a build from the file, a failed import takes back its pictures and build, a
    deleted clone's unused modules under its name are removed."""
    from . import m3, ownedit, ownkind
    from .. import customenemies as ce, enemylib
    out = []
    # 1: Infinity, NaN and huge numbers are OwnEditError (never OverflowError), also in the patrol
    own0 = None
    tmp = _tmp()
    try:
        own0 = snort_own(tmp)
        for v in (float("inf"), float("-inf"), float("nan"), 10 ** 400, 1e300):
            o = json.loads(json.dumps(own0))
            o["frames"][0]["pivot"][0] = v
            _refused(lambda: ownedit.validate(o), "whole number")
        for k, v in (("pause_chance", float("inf")), ("speed", float("inf")), ("cooldown", float("nan")),
                     ("pauses", [float("inf")]), ("idle", float("inf"))):
            o = json.loads(json.dumps(own0))
            o["move"].update(think="patrol", box=[-9, -24, 9, 1], patrol={k: v})
            _refused(lambda: ownedit.validate(o), "patrol")
        out.append("Infinity / NaN / 1e400 refused (frames and patrol)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    eid = "zmrvw"
    name = enemylib.clone_name(eid)
    store = ce.module_store()
    if os.path.exists(os.path.join(store, name)):
        raise AssertionError("%s is in the module store already (a test left it?)" % name)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets, old_save, old_bs = enemylib.LIB, enemylib.ASSETS, enemylib.save, ownedit.build_state
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    st = os.path.join(store, name, "own")
    try:
        ib = enemylib.free_slot(library.CONTENT)
        e = {"id": eid, "version": 0, "kind": "own", "base": "own", "name": "Review", "desc": "", "bestiary": True,
             "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0, "common_chance": 0,
             "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11,
             "ai": m3.AI, "own": snort_own(assets, name=name, stem=eid, image_base=ib)}
        e = enemylib.save(e)
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        info = ownkind.read_store(st)
        pj = os.path.join(st, "own.json")
        good_json = open(pj, "rb").read()
        pd = os.path.join(st, "portrait.dds")
        assert info["portrait_sha256"] == hashlib.sha256(open(pd, "rb").read()).hexdigest()
        assert not enemylib.build_state(e)["stale"]
        # 10: cached (no second ownedit.build_state while nothing changed)
        calls = []
        ownedit.build_state = lambda *a, **k: calls.append(1) or old_bs(*a, **k)
        enemylib.build_state(e)
        enemylib.build_state(e)
        assert calls == [], "build state not cached"
        ownedit.build_state = old_bs
        # 4: portrait.dds changed -> stale and stage refuses; no record (an older build) -> unchecked
        pbytes = open(pd, "rb").read()
        open(pd, "wb").write(pbytes + b"x")
        s = enemylib.build_state(e)
        assert s["stale"] and "portrait.dds" in s["why"], s
        _refused(lambda: ownkind.stage(os.path.join(tmp, "stage"), e, modules=store), "portrait.dds")
        old_rec = dict(info)
        old_rec.pop("portrait_sha256")
        open(pj, "w").write(json.dumps(old_rec))
        assert not enemylib.build_state(e)["stale"], "a build from before the portrait record went stale"
        open(pd, "wb").write(pbytes)
        open(pj, "wb").write(good_json)
        out.append("portrait.dds recorded; a changed one stale and refused by stage; no record: unchecked")
        # 3: a damaged store own.json: "damaged", never raised; list_all keeps listing
        for bad in ([1, 2], 5, {"p_x.opd": 3}, {"../x.opd": "0" * 64}):
            open(pj, "w").write(json.dumps(dict(info, sha256=bad)))
            s = enemylib.build_state(e)
            assert s["built"] and s["stale"] and "damaged" in s["why"], s
            s2 = ownedit.build_state(e, assets=assets)
            assert "damaged" in s2["why"], s2
            lst = [x for x in enemylib.list_all() if x["id"] == eid]
            assert lst and "damaged" in lst[0]["build"]["why"], lst
        open(pj, "w").write(json.dumps(dict(info, portrait_sha256=7)))
        assert "damaged" in enemylib.build_state(e)["why"]
        open(pj, "wb").write(good_json)
        assert not enemylib.build_state(e)["stale"]
        out.append("a damaged own.json (sha256 list / number / bad entries, portrait record) is a damaged build state")
        # .hodenemy: export, then imports of altered copies into an empty library and store
        data = open(enemylib.export_pack(eid, os.path.join(tmp, "exp")), "rb").read()

        def altered(own_json=None, rename=None, enemy=None, blob=None):
            b = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(b, "w") as zo:
                for n in zi.namelist():
                    c = zi.read(n)
                    if n == "own/own.json" and own_json:
                        c = json.dumps(own_json(json.loads(c))).encode()
                    if n == "enemy.json" and enemy:
                        c = json.dumps(enemy(json.loads(c))).encode()
                    if blob and n in blob:
                        c = blob[n](c)
                    zo.writestr((rename or {}).get(n, n), c)
            return b.getvalue()

        def fresh():
            shutil.rmtree(os.path.join(store, name), ignore_errors=True)
            if os.path.exists(enemylib.path(eid)):
                os.remove(enemylib.path(eid))
            for f in os.listdir(assets):
                os.remove(os.path.join(assets, f))

        def damaged(blob, words="damaged"):
            fresh()
            r = enemylib.import_pack(blob)
            assert any(words in n for n in r["notes"]) and not os.path.exists(st), r
        damaged(altered(own_json=lambda j: dict(j, sha256=list(j["sha256"].values()))))   # 2
        damaged(altered(own_json=lambda j: dict(j, sha256=12)))
        damaged(altered(blob={"own/portrait.dds": lambda c: c + b"x"}))   # 4
        po, pz = "own/sprites/p_%s.opd" % eid, "own/sprites/p_zqoth.opd"   # 7: another stem's name, its record moved too

        def other_stem(j):
            j["sha256"]["p_zqoth.opd"] = j["sha256"].pop("p_%s.opd" % eid)
            return j
        damaged(altered(own_json=other_stem, rename={po: pz}))

        def game_art(en):   # 6: the enemy uses game art; the build's own.json says it does not
            en["own"]["from"] = {"base": "zombi", "pieces": [0], "game_art": True}
            en["own"]["frames"][0] = {"game": 0}
            return en
        damaged(altered(enemy=game_art), "draws pictures from the game")
        out.append(".hodenemy: a non-dict sha256, a changed portrait, another stem's sprite name: damaged; game art: "
                   "no build taken")
        # an import failing after it wrote pictures and the build takes them back
        fresh()

        def boom(*a, **k):
            raise RuntimeError("save failed")
        enemylib.save = boom
        try:
            enemylib.import_pack(data)
            raise AssertionError("the import did not fail")
        except RuntimeError:
            pass
        finally:
            enemylib.save = old_save
        assert os.listdir(assets) == [] and not os.path.exists(os.path.join(store, name)), os.listdir(assets)
        # 8: a deleted clone's modules under its name (no XEX record), no level uses them: removed, its build fits
        _fake_modules(name, ib, None, store)
        r = enemylib.import_pack(data)
        assert any("removed the unused modules" in n for n in r["notes"]) and any("brought its build" in n for n in r["notes"]), r
        assert not ce.module_profiles(name) and not enemylib.build_state(enemylib.load(eid))["stale"]
        out.append("a failed import leaves no pictures or build; a deleted clone's unused modules removed")
    finally:
        enemylib.LIB, enemylib.ASSETS, enemylib.save, ownedit.build_state = old_lib, old_assets, old_save, old_bs
        shutil.rmtree(os.path.join(store, name), ignore_errors=True)
        for prof in ("dojutsu", "wrexxial", "xex"):
            shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, name), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    assert not os.path.exists(os.path.join(store, name))
    return "; ".join(out) + "; test enemy removed"


# ---------------------------------------------------------------------- m4loop
LOOP_SCRIPT = """\
state start:
    anim 4
    goto watch
state watch:
    if anim_done:
        goto after
state after:
    anim 2
    goto watch2
state watch2:
    if anim_done:
        goto back
state back:
    anim 1
    goto stay
state stay:
    move stop
    if anim_done:
        goto start
"""


def t_m4loop():
    """M4 step 3: the per-animation mode table. A non-looping animation plays once (part 0's +43 = 0), the exe's +40
    then says it ended and `anim_done` sees it; a looping one never ends; with every flag equal to animation 0's there
    is no table and the XEX is the M3 form (m4snort: byte-identical)."""
    from .. import aiscenarios as A
    from . import harness, m2world, m3, m3world, ownedit, xexcheck
    from . import ppcasm
    tmp = _tmp()
    out = []
    try:
        ai = {"mode": "replace", "level": "script", "script": LOOP_SCRIPT}
        own = snort_own(tmp)
        lens = [sum(k[1] for k in a["keys"]) for a in own["anims"]]
        # the same flags everywhere: no table (the M3 form)
        p0 = ownedit.prepare(json.loads(json.dumps(own)), ai, assets=tmp)
        assert p0["spec"].anim_modes is None
        own["anims"][4]["loop"] = False
        own["anims"][2]["loop"] = False
        xex, info, p = ownedit.build_xex(json.loads(json.dumps(own)), ai, assets=tmp)
        assert p["spec"].anim_modes == (1, 1, 0, 1, 0), p["spec"].anim_modes
        assert not xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
        sub = ppcasm.check_subset(info["text"], info["text_at"])
        assert not sub, sub[:5]
        exp = dict(m3.expect(p["box"]), name=own["name"])
        exp["parts"] = p["spec"].parts
        rep = harness.run(xex, exp, services=m2world.no_stage_services())
        out.append("harness: %d steps" % len(rep["steps"]))
        # the non-looping control: a spec built without the table from the same section
        xex_flat, _, _ = ownedit.build_xex(json.loads(json.dumps(dict(own, anims=[dict(a, loop=True) for a in own["anims"]]))),
                                           ai, assets=tmp)
        assert xex_flat != xex

        class ExeAnims(m3world.World):
            """m3world plus the exe's sprite playback of part 0: +40 set once a mode-0 animation has run its keys."""
            def __init__(self, *a, **kw):
                self.tick, self.seen, self.log = 0, 0, []
                super().__init__(*a, **kw)

            def frame(self, dt=m2world.DT):
                fr = super().frame(dt)
                mm = self.m
                part = mm.part(1, 0)
                if self.restarts != self.seen:
                    self.seen, self.tick = self.restarts, 0
                self.tick += 1
                anim, mode = mm.mem.u32(part), mm.mem.u8(part + 43)
                if mode == 0 and anim < len(lens) and self.tick >= lens[anim]:
                    mm.mem.w8(part + 40, 1)
                self.log.append((fr.n, anim, mode, mm.mem.u8(part + 40), fr.ai["state"]))
                return fr

        r = A.build("flat")
        g = A.grid_of(r)
        x = r["enemy"]["x"]

        def run(x_):
            w = ExeAnims(x_, r, x, g.surface(int(x)) - 1, face=-1, player=None)
            w.run(200)
            return w.log
        log = run(xex)
        # state order: start 0, watch 1, after 2, watch2 3, back 4, stay 5
        first = {}
        for n, anim, mode, done, st in log:
            first.setdefault(st, (n, anim, mode))
        assert {1, 2, 3, 4, 5} <= set(first), first      # (start runs and leaves within the first think)
        n_watch, n_after, n_back = first[1][0], first[2][0], first[4][0]
        bite = [e for e in log if e[1] == 4]
        assert bite and all(e[2] == 0 for e in bite), "the bite played with mode %r" % {e[2] for e in bite}
        assert lens[4] <= n_after - n_watch <= lens[4] + 3, (n_watch, n_after, lens[4])
        alert = [e for e in log if e[1] == 2]
        assert alert and all(e[2] == 0 for e in alert)
        assert lens[2] <= n_back - first[3][0] <= lens[2] + 3, (first[3][0], n_back, lens[2])
        tail = [e for e in log if e[0] > n_back + 1]
        assert tail and all(e[1] == 1 and e[2] == 1 and e[3] == 0 and e[4] == 5 for e in tail), \
            "the looping walk should never end: %r" % tail[:3]
        out.append("bite (mode 0, %d ticks) ended after %d frames and anim_done moved on; alert (mode 0, %d) after %d; "
                   "walk loops (mode 1) and never ends in %d frames" % (lens[4], n_after - n_watch, lens[2],
                                                                       n_back - first[3][0], 200 - n_back))
        # without the table (every flag on): the bite loops, so anim_done never comes
        log = run(xex_flat)
        assert all(e[2] == 1 for e in log) and all(e[4] in (0, 1) for e in log), "no table: the bite should loop"
        out.append("all looping: no table, the bite loops and the AI waits in 'watch' (as M3)")
        # an animation past the table's end gets Init's mode
        ai2 = {"mode": "replace", "level": "script", "script": "state a:\n    anim 7\n"}
        xex2, _, p2 = ownedit.build_xex(json.loads(json.dumps(own)), ai2, assets=tmp)
        w = ExeAnims(xex2, r, x, g.surface(int(x)) - 1, face=-1, player=None)
        w.run(3)
        part = w.m.part(1, 0)
        assert w.m.mem.u32(part) == 7 and w.m.mem.u8(part + 43) == 1
        out.append("an animation past the table plays with Init's mode")
        # m4snort's form: every flag equal -> the M3 XEX
        assert ownedit.build_xex(snort_own(tmp), m3.AI, assets=tmp)[0] == m3.build_xex()[0]
        out.append("equal flags: Snort's XEX byte-identical to M3")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


# ---------------------------------------------------------------------- m4flow (step 4)
def _enemymaker():
    import sys
    ed = os.path.join(library.ROOT, "tools", "editor")
    if ed not in sys.path:
        sys.path.insert(0, ed)
    import enemymaker
    return enemymaker


def t_m4flow():
    """M4 step 4: the Enemy Maker's server side for the Behaviour tab and the action bar. The AI preview of an own
    enemy (its own packed frames, collision box, animation lengths and loop flags: a one-shot plays once and anim_done
    moves the AI on), aicomp's refusals in its own words, and own_ready (Test / Preview in game) before and after a build
    (the store real, the host libraries stand-ins), and stale after a change. No host build (the JS suite ownflow.js and
    the game-test setup run real ones); the test enemy is removed."""
    from . import aicomp, m3, ownedit
    from .. import customenemies as ce, enemyai, enemylib
    em = _enemymaker()
    eid = "zmflw"
    name = enemylib.clone_name(eid)
    store = ce.module_store()
    if os.path.exists(os.path.join(store, name)):
        raise AssertionError("%s is in the module store already (a test left it?)" % name)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets = enemylib.LIB, enemylib.ASSETS
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    out = []
    try:
        ib = enemylib.free_slot(library.CONTENT)
        own = snort_own(assets, name=name, stem=eid, image_base=ib)
        own["anims"][4]["loop"] = False   # (the bite plays once)
        script = ("state start:\n    anim 4\n    goto watch\nstate watch:\n    if anim_done:\n        goto rest\n"
                  "state rest:\n    anim 0\n    wait 1\n    goto start\n")
        ai = {"mode": "replace", "level": "script", "script": script}
        sent = {"name": "Flowbo", "own": own}
        # the preview's picture: its packed frames, box 0 from the pivot, animations with their loop flags
        sh = em.own_sheet(sent)
        packed = em.own_packed(sent)[1]
        assert len(sh["frames"]) == len(m3.FRAMES) and sh["frames"][0][6] == [list(h) for h in packed.frames[0].hitboxes], sh["frames"][0]
        assert sh["anims"]["4"]["loop"] is False and sh["anims"]["1"]["loop"] is True and sh["image"].startswith("data:image/png")
        assert sh["anims"]["4"]["len"] == sum(d for _, d in own["anims"][4]["keys"])
        assert em.own_box(*em.own_packed(sent)) == (-m3.BOX_HALF, -24, m3.BOX_HALF, 1), em.own_box(*em.own_packed(sent))
        bare = dict(own, move={"think": "idle", "gravity": False, "box": None})
        assert em.own_box(ownedit.validate(bare), packed) == (-8, -26, 8, 1)   # (no box: the 16 x 27 walker)
        out.append("own sheet and box (box_from_hitbox, half 9)")
        # the room preview: the one-shot plays once, anim_done moves it on
        _, _, blob = aicomp.check_ai(ai)
        trace, extra = em.own_room_preview(blob, {"own": sent, "scenario": "flat", "distance": 200, "character": 0}, 3.0)
        rows = [r for r in trace if r[5]]
        bite = [r for r in rows if r[5]["anim"] == 4]
        rest = [r for r in rows if r[5]["anim"] == 0]
        n4 = sum(d for _, d in own["anims"][4]["keys"]) / 60.0
        assert bite and all(not r[5]["loop"] for r in bite), bite[:2]
        assert rest and rest[0][3] == 2 and rest[0][0] >= n4 - 0.05, (rest[:1], n4)
        assert extra["box"] == [-m3.BOX_HALF, -24, m3.BOX_HALF, 1] and extra["anim_lengths"]["4"] == round(n4 * 60)
        out.append("room preview: the bite once (%.2f s), then anim_done -> rest" % n4)
        # aicomp's refusals, in its words (the page greys out extend and shoot with these)
        ref = em._own_refusals()
        assert "no AI of its own to run beside" in ref["extend"] and ref["shoot"] == aicomp.NO_PROJECTILES % "shoot"
        _refused(lambda: aicomp.check_ai({"mode": "replace", "level": "script", "script": "state a:\n    shoot \"fireball\"\n"}),
                 "no projectiles yet")
        out.append("refusals: extend, shoot")
        # own_ready: Test / Preview in game need a current build with the game's host library
        e = enemylib.save({"id": eid, "version": 0, "kind": "own", "base": "own", "name": "Flowbo", "desc": "", "bestiary": True,
                           "hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0, "common_chance": 0,
                           "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11, "ai": ai, "own": own})
        assert "build it first" in em.own_ready(e, "dojutsu")
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        assert "no built module" in em.own_ready(e) and "not built for the game in use" in em.own_ready(e, "dojutsu")
        from .ownkind import read_store
        xs = read_store(os.path.join(store, name, "own"))["sha256"][name + ".xex"]
        _fake_modules(name, ib, xs, store)
        assert em.own_ready(e, "dojutsu") == "" and em.own_ready(e, "wrexxial") == "" and em.own_ready(e) == ""
        changed = json.loads(json.dumps(e))
        changed["own"]["move"]["half"] = 7
        assert "out of date" in em.own_ready(enemylib.validate(changed), "dojutsu")
        entry, _ = enemylib.to_level(e)
        assert entry["base"] == "own" and entry["own"]["name"] == name and entry["ai"]["script"] == script and "gravity" not in entry
        out.append("own_ready: unbuilt / no module / current / stale; to_level base own with its AI")
        _ = enemyai   # (kept: the ScriptError type _refused sees)
    finally:
        enemylib.LIB, enemylib.ASSETS = old_lib, old_assets
        shutil.rmtree(os.path.join(store, name), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    assert not os.path.exists(os.path.join(store, name))
    return "; ".join(out) + "; test enemy removed"


# ---------------------------------------------------------------------- M4 step 5: "Start from..." and game art shared
def _fake_zombi(tmp):
    """'The base game' faked as m4gameart does: zombi's sprite folder holds our own Snort art (no game picture used)."""
    from . import m3
    from .. import customenemies as ce
    _, _, files, _ = m3.make_art()
    fake = os.path.join(tmp, "game", "zombi")
    os.makedirs(fake, exist_ok=True)
    for k, v in files.items():
        with open(os.path.join(fake, "p_zombi.opd" if k.endswith(".opd") else k), "wb") as f:
            f.write(v)
    ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "game", base)
    return fake


def t_m4start():
    """Each "Start from..." piece fills only its part from a base: art (game frames, flagged game_art), frames (the
    base frames' boxes on the author's pivots), animations (keys mapped to its frames, the base's loop flags), AI (the
    base's own AI from aioriginals as "only my AI"), stats (its record); refusals."""
    from . import m3, ownedit, ownstart
    from .. import aioriginals, customenemies as ce
    tmp = _tmp()
    out = []
    old_dir = ce.basegame_art_dir
    try:
        _fake_zombi(tmp)
        assets = os.path.join(tmp, "assets")
        os.makedirs(assets)
        blank = ownedit.new_own("zqsta", 0x87A00000)
        e = {"name": "Starter", "own": blank, "hp": 1}
        r = ownstart.start("zombi", "art", e)
        own = r["own"]
        assert own["from"] == {"base": "zombi", "pieces": list(range(len(m3.FRAMES))), "game_art": True}, own["from"]
        assert [f["game"] for f in own["frames"]] == list(range(len(m3.FRAMES))) and own.get("images") == []
        assert r["game_art"] == {"base": "zombi", "needs": "the base game"} and "needs the base game installed" in r["note"]
        assert own["move"] == blank["move"] and own["anims"] == [], "art changed more than the art"
        out.append("art: %d game frames, game_art flagged (%s)" % (len(own["frames"]), r["game_art"]["needs"]))
        r2 = ownstart.start("zombi", "anims", dict(e, own=own))
        an = r2["own"]["anims"]
        assert [a["name"] for a in an] == [n for n, _ in m3.ANIMS] and [a["keys"] for a in an] == [[list(k) for k in ks] for _, ks in m3.ANIMS]
        loops = ce.BASE_GAME_LOOPS["zombi"]
        assert [a["loop"] for a in an[:3]] == [loops[i] != 0 for i in range(3)], [a["loop"] for a in an]
        assert r2["own"]["frames"] == own["frames"] and r2["own"]["from"] == own["from"]
        p = ownedit.prepare(r2["own"])
        assert len(p["packed"].frames) == len(m3.FRAMES)
        out.append("anims: %d, keys on its game frames, loop flags as the base's; it builds" % len(an))
        # frames + boxes: the author's own pictures (Snort's) get the base frames' boxes on their own pivots
        mine = snort_own(assets)
        for f in mine["frames"]:
            f["boxes"] = []
        r3 = ownstart.start("zombi", "frames", {"name": "S", "own": mine})
        ref = snort_own(assets)
        assert [f["boxes"] for f in r3["own"]["frames"]] == [f["boxes"] for f in ref["frames"]], "boxes not the base's"
        assert [f["pivot"] for f in r3["own"]["frames"]] == [f["pivot"] for f in ref["frames"]]
        assert r3["own"]["images"] == mine["images"] and r3["own"]["anims"] == mine["anims"]
        # a game frame with its own boxes goes back to its base frame's
        g = json.loads(json.dumps(r2["own"]))
        g["frames"][0]["boxes"] = [[0, 0, 3, 3]]
        g["frames"][0]["pivot"] = [1, 1]
        r3b = ownstart.start("zombi", "frames", {"name": "S", "own": g})
        assert "boxes" not in r3b["own"]["frames"][0] and "pivot" not in r3b["own"]["frames"][0]
        out.append("frames: base boxes on the author's pivots; a game frame back to its base's")
        # AI: the base's own AI written down, as "only my AI"
        d = aioriginals.for_base("zombi")
        r4 = ownstart.start("zombi", "ai", {"name": "S", "own": mine})
        assert r4["ai"] == {"mode": "replace", "level": "script", "script": d["script"]}
        assert r4["own"]["move"]["think"] == "ai" and r4["own"]["move"]["gravity"] and r4["own"]["move"]["box"] == "auto"
        assert r4["own"]["frames"] == mine["frames"] and r4["own"]["anims"] == mine["anims"]
        out.append("ai: aioriginals' script as only my AI (%s)" % ("compiles" if not r4["problem"] else "draft: " + r4["problem"][:40]))
        # stats: its record (the real base game's, when it is here)
        try:
            r5 = ownstart.start("zombi", "stats", e)
            assert set(r5["stats"]) >= {"hp", "attack", "points", "resist"} and "own" not in r5
            out.append("stats: hp %d from the record" % r5["stats"]["hp"])
        except ownstart.StartError as ex:
            out.append("stats: no base game here (%s)" % str(ex)[:40])
        _refused(lambda: ownstart.start("nobody", "art", e), "pick an enemy")
        _refused(lambda: ownstart.start("zombi", "eyes", e), "the piece is")
        _refused(lambda: ownstart.start("zombi", "frames", e), "no frames yet")
        ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "nowhere", base)
        _refused(lambda: ownstart.start("zombi", "art", e), "not found on this PC")
        out.append("4 refusals")
    finally:
        ce.basegame_art_dir = old_dir
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


def _zip_names(path_or_bytes):
    with zipfile.ZipFile(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes) as z:
        return z.namelist()


def t_m4share():
    """Game art never leaves this PC: a level with a game-art own enemy stages, exports (.hodchapter) and shares
    (.hodlevel.zip) its rebuild record and author pictures, never its sprites or drawn portrait; the install uses the
    local build here, rebuilds from the game files elsewhere, or refuses ("needs the base game installed"). An own enemy
    without game art round-trips through a share pack with its build."""
    from PIL import Image
    from . import m3, ownedit, ownkind
    from .. import build_package, chapterpack, customenemies as ce, enemylib, sharepack
    ids = ("zqshr", "zqshn")
    names = [enemylib.clone_name(i) for i in ids]
    store = ce.module_store()
    for n in names:
        if os.path.exists(os.path.join(store, n)):
            raise AssertionError("%s is in the module store already (a test left it?)" % n)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets, old_dir = enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    made_projects = []
    out = []
    try:
        _fake_zombi(tmp)
        name = names[0]
        ib = enemylib.free_slot(library.CONTENT)
        rgba, pivot, box = m3.draw_frame(**m3.FRAMES[3])
        Image.fromarray(rgba, "RGBA").save(os.path.join(assets, "zqshr_mine.png"))
        own = {"v": 1, "name": name, "image_base": "0x%08X" % ib, "stem": ids[0], "images": ["zqshr_mine.png"],
               "from": {"base": "zombi", "pieces": [0, 1], "game_art": True},
               "frames": [{"game": 0}, {"game": 1}, {"src": 0, "pivot": list(pivot), "boxes": [list(box)]}],
               "anims": [{"name": "idle", "keys": [[0, 20], [1, 20], [2, 20]]}],
               "move": {"think": "idle", "gravity": False, "box": None}}
        e = enemylib.save({"id": ids[0], "version": 0, "kind": "own", "base": "own", "name": "Sharer", "desc": "x",
                           "bestiary": True, "hp": 9, "attack": 1, "defense": 0, "defense2": 0, "points": 1, "common": 0,
                           "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0,
                           "resist": [0] * 11, "own": own})
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        sd = ownkind.store(name)
        info = ownkind.read_store(sd)
        assert info["rebuild"]["portrait"] == "auto" and os.listdir(os.path.join(sd, "source")) == ["zqshr_mine.png"]
        local = {fn: open(os.path.join(sd, "sprites", fn), "rb").read() for fn in os.listdir(os.path.join(sd, "sprites"))}
        local_portrait = open(os.path.join(sd, "portrait.dds"), "rb").read()
        _fake_modules(name, ib, info["sha256"][name + ".xex"], store)
        out.append("built: rebuild record (portrait auto) and source/ in its store")
        # Install / Play's package: no game pictures staged; the dependency in the recipe
        with open(m3.LEVEL, encoding="utf-8") as f:
            project = json.load(f)
        entry, _ = enemylib.to_level(e)
        project["custom_enemies"] = [dict(entry, id="snort")]
        r = build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk"))
        dst = r["path"]
        st = os.path.join(dst, "data", "enemy", "own", name.lower())
        assert not os.path.exists(os.path.join(st, "sprites")) and not os.path.exists(os.path.join(st, "portrait.dds")), os.listdir(st)
        assert sorted(os.listdir(st)) == sorted(["own.json", name + ".xex", "source"])
        recipe = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
        assert recipe["enemies"][0]["own"]["game_art"] == {"base": "zombi", "needs": "the base game"}
        out.append("staged without sprites or portrait; recipe records zombi (the base game)")
        # .hodchapter: no game pictures; the manifest says what it needs
        pack = os.path.join(tmp, "s5.hodchapter")
        chapterpack.export_package(dst, os.path.join(dst, r["content_id"] + ".header"), pack,
                                   {"title": "S5", "package": 19, "stage": r["stage"]})
        zn = _zip_names(pack)
        assert not any(("/own/%s/sprites/" % name.lower()) in n or n.endswith("/own/%s/portrait.dds" % name.lower()) for n in zn)
        assert not any(n.startswith("package/data/enemy/%s/" % name) for n in zn)
        man = chapterpack.read_manifest(pack)
        assert man["needs_game_art"] == ["zombi"], man
        out.append(".hodchapter: no game pictures (%d files), needs_game_art %s" % (len(zn), man["needs_game_art"]))
        # finalize here: the local build's sprites and portrait
        ce.finalize(dst, 19, library.CONTENT)
        inst = os.path.join(dst, "data", "enemy", name)
        assert {fn: open(os.path.join(inst, fn), "rb").read() for fn in os.listdir(inst)} == local
        gi = ce.global_index(19, 0)
        assert open(os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi), "rb").read() == local_portrait
        # the chapter exported again from an installed package still carries no game pictures
        pack2 = os.path.join(tmp, "s5b.hodchapter")
        chapterpack.export_package(dst, os.path.join(dst, r["content_id"] + ".header"), pack2,
                                   {"title": "S5", "package": 19, "stage": r["stage"]})
        zn2 = _zip_names(pack2)
        assert not any("/sprites/" in n or "/dictionary/" in n or n.startswith("package/data/enemy/%s/" % name) for n in zn2), zn2
        # "another PC": no local build -> drawn from the game files there (here the same, so the same bytes)
        away = sd + ".away"
        os.rename(sd, away)
        try:
            shutil.rmtree(inst)
            ce.finalize(dst, 19, library.CONTENT)
            assert {fn: open(os.path.join(inst, fn), "rb").read() for fn in os.listdir(inst)} == local, "rebuilt sprites differ"
            assert open(os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi), "rb").read() == local_portrait
            out.append("install: local build here; rebuilt from the game files elsewhere (identical)")
            ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "nowhere", base)
            m = _refused(lambda: ce.finalize(dst, 19, library.CONTENT), "needs the base game installed")
            out.append("refused: \"%s\"" % m[:70])
            _fake_zombi(tmp)
        finally:
            os.rename(away, sd)
        # share pack: its build without game pictures, the modules; imported elsewhere and installed from the game files
        pname = "zz_m4share_tmp"
        p2 = dict(project, name=pname)
        with open(os.path.join(sharepack.PROJECTS, pname + ".json"), "w", encoding="utf-8") as f:
            json.dump(p2, f)
        made_projects.append(pname)
        sp = sharepack.export(pname, os.path.join(tmp, "s5.hodlevel.zip"))
        zn3 = _zip_names(sp)
        pre = "enemymods/%s/own/" % name
        assert sorted(n[len(pre):] for n in zn3 if n.startswith(pre)) == sorted(["own.json", name + ".xex", "source/zqshr_mine.png"]), zn3
        assert "enemymods/%s/dojutsu/harmonyrecomp_%s.dll" % (name, name) in zn3
        data = open(sp, "rb").read()
        shutil.rmtree(os.path.join(store, name))
        try:
            sharepack.import_pack(data)
            raise AssertionError("native code imported without asking")
        except sharepack.NativeCodeQuestion as q:
            assert any(name in x for x in q.modules), q.modules
        assert not os.path.exists(os.path.join(store, name))
        res = sharepack.import_pack(data, allow_native=True)
        made_projects.append(res["project"])
        assert any("needs the base game installed" in x for x in res["renamed"]), res
        assert sorted(ownkind.shared_files(sd, ownkind.read_store(sd))) == sorted(["own.json", name + ".xex", "source/zqshr_mine.png"])
        assert not os.path.exists(os.path.join(sd, "sprites"))
        r2 = build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk2"))
        ce.finalize(r2["path"], 19, library.CONTENT)
        inst2 = os.path.join(r2["path"], "data", "enemy", name)
        assert {fn: open(os.path.join(inst2, fn), "rb").read() for fn in os.listdir(inst2)} == local
        ce.basegame_art_dir = lambda base, game_data=None: os.path.join(tmp, "nowhere", base)
        _refused(lambda: build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk3")), "needs the base game installed")
        _fake_zombi(tmp)
        out.append("share pack: build without game pictures, imported (asked first), installed from the game files")
        # a pack whose build carries sprites of a game-art enemy is not taken
        bad = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as zi, zipfile.ZipFile(bad, "w") as zo:
            for n in zi.namelist():
                zo.writestr(n, zi.read(n))
            zo.writestr(pre + "sprites/p_%s.opd" % ids[0], local["p_%s.opd" % ids[0]])
        shutil.rmtree(os.path.join(store, name))
        res_b = sharepack.import_pack(bad.getvalue(), allow_native=True)
        made_projects.append(res_b["project"])
        assert any("must not carry game pictures" in x for x in res_b["skipped"]), res_b
        assert not os.path.exists(os.path.join(store, name, "own"))
        out.append("a pack with game sprites refused")
        # an own enemy without game art round-trips through a share pack, its build whole
        n2 = names[1]
        ib2 = enemylib.free_slot(library.CONTENT)
        e2 = enemylib.save({"id": ids[1], "version": 0, "kind": "own", "base": "own", "name": "Plain", "desc": "y",
                            "bestiary": True, "hp": 9, "attack": 1, "defense": 0, "defense2": 0, "points": 1, "common": 0,
                            "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0,
                            "resist": [0] * 11, "ai": m3.AI, "own": snort_own(assets, name=n2, stem=ids[1], image_base=ib2)})
        ownedit.build(e2, profiles=(), assets=assets, log=lambda m: None)
        sd2 = ownkind.store(n2)
        _fake_modules(n2, ib2, ownkind.read_store(sd2)["sha256"][n2 + ".xex"], store)
        before = {rel: open(os.path.join(sd2, *rel.split("/")), "rb").read() for rel in ownkind.shared_files(sd2, ownkind.read_store(sd2))}
        assert any(r_.startswith("sprites/") for r_ in before) and "portrait.dds" in before
        entry2, _ = enemylib.to_level(e2)
        p3 = dict(project, name="zz_m4share_tmp2", custom_enemies=[dict(entry2, id="snort")])
        with open(os.path.join(sharepack.PROJECTS, "zz_m4share_tmp2.json"), "w", encoding="utf-8") as f:
            json.dump(p3, f)
        made_projects.append("zz_m4share_tmp2")
        data2 = open(sharepack.export("zz_m4share_tmp2", os.path.join(tmp, "s5b.hodlevel.zip")), "rb").read()
        shutil.rmtree(os.path.join(store, n2))
        res2 = sharepack.import_pack(data2, allow_native=True)
        made_projects.append(res2["project"])
        after = {rel: open(os.path.join(sd2, *rel.split("/")), "rb").read() for rel in ownkind.shared_files(sd2, ownkind.read_store(sd2))}
        assert after == before and sorted(ce.module_profiles(n2)) == ["dojutsu", "wrexxial"], res2
        r4 = build_package.build(dict(p3), install=False, out_dir=os.path.join(tmp, "pk4"))
        assert os.path.isdir(os.path.join(r4["path"], "data", "enemy", "own", n2.lower(), "sprites"))
        out.append("no-game-art enemy: share pack round trip with its build (%d files) and modules" % len(after))
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir = old_lib, old_assets, old_dir
        for n in names:
            shutil.rmtree(os.path.join(store, n), ignore_errors=True)
            shutil.rmtree(os.path.join(store, n) + ".away", ignore_errors=True)
            for prof in ("dojutsu", "wrexxial", "xex"):
                shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, n), ignore_errors=True)
        for pn in made_projects:
            try:
                os.remove(os.path.join(sharepack.PROJECTS, pn + ".json"))
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    for n in names:
        assert not os.path.exists(os.path.join(store, n))
    return "; ".join(out) + "; test enemies removed"


def t_m4d():
    """(M4d review) A stale source/ never leaves: after game art -> own art a rebuild clears it, and export carries only
    the listed files (check_pack_store accepts them). Windows' reserved names (CON, PRN, AUX, NUL, COM1-9, LPT1-9, any
    extension) refused as pictures and in a pack's source/. Redrawn sprites that differ from the author's install with
    a warning; another failure while drawing names the enemy and base. A share pack's own build whose game name a clone
    holds here is skipped, never written beside it. "Start from..." Art says the own pictures were removed."""
    from PIL import Image
    from . import m3, ownedit, ownkind, ownstart
    from .. import build_package, customenemies as ce, enemylib, sharepack
    ids = ("zqsda", "zqsdb")
    names = [enemylib.clone_name(i) for i in ids]
    store = ce.module_store()
    for n in names:
        if os.path.exists(os.path.join(store, n)):
            raise AssertionError("%s is in the module store already (a test left it?)" % n)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets, old_dir, old_rebuild = enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir, ownedit.rebuild_art
    old_load = enemylib.load
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    made_projects = []
    out = []
    try:
        _fake_zombi(tmp)
        name = names[0]
        ib = enemylib.free_slot(library.CONTENT)
        rgba, pivot, box = m3.draw_frame(**m3.FRAMES[3])
        Image.fromarray(rgba, "RGBA").save(os.path.join(assets, "zqsda_mine.png"))
        game_own = {"v": 1, "name": name, "image_base": "0x%08X" % ib, "stem": ids[0], "images": ["zqsda_mine.png"],
                    "from": {"base": "zombi", "pieces": [0, 1], "game_art": True},
                    "frames": [{"game": 0}, {"game": 1}, {"src": 0, "pivot": list(pivot), "boxes": [list(box)]}],
                    "anims": [{"name": "idle", "keys": [[0, 20], [1, 20], [2, 20]]}],
                    "move": {"think": "idle", "gravity": False, "box": None}}
        rec = {"id": ids[0], "version": 0, "kind": "own", "base": "own", "name": "Stale", "desc": "x", "bestiary": True,
               "hp": 9, "attack": 1, "defense": 0, "defense2": 0, "points": 1, "common": 0, "common_chance": 0, "rare": 0,
               "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0] * 11}
        e = enemylib.save(dict(rec, own=game_own))
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        sd = ownkind.store(name)
        assert os.listdir(os.path.join(sd, "source")) == ["zqsda_mine.png"]
        # 1. back to its own art: the rebuild clears source/; leftovers are never exported
        e = enemylib.save(dict(e, ai=m3.AI, own=snort_own(assets, name=name, stem=ids[0], image_base=ib)))
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        assert not os.path.exists(os.path.join(sd, "source")), os.listdir(sd)
        _fake_modules(name, ib, ownkind.read_store(sd)["sha256"][name + ".xex"], store)
        os.makedirs(os.path.join(sd, "source"))
        shutil.copyfile(os.path.join(assets, "zqsda_mine.png"), os.path.join(sd, "source", "zqsda_mine.png"))
        with open(os.path.join(sd, "notes.txt"), "w") as f:
            f.write("left over")
        info = ownkind.read_store(sd)
        listed = ownkind.shared_files(sd, info)
        assert not any(r.startswith("source/") or r == "notes.txt" for r in listed), listed
        pk = enemylib.export_pack(ids[0], os.path.join(tmp, "ex"))
        with zipfile.ZipFile(pk) as z:
            got = {n[4:]: z.read(n) for n in z.namelist() if n.startswith("own/")}
        assert sorted(got) == sorted(listed), sorted(got)
        ownkind.check_pack_store(got, name, ib)
        out.append("own art again: rebuild cleared source/; export carries %d listed files (check_pack_store ok)" % len(got))
        shutil.rmtree(os.path.join(sd, "source"))
        os.remove(os.path.join(sd, "notes.txt"))
        # 2. Windows' reserved device names
        bad = ["CON.png", "con.png", "Nul.jpg", "aux.tar.png", "COM1.png", "lpt9.jpeg", "PRN .png", "com3 .x.png"]
        fine = ["CONSOLE.png", "con_1.png", "COM0.png", "LPT10.png", "nully.png", "my con.png"]
        for res in (ownedit.ASSET_RE, sharepack.ASSET_RE, ce.PICTURE_RE):
            assert not any(res.match(n) for n in bad), [n for n in bad if res.match(n)]
            assert all(res.match(n) for n in fine), [n for n in fine if not res.match(n)]
        assert not any(ownkind.PACK_FILE_RE.match("source/" + n) for n in bad)
        assert all(ownkind.PACK_FILE_RE.match("source/" + n) for n in fine)
        for n in ("CON.png", "lpt1.jpg"):
            o = snort_own(assets, name=name, stem=ids[0], image_base=ib)
            o["images"][0] = n
            _refused(lambda: ownedit.validate(o), "a picture name")
            _refused(lambda: enemylib.validate(dict(rec, own=o, ai=m3.AI)), "a picture name")
        pack = dict(got)
        pack["source/AUX.png"] = b"x"
        _refused(lambda: ownkind.check_pack_store(pack, name, ib), "unexpected files")
        out.append("reserved names refused (%d), look-alikes kept (%d); validate, library and pack refuse them"
                   % (len(bad), len(fine)))
        # 3. "Start from..." Art says the author's pictures went
        r3 = ownstart.start("zombi", "art", {"name": "Stale", "own": snort_own(assets, name=name, stem=ids[0], image_base=ib)})
        assert "removed from this enemy" in r3.get("removed", "") and "stay in projects/assets" in r3["note"], r3
        # 5. redrawn sprites that differ from the author's: installed with a warning; other failures named
        e = enemylib.save(dict(e, own=game_own, ai=None))
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        _fake_modules(name, ib, ownkind.read_store(sd)["sha256"][name + ".xex"], store)
        with open(m3.LEVEL, encoding="utf-8") as f:
            project = json.load(f)
        entry, _ = enemylib.to_level(e)
        project["custom_enemies"] = [dict(entry, id="snort")]
        r = build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk"))
        dst = r["path"]
        sj = os.path.join(dst, "data", "enemy", "own", name.lower(), "own.json")
        away = sd + ".away"
        os.rename(sd, away)
        try:
            notes = [o.get("note") for o in ce.finalize(dst, 19, library.CONTENT) if o.get("note")]
            assert not any("differ" in n for n in notes), notes
            si = json.load(open(sj, encoding="utf-8"))
            fn = next(k for k in si["sha256"] if not k.endswith(".xex"))
            si["sha256"][fn] = "0" * 64
            with open(sj, "w", encoding="utf-8") as f:
                json.dump(si, f)
            notes = [o.get("note") for o in ce.finalize(dst, 19, library.CONTENT) if o.get("note")]
            assert any("differ from the author's: the pictures may look different" in n for n in notes), notes
            assert os.listdir(os.path.join(dst, "data", "enemy", name))
            out.append("redrawn sprites unlike the author's: installed, warned")

            def boom(*a, **k):
                raise KeyError("frame 7")
            ownedit.rebuild_art = boom
            m = _refused(lambda: ce.finalize(dst, 19, library.CONTENT), "could not be drawn from")
            assert "Stale" in m and ownstart.base_title("zombi") in m, m
            ownedit.rebuild_art = old_rebuild
            out.append("another drawing failure: \"%s\"" % m[:60])
        finally:
            ownedit.rebuild_art = old_rebuild
            os.rename(away, sd)
        # 6. a share pack's own build whose game name a clone's modules hold here: skipped, nothing written beside them
        pname = "zz_m4d_tmp"
        with open(os.path.join(sharepack.PROJECTS, pname + ".json"), "w", encoding="utf-8") as f:
            json.dump(dict(project, name=pname), f)
        made_projects.append(pname)
        data = open(sharepack.export(pname, os.path.join(tmp, "s.hodlevel.zip")), "rb").read()
        shutil.rmtree(os.path.join(store, name))
        _fake_modules(name, ib, None, store)   # (no XEX record: a clone's)
        before = sorted(os.listdir(os.path.join(store, name)))
        res = sharepack.import_pack(data, allow_native=True)
        made_projects.append(res["project"])
        assert any("cloned enemy's modules" in x for x in res["skipped"]), res
        assert sorted(os.listdir(os.path.join(store, name))) == before and not os.path.exists(os.path.join(store, name, "own"))
        shutil.rmtree(os.path.join(store, name))
        os.makedirs(enemylib.LIB, exist_ok=True)   # (a clone in the library with that name, any case)
        open(os.path.join(enemylib.LIB, "zqsdc.json"), "w").write("{}")
        enemylib.load = lambda eid: ({"kind": "clone", "name": "Cl", "clone": {"name": name.lower()}} if eid == "zqsdc"
                                     else old_load(eid))
        res = sharepack.import_pack(data, allow_native=True)
        made_projects.append(res["project"])
        enemylib.load = old_load
        assert any("the cloned enemy Cl in your library" in x for x in res["skipped"]), res
        assert not os.path.exists(os.path.join(store, name)), os.listdir(os.path.join(store, name))
        out.append("own build under a clone's game name skipped (modules here / library clone)")
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir, enemylib.load = old_lib, old_assets, old_dir, old_load
        ownedit.rebuild_art = old_rebuild
        for n in names:
            shutil.rmtree(os.path.join(store, n), ignore_errors=True)
            shutil.rmtree(os.path.join(store, n) + ".away", ignore_errors=True)
            for prof in ("dojutsu", "wrexxial", "xex"):
                shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, n), ignore_errors=True)
        for pn in made_projects:
            try:
                os.remove(os.path.join(sharepack.PROJECTS, pn + ".json"))
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    for n in names:
        assert not os.path.exists(os.path.join(store, n))
    return "; ".join(out) + "; test enemy removed"


def _rezip(data, change):
    """A copy of zip bytes `data` with change({name: bytes}) applied to its entries."""
    with zipfile.ZipFile(io.BytesIO(data)) as zi:
        ent = {n: zi.read(n) for n in zi.namelist()}
    change(ent)
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zo:
        for n, v in ent.items():
            zo.writestr(n, v)
    return b.getvalue()


def t_m4e():
    """(M4e review) A game-art build lists portrait.dds only when its rebuild record says it is the author's, and with
    no rebuild record shares neither portrait nor sprites; export leaves out (with a note) a game-art build that fails
    check_rebuild. A package store whose own.json can't be read keeps its sprites/ and portrait.dds out of a .hodchapter.
    A crafted share pack with a clone and an own enemy under one game name writes only the clone's; a pack's
    portrait.dds that is not a 384x272 32-bit portrait is left out with a note (the build comes in without one)."""
    from PIL import Image
    from . import m3, ownedit, ownkind, records
    from .. import customenemies as ce, enemylib, sharepack
    ids = ("zqsea", "zqseb")
    names = [enemylib.clone_name(i) for i in ids]
    store = ce.module_store()
    for n in names:
        if os.path.exists(os.path.join(store, n)):
            raise AssertionError("%s is in the module store already (a test left it?)" % n)
    tmp = _tmp()
    assets = os.path.join(tmp, "assets")
    os.makedirs(assets)
    old_lib, old_assets, old_dir = enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir
    enemylib.LIB, enemylib.ASSETS = os.path.join(tmp, "lib"), assets
    made_projects = []
    out = []
    rec = {"version": 0, "kind": "own", "base": "own", "desc": "x", "bestiary": True, "hp": 9, "attack": 1, "defense": 0,
           "defense2": 0, "points": 1, "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0,
           "soul_chance": 0, "resist": [0] * 11}
    try:
        _fake_zombi(tmp)
        with open(m3.LEVEL, encoding="utf-8") as f:
            level = json.load(f)
        # 1. listed_files: a game-art build's portrait only when the rebuild record says "author"
        name = names[0]
        ib = enemylib.free_slot(library.CONTENT)
        rgba, pivot, box = m3.draw_frame(**m3.FRAMES[3])
        Image.fromarray(rgba, "RGBA").save(os.path.join(assets, "zqsea_mine.png"))
        game_own = {"v": 1, "name": name, "image_base": "0x%08X" % ib, "stem": ids[0], "images": ["zqsea_mine.png"],
                    "from": {"base": "zombi", "pieces": [0, 1], "game_art": True},
                    "frames": [{"game": 0}, {"game": 1}, {"src": 0, "pivot": list(pivot), "boxes": [list(box)]}],
                    "anims": [{"name": "idle", "keys": [[0, 20], [1, 20], [2, 20]]}],
                    "move": {"think": "idle", "gravity": False, "box": None}}
        e = enemylib.save(dict(rec, id=ids[0], name="Gamer", own=game_own))
        ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
        sd = ownkind.store(name)
        info = ownkind.read_store(sd)
        assert info.get("portrait") == "portrait.dds" and info["rebuild"]["portrait"] == "auto", info.get("rebuild")
        assert "portrait.dds" not in ownkind.listed_files(info)
        author = dict(info, rebuild=dict(info["rebuild"], portrait="author"))
        assert "portrait.dds" in ownkind.listed_files(author)
        bare = {k: v for k, v in info.items() if k != "rebuild"}
        lb = ownkind.listed_files(bare)
        assert "portrait.dds" not in lb and not any(r.startswith(("sprites/", "source/")) for r in lb), lb
        assert "portrait.dds" not in ownkind.listed_files(dict(info, rebuild="junk"))
        out.append("game art: portrait listed only for an author's rebuild record; none without a record")
        # ... and export leaves out a game-art build that fails check_rebuild, with a note
        _fake_modules(name, ib, info["sha256"][name + ".xex"], store)
        entry, _ = enemylib.to_level(e)
        pname = "zz_m4e_tmp"
        with open(os.path.join(sharepack.PROJECTS, pname + ".json"), "w", encoding="utf-8") as f:
            json.dump(dict(level, name=pname, custom_enemies=[dict(entry, id="gamer")]), f)
        made_projects.append(pname)
        pic = os.path.join(sd, "source", "zqsea_mine.png")
        os.rename(pic, pic + ".away")
        try:
            notes = []
            zn = _zip_names(sharepack.export(pname, os.path.join(tmp, "e1.hodlevel.zip"), notes=notes))
        finally:
            os.rename(pic + ".away", pic)
        assert not any(n.startswith("enemymods/%s/own/" % name) for n in zn), zn
        assert any("Gamer's build was left out" in n and "missing" in n for n in notes), notes
        notes = []
        zn = _zip_names(sharepack.export(pname, os.path.join(tmp, "e1b.hodlevel.zip"), notes=notes))
        assert "enemymods/%s/own/own.json" % name in zn and not notes, (zn, notes)
        out.append("export: a game-art build failing check_rebuild left out with a note")
        # 2. unshared: a store whose own.json can't be read keeps its sprites/ and portrait.dds out
        pk = os.path.join(tmp, "pkg")
        d = os.path.join(pk, *ownkind.STAGE_DIR.split("/"), "dll_broke")
        os.makedirs(os.path.join(d, "sprites"))
        for rel, b in (("own.json", b"{not json"), ("sprites/p_x.opd", b"o"), ("portrait.dds", b"DDS "), ("DLL_BROKE.xex", b"x")):
            with open(os.path.join(d, *rel.split("/")), "wb") as f:
                f.write(b)
        un = ownkind.unshared(pk)
        pre = ownkind.STAGE_DIR + "/dll_broke/"
        assert un == {pre + "sprites/p_x.opd", pre + "portrait.dds"}, un
        out.append("unshared: an unreadable own.json keeps sprites/ and portrait.dds out")
        # 6. a share pack's portrait.dds must be a real portrait (a plain own enemy's build carries it)
        n2 = names[1]
        ib2 = enemylib.free_slot(library.CONTENT)
        e2 = enemylib.save(dict(rec, id=ids[1], name="Plain", ai=m3.AI, own=snort_own(assets, name=n2, stem=ids[1], image_base=ib2)))
        ownedit.build(e2, profiles=(), assets=assets, log=lambda m: None)
        sd2 = ownkind.store(n2)
        good = open(os.path.join(sd2, "portrait.dds"), "rb").read()
        assert records.portrait_dds_ok(good)
        assert not any(records.portrait_dds_ok(b) for b in (b"", b"DDS ", good[:-1], good + b"x", b"XXXX" + good[4:],
                                                             good[:12] + b"\x11\x01" + good[14:]))
        _fake_modules(n2, ib2, ownkind.read_store(sd2)["sha256"][n2 + ".xex"], store)
        entry2, _ = enemylib.to_level(e2)
        pname2 = "zz_m4e_tmp2"
        with open(os.path.join(sharepack.PROJECTS, pname2 + ".json"), "w", encoding="utf-8") as f:
            json.dump(dict(level, name=pname2, custom_enemies=[dict(entry2, id="plain")]), f)
        made_projects.append(pname2)
        data2 = open(sharepack.export(pname2, os.path.join(tmp, "e2.hodlevel.zip")), "rb").read()
        pre2 = "enemymods/%s/own/" % n2
        bad_dds = b"DDS " + b"\0" * 200

        def bad_portrait(ent):
            ent[pre2 + "portrait.dds"] = bad_dds
            oj = json.loads(ent[pre2 + "own.json"])
            oj["portrait_sha256"] = hashlib.sha256(bad_dds).hexdigest()
            ent[pre2 + "own.json"] = json.dumps(oj).encode()
        shutil.rmtree(os.path.join(store, n2))
        res = sharepack.import_pack(_rezip(data2, bad_portrait), allow_native=True)
        made_projects.append(res["project"])
        assert any("Plain's bestiary picture" in x for x in res["skipped"]), res
        assert os.path.isdir(sd2) and not os.path.exists(os.path.join(sd2, "portrait.dds")), os.listdir(sd2)
        i2 = ownkind.read_store(sd2)
        assert "portrait" not in i2 and "portrait_sha256" not in i2 and ownkind.portrait_ok(sd2, i2)
        shutil.rmtree(os.path.join(store, n2))
        res = sharepack.import_pack(data2, allow_native=True)   # (the real one comes in whole)
        made_projects.append(res["project"])
        assert open(os.path.join(sd2, "portrait.dds"), "rb").read() == good and not any("bestiary" in x for x in res["skipped"]), res
        out.append("share pack: a bad portrait.dds left out with a note; a real one installed")
        # 3. a crafted pack with a clone and an own enemy under one game name: the own build is skipped
        def add_clone(ent):
            pj = json.loads(ent["project.json"])
            pj["custom_enemies"].append({"id": "twin", "name": "Twin", "base": "Zombie",
                                         "clone": {"name": n2, "image_base": "0x%08X" % ib2}})
            ent["project.json"] = json.dumps(pj).encode()
        shutil.rmtree(os.path.join(store, n2))
        res = sharepack.import_pack(_rezip(data2, add_clone), allow_native=True)
        made_projects.append(res["project"])
        assert any("also a cloned enemy's in this pack" in x for x in res["skipped"]), res
        assert not os.path.exists(os.path.join(store, n2, "own")), os.listdir(os.path.join(store, n2))
        out.append("crafted pack: clone + own under one game name writes only the clone's")
    finally:
        enemylib.LIB, enemylib.ASSETS, ce.basegame_art_dir = old_lib, old_assets, old_dir
        for n in names:
            shutil.rmtree(os.path.join(store, n), ignore_errors=True)
            for prof in ("dojutsu", "wrexxial", "xex"):
                shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, n), ignore_errors=True)
        for pn in made_projects:
            try:
                os.remove(os.path.join(sharepack.PROJECTS, pn + ".json"))
            except OSError:
                pass
        shutil.rmtree(tmp, ignore_errors=True)
    for n in names:
        assert not os.path.exists(os.path.join(store, n))
    return "; ".join(out) + "; test enemies removed"


TESTS = ["m4model", "m4sheet", "m4snort", "m4package", "m4gameart", "m4colours", "m4review", "m4loop", "m4flow", "m4start",
         "m4share", "m4d", "m4e"]


if __name__ == "__main__":
    import sys
    from . import selftest
    sys.exit(selftest.main(sys.argv[1:] or TESTS))
