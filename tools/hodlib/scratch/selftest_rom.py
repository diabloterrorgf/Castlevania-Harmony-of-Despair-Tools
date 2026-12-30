"""ROM art and sound for enemies made from scratch (FROM_SCRATCH_ENEMY_DESIGN.md "ROM art and sound for enemies made
from scratch (design, 2026-12-05)", ownrom.py); run through `python -m hodlib.scratch.selftest` or directly:

  python -m hodlib.scratch.selftest_rom [test ...]     (from tools/; no names: these tests)

The ROM is a synthetic one the readers accept: a DxLib game's folder (dumps kind dxlib-game, game RKS-STEAM) made
here, with a 24-bit .bmp sheet (romart dxlib-cells) and an 8-bit .wav (romsound dxlib-wav). Nothing of a real game.

  romunit    the rom block: validate round trip (v 2 only with it), refusals; drawing before and after the files are
             taken (Resources.extract into <loader data>/enemy-resources), pivots at the source's origin, colours as
             the .col writer expands them; description SHA follows the block; ROM sounds decoded to PCM16 mono 22050 Hz;
             a picker table taken once lends its files to an enemy; the editor's own_rom_* ops
  rompackage a library enemy with ROM frames, an auto portrait, a WAV sound and a ROM sound: built (own.json's rom
             record and rebuild record), staged and exported (.hodchapter) without its sprites or portrait, the manifest's
             needs_rom; finalize uses the local build, else draws byte-identical sprites and portrait from this PC's
             store, else refuses ("needs your <label>: choose it in the Mod Loader"); the bank holds the ROM sound; a
             share pack's store carrying ROM-drawn sprites is refused
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zipfile

import numpy as np

from .. import library

LABEL = "Rosenkreuzstilette (test copy)"


def _tmp():
    return tempfile.mkdtemp(dir=os.path.join(library.ROOT, "work"))


def _refused(fn, words):
    try:
        fn()
    except ValueError as ex:
        assert words in str(ex), "expected %r, got %r" % (words, str(ex))
        return str(ex)
    raise AssertionError("not refused (%s)" % words)


def _sha(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


def _sheet():
    """A 64x32 24-bit .bmp of two 32x32 cells on black: cell 0 a red 8x16 block standing on the cell's bottom with a
    yellow top row, cell 1 a blue 10x10 square at its top left."""
    from PIL import Image
    im = Image.new("RGB", (64, 32), (0, 0, 0))
    for y in range(16, 32):
        for x in range(12, 20):
            im.putpixel((x, y), (255, 255, 0) if y == 16 else (255, 0, 0))
    for y in range(10):
        for x in range(32, 42):
            im.putpixel((x, y), (0, 0, 255))
    b = io.BytesIO()
    im.save(b, "BMP")
    return b.getvalue()


def _wave(n=5000):
    body = bytes(128 + (50 if (i // 25) % 2 else -50) for i in range(n))
    fmt = struct.pack("<HHIIHH", 1, 1, 22050, 22050, 1, 8)
    return b"RIFF" + struct.pack("<I", 4 + 8 + len(fmt) + 8 + len(body)) + b"WAVE" + b"fmt " + \
        struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(body)) + body


SHEET, WAVE, EXE = _sheet(), _wave(), b"MZ synthetic DxLib program for the ROM-art tests"


def _game(tmp):
    """The synthetic game's folder -> its program's path (what the player picks)."""
    root = os.path.join(tmp, "Game")
    os.makedirs(os.path.join(root, "data"))
    for rel, b in (("rks.exe", EXE), ("data/sheet.bmp", SHEET), ("data/hit.wav", WAVE)):
        with open(os.path.join(root, *rel.split("/")), "wb") as f:
            f.write(b)
    return os.path.join(root, "rks.exe")


ACCEPT = [{"id": "steam", "label": "Steam", "game_code": "RKS-STEAM", "files": {"rks.exe": _sha(EXE)}}]
FILES = [{"name": "raw/rom/sheet.bmp", "get": {"path": "data/sheet.bmp"}, "sha256": _sha(SHEET)},
         {"name": "raw/rom/hit.wav", "get": {"path": "data/hit.wav"}, "sha256": _sha(WAVE)}]
SOURCES = {"body": {"format": "dxlib-cells", "file": "data/sheet.bmp", "cell": [32, 32]}}
HIT = {"format": "dxlib-wav", "file": "data/hit.wav", "seconds": 1.0}


def rom_block(label=LABEL):
    return {"game": "RKS-STEAM", "table": "zztest", "enemy": "blocky",
            "resources": {"sources": [{"id": "rom", "label": label, "kind": "dxlib-game", "required": True,
                                       "accept": ACCEPT}],
                          "files": [dict(f, **{"from": "rom"}) for f in FILES], "make": []},
            "sources": json.loads(json.dumps(SOURCES))}


def _table(d):
    os.makedirs(d, exist_ok=True)
    t = {"game": "RKS-STEAM", "label": LABEL, "kind": "dxlib-game", "accept": ACCEPT,
         "enemies": [{"id": "blocky", "name": "Blocky", "files": FILES, "sources": SOURCES,
                      "frames": [{"src": "body", "frame": 0}, {"src": "body", "frame": 1}],
                      "anims": [{"name": "stand", "keys": [[0, 10], [1, 10]], "loop": True}],
                      "sounds": {"hurt": HIT}}]}
    with open(os.path.join(d, "zztest.json"), "w", encoding="utf-8") as f:
        json.dump(t, f)


def rom_own(name, stem, ib):
    return {"v": 2, "name": name, "image_base": "0x%08X" % ib, "stem": stem, "images": [], "rom": rom_block(),
            "frames": [{"rom": {"src": "body", "frame": 0}, "palette": 0, "boxes": [[-4, -16, 4, 0]]},
                       {"rom": {"src": "body", "frame": 1}, "palette": 0}],
            "anims": [{"name": "stand", "keys": [[0, 12], [1, 12]]}],
            "move": {"think": "idle", "gravity": False, "box": None}}


class _Paths:
    """ownrom's data and table folders pointed into the test's folder (restored on exit)."""

    def __init__(self, tmp):
        from . import ownrom
        self.ownrom, self.tmp = ownrom, tmp

    def __enter__(self):
        self.old = (self.ownrom.DATA_DIR, self.ownrom.TABLES_DIR)
        self.ownrom.DATA_DIR = os.path.join(self.tmp, "loader_data")
        self.ownrom.TABLES_DIR = os.path.join(self.tmp, "rom_enemies")
        return self

    def __exit__(self, *a):
        self.ownrom.DATA_DIR, self.ownrom.TABLES_DIR = self.old


# ---------------------------------------------------------------------- romunit
def t_romunit():
    from . import ownedit, ownrom
    from .. import dxlib, enemysounds
    tmp = _tmp()
    out = []
    try:
        with _Paths(tmp):
            exe = _game(tmp)
            own = rom_own("DLL_ZQRMU", "zqrmu", 0x87C00000)
            v = ownedit.validate(own)
            assert v["v"] == 2 and ownedit.validate(v) == v and v["rom"] == rom_block(), v
            assert ownedit.uses_rom_art(v) and ownedit.drawn_art(v) and not ownedit.uses_game_art(v)
            plain = ownedit.validate(dict(own, rom=None, frames=[], anims=[]))
            assert plain["v"] == 1 and "rom" not in plain
            n = 0

            def bad(change, words):
                nonlocal n
                o = json.loads(json.dumps(own))
                change(o)
                _refused(lambda: ownedit.validate(o), words)
                n += 1
            bad(lambda o: o.update(v=ownedit.V_FALL + 1), "made with newer tools")
            bad(lambda o: o.pop("rom"), "has no ROM block")
            bad(lambda o: o["frames"][0]["rom"].update(src="legs"), "of its ROM sources")
            bad(lambda o: o["frames"][0]["rom"].update(step=1), "of its ROM sources")
            bad(lambda o: o["frames"][0].update(src=0), "or a ROM frame (rom)")
            both = json.loads(json.dumps(own))
            first = both["frames"][0]["rom"]
            first["with"] = [{"src": first["src"], "frame": 0, "at": [3, -2], "over": True}]
            v3 = ownedit.validate(both)
            assert v3["v"] == ownedit.V_FALL and v3["frames"][0]["rom"] == first, v3["frames"][0]
            for k, x in (("src", "legs"), ("at", [1]), ("over", 1), ("frame", -1)):
                bad(lambda o: o["frames"][0]["rom"].update({"with": [dict(first["with"][0], **{k: x})]}), "drawn with it")
            bad(lambda o: o["frames"][0]["rom"].update({"with": []}), "1 to 4 others")
            bad(lambda o: o["rom"].update(game="NOPE"), "not one the tools read")
            bad(lambda o: [o["rom"]["resources"]["sources"][0].update(id="disc")] +
                [f.update({"from": "disc"}) for f in o["rom"]["resources"]["files"]], "exactly one source")
            bad(lambda o: o["rom"]["resources"]["sources"][0].update(kind="nds-rom"), "source is a nds-rom")
            bad(lambda o: o["rom"]["sources"]["body"].update(file="data/other.bmp"), "does not take")
            bad(lambda o: o["rom"]["sources"]["body"].update(format="gba-sprite"), "format is dxlib-cells")
            bad(lambda o: o["rom"].update(extra=1), "{game, table?, enemy?, resources, sources}")
            bad(lambda o: o["rom"]["resources"].update(make=[1]), "resources.make must be empty")
            out.append("validate: round trip (v 2 with a ROM block, 1 without), %d refusals" % n)
            # before the files are taken: the build says what to pick
            m = _refused(lambda: ownedit.frame_inputs(v, assets=tmp), "pick your %s in the Enemy Maker" % LABEL)
            out.append("not taken: \"%s\"" % m[:60])
            st = ownrom.take(v, exe)
            assert st["ready"] and os.path.isdir(os.path.join(tmp, "loader_data", "enemy-resources")), st
            assert os.path.basename(ownrom.resources_of(v).folder).startswith("dll-zqrmu-RESOURCES-")
            fi = ownedit.frame_inputs(v, assets=tmp)
            sheet = dxlib.Sheet(SHEET, [32, 32], "s")
            for k, f in enumerate(fi):
                x, y, w, h, px = sheet.frame(k)
                pal = sheet.palette(0)
                img = f["image"]
                assert img.shape == (h, w, 4) and f["pivot"] == (-x, -y), (img.shape, f["pivot"], (x, y, w, h))
                idx = np.asarray(px, np.uint8).reshape(h, w)
                assert ((img[..., 3] == 0) == (idx == 0)).all()
                for (yy, xx) in zip(*np.nonzero(idx)):
                    c = pal[idx[yy, xx]]
                    assert tuple(img[yy, xx][:3]) == tuple(v_ * 255 // 31 for v_ in c[:3])
            assert tuple(fi[0]["image"][0, 0][:3]) == (255, 255, 0) and tuple(fi[0]["image"][-1, 0][:3]) == (255, 0, 0)
            assert fi[0]["hitboxes"] == [(-4, -16, 4, 0)] and fi[1]["hitboxes"] == []
            v2 = ownedit.validate(dict(json.loads(json.dumps(v)), frames=[dict(v["frames"][0], pivot=[1, 2])], anims=[]))
            assert ownedit.frame_inputs(v2, assets=tmp)[0]["pivot"] == (1, 2)
            out.append("taken, drawn: %dx%d pivot %s (the source's origin), colours as the .col writer's"
                       % (fi[0]["image"].shape[1], fi[0]["image"].shape[0], fi[0]["pivot"]))
            s1 = ownedit.description_sha(v, assets=tmp)
            s2 = ownedit.description_sha(ownedit.validate(dict(own, rom=rom_block("Another label"))), assets=tmp)
            assert s1 != s2 and s1 == ownedit.description_sha(ownedit.validate(own), assets=tmp)
            # a damaged store: refused again (deep status is not needed: a size or record change shows)
            p = os.path.join(ownrom.resources_of(v).folder, "raw", "rom", "sheet.bmp")
            with open(p, "ab") as f:
                f.write(b"x")
            _refused(lambda: ownedit.frame_inputs(v, assets=tmp), "pick your %s" % LABEL)
            ownrom.take(v, exe)
            out.append("description SHA follows the block; a damaged store refused, taken again")
            # ROM sounds
            sounds = [{"name": "Hit", "rom": HIT}]
            ownedit.check_rom_sounds(v, sounds)
            _refused(lambda: ownedit.check_rom_sounds(plain, sounds), "has no ROM block")
            _refused(lambda: ownedit.check_rom_sounds(v, [{"name": "X", "rom": dict(HIT, file="data/no.wav")}]),
                     "does not take")
            _refused(lambda: ownedit.check_rom_sounds(v, [{"name": "X", "rom": {"format": "m4a-song", "song": 1}}]),
                     "format is one of dxlib-wav")
            (pcm, frames), = ownrom.sound_clips(v["rom"], [HIT], ownrom.reader(v))
            assert len(pcm) == 2 * frames and 0 < frames <= len(WAVE)
            enemysounds.build_bank("ZQRMU", [(pcm, frames)])
            assert enemysounds.clean_sounds("x", sounds, rom=True) == sounds
            _refused(lambda: enemysounds.clean_sounds("x", sounds), "only an enemy made from scratch")
            _refused(lambda: enemysounds.clean_sounds("x", [{"name": "H", "rom": HIT, "file": "a.wav"}], rom=True),
                     "ROM source is damaged")
            out.append("ROM sound: checked against the block, decoded (%d frames of PCM16 mono 22050 Hz)" % frames)
            # a picker table taken once lends its files to an enemy whose block is the table's
            _table(os.path.join(tmp, "rom_enemies"))
            t = ownrom.table("zztest")
            assert not ownrom.table_status(t)["ready"]
            assert ownrom.take_table(t, exe)["ready"]
            other = ownedit.validate(rom_own("DLL_ZQRMV", "zqrmv", 0x87C00000))
            assert ownrom.status(other)["ready"], "filled from the table's folder"
            assert ownedit.frame_inputs(other, assets=tmp)[0]["pivot"] == fi[0]["pivot"]
            out.append("a table taken once fills an enemy's folder")
            # the editor's ops
            from .selftest_m4 import _enemymaker
            em = _enemymaker()
            g = em.own_rom_games()["tables"]
            assert g == [{"linked": "", "table": "zztest", "game": "RKS-STEAM", "label": LABEL, "kind": "dxlib-game", "enemies": 1, "imports": 0,
                          "ready": True}], g
            assert em.own_rom_take({"table": "zztest", "path": exe})["ready"]
            _refused(lambda: em.own_rom_take({"table": "zztest", "path": os.path.join(tmp, "none.exe")}),
                     "that file is not there")
            ls = em.own_rom_enemies({"table": "zztest"})
            assert ls["ready"] and ls["enemies"][0]["picture"].startswith("data:image/png;base64,"), ls
            page = {"name": "Mine", "own": ownedit.validate(dict(own, name="DLL_ZQRMW", stem="zqrmw", rom=None,
                                                                 frames=[], anims=[])),
                    "sounds": [{"name": "Hurt", "file": "old.wav"}, {"name": "Roar", "file": "roar.wav"}]}
            use = em.own_rom_use({"enemy": page, "table": "zztest", "id": "blocky"})
            u = use["own"]
            assert u["v"] == 2 and u["rom"]["enemy"] == "blocky" and len(u["frames"]) == 2 and u["anims"][0]["keys"] == \
                [[0, 10], [1, 10]] and u["sound_on"] == {"hurt": "Hurt"}, u
            assert use["sounds"] == [{"name": "Roar", "file": "roar.wav"}, {"name": "Hurt", "rom": HIT}], use["sounds"]
            assert ownrom.status(u)["ready"]
            _refused(lambda: em.own_rom_use({"enemy": page, "table": "zztest", "id": "nobody"}), "has no enemy nobody")
            _refused(lambda: em.own_rom_enemies({"table": "../x"}), "no such ROM table")
            out.append("editor: own_rom_games, own_rom_take, own_rom_enemies (a PNG each), own_rom_use (nothing saved)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "; ".join(out)


# ---------------------------------------------------------------------- rompackage
def t_rompackage():
    from PIL import Image
    from . import m3, ownedit, ownkind, ownrom, soundlib
    from .selftest_m4 import _fake_modules, _zip_names
    from .. import build_package, chapterpack, customenemies as ce, enemylib, enemysounds
    eid = "zqrom"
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
    real_wav = os.path.join(library.ROOT, "projects", "assets", "zqrom_moan.wav")
    os.makedirs(os.path.dirname(real_wav), exist_ok=True)
    if os.path.exists(real_wav):
        raise AssertionError("%s is there already (a test left it?)" % real_wav)
    try:
        with _Paths(tmp):
            exe = _game(tmp)
            ib = enemylib.free_slot(library.CONTENT)
            own = rom_own(name, eid, ib)
            own["sound_on"] = {"hurt": "Hit", "death": "Moan"}
            from .selftest_snd import _wav
            _wav(os.path.join(assets, "zqrom_moan.wav"))
            shutil.copyfile(os.path.join(assets, "zqrom_moan.wav"), real_wav)   # (build_package packs projects/assets')
            Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(os.path.join(assets, "unused.png"))
            e = enemylib.save({"id": eid, "version": 0, "kind": "own", "base": "own", "name": "Romling", "desc": "x",
                               "bestiary": True, "hp": 9, "attack": 1, "defense": 0, "defense2": 0, "points": 1,
                               "common": 0, "common_chance": 0, "rare": 0, "rare_chance": 0, "soul": 0,
                               "soul_chance": 0, "resist": [0] * 11, "own": own,
                               "sounds": [{"name": "Moan", "file": "zqrom_moan.wav"}, {"name": "Hit", "rom": HIT}]})
            assert e["own"]["v"] == 2 and e["sounds"][1] == {"name": "Hit", "rom": HIT}, e["sounds"]
            _refused(lambda: ownedit.build(e, profiles=(), assets=assets, log=lambda m: None),
                     "pick your %s in the Enemy Maker" % LABEL)
            ownrom.take(ownedit.validate(e["own"]), exe)
            ownedit.build(e, profiles=(), assets=assets, log=lambda m: None)
            sd = ownkind.store(name)
            info = ownkind.read_store(sd)
            assert info["rom"] == {"game": "RKS-STEAM", "label": LABEL, "spec": ownrom.spec_hash(own["rom"]),
                                   "art": True}, info["rom"]
            assert info["rebuild"]["portrait"] == "auto" and info["own_v"] == 2 and not info.get("game_art")
            assert ownkind.drawn_of(info) and sorted(ownkind.listed_files(info)) == ["DLL_ZQROM.xex", "own.json"]
            local = {fn: open(os.path.join(sd, "sprites", fn), "rb").read() for fn in os.listdir(os.path.join(sd, "sprites"))}
            local_portrait = open(os.path.join(sd, "portrait.dds"), "rb").read()
            _fake_modules(name, ib, info["sha256"][name + ".xex"], store)
            out.append("built: own.json's rom record (art) and rebuild record, a level gets own.json and the XEX, no picture")
            project = m3.level()
            entry, _ = enemylib.to_level(e)
            project["custom_enemies"] = [dict(entry, id="snort")]
            r = build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk"))
            dst = r["path"]
            st = os.path.join(dst, "data", "enemy", "own", name.lower())
            assert sorted(os.listdir(st)) == sorted(["own.json", name + ".xex"]), os.listdir(st)
            recipe = json.load(open(os.path.join(dst, *ce.RECIPE.split("/")), encoding="utf-8"))
            re0 = recipe["enemies"][0]
            assert re0["own"]["rom"] == dict(info["rom"]), re0["own"]
            assert re0["sounds"][1] == {"name": "Hit", "rom": HIT} and "file" in re0["sounds"][0], re0["sounds"]
            assert os.listdir(os.path.join(dst, *ce.SOUNDS_DIR.split("/"))) == ["ce_snort_00.wav"]
            out.append("staged without sprites or portrait; the recipe names the ROM; only the WAV sound is packed")
            pack = os.path.join(tmp, "rom.hodchapter")
            chapterpack.export_package(dst, os.path.join(dst, r["content_id"] + ".header"), pack,
                                       {"title": "ROM", "package": 19, "stage": r["stage"]})
            zn = _zip_names(pack)
            assert not any("/sprites/" in n or n.endswith("portrait.dds") or "/data/enemy/%s/" % name in n or
                           "/data/sound/" in n for n in zn), zn
            man = chapterpack.read_manifest(pack)
            assert man["needs_rom"] == [{"enemy": name, "title": "Romling", "label": LABEL, "game": "RKS-STEAM"}], man
            out.append(".hodchapter: no ROM pictures or bank; needs_rom %s" % man["needs_rom"][0]["label"])
            # the Mod Loader's card and Install read the ROM block from the build's rebuild record (the recipe holds
            # only its summary): found, and ready with this PC's store
            ps = ownrom.pack_status(pack)
            assert [(n["enemy"], n["label"], n["ready"]) for n in ps] == [(name, LABEL, True)], ps
            assert ownrom.pack_refusal(pack, "ROM") is None
            ce.finalize(dst, 19, library.CONTENT)
            inst = os.path.join(dst, "data", "enemy", name)
            gi = ce.global_index(19, 0)
            port = os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi)
            assert {fn: open(os.path.join(inst, fn), "rb").read() for fn in os.listdir(inst)} == local
            assert open(port, "rb").read() == local_portrait
            tag = soundlib.own_tag(name)
            clips = [enemysounds.read_wav(os.path.join(assets, "zqrom_moan.wav")),
                     ownrom.sound_clips(own["rom"], [HIT], ownrom.reader(ownedit.validate(own)))[0]]
            want = enemysounds.build_bank(tag, clips)
            for fn, blob in want.items():
                assert open(os.path.join(dst, "data", "sound", fn), "rb").read() == blob, fn
            out.append("finalize: the local build; the bank holds the WAV and the ROM sound")
            away = sd + ".away"
            os.rename(sd, away)
            try:
                shutil.rmtree(inst)
                os.remove(port)
                ce.finalize(dst, 19, library.CONTENT)
                assert {fn: open(os.path.join(inst, fn), "rb").read() for fn in os.listdir(inst)} == local, "redrawn differ"
                assert open(port, "rb").read() == local_portrait
                out.append("another PC: drawn again from its store, byte-identical sprites and portrait")
                hold = os.path.join(tmp, "loader_data.away")
                os.rename(os.path.join(tmp, "loader_data"), hold)
                try:
                    m = _refused(lambda: ce.finalize(dst, 19, library.CONTENT),
                                 "Romling needs your %s: choose it in the Mod Loader" % LABEL)
                    out.append("without its ROM: \"%s\"" % m[:70])
                    ownrom._PACK_CACHE.clear()
                    assert [n["ready"] for n in ownrom.pack_status(pack)] == [False]
                    assert LABEL in (ownrom.pack_refusal(pack, "ROM") or ""), ownrom.pack_refusal(pack, "ROM")
                    out.append("the Mod Loader's card: needs %s; Install refused" % LABEL)
                finally:
                    shutil.rmtree(os.path.join(tmp, "loader_data"), ignore_errors=True)   # (the list of linked games, looked at meanwhile)
                    os.rename(hold, os.path.join(tmp, "loader_data"))
            finally:
                os.rename(away, sd)
            # stage on a PC without the ROM: refused before anything is packed
            hold = os.path.join(tmp, "loader_data.away")
            os.rename(os.path.join(tmp, "loader_data"), hold)
            try:
                _refused(lambda: build_package.build(project, install=False, out_dir=os.path.join(tmp, "pk2")),
                         "needs your %s" % LABEL)
            finally:
                shutil.rmtree(os.path.join(tmp, "loader_data"), ignore_errors=True)
                os.rename(hold, os.path.join(tmp, "loader_data"))
            out.append("stage without the ROM refused")
    finally:
        enemylib.LIB, enemylib.ASSETS = old_lib, old_assets
        shutil.rmtree(os.path.join(store, name), ignore_errors=True)
        shutil.rmtree(os.path.join(store, name) + ".away", ignore_errors=True)
        for prof in ("dojutsu", "harmonyrecomp", "xex"):
            shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, name), ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(real_wav):
            os.remove(real_wav)
    assert not os.path.exists(os.path.join(store, name))
    return "; ".join(out) + "; test enemy removed"


TESTS = ["romunit", "rompackage"]


if __name__ == "__main__":
    import time
    fails = 0
    for n in sys.argv[1:] or TESTS:
        t = time.time()
        try:
            msg = globals()["t_" + n]()
            print("PASS %-10s %5.1fs  %s" % (n, time.time() - t, msg))
        except Exception as ex:  # noqa: BLE001
            import traceback
            fails += 1
            traceback.print_exc()
            print("FAIL %-10s %s" % (n, ex))
    sys.exit(1 if fails else 0)
