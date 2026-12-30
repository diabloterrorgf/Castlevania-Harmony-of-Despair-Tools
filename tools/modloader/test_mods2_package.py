"""Offline tests of the package every format 2 mod shares (hodlib/sharedpack.py and the Mod Loader's sync of it): a first
install, nothing to do, one mod off, another order, a format 1 mod's items beside it, a stopped run, the last mod off, two
templates in one package, and what is refused. On the player's own game files (read only) with a content folder in %TEMP%;
no game is started and nothing is put in a real content folder.

  py -3 -I tools/modloader/test_mods2_package.py              (skips when the game's files are not in this checkout)
  py -3 -I tools/modloader/test_mods2_package.py --times 50   only the times: 50 mods of each shape
"""
import copy
import dataclasses
import glob
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
for _p in (os.path.join(TOOLS, "hodlib"), TOOLS):
    sys.path.insert(0, _p)
import test_mod2check as base  # noqa: E402  (its Loader and stamp)
from charhost import charbuild  # noqa: E402
from hodlib import (build_package, charmodules, hodmod, itemslots, mod2check, modpackage, playerhost, sharedicons,  # noqa: E402
                    sharedpack, testmods2, txrc)
from hodlib import gamefiles  # noqa: E402

EXE = gamefiles.EXE
SHARED = (mod2check.SHARED_ID, mod2check.SHARED_PACKAGE)
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def plain(mod):
    """A test mod without scripts (an OpenHoD build can't run them yet)."""
    m = copy.deepcopy(mod[0])
    m.pop("scripts")
    for c in m["characters"]:
        c.pop("scripts")
    return m, {k: v for k, v in mod[1].items() if not k.endswith(".lua")}


class Site:
    """A content folder with Simon's DLC in it and the Mod Loader on it."""

    def __init__(self, tmp, read):
        from modloader import modloader as ml
        self.ml, self.read, self.images = ml, read, []
        self.gd = hodmod.exe_game_data(EXE)
        real = glob.glob(os.path.join(os.path.dirname(EXE), "user", "0" * 16, "*", "00000002"))[0]
        self.loader = ld = base.Loader(tmp)
        shutil.rmtree(ld.root)
        os.makedirs(ld.root)
        simon = hodmod.Stack(self.gd, None, real).dlc_folder(15)
        shutil.copytree(os.path.join(real, simon), os.path.join(ld.root, simon))
        ld.gd = self.gd
        self.hd = os.path.join(tmp, "headers")
        os.makedirs(self.hd)
        template = os.path.join(tmp, "dlc.header")
        with open(template, "wb") as f:
            f.write(bytes(332))
        self.parts = os.path.join(tmp, "parts")
        self.cfg = {"exe": ld.exe, "content_root": ld.root}
        for k, v in {"HODMODS": ld.m, "marketplace": lambda c: ld.root, "headers_dir": lambda c: self.hd,
                     "game_data_dir": lambda c: self.gd, "SHARED_PARTS": self.parts, "_player_modules": lambda *a: None,
                     "_mod_enemy_kits": lambda *a: None, "_relist": lambda *a: None, "game_running": lambda *a: False,
                     "state": lambda sync=False: {"free_packages": [n for n in range(1, 64) if n != 15]}}.items():
            setattr(ml, k, v)
        build_package.header_template = lambda hd: template
        playerhost.ensure_image = self.image

    def image(self, folders, template, base_at, exe, mk, values=None, keep=None, **_k):
        """In ensure_image's place: files of the names it makes."""
        self.images.append((template, values, [os.path.basename(f) for f in folders]))
        name = charmodules.template_guest(template)
        for f in folders:
            for rel in ("data/player/" + charmodules.placed_name(name), "hodmods/rex/harmonyrecomp_dllh%s.dll" % template,
                        "hodmods/rex/dllh%s.rex.json" % template):
                p = os.path.join(f, *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                if not os.path.exists(p):
                    with open(p, "wb") as fh:
                        fh.write(b"built %d" % len(self.images))
        return {"state": "ready", "text": ""}

    def sync(self):
        failed = []
        self.images = []
        t = time.time()
        self.notes = self.ml.hodmod_packages_sync(self.cfg, failed)
        self.took = time.time() - t
        return failed

    def switch(self, mid, on):
        self.loader.store["hodmods.json"][mid]["enabled"] = on

    def folder(self):
        e = modpackage.installed(self.loader.root).get(SHARED)
        return e["folder"] if e else None

    def file(self, rel):
        with open(os.path.join(self.folder(), *rel.split("/")), "rb") as f:
            return f.read()

    def doc(self, name):
        return json.loads(self.file(name))

    def tree(self):
        """{path: (size, time written)} of the package."""
        f, out = self.folder(), {}
        for d, _s, names in os.walk(f):
            for n in names:
                st = os.stat(os.path.join(d, n))
                out[os.path.relpath(os.path.join(d, n), f).replace(os.sep, "/")] = (st.st_size, st.st_mtime_ns)
        return out

    def differs(self):
        return self.ml.hodmod_packages_differ(self.cfg)


def agree(s, what):
    """Every number in the package says the same: ids, tables, text and defs."""
    nn = int(s.folder()[-2:])
    ids, items = s.doc(mod2check.IDS_FILE), s.doc(sharedpack.ITEMS_FILE)
    sharedicons.read_items_json(items)
    _key, bank = txrc.read(s.file("data/text/textres%02d_en.txrc" % nn))
    wrong = []
    for e in ids["items"]:
        kind, index = itemslots.index_of_id(e["id"])
        k = itemslots.KINDS[kind]
        if kind == "martial":
            continue
        t = s.file("data/item/%s_dlc%02d.dat" % (k.set, nn))
        _v, count, first = struct.unpack_from(">III", t, 4)
        if not first <= index < first + count:
            wrong.append(e["name"])
            continue
        word = struct.unpack_from(">I", t, 20 + (index - first) * k.size + k.text[0] - 4)[0]
        if bank[0][k.groups[0]][word] != e["name"]:
            wrong.append((e["name"], bank[0][k.groups[0]][word]))
    by = {e["uuid"]: e["id"] for e in ids["items"]}
    for c in ids["characters"]:
        d = s.file(c["def"])
        if struct.unpack_from(">I", d, 0x30)[0] not in by.values():
            wrong.append("start of " + c["name"])
        for at, group in ((8, 6), (12, 7), (16, 8)):
            word = struct.unpack_from(">I", d, at)[0]
            if (word >> 26) != nn or (word >> 16 & 0x3FF) != group:
                wrong.append("text of %s: %08X" % (c["name"], word))
        if bank[0][8][struct.unpack_from(">I", d, 16)[0] & 0xFFFF] != c["name"]:
            wrong.append("name of " + c["name"])
    listing = s.doc("mod.json")["files"]
    for i in items["items"]:
        for f in (i.get("weapon_art") or {}).get("files") or []:
            if "data/opd/weapon/" + f not in listing:
                wrong.append(f)
    check(not wrong, "%s: ids, tables, text, defs and art agree (%d items, %d characters) %s" % (
        what, len(by), len(ids["characters"]), wrong[:4]))
    return by


def main_test(tmp, read):
    s = Site(tmp, read)
    ld = s.loader
    mods = [testmods2.with_art(plain(x), read) for x in (testmods2.rusty(1), testmods2.nathan(1), testmods2.rusty(2))]
    alu = copy.deepcopy(mods[2][0])
    alu["characters"][0].update(host="alucard", equips={"like": "game:character/alucard", "items": ["whip"]})
    alu["game_characters"] = None
    del alu["game_characters"]
    mods[2] = (alu, mods[2][1])
    ld.put(*mods)
    listed, _st = ld.scan()
    check(all(m["status"] == "compatible" for m in listed.values()), "the mods fit: %s" % [
        m["reason"] for m in listed.values() if m["status"] != "compatible"])
    check(s.differs(), "not installed yet: a sync is due")

    print("-- first install (%s)" % "two templates")
    bad = s.sync()
    check(not bad and s.folder(), "installed in %.1f s %s" % (s.took, bad))
    if bad:
        print("\n".join(s.notes))
        return
    first, ids = s.tree(), agree(s, "first")
    info = s.doc("mod.json")
    check([m[1] for m in info["mods"]] == ["rusty-01", "nathan-01", "rusty-02"] and set(info["select_voice"]) == {
        testmods2.uid(m, "character", "hero") for m in ("rusty-01", "nathan-01", "rusty-02")}, "mod.json names the mods and voices")
    check(sorted((t, v) for t, v, _f in s.images) == [("alucard", {}), ("simon", {})], "two images, no values baked in")
    names = [r.rpartition("/")[2].lower() for r in info["files"] if r.lower().endswith((".csr", ".col"))]
    check(len(names) == len(set(names)) and all(len(n) <= 15 for n in names), "%d pages, no name twice" % len(names))
    check(not any(r.startswith("data/item/icon/") for r in info["files"]), "no data/item/icon/")
    check(os.path.isfile(os.path.join(s.hd, os.path.basename(s.folder()) + ".header")) and not s.differs(), "header; no sync due")

    print("-- slot pictures (sloticons.py)")
    from hodlib import gamenames, kinds, sloticons, sotn_sprites
    pics = sloticons.installed(s.folder(), info)
    nathan = testmods2.uid("nathan-01", "character", "hero")
    check([p[1:3] for p in pics] == [(nathan, "enchanted")], "the package keeps the character's slot picture: %s" % [p[1:3] for p in pics])
    listed, st = ld.scan()
    act = [m for m in listed.values()]
    note = ld.m.add_slot_icons(act, st)
    row = [m["slot_icons"] for m in act if m.get("slot_icons")]
    opd = sotn_sprites.OpdDoc(st.data["data/" + sloticons.OPD_REL]) if not note else None
    check(not note and len(row) == 1 and row[0][0]["characters"] == [nathan] and row[0][0]["dim_frame"] < len(opd.frames),
          "this start draws it: %s %s" % (note, row))
    plan = s.ml._kinds_plan(act, {}, lambda f: True)
    text = kinds.files_text(kinds.merge(plan["mods"]), {}).get("menu_icons.txt", "")
    check("icon enchanted %s %d %d nathan-01" % (nathan, row[0][0]["frame"], row[0][0]["dim_frame"]) in text and
          plan["feats"].get("kinds") and gamenames, "the engine's row names the character by its uuid")

    print("-- nothing to do")
    check(not s.sync() and s.tree() == first, "the same files, none written again (%.1f s)" % s.took)

    print("-- its header damaged, then put right on a full disk and with room")
    from hodlib.test_safe_writes import FullDisk
    head = os.path.join(s.hd, os.path.basename(s.folder()) + ".header")
    good = open(head, "rb").read()
    with open(head, "wb"):
        pass
    with FullDisk(lambda p: ".header" in p) as disk:
        bad = s.sync()
    check(bad and "No space left" in bad[0] and disk.met == 1, "a full disk is said: %d %s" % (disk.met, bad))
    now = s.tree()
    other = [r for r in sorted(set(now) | set(first)) if now.get(r) != first.get(r) and (r != "mod.json" or r not in now or now[r][0] != first[r][0])]
    check(not other, "the package is as it was (its mod.json written back): %s" % other[:9])
    s.ml._PKG_FAILED[0] = None
    check(not s.sync() and open(head, "rb").read() == good, "with room the header is whole again")
    first = s.tree()

    print("-- one mod off, on again, another order")
    s.switch("rusty-01", False)
    check(s.differs() and not s.sync(), "a sync was due")
    now, left = s.tree(), agree(s, "without rusty-01")
    tag = charmodules.tag(testmods2.uid("rusty-01", "character", "hero"))
    check(not [r for r in now if tag in r] and [r for r in first if tag in r], "its character's files are gone")
    stay = [r for r in now if r in first and r in info["files"] and not r.startswith(("data/item/", "data/text/", "data/player/",
                                                                                      "openhod", "data/menu/ohicon"))]
    check(len(stay) > 30 and all(now[r] == first[r] for r in stay), "%d files moved over, not written again" % len(stay))
    img = [r for r in now if "dllh" in r.lower()]
    check(len(img) == 6 and all(now[r] == first[r] for r in img), "both templates' images kept")
    check(all(left[u] != ids[u] for u in left if u == testmods2.uid("nathan-01", "item", "hunter-whip")), "numbered again")
    s.switch("rusty-01", True)
    check(not s.sync() and agree(s, "on again") == ids, "the same numbers as at first")
    ld.store["hodmods.json"]["rusty-01"]["order"] = 9
    check(s.differs() and not s.sync(), "another order: synced")
    check(agree(s, "another order") != ids, "another order gives other numbers")
    ld.store["hodmods.json"]["rusty-01"]["order"] = 0
    s.sync()

    print("-- a template no character is on any more")
    s.switch("rusty-02", False)
    s.sync()
    check(not [r for r in s.tree() if "dllhalucard" in r.lower()] and [r for r in s.tree() if "dllhsimon" in r.lower()],
          "its image is gone, the other stays")
    s.switch("rusty-02", True)
    s.sync()

    print("-- stopped halfway")
    before = s.doc("mod.json")["set"]
    s.switch("nathan-01", False)
    retry = sharedpack.chapterpack.retry
    n = [0]

    def stop(fn, *a, **k):
        n[0] += 1
        if n[0] == 12:
            raise OSError("no room")
        return retry(fn, *a, **k)
    sharedpack.chapterpack.retry = stop
    try:
        bad = s.sync()
    finally:
        sharedpack.chapterpack.retry = retry
    check(bad and "no room" in bad[0] and s.folder() and s.doc("mod.json")["set"] == before and
          sharedpack._there(s.folder(), s.doc("mod.json")["files"]), "an error: told, and the old package is whole again")
    check(not glob.glob(os.path.join(ld.root, "hodmod_*")) and not s.differs(), "nothing left over; the page doesn't try at each look")
    check(not s.sync() and "nathan-01" not in [m[1] for m in s.doc("mod.json")["mods"]], "the next start does it")
    os.remove(os.path.join(s.folder(), "mod.json"))   # (the PC went off in the middle)
    check(not s.sync() and agree(s, "after a cut") and len(modpackage.installed(ld.root)) == 1, "a folder without mod.json is made new")
    s.switch("nathan-01", True)
    s.sync()

    print("-- a format 1 package's table beside it")
    k = itemslots.KINDS["weapon"]
    other = os.path.join(ld.root, "HoDMod_40", "data", "item")
    os.makedirs(other)
    with open(os.path.join(other, "weaponset_dlc40.dat"), "wb") as f:
        f.write(k.magic.encode() + struct.pack(">IIII", k.version, 3, 147, 0) + bytes(3 * k.size))
    check(not s.sync(), "synced")
    got = agree(s, "beside it")
    low = min(itemslots.index_of_id(i)[1] for i in got.values() if itemslots.index_of_id(i)[0] == "weapon")
    check(low == 150, "the weapons come after its three (%d)" % low)
    shutil.rmtree(os.path.join(ld.root, "HoDMod_40"))

    print("-- a mod that can't be made")
    m, files = testmods2.with_art(plain(testmods2.rusty(3)), read)
    files = {n: b for n, b in files.items() if not (n.startswith("files/art/whip/") and n.lower().endswith(".col"))}
    ld.put((m, files))
    bad = s.sync()
    check(len(bad) == 1 and "Rusty 03" in bad[0] and "isn't in the folder" in bad[0], "told: %s" % bad)
    check([x[1] for x in s.doc("mod.json")["mods"]] == ["rusty-01", "nathan-01", "rusty-02"] and agree(s, "without it"), "the others are in")
    s.switch("rusty-03", False)
    s.sync()

    print("-- the last one off")
    for mid in ("rusty-01", "nathan-01", "rusty-02"):
        s.switch(mid, False)
    check(s.differs() and not s.sync() and not s.folder() and not os.listdir(s.hd) and not s.differs(),
          "the package and its header are gone")


def bare_hand_test(read, hodmod2, sharedpack):
    """_bare_hand_notes: a start weapon that the game has no art of for the character's host (kit fork_mods2_k3, 2026-12-21: a
    copy of the base Vampire Killer on Simon made no attack box in 3 minutes)."""
    from hodlib import gamenames, shareditems
    rows = shareditems.rowsource(read)

    def notes(host, copy_of, art=None, start="whip", equips=("whip",), glyph=None):
        m, files = plain(testmods2.rusty(7))
        whip = m["items"][0]
        whip.pop("art")
        whip["copy_of"] = copy_of
        if art:
            whip["art"] = art
        if glyph is not None:
            whip["glyph"] = glyph
        m["characters"][0].update(host=host, start={"main_hand": start}, equips={"like": "game:character/" + host, "items": list(equips)})
        return sharedpack._bare_hand_notes([hodmod2.parse(m, set(files))], rows)
    whip1, whip2 = "game:weapon/vampire-killer", "game:weapon/vampire-killer-2"
    n = notes("simon", whip1)
    check(len(n) == 1 and "hits nothing" in n[0] and "or use " + whip2 in n[0], "the base whip on Simon: told, once: %s" % n)
    check(len(notes("simon", whip2, whip1)) == 1, "so is the base whip's art on a copy of his")
    check(len(notes("simon", whip2, start=whip1)) == 1, "and the game's own weapon as a start weapon")
    check(len(notes("simon", whip2, equips=("whip", whip1))) == 1, "and one it may only equip")
    for what, got in (("his own whip", notes("simon", whip2)), ("his own whip's art", notes("simon", whip1, whip2)),
                      ("art of its own", notes("simon", whip1, "files/art/whip/")), ("Jonathan", notes("jonathan", whip1)),
                      ("a glyph on Shanoa", notes("shanoa", whip1, glyph=True))):
        check(not got, "nothing said: %s %s" % (what, got))
    for fist in ("mach-punch", "whip-knuckle", "cestus", "brass-knuckles"):
        got = notes("alucard", "game:weapon/" + fist)
        check(not got, "%s on Alucard, whose body hits: nothing said %s" % (fist, got))
    check(not notes("yoko", whip1), "a whip on Yoko, whose body hits: nothing said")
    check(len(notes("alucard", whip1)) == 1, "a whip on Alucard: told")
    check(len(notes("shanoa", whip1, glyph=False)) == 1, "a whip as Shanoa's rapier: told")
    from hodlib import behaviourmod, sharedchars
    names = {g.number: g.ref for g in gamenames.names()["weapon"].values()}
    for g in gamenames.names()["character"].values():
        try:
            w = (behaviourmod.host_template(sharedchars.template_name(hodmod2.Ref("game", "character", g.name, g.uuid, g.number)))
                 .get("equipment") or {}).get("weapon")
        except sharedchars.SharedCharError:
            continue
        if w:
            ref = names[int(w["item"], 0)]
            got = notes(g.name, ref, start=ref)
            check(not got, "%s with its own weapon %s: nothing said %s" % (g.name, ref, got))
        else:
            check(not notes(g.name, whip1), "%s, who has no weapon: nothing said" % g.name)


def parts_test(read):
    print("-- parts")
    m, files = testmods2.with_art(plain(testmods2.rusty(5)), read)
    from hodlib import hodmod2
    mod = hodmod2.parse(m, set(files))
    w = sharedpack.Want(mod, files, "0" * 64)
    tags = sharedpack.tags_of([mod])
    f, icons, art, select, _s, _n, inputs = sharedpack.make_part(w, tags, read)
    whip = testmods2.uid("rusty-05", "item", "whip")
    check(art == {whip: ["wp/p_%s.opd" % tags[whip]]} and len(icons) == 5 and len(select) == 1 and inputs, "art, icons, voice")
    from hodlib import hostparts
    for rel in [r for r in f if r.endswith(".opd")]:
        pages, pal = hostparts.opd_names(f[rel])
        folder = rel.rpartition("/")[0] + "/"
        have = {r.lower() for r in f}
        lack = [n for n in pages + pal if (folder + (n if n.lower().endswith((".csr", ".col")) else n + ".csr")).lower() not in have]
        check(not lack, "%s names files that are there %s" % (rel, lack))
    from hodlib import sprites
    for path in ("opd/weapon/wp/p_wpa9.opd", "opd/weapon/wp/P_wp70.opd"):
        o = sprites.Opd(os.path.join(os.path.dirname(charbuild.__file__), "..", "..", "game", "game-data", "data", path))
        got = sharedpack._opd_counts(read("data/" + path))
        check(got == (len(o.frames), len(o.anims)), "%s: %d frames, %d animations" % ((path,) + got))
        enough = got[0] >= 2 and got[1] >= 9
        for host in ("julius", "simon"):
            m["characters"][0]["host"] = host
            notes = sharedpack._whip_notes(hodmod2.parse(m, set(files)), {whip: ["wp/x.opd"]},
                                           {"data/opd/weapon/wp/x.opd": read("data/" + path)})
            check(len(notes) == (host == "julius" and not enough), "a start weapon with it on %s: %s" % (host, notes))
    check(sharedpack._opd_counts(b"short") == (0, 0), "not a sprite: nothing counted")
    bare_hand_test(read, hodmod2, sharedpack)
    with tempfile.TemporaryDirectory() as tmp:
        c = sharedpack.Cache(tmp)
        a = c.get(w, tags, sharedpack._Reads(read))
        stamp = os.path.getmtime(a.path(next(iter(a.files))))
        b = c.get(w, tags, sharedpack._Reads(read))
        check(a == b and os.path.getmtime(b.path(next(iter(b.files)))) == stamp, "kept")
        some = next(p for p, sha in inputs.items() if sha)
        d = c._load(a.folder, sharedpack._Reads(lambda p: b"other" if p == some else read(p)))
        check(d is None, "a game file that changed: made again")
        key = sharedpack.part_key(w, tags)
        real, sharedpack.code_key = sharedpack.code_key, lambda: "a newer version"
        check(sharedpack.part_key(w, tags) != key, "newer tools make the part again")
        sharedpack.code_key = real
        ws = dataclasses.replace(w, short_art=True)
        check(sharedpack.part_key(ws, tags) != key and sharedpack.signature([ws]) != sharedpack.signature([w]),
              "a build with other art names: another part, and a sync is due")
        e = c.get(ws, tags, sharedpack._Reads(read))
        ours = {p for p in e.files if p.startswith("data/menu/chara/")}
        check(ours and len(ours) == sum(p.startswith("data/menu/chara/") for p in a.files) and
              all(re.match(r"data/menu/chara/c[0-9A-F]{8}_\w+\.dds$", p) for p in ours) and
              {p: v for p, v in e.files.items() if p not in ours} ==
              {p: v for p, v in a.files.items() if not p.startswith("data/menu/chara/")},
              "its menu pictures by the short names only, the rest the same")
        here = os.path.dirname(sharedpack.__file__)
        check(all(os.path.isfile(os.path.join(here, *n.split("/"))) for n in sharedpack.PART_CODE), "the code files in the key are there")
        c.sweep(time.time() + 31 * 86400)
        check(not os.listdir(tmp), "not used for a month: removed")
    check(mod2check.item_tags(["aaaaaaaa-1111-4111-8111-111111111111"], ["AAAAAAAA-2222-4222-8222-222222222222"]) == {
        "aaaaaaaa-1111-4111-8111-111111111111": "11114111"}, "an item never has a character's tag")
    whip = testmods2.uid("rusty-05", "item", "whip")
    near = sharedpack.apart([mod], ["0" * 8 + "-2222-4222-8222-222222222222", whip[:8].upper() + "-2222-4222-8222-222222222222"])
    wa = dataclasses.replace(w, apart=near)
    check(len(near) == 1 and sharedpack.tags_of([mod], near)[whip] != whip[:8] == sharedpack.tags_of([mod])[whip] and
          sharedpack.signature([wa]) != sharedpack.signature([w]), "nor a format 1 character's: only one that is near counts")


def builder_test(tmp, read):
    """What the Character Builder's mods need of the package: their sound bank, for the scripts and for Character Select."""
    print("-- a Builder character")
    from hodlib import hodmod2

    def want(n, change=None, version=0):   # (version: another .hodmod of the same mod, for the cache)
        m, files = testmods2.moves(n)
        if change:
            change(m, files)
        m, files = testmods2.with_art((m, files), read)
        return sharedpack.Want(hodmod2.parse(m, set(files)), files, "%064d" % (n + 1000 * version))
    cache = sharedpack.Cache(os.path.join(tmp, "parts"))
    taken = {k: set() for k in itemslots.KINDS}

    def plan(*wants):
        return sharedpack.plan(list(wants), taken, read, 41, cache)
    a, b = want(1), want(2)
    p = plan(a, b)
    check(not p.failed, "two of them: %s" % p.failed)
    hero = a.mod.characters[0].uuid
    check(p.sounds == {a.mod.uuid: {"voice": "data/sound/VX_K00000001.xsb"}, b.mod.uuid: {"voice": "data/sound/VX_K00000002.xsb"}} and
          p.select[hero] == {"bank": "data/sound/VX_K00000001.xsb", "cue": "VX_K00000001_SELECT", "cue_ja": "VXJ_K00000001_SELECT"},
          "the bank of the scripts, and the select voice in it")
    check({"data/sound/%s_K00000001.%s" % (h, e) for h in ("VX", "VXJ") for e in ("xsb", "xwb")} <= set(p.listing), "its four files")
    check(plan(a, b).sounds == p.sounds, "the same from the cache")

    def silent(m, _files):
        m["characters"][0]["voice"] = False
        del m["characters"][0]["select_voice"]
        m["sounds"] = []
    q = plan(want(3, silent))
    check(not q.failed and not q.select and not [f for f in q.listing if f.startswith("data/sound/")], "a silent one has no bank")

    def alike(m, _files):
        m["art"][0]["params"]["name"] = "K00000001"
    q = plan(a, want(4, alike))
    check(len(q.failed) == 1 and "above it" in list(q.failed.values())[0],
          "two mods with one bank name: %s" % list(q.failed.values()))

    def pair(art, name=None):
        """A second character in the mod, with the select voice of that art: "lines" is the first one's."""
        def change(m, files):
            c = {k: v for k, v in m["characters"][0].items() if k not in (
                "start", "equips", "motions", "borrow", "mechanics", "layout", "move", "native_off", "growth", "fixed_slots")}
            m["characters"].append(dict(c, id="hero2", uuid=testmods2.uid("x", "hero2"), name="Hero Two", voice=False, select_voice={"art": art}))
            m["sounds"] = []
            if art != "lines":
                two = json.loads(json.dumps(m["art"][0]))
                two["id"], two["params"]["files"] = art, {k: "files/other/" + k for k in two["params"]["files"]}
                if name:
                    two["params"]["name"] = name
                m["art"].append(two)
                files.update({v: b"" for v in two["params"]["files"].values()})
        return change
    q = plan(want(6, pair("lines")))
    check(not q.failed and len({v["bank"] for v in q.select.values()}) == 1, "two characters with one select voice, as the mod says: %s" % q.failed)
    q = plan(want(6, pair("lines2", "K0000002A"), 1))
    check(not q.failed and len({v["bank"] for v in q.select.values()}) == 2, "two characters, each with a bank of its own: %s" % q.failed)
    for k, sounds in enumerate(([], [{"id": "voice", "art": "lines2"}])):
        def both(m, files):
            pair("lines2")(m, files)
            m["sounds"] = sounds
        why = "".join(plan(want(6, both, 2 + k)).failed.values())
        check("hero2" in why and "character hero:" in why and "VX_K00000006.x" in why and "another name" in why,
              "two banks of one name in one mod are refused: %s" % (why or "it wasn't"))

    def sounds(m, files):
        pair("lines2")(m, files)
        del m["characters"][1]
        m["sounds"] = [{"id": "voice", "art": "lines2"}]
    why = "".join(plan(want(6, sounds, 4)).failed.values())
    check("sounds: voice" in why and "character hero:" in why and "another name" in why, "a bank of the scripts with a character's name too: %s" % why)

    def only(m, _files):
        for k in ("items", "characters", "charparts", "data"):
            m.pop(k, None)
    w = want(5, only)
    check(sharedpack.needs_package(w.mod) and plan(w).sounds == {w.mod.uuid: {"voice": "data/sound/VX_K00000005.xsb"}},
          "a mod with scripts and a bank alone goes in too")


def drop_test(tmp):
    print("-- images that stay")
    prof = playerhost.PROFILE
    d = os.path.join(tmp, "hodmods", prof)
    os.makedirs(d)
    os.makedirs(os.path.join(tmp, "data", "player"))
    for t in ("simon", "alucard", "soma"):
        with open(os.path.join(d, "dllh%s.%s.json" % (t, prof)), "w") as f:
            json.dump({"image": True, "host": t}, f)
        for p in (os.path.join(d, "harmonyrecomp_dllh%s.dll" % t), os.path.join(tmp, "data", "player", "dllH%s.dll" % t)):
            open(p, "wb").close()
    playerhost._drop_images(tmp, {"dllhsimon", "dllhAlucard"})
    check(sorted(os.listdir(os.path.join(tmp, "data", "player"))) == ["dllHalucard.dll", "dllHsimon.dll"] and
          len(os.listdir(d)) == 4, "two kept, the third's three files gone")


def times(tmp, read, each):
    s = Site(tmp, read)
    s.loader.put(*[testmods2.with_art(plain(x), read) for x in testmods2.hundred(each)])
    t = time.time()
    s.loader.scan()
    print("scan alone: %.1f s" % (time.time() - t))
    for what in ("first", "nothing to do", "one off"):
        if what == "one off":
            s.switch("rusty-01", False)
        bad = s.sync()
        size = sum(v[0] for v in s.tree().values()) if s.folder() else 0
        print("%s: sync %.1f s, %d MB %s" % (what, s.took, size >> 20, bad[:2]))


def main():
    if not os.path.exists(EXE):
        print("skip: the game's files are not in this checkout")
        return 0
    read = charbuild.game_reader(EXE)
    base.fake_images()
    ready = mod2check.TOOLS_READY
    mod2check.TOOLS_READY = True
    try:
        for fn, args in ((times, (read, int(sys.argv[2]))),) if sys.argv[1:2] == ["--times"] else (
                (parts_test, None), (builder_test, (read,)), (drop_test, ()), (main_test, (read,))):
            if args is None:
                fn(read)
                continue
            with tempfile.TemporaryDirectory(prefix="mods2_package_") as tmp:
                fn(tmp, *args)
    finally:
        mod2check.TOOLS_READY = ready
    print("\n%s" % ("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
