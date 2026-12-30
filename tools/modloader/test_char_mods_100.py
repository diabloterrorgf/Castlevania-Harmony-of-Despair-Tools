"""100 character mods at once on OpenHoD (T-recomp-fork-char-mods-100; docs/research/OPENHOD_100_CHAR_MODS.md section
10): 50 Rusty-shaped and 50 Nathan-shaped format 2 mods (testmods2.hundred()), through the Mod Loader's real scan,
shared package and start, on the player's own game files (read only), in %TEMP%; nothing is installed and no game is
started. It passes when
  1. no manifest or script of the 100 has a slot number (a checker of its own, shown to catch planted numbers);
  2. all 100 are accepted, in another (seeded) order too, and with old-form mods on next to them (one Tomba-shaped);
  3. every item, character, icon and text in the built package belongs to the right mod (read back by UUID);
  4. a save made with one order reads the same with another (the uuid <-> number tables of two orders).
  5. the engine is handed all 100 scripts, on a build whose stamp says script-mods-grow (a build without it runs 64:
     test_script_limit.py).
Known limit, said in the output and never counted as passed: the behaviour engine holds 16 sound banks, so only the first
scripted characters in load order have their own select voice. Its check goes red when the cap is raised.
Plants (faults put in memory) show each check can fail. Skipped without the game's files.
  py -3 -I tools/modloader/test_char_mods_100.py"""
import collections
import copy
import hashlib
import io
import os
import random
import re
import struct
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
for _p in (HERE, os.path.join(TOOLS, "hodlib"), TOOLS):
    sys.path.insert(0, _p)
import test_mods2_package as pk  # noqa: E402  (its Site: a content folder, the Mod Loader on it, and the sync)
import test_mods2_start as ts  # noqa: E402  (its Start: a whole start in %TEMP%)
sys.path.insert(0, TOOLS)   # (ts puts this folder first, where modloader.py hides the package)
from charhost import equipment, template as T  # noqa: E402
from hodlib import (behaviourmod, charmodules, enemyproxy, hodmod, hodmod2, itemslots, mod2check, playerhost,  # noqa: E402
                    resrecipes, sharedicons, sharedpack, testmods2, txrc)
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402

base = pk.base
FAILS = []
GAME = os.path.join(REPO, "game", "game-data")
DLC = gamefiles.PACKAGES
SEAT, DEF, BUILT, WEAPON = 12, "data/player/player_test12.def", 17, 340
SUB_CELLS = (120, 121, 122, 123)
FEATURES = set(hodmod.FEATURES) | {mod2check.LOOT, "content-rows", "behaviour", "ids", "game-api", "char-modules",
                                   "item-ext-ids", "fields", "motions", "menu-icons", "file-table-grow",
                                   charmodules.ART_NAMES}
BEHAVIOUR = os.path.join(TOOLS, "hodproxy", "behaviour")
OLD_BANKS = 1           # (sound banks the old-form mods of the Site declare: ts.old_mods()' horn has one)
SEED = 100
# What a test mod may hold as a plain number (the checker of point 1 flags every other number in a manifest).
NUMBERS_OK = {"format_version", "version", "attack", "attack_max", "defense", "power", "power_max", "mp", "rarity",
              "hp", "chance", "price"}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def say(text):
    print("    %s" % text)


# ================================================================ old-form (Tomba-shaped) mods
def uid(n, k):
    """UUID k of old-form mod n (its first 32 bits differ, as real random ones do: charmodules.tag reads them)."""
    return "%08x-0000-4000-8000-%012x" % ((0x10000000 + n * 0x00F00F01) & 0xFFFFFFFF, n * 100 + k)


def png(n):
    """A 16x16 drawing of its own for icon n."""
    from PIL import Image
    im = Image.new("RGBA", (16, 16), (255, 255, 255, 255))
    for b in range(16):
        if n >> b & 1:
            for y in range(4):
                for x in range(4):
                    im.putpixel((b % 4 * 4 + x, b // 4 * 4 + y), (200, 30, 30, 255))
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


class Maker:
    """The Tomba-shaped format 1 mods' manifests, made from the game's own files as Tomba's build script makes its
    mod's: one package on the Simon host with its own weapon row, 4 item_slots weapons, 4 subweapons with icons on the
    sub sheet, a soul and one script. Every one has the same author-picked numbers (weapon row 340, subweapons 40-43,
    soul 130, cells 120-123), so only one of them can be accepted."""

    def __init__(self):
        self.t = T.load("simon")
        self.stack = hodmod.Stack(GAME, None, DLC)
        self.memo = {}

    def read(self, rel):
        return self.stack.original(rel)

    def sha(self, rel):
        if rel not in self.memo:
            self.memo[rel] = hashlib.sha256(self.read(rel)).hexdigest()
        return self.memo[rel]

    def icons(self, n):
        files = {"files/icon%d.png" % k: png(n * 4 + k + 1) for k in range(4)}
        p = {"sheet": "sub", "files": {}}
        for k, cell in enumerate(SUB_CELLS):
            s = "" if k == 0 else str(k + 1)
            p["files"]["item_icon%s.png" % s] = "files/icon%d.png" % k
            p["cell" + s] = cell
        outs, _ = resrecipes.made("item-icon-art", p, None, self.read, files=files)
        target = "data/gimmick/icon/icon00_sub.dds"
        return files, {"id": "icons", "target": target,
                       "build": {"kind": "item-icon-art", "params": p, "output": "icon00_sub.dds"},
                       "expect_sha256": self.sha(target), "sha256": hashlib.sha256(outs["icon00_sub.dds"]).hexdigest()}

    def mod(self, n):
        """(manifest, files) of the old-form mod n."""
        t, cu = self.t, uid(n, 1)
        chars = [{"character": cu}]
        shop = {"price": 1000, "unlock": "always"}
        w = T.equipment(t)["weapon"]
        mask = T.WEAPON_ROW[3]
        its = [{"uuid": uid(n, 10 + k), "id": "ball%d" % k, "kind": "weapon", "tested_index": 151 + k,
                "from": w["from"], "from_sha256": w["sha256"], "row": w["row"], "check": [[mask, "u32", w["mask"]]],
                "set": [[mask, "u32", 0]], "characters": chars, "shop": shop,
                "text": {"en": ["Ball %d-%d" % (n, k), "A ball."]}} for k in range(4)]
        sub = "data/player/subweaponset.dat"
        its += [{"uuid": uid(n, 20 + k), "id": "bag%d" % k, "kind": "subweapon", "tested_index": 40 + k, "from": sub,
                 "from_sha256": self.sha(sub), "row": 0, "set": [[0x22, "u32", 0], [0x1A, "u16", cell]],
                 "characters": chars, "shop": shop, "text": {"en": ["Bag %d-%d" % (n, k), "A bag."]}}
                for k, cell in enumerate(SUB_CELLS)]
        soul = "data/player/soulset.dat"
        its.append({"uuid": uid(n, 30), "id": "hook", "kind": "soul", "tested_index": 130, "from": soul,
                    "from_sha256": self.sha(soul), "row": 10, "check": [], "characters": chars,
                    "text": {"en": ["Hook %d" % n, "A hook."]}})
        fields = dict(equipment.def_fields(t, WEAPON))
        bags = [i for i in its if i["kind"] == "subweapon"]
        fields.update({"collection_mode": 2, "collection_count": len(bags)})
        fields.update({"collection_%d" % k: {"item": b["uuid"], "as": "id"} for k, b in enumerate(bags)})
        make = {DEF: {"kind": "def-clone", "params": {"from": {"host": "simon"}, "seat": SEAT, "fields": fields}}}
        make.update(equipment.package_make(t, SEAT, WEAPON, BUILT, {"en": ["Blackjack %d" % n, "A ball on a string."]}))
        files, icon = self.icons(n)
        files["files/behaviour/ball.lua"] = ("local blackjack_item = %d\n" % (0x33 + WEAPON)).encode()
        m = {"format": "hodmod", "format_version": 1, "uuid": uid(n, 0), "id": "ball%03d" % n, "version": 1,
             "title": "Ball Boy %d" % n, "summary": "Synthetic.", "author": "test",
             "needs": ["packages", "behaviour", "file-overlay", "table-edit", "item-slots", "sprite-edit"],
             "characters": [{"uuid": cu, "name": "Ball Boy %d" % n, "seat": SEAT, "package": "ball", "def": DEF}],
             "packages": [{"id": "ball", "uuid": uid(n, 2), "title": "Ball Boy %d" % n, "built_package": BUILT,
                           "make": make}],
             "item_slots": its,
             "behaviour": {"api": 1, "scripts": [{"id": "ball", "lua": "files/behaviour/ball.lua"}],
                           "families": ["harmonyrecomp"], "items": {i["id"]: {"item": i["uuid"]} for i in its},
                           "characters": {"ball": {"character": cu, "host": "simon", "scripts": ["ball"]}}},
             "overlays": [icon]}
        return m, files


class OldStart:
    """A temporary Mod Loader whose chosen game is an OpenHoD build (by its stamp's features) with the mods on, for
    scans only: the game's files come from this checkout, nothing is written outside %TEMP%."""

    def __init__(self, mods, features):
        self.tmp = tempfile.mkdtemp(prefix="mods100_")
        self.real = [(o, k, o.__dict__[k]) for o, k in (
            (enemyproxy, "fork_without_proxy"), (enemyproxy, "fork_api"), (enemyproxy, "fork_features"),
            (enemyproxy, "fork_marks"), (hodmod, "identify"), (playerhost, "image_status"), (playerhost, "status"),
            (hodmods.Mods, "_proxy_log"), (hodmods.Mods, "redirects_ready"), (hodmods.Mods, "hub_ready"))]
        enemyproxy.fork_without_proxy = lambda exe: True
        enemyproxy.fork_api = lambda exe: 99
        enemyproxy.fork_features = lambda exe: set(features)
        enemyproxy.fork_marks = lambda exe: set()
        hodmod.identify = lambda exe: {"path": exe, "sha256": "0" * 64, "family": "harmonyrecomp", "known": True,
                                       "build": hodmod.V060 if hasattr(hodmod, "V060") else None}
        playerhost.image_status = lambda *a, **k: None
        playerhost.status = lambda *a, **k: None
        hodmods.Mods._proxy_log = classmethod(lambda cls, exe: ({}, {}, {}))
        hodmods.Mods.redirects_ready = classmethod(lambda cls: True)
        hodmods.Mods.hub_ready = classmethod(lambda cls, fid: True)
        user = os.path.join(self.tmp, "data", "hodmods")
        os.makedirs(user)
        os.makedirs(os.path.join(self.tmp, "builtin"))
        self.exe = os.path.join(self.tmp, "harmonyrecomp.exe")
        open(self.exe, "wb").close()
        for m, files in mods:
            with open(os.path.join(user, m["id"] + ".hodmod"), "wb") as f:
                f.write(hodmod.build_patch(m, files))
        self.store = {"hodmods.json": {m["id"]: {"enabled": True, "order": i} for i, (m, _f) in enumerate(mods)}}
        self.mods = hodmods.Mods(os.path.join(self.tmp, "builtin"), os.path.join(self.tmp, "data"),
                                 lambda n, d: self.store.get(n, d), lambda n, v: self.store.__setitem__(n, v),
                                 lambda c: GAME, lambda c: DLC, lambda c: [])
        self.cfg = {"exe": self.exe, "content_root": self.tmp}

    def scan(self):
        t0 = time.time()
        self.out, self.stack = self.mods.scan(self.cfg)
        self.seconds = time.time() - t0
        return self

    def refused(self):
        """[(mod id, why)] of the mods that are not compatible."""
        return [(x["id"], x["reason"]) for x in self.out if x["status"] != "compatible"]

    def close(self):
        import shutil
        for o, k, v in self.real:
            setattr(o, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)


# ================================================================ point 1: no slot numbers
def numbers_in_manifest(m):
    """[path] of every number in a manifest that is not one of NUMBERS_OK, every string that is a bare number or a
    game: name ending in one ("game:weapon/12"), and every key that picks a slot (written on its own, not taken from the
    product)."""
    slot_keys = {"index", "tested_index", "max_index", "first", "last", "item_id", "weapon_index", "row", "from",
                 "cell", "cells", "icon_cell", "seat", "pin", "character_id", "def", "package", "built_package",
                 "text_id", "text_ids", "shot_id", "art_id", "sprite_id", "mask", "bits"}
    out = []

    def walk(v, path, key):
        if isinstance(v, dict):
            for k, x in v.items():
                if k in slot_keys:
                    out.append("%s/%s: a key that picks a slot" % (path, k))
                walk(x, "%s/%s" % (path, k), k)
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, "%s/%d" % (path, i), key)
        elif isinstance(v, bool) or v is None:
            pass
        elif isinstance(v, (int, float)):
            if key not in NUMBERS_OK and not re.search(r"/(hud_icon/portrait|menu_boxes/(panel|select))/\d\Z", path):   # (a part of a picture)
                out.append("%s: the number %s" % (path, v))
        elif isinstance(v, str) and (re.fullmatch(r"\s*(0x[0-9a-fA-F]+|\d+)\s*", v) or
                                     re.fullmatch(r"game:[a-z]+/\d+", v)):
            out.append("%s: %r names a slot by its number" % (path, v))
    walk(m, "", "")
    return out


def numbers_in_script(text):
    """[number] in a Lua script outside its comments and strings (the test mods' scripts hold none: they name every
    item)."""
    code = re.sub(r"--[^\n]*", "", text)
    code = re.sub(r'"[^"\n]*"|\'[^\'\n]*\'', '""', code)
    return re.findall(r"\b0[xX][0-9a-fA-F]+\b|\b\d+(?:\.\d+)?\b", code)


def numbers_test(mods):
    print("-- 1. no slot number in a manifest or a script")
    bad = [(m["id"], n) for m, _f in mods for n in numbers_in_manifest(m)]
    check(not bad, "the 100 manifests hold no slot number (%d checked) %s" % (len(mods), bad[:3]))
    scripts = [(m["id"], f["lua"], files[f["lua"]].decode()) for m, files in mods for f in m["scripts"]]
    bad = [(mid, numbers_in_script(text)) for mid, _p, text in scripts if numbers_in_script(text)]
    check(len(scripts) == len(mods) and not bad, "the %d scripts hold none %s" % (len(scripts), bad[:3]))
    m, files = copy.deepcopy(mods[0])
    m["items"][0]["tested_index"] = 341
    check(any("tested_index" in w for w in numbers_in_manifest(m)),
          "planted: a key tested_index in a manifest is found")
    m, files = copy.deepcopy(mods[1])
    m["items"][1]["copy_of"] = "game:subweapon/12"
    check(any("12" in w for w in numbers_in_manifest(m)), "planted: copy_of game:subweapon/12 is found")
    m, files = copy.deepcopy(mods[2])
    m["characters"][0]["start"]["main_hand"] = "341"
    check(any("341" in w for w in numbers_in_manifest(m)), "planted: a start item written 341 is found")
    m, files = copy.deepcopy(mods[3])
    m["items"][0]["name"] = 4
    m["items"][1]["set"]["luck"] = 3
    check(len(numbers_in_manifest(m)) == 2, "planted: a stray number is found where none belongs")
    text = mods[0][1]["files/hero.lua"].decode()
    check(numbers_in_script(text + "hod.claim_skill{item = 340}\n") == ["340"] and
          numbers_in_script(text + 'local x = hod.item(0x623) -- 12 "7"\n') == ["0x623"],
          "planted: 340 and 0x623 in a script are found (comments and strings are not)")


# ================================================================ point 2: acceptance
def accept_test(mods, mk):
    print("-- 2. all 100 accepted, in another order, beside old-form mods")
    feats = FEATURES | base.FORK
    old = [mk.mod(0)] + ts.old_mods()
    names = [m["id"] for m, _f in mods]
    rng = random.Random(SEED)
    cases = [("in their own order", list(mods)), ("in a seeded order, old-form mods between", None)]
    for what, order in cases:
        if order is None:
            order = list(mods)
            rng.shuffle(order)
            for x in old:
                order.insert(rng.randrange(len(order) + 1), x)
        else:
            order = old[:1] + order
        s = OldStart(order, feats)
        try:
            s.scan()
            bad = s.refused()
            made = {m["id"] for m, _f in order}
            check(not bad and made >= set(names) and len(s.out) == len(order),
                  "%s: %d of %d accepted, %d new-form and %d old-form (%.1f s) %s" % (
                      what, len(s.out) - len(bad), len(order), len(names), len(order) - len(names), s.seconds, bad[:2]))
        finally:
            s.close()
    # (only one Tomba-shaped mod fits: the numbers are the same)
    s = OldStart([mk.mod(0), mk.mod(1)] + mods[:2], feats)
    try:
        bad = s.scan().refused()
        check([b[0] for b in bad] == ["ball001"] and "340" in bad[0][1],
              "planted: a second mod with the same author-picked numbers is refused, the first stays (%s)" % bad)
    finally:
        s.close()


# ================================================================ the engine's caps (read from its source)
def source_number(path, pattern):
    """The number the first match of `pattern` holds in a file of tools/hodproxy/behaviour/, or None."""
    try:
        with open(os.path.join(BEHAVIOUR, path), encoding="utf-8") as f:
            m = re.search(pattern, f.read())
    except OSError:
        return None
    return int(m.group(1)) if m else None


# ================================================================ the built package, read back
class Snap:
    """What the shared package holds, read back (every part a test looks at)."""

    def __init__(self, s):
        self.nn = int(s.folder()[-2:])
        self.mod, self.ids, self.items = s.doc("mod.json"), s.doc(mod2check.IDS_FILE), s.doc(sharedpack.ITEMS_FILE)
        self.kinds = {itemslots.index_of_id(e["id"])[0] for e in self.ids["items"]} - {"martial"}
        self.tables = {k: s.file("data/item/%s_dlc%02d.dat" % (itemslots.KINDS[k].set, self.nn)) for k in self.kinds}
        self.banks = {lang: txrc.read(s.file("data/text/textres%02d_%s.txrc" % (self.nn, lang)))[1][0]
                      for lang in itemslots.LANGS}
        self.defs = {c["uuid"]: s.file(c["def"]) for c in self.ids["characters"]}
        self.pages = [s.file(p) for p in self.items["icon_pages"]]
        self.menu = {c["uuid"]: s.file("data/menu/chara/c%s_chara_SEL.dds" % c["uuid"][:8].upper())
                     for c in self.ids["characters"]}
        self.martial = None    # (the base martial table and text, served by a start: set by martial())

    def numbers(self):
        return {e["uuid"]: e["id"] for e in self.ids["items"]}

    def martial_from(self, s):
        k = itemslots.KINDS["martial"]
        table, text = s.served("data/player/%s.dat" % k.set), s.served("data/text/textres_en.txrc")
        self.martial = (bytes(table), txrc.read(text)[1][0][k.groups[0]], txrc.read(text)[1][0][k.groups[1]])
        return self


def tr(v, lang):
    return v if isinstance(v, str) else v.get(lang, v["en"])


def cell_of(png_bytes):
    """The 512-byte cell a one-colour 16x16 picture should be: 256 A1R5G5B5 words (opaque bit, 5 bits a channel)."""
    from PIL import Image
    r, g, b, a = Image.open(io.BytesIO(png_bytes)).convert("RGBA").getpixel((0, 0))
    assert a == 255
    return struct.pack(">H", 0x8000 | (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)) * 256


def verify(sn, mods, order):
    """[(what is wrong, detail)] when something in the package does not belong to the mod that made it, compared with
    every manifest by UUID. order: the mod ids in load order."""
    bad = []
    want = {i["uuid"]: (m, files, i) for m, files in mods for i in m["items"]}
    got = {e["uuid"]: e for e in sn.ids["items"]}
    if set(got) != set(want):
        bad.append(("items", "%d missing, %d extra" % (len(set(want) - set(got)), len(set(got) - set(want)))))
    numbers = [e["id"] for e in sn.ids["items"]]
    if len(set(numbers)) != len(numbers):
        bad.append(("numbers", "a number is held by two items"))
    pic = {e["uuid"]: e for e in sn.items["items"]}
    listed = set(sn.mod["files"])
    for u, (m, files, i) in want.items():
        e = got.get(u)
        if e is None:
            continue
        what = "%s/%s" % (m["id"], i["id"])
        if e["owner"] != m["uuid"]:
            bad.append(("owner", what))
        if e["name"] != tr(i["name"], "en"):
            bad.append(("name", "%s: %r" % (what, e["name"])))
        kind, index = itemslots.index_of_id(e["id"])
        if kind != i["kind"]:
            bad.append(("kind", what))
            continue
        if kind != "martial":
            k = itemslots.KINDS[kind]
            table = sn.tables[kind]
            _v, count, first = struct.unpack_from(">III", table, 4)
            if not first <= index < first + count:
                bad.append(("row", "%s: number %d outside its table" % (what, e["id"])))
                continue
            at = 20 + (index - first) * k.size
            for key, value in i.get("set", {}).items():
                if key == "element":
                    continue
                names = [key] + (["attack_max"] if key == "attack" and "attack_max" not in i["set"] else [])
                for name in names:
                    got_v = struct.unpack_from(">H", table, at + hodmod2.VALUES[kind][name][0] - 4)[0]
                    if got_v != value:
                        bad.append(("row", "%s: %s is %d, not %d" % (what, name, got_v, value)))
            for lang in itemslots.LANGS:
                for off, group, field in zip(k.text, k.groups, ("name", "description")):
                    word = struct.unpack_from(">I", table, at + off - 4)[0]
                    strings = sn.banks[lang][group]
                    text = strings[word] if word < len(strings) else None
                    if text != tr(i[field], lang):
                        bad.append(("text", "%s %s %s: %r" % (what, lang, field, text)))
        p = pic.get(u)
        if p is None or "icon" not in p or "cell" not in p["icon"]:
            bad.append(("icon", "%s: no icon" % what))
        else:
            page = sn.pages[p["icon"]["page"]] if p["icon"]["page"] < len(sn.pages) else None
            if page is None or sharedicons.cell_at(page, p["icon"]["cell"]) != cell_of(files[i["icon"]]):
                bad.append(("icon", "%s: another picture in cell %s" % (what, p["icon"])))
        if i.get("art"):
            chunks = [u.replace("-", "")[x:x + 8] for x in range(0, 32, 8)]
            if kind == "weapon":
                files_in = ["data/opd/weapon/" + f for f in (p or {}).get("weapon_art", {}).get("files", [])]
                ok = files_in and all(f in listed and re.search(r"/p_([0-9a-f]{8})", f).group(1) in chunks
                                      for f in files_in)
            else:
                ok = any("data/opd/skill/oh/p_%s.opd" % t in listed for t in chunks)
            if not ok:
                bad.append(("art", what))
    chars = {c["uuid"]: (m, files, c) for m, files in mods for c in m["characters"]}
    cgot = {c["uuid"]: c for c in sn.ids["characters"]}
    if set(cgot) != set(chars):
        bad.append(("characters", "%d missing, %d extra" % (len(set(chars) - set(cgot)), len(set(cgot) - set(chars)))))
    shared = set(numbers)
    for u, (m, files, c) in chars.items():
        e = cgot.get(u)
        if e is None:
            continue
        what = "%s/%s" % (m["id"], c["id"])
        own = {i["id"]: i["uuid"] for i in m["items"]}
        if e["owner"] != m["uuid"] or e["name"] != c["name"] or \
                e["def"] != "data/player/player_c%s.def" % u[:8].upper():
            bad.append(("character", "%s: its entry %s" % (what, {k: e[k] for k in ("owner", "name", "def")})))
        d = sn.defs[u]
        for at, group, expect in ((8, 6, (c["title"], c["name"])), (12, 7, (c["bio"],)), (16, 8, (c["name"],))):
            word = struct.unpack_from(">I", d, at)[0]
            strings = sn.banks["en"][group]
            text = strings[word & 0xFFFF] if (word & 0xFFFF) < len(strings) else None
            if word >> 26 != sn.nn or (word >> 16 & 0x3FF) != group or text not in expect:
                bad.append(("character", "%s: text word %08X says %r" % (what, word, text)))
        starts = {hodmod2.SLOTS.index(slot): numbers_of(sn, own[local]) for slot, local in c["start"].items()}
        words = {n: struct.unpack_from(">I", d, 0x30 + 4 * n)[0] for n in range(len(hodmod2.SLOTS))}
        if any(words[n] != v for n, v in starts.items()) or \
                any(w in shared for n, w in words.items() if n not in starts):
            bad.append(("character", "%s: start items %s" % (what, [(n, words[n]) for n in sorted(words) if words[n]])))
        eq = {own[x] for x in c["equips"]["items"]} | {own[x] for x in c["start"].values()} | \
            {own[x] for x in c.get("skill_list", [])}
        if set(e["equips"]["items"]) != eq:
            bad.append(("character", "%s: it may hold %d items, not %d" % (what, len(e["equips"]["items"]), len(eq))))
        if not any(f.startswith("data/menu/chara/c%s_" % u[:8].upper()) for f in listed):
            bad.append(("character", "%s: no menu art" % what))
    bad += verify_loot(sn, mods)
    shown = collections.Counter(sn.menu.values())
    if len(shown) != len(sn.menu):
        bad.append(("character", "two characters have the same select portrait"))
    voices = sn.mod["select_voice"]   # (a bank for every character: the scripts take what the engine has room for)
    if set(voices) != set(chars) or any(not all(v[k] for k in ("bank", "cue", "cue_ja")) or v["bank"] not in listed or
                                        v["bank"].replace(".xsb", ".xwb") not in listed for v in voices.values()):
        bad.append(("voices", "%d select banks for %d characters" % (len(voices), len(chars))))
    if [m[1] for m in sn.mod["mods"] if m[1] in {x["id"] for x, _f in mods}] != [i for i in order if i in {
            x["id"] for x, _f in mods}]:
        bad.append(("mods", "mod.json lists the mods in another order"))
    return bad


def verify_loot(sn, mods):
    """[(what, detail)] for the chest and drop lists of openhod_items.json against each mod's "loot": its item in the
    chest of its stage (stage "00-11" is stage00_11) at its chance (1/10,000), once; its drops in one entry each, the
    same entry for the same enemy in every mod, another for another enemy."""
    bad, chests = [], {c["stage"]: c.get("add", []) for c in sn.items.get("chests", [])}
    entries = [e.get("add", []) for e in sn.items.get("drops", [])]
    wanted = {(m["id"], "chest", n): (i["uuid"], "stage" + c["stage"].split("/")[1].replace("-", "_"),
                                      round(c["chance"] * 100))
              for m, _f in mods for n, c in enumerate(m.get("loot", {}).get("chests", []))
              for i in m["items"] if i["id"] == c["item"]}
    for (mid, _k, n), (u, stage, chance) in wanted.items():
        if [a["chance"] for a in chests.get(stage, []) if a["uuid"] == u] != [chance]:
            bad.append(("loot", "%s: chest %d (%s)" % (mid, n, stage)))
    if sum(len(a) for a in chests.values()) != len(wanted):
        bad.append(("loot", "%d chest entries, %d wanted" % (sum(len(a) for a in chests.values()), len(wanted))))
    where, count = collections.defaultdict(set), 0
    for m, _f in mods:
        for n, d in enumerate(m.get("loot", {}).get("drops", [])):
            u = next(i["uuid"] for i in m["items"] if i["id"] == d["item"])
            chance = round(d["chance"] * 100)
            holders = [x for x, e in enumerate(entries) if any(a["uuid"] == u and a["chance"] == chance for a in e)]
            count += 1
            if len(holders) != 1:
                bad.append(("loot", "%s: drop %d is in %d entries" % (m["id"], n, len(holders))))
            where[n] |= set(holders)
    one = {next(iter(h)) for h in where.values() if len(h) == 1}
    if any(len(h) != 1 for h in where.values()) or len(one) != len(where) or sum(len(e) for e in entries) != count:
        bad.append(("loot", "the drops are not one entry for each enemy %s" % {n: sorted(h) for n, h in where.items()}))
    return bad


def numbers_of(sn, uuid):
    return sn.numbers()[uuid]


def verify_martial(sn, mods):
    """[(what, detail)] for the martial arts (they live in the base table, which a start serves): power and text by
    UUID."""
    k, bad = itemslots.KINDS["martial"], []
    table, names, descs = sn.martial
    count = struct.unpack_from(">I", table, 8)[0]
    got = {e["uuid"]: e for e in sn.ids["items"]}
    for m, _f in mods:
        for i in m["items"]:
            if i["kind"] != "martial":
                continue
            index = itemslots.index_of_id(got[i["uuid"]]["id"])[1]
            at = 20 + index * k.size
            if index >= count:
                bad.append(("martial", "%s: outside the table" % m["id"]))
                continue
            power = struct.unpack_from(">H", table, at + hodmod2.VALUES["martial"]["power"][0] - 4)[0]
            word = struct.unpack_from(">I", table, at + k.text[0] - 4)[0]
            dword = struct.unpack_from(">I", table, at + k.text[1] - 4)[0]
            if power != i["set"]["power"]:
                bad.append(("martial", "%s: power %d" % (m["id"], power)))
            if (names[word] if word < len(names) else None) != i["name"] or (
                    descs[dword] if dword < len(descs) else None) != i["description"]:
                bad.append(("martial", "%s: text %r" % (m["id"], names[word] if word < len(names) else None)))
    return bad


def same_save(a, b, mods):
    """[(what, detail)] when a save made with package a does not read the same with package b. A save holds numbers
    and the uuid <-> number table beside them (openhod_ids.json): each number is looked up in a's table for the item,
    then found again by uuid in b's table, and the row, text, icon and picture there must be the same. Characters
    likewise."""
    bad, nb = [], b.numbers()
    by_a = {e["id"]: e["uuid"] for e in a.ids["items"]}
    for e in a.ids["items"]:
        u = by_a[e["id"]]
        if u not in nb:
            bad.append(("save", "%s is gone" % u))
            continue
        kind, ia = itemslots.index_of_id(e["id"])
        kb, ib = itemslots.index_of_id(nb[u])
        if kind != kb:
            bad.append(("save", "%s changed kind" % e["name"]))
        elif kind == "martial":
            k = itemslots.KINDS[kind]
            ra, rb = (x.martial[0][20 + n * k.size:20 + (n + 1) * k.size] for x, n in ((a, ia), (b, ib)))
            txt = [(x.martial[1][struct.unpack_from(">I", r, k.text[0] - 4)[0]]) for x, r in ((a, ra), (b, rb))]
            if ra[:k.text[0] - 4] != rb[:k.text[0] - 4] or txt[0] != txt[1]:
                bad.append(("save", "%s reads another martial art" % e["name"]))
        else:
            if row_of(a, kind, ia) != row_of(b, kind, ib) or text_of(a, kind, ia) != text_of(b, kind, ib):
                bad.append(("save", "%s reads another row or text" % e["name"]))
        pa = {x["uuid"]: x for x in a.items["items"]}[u]["icon"]
        pb = {x["uuid"]: x for x in b.items["items"]}[u]["icon"]
        if sharedicons.cell_at(a.pages[pa["page"]], pa["cell"]) != sharedicons.cell_at(b.pages[pb["page"]], pb["cell"]):
            bad.append(("save", "%s has another icon" % e["name"]))
    rev_b = {e["id"]: e["uuid"] for e in b.ids["items"]}
    cb_all = {x["uuid"]: x for x in b.ids["characters"]}
    for u, d in a.defs.items():
        ca = {x["uuid"]: x for x in a.ids["characters"]}[u]
        if u not in cb_all or a.menu[u] != b.menu.get(u):
            bad.append(("save", "character %s is another one" % ca["name"]))
            continue
        for n in range(len(hodmod2.SLOTS)):
            wa, wb = (struct.unpack_from(">I", x, 0x30 + 4 * n)[0] for x in (d, b.defs[u]))
            if by_a.get(wa) != rev_b.get(wb) or (wa not in by_a and wa != wb):
                bad.append(("save", "character %s starts with another item in slot %d" % (ca["name"], n)))
    return bad


def row_of(sn, kind, index):
    k = itemslots.KINDS[kind]
    first = struct.unpack_from(">I", sn.tables[kind], 12)[0]
    row = bytearray(sn.tables[kind][20 + (index - first) * k.size:20 + (index - first + 1) * k.size])
    for off in k.text:
        struct.pack_into(">I", row, off - 4, 0)
    return bytes(row)


def text_of(sn, kind, index):
    k = itemslots.KINDS[kind]
    first = struct.unpack_from(">I", sn.tables[kind], 12)[0]
    at = 20 + (index - first) * k.size
    return tuple(sn.banks[lang][g][struct.unpack_from(">I", sn.tables[kind], at + off - 4)[0]]
                 for lang in itemslots.LANGS for off, g in zip(k.text, k.groups))


# ---------------------------------------------------------------- plants
def planted(sn, **parts):
    c = copy.copy(sn)
    for k, v in parts.items():
        setattr(c, k, v)
    return c


def item_of(mods, mid, local):
    m = next(x for x, _f in mods if x["id"] == mid)
    return next(i for i in m["items"] if i["id"] == local)


def plant_tests(sn, mods, order):
    print("-- the checks can fail (faults put in memory)")
    want = {i["uuid"]: m for m, _f in mods for i in m["items"]}
    clean = verify(sn, mods, order)
    check(not clean, "the unharmed package reads clean %s" % clean[:2])
    wa, wb = (item_of(mods, "rusty-0%d" % n, "whip")["uuid"] for n in (1, 2))
    ba, bb = (item_of(mods, "nathan-0%d" % n, "card-03")["uuid"] for n in (1, 2))

    def red(label, expect, sn2):
        found = {w for w, _d in verify(sn2, mods, order)}
        check(expect in found, "planted: %s -> the check for %s goes red (%s)" % (label, expect, sorted(found)))

    ids = copy.deepcopy(sn.ids)
    e1, e2 = (next(e for e in ids["items"] if e["uuid"] == u) for u in (wa, wb))
    e1["id"], e2["id"] = e2["id"], e1["id"]
    red("two items' numbers swapped (two whips)", "row", planted(sn, ids=ids))
    ids = copy.deepcopy(sn.ids)
    e1, e2 = (next(e for e in ids["items"] if e["uuid"] == u) for u in (ba, bb))
    e1["id"], e2["id"] = e2["id"], e1["id"]
    red("two items' numbers swapped (two cards of different mods)", "row", planted(sn, ids=ids))
    k = itemslots.KINDS["weapon"]
    t, first = bytearray(sn.tables["weapon"]), struct.unpack_from(">I", sn.tables["weapon"], 12)[0]
    ia, ib = (itemslots.index_of_id(sn.numbers()[u])[1] for u in (wa, wb))
    pa, pb = (20 + (n - first) * k.size + k.text[0] - 4 for n in (ia, ib))
    t[pa:pa + 8] = sn.tables["weapon"][pb:pb + 8]
    red("one mod's text under another's (rusty-02's name and description on rusty-01's whip)", "text",
        planted(sn, tables=dict(sn.tables, weapon=bytes(t))))
    pics = copy.deepcopy(sn.items)
    p1, p2 = (next(p for p in pics["items"] if p["uuid"] == u) for u in (wa, wb))
    p1["icon"], p2["icon"] = p2["icon"], p1["icon"]
    red("an icon in the wrong cell (two whips' cells swapped)", "icon", planted(sn, items=pics))
    pics = copy.deepcopy(sn.items)
    next(p for p in pics["items"] if p["uuid"] == ba)["icon"]["cell"] += 1
    red("an icon one cell off", "icon", planted(sn, items=pics))
    ids = copy.deepcopy(sn.ids)
    c1, c2 = ids["characters"][:2]
    d = dict(sn.defs)
    d[c1["uuid"]], d[c2["uuid"]] = d[c2["uuid"]], d[c1["uuid"]]
    red("two characters' def files swapped", "character", planted(sn, defs=d))
    ids = copy.deepcopy(sn.ids)
    a1, a2 = (next(e for e in ids["items"] if e["uuid"] == u) for u in (wa, wb))
    a1["owner"], a2["owner"] = a2["owner"], a1["owner"]
    red("two items' owners swapped", "owner", planted(sn, ids=ids))
    pics = copy.deepcopy(sn.items)
    p1, p2 = (next(p for p in pics["items"] if p["uuid"] == u) for u in (wa, wb))
    p1["weapon_art"], p2["weapon_art"] = p2["weapon_art"], p1["weapon_art"]
    red("two whips' art files swapped", "art", planted(sn, items=pics))
    pics = copy.deepcopy(sn.items)
    c1, c2 = pics["chests"][:2]
    c1["add"][0], c2["add"][0] = c2["add"][0], c1["add"][0]
    red("two stages' chests swapped between two mods' cards", "loot", planted(sn, items=pics))
    pics = copy.deepcopy(sn.items)
    a, b = pics["drops"][:2]
    a["add"][0], b["add"][0] = b["add"][0], a["add"][0]
    red("one card in another enemy's drops", "loot", planted(sn, items=pics))
    sel = copy.deepcopy(sn.mod)
    first_voice = next(iter(sel["select_voice"]))
    del sel["select_voice"][first_voice]
    red("a select voice missing", "voices", planted(sn, mod=sel))
    return clean


def plant_martial(sn, mods):
    t = bytearray(sn.martial[0])
    k = itemslots.KINDS["martial"]
    m = item_of(mods, "nathan-03", "tackle")
    n = itemslots.index_of_id(sn.numbers()[m["uuid"]])[1]
    struct.pack_into(">H", t, 20 + n * k.size + hodmod2.VALUES["martial"]["power"][0] - 4, 999)
    bad = verify_martial(planted(sn, martial=(bytes(t),) + sn.martial[1:]), mods)
    check(len(bad) == 1 and "nathan-03" in bad[0][1],
          "planted: a martial art's power changed -> the martial check goes red %s" % bad)


def plant_save(a, b, mods):
    nb = b.numbers()
    ids = copy.deepcopy(b.ids)
    ua, ub = (item_of(mods, "rusty-0%d" % n, "bomb")["uuid"] for n in (1, 2))
    e1, e2 = (next(e for e in ids["items"] if e["uuid"] == u) for u in (ua, ub))
    e1["id"], e2["id"] = e2["id"], e1["id"]
    bad = same_save(a, planted(b, ids=ids), mods)
    check(bad and all(w == "save" for w, _d in bad) and any("Bomb" in d for _w, d in bad),
          "planted: order B's numbers swapped for two sub-weapons -> a save from order A reads wrong (%d) %s" % (
              len(bad), bad[:1]))
    nums = copy.deepcopy(b.ids)
    del nums["items"][0]
    check(any("is gone" in d for _w, d in same_save(a, planted(b, ids=nums), mods)),
          "planted: an item missing from B is found")
    return nb


# ================================================================ the package, the start, the other order
def scripted_rows(s, mods_on):
    """{mod id: rows its behaviour.txt lists} for the mods that have a script in this start."""
    out = {}
    for mid in mods_on:
        text = s.script(mid, "behaviour.txt")
        out[mid] = sum(1 for x in text.splitlines() if x.startswith("row "))
    return out


def voices_in_scripts(s, sn, mods, order, room):
    """[what] when the characters that get a select voice in the scripts are not the first `room` scripted ones in load
    order, or a voice is not the package's bank for that character."""
    import json
    on = {m["id"]: m for m, _f in mods}
    scripted = [i for i in order if i in on and on[i].get("scripts")]
    chars = {i: json.loads(s.script(i, "characters.json"))["hero"] for i in scripted}
    have = [i for i in scripted if chars[i].get("select_voice")]
    bad = [] if have == scripted[:room] else ["%d have a select voice, not the first %d" % (len(have), room)]
    for i in have:
        v, want = chars[i]["select_voice"], sn.mod["select_voice"][on[i]["characters"][0]["uuid"]]
        assets = json.loads(s.script(i, "assets.json"))["sounds"].get(v.get("bank")) or {}
        if assets.get("xsb") != want["bank"] or (v.get("cue"), v.get("cue_ja")) != (want["cue"], want["cue_ja"]):
            bad.append("%s: its voice is not its own bank" % i)
    return bad


def script_data_agree(s, sn, mods_on, mods):
    """[mod id] whose scripts' item list (items.json) and rows (behaviour.txt) do not match the package's numbers."""
    import json
    nums, bad = sn.numbers(), []
    for m, _f in mods:
        if m["id"] not in mods_on:
            continue
        data = json.loads(s.script(m["id"], "items.json"))
        rows = {tuple(map(int, x.split()[1:3])) for x in s.script(m["id"], "behaviour.txt").splitlines()
                if x.startswith("row ")}
        ok = set(data) == {i["id"] for i in m["items"]}
        for local, e in data.items():
            u = testmods2.uid(m["id"], "item", local)
            ok = ok and e["uuid"] == u and e["id"] == nums[u] and \
                (e["kind"], e["index"]) == itemslots.index_of_id(e["id"])
            if e.get("cast"):
                ok = ok and (e["cast"], e["index"]) in rows
        if not ok:
            bad.append(m["id"])
    return bad


def package_test(tmp, read, mods, mk):
    banks = source_number("bh_sound.h", r"kMaxBanks\s*=\s*(\d+)")   # (read from tools/hodproxy/behaviour)
    # (no kMaxBanks since T-recomp-fork-nolimit-script-tables d: the engine's bank table grows; 16 is an older build's,
    #  one without behaviourmod.GROWN_FEATURE, as the stamp of this test is)
    check(banks in (None, 16) and mod2check.SELECT_VOICES == 15,
          "select voices: %s sound banks in the engine, %d places in the tools (red when raised)" % (banks, mod2check.SELECT_VOICES))
    ts.FEATURES = sorted(set(ts.FEATURES) | {mod2check.LOOT, charmodules.ART_NAMES,   # (mod-loot: the loot lists get built)
                                             behaviourmod.MODS_FEATURE})
    s = ts.Start(tmp, read)
    ld = s.loader
    oldmods = ts.old_mods()
    ld.put(*oldmods)
    ld.put(*[testmods2.with_art(x, read) for x in mods])
    names = [m["id"] for m, _f in mods]
    t = time.time()
    listed, _st = ld.scan()
    scan = time.time() - t
    check(all(m["status"] == "compatible" for m in listed.values()) and len(listed) == len(names) + len(oldmods),
          "scan: all %d new-form and %d old-form accepted (%.1f s)" % (len(names), len(oldmods), scan))
    room = mod2check.SELECT_VOICES - OLD_BANKS

    print("-- 3. the first install of all 100, read back by UUID")
    bad = s.sync()
    check(not bad and s.folder(), "installed in %.1f s %s" % (s.took, bad[:2]))
    if bad or not s.folder():
        return
    install = s.took
    A = Snap(s)
    check(len(A.ids["items"]) == 1400 and len(A.ids["characters"]) == 100, "%d items, %d characters" % (
        len(A.ids["items"]), len(A.ids["characters"])))
    order = sorted(ld.store["hodmods.json"], key=lambda i: ld.store["hodmods.json"][i]["order"])
    t = time.time()
    wrong = verify(A, mods, [i for i in order if i in names])
    check(not wrong, "every item, character, icon and text belongs to its mod (%d things, %.1f s) %s" % (
        len(A.ids["items"]) + len(A.ids["characters"]), time.time() - t, wrong[:3]))
    plant_tests(A, mods, [i for i in order if i in names])

    print("-- the start with all 100 scripted")
    t = time.time()
    st = s.start()
    start1 = time.time() - t
    check([m["id"] for m in st["act"]] == order, "the start takes all %d mods" % len(order))
    A.martial_from(s)
    wrong = verify_martial(A, mods)
    check(not wrong, "the %d martial arts' power and text, from the start's served table %s" % (
        len(names) // 2, wrong[:2]))
    plant_martial(A, mods)
    behaviour = behaviourmod.listed(s.ml.HODMODS.feature_root(), st["env"]["HOD_BEHAVIOUR"])
    run = [i for i in behaviour if i in names]   # (the mods whose scripts this start runs)
    bad = voices_in_scripts(s, A, mods, run, room)
    check(not bad, "the first %d scripted characters have their select voice in the scripts, the other %d none %s" % (
        room, len(run) - room, bad[:2]))
    check(bool(voices_in_scripts(s, A, mods, run, room - 1)),
          "planted: a cap one place lower than it is -> the voices check goes red")
    rows_of = scripted_rows(s, run)
    bad = script_data_agree(s, A, set(run), mods)
    check(not bad, "the scripts' items.json and rows say the numbers of the package %s" % bad[:3])
    scripted = [i for i in order if i in names or i == "horn"]
    check(behaviour == scripted and len(run) == len(names) and not [n for n in st["save_notes"] if "script mods are on" in n],
          "the engine is handed all %d script mods in load order (%d rows, start %.1f s)" % (
              len(behaviour), sum(rows_of.values()), start1))

    print("-- 4. another order: a save made with the first reads the same")
    rng = random.Random(SEED)
    keys = list(ld.store["hodmods.json"])
    rng.shuffle(keys)
    for n, mid in enumerate(keys):
        ld.store["hodmods.json"][mid]["order"] = n
    other = list(keys)
    bad = s.sync()
    check(not bad, "synced in the seeded order in %.1f s %s" % (s.took, bad[:2]))
    B = Snap(s)
    wrong = verify(B, mods, [i for i in other if i in names])
    check(not wrong, "the package of the other order, read back by UUID %s" % wrong[:3])
    run = behaviourmod.listed(s.ml.HODMODS.feature_root(), s.start()["env"]["HOD_BEHAVIOUR"])
    B.martial_from(s)
    check(not verify_martial(B, mods) and not voices_in_scripts(s, B, mods, [i for i in run if i in names], room),
          "its martial arts and select voices too")
    na, nb = A.numbers(), B.numbers()
    moved = sum(1 for u in na if na[u] != nb[u])
    check(moved > len(na) // 4, "the numbers did move (%d of %d items have another number)" % (moved, len(na)))
    wrong = same_save(A, B, mods)
    check(not wrong, "every number of a save made with order A, looked up in A's table and found again by UUID in B's, "
          "reads the same row, text, icon and martial art; every character's start items the same %s" % wrong[:3])
    wrong = same_save(B, A, mods)
    check(not wrong, "and the other way round")
    plant_save(A, B, mods)
    print("   (installed %.0f s, other order %.0f s)" % (install, s.took))


def main():
    t0 = time.time()
    if not os.path.isdir(os.path.join(GAME, "data", "player")) or not os.path.isdir(DLC) or not os.path.exists(pk.EXE):
        print("skip (the game's files are not in this checkout)")
        return 0
    mk = Maker()
    if mk.read(mk.t["def"]["path"]) is None:
        print("skip (Simon's DLC is not in this checkout)")
        return 0
    from charhost import charbuild
    read = charbuild.game_reader(pk.EXE)
    base.fake_images()
    ready, dev = mod2check.TOOLS_READY, os.environ.get(mod2check.DEV)
    mod2check.TOOLS_READY, os.environ[mod2check.DEV] = True, "1"
    mods = testmods2.hundred()
    try:
        numbers_test(mods)
        accept_test(mods, mk)
        with tempfile.TemporaryDirectory(prefix="mods100_pk_") as tmp:
            package_test(tmp, read, mods, mk)
    finally:
        mod2check.TOOLS_READY = ready
        os.environ.pop(mod2check.DEV) if dev is None else os.environ.__setitem__(mod2check.DEV, dev)
    print("\nNOT COVERED for 100 mods: the engine half: the game never runs these mods here, and only %d select\n"
          "voices exist. Also how the game draws\n"
          "from the loot lists, and saves in the game (test_mods2_saves.py and a fork test do that)."
          % mod2check.SELECT_VOICES)
    print("%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed", "(%.0f s)" % (time.time() - t0))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
