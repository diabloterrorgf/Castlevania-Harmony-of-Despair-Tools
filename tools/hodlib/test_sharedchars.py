"""hodlib/sharedchars.py: format 2 characters made into the shared package's files (work package T3).

Always: refusals and the openhod_ids.json entry. With the player's own game files (the development game, read only; skipped
without them): all 12 hosts, Simon's files against those of the format 1 route (frozen), own body, voice and menu art folders.

  py -3 -I tools/hodlib/test_sharedchars.py
"""
import dataclasses
import hashlib
import io
import os
import struct
import sys
import uuid
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from charhost import charbuild  # noqa: E402
from hodlib import behaviourmod, dds as hdds, gamenames, hodmod2, hostparts, identity, nathan_menu_art, testmods2, xact  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import sharedchars as sc  # noqa: E402

EXE = gamefiles.EXE
FAILS = []
COUNT = [0]


def check(cond, what):
    COUNT[0] += 1
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, error=sc.SharedCharError):
    try:
        fn()
    except error as e:
        check(part in str(e), "%s: %s" % (what, str(e)[:150]))
        return
    check(False, what + " (not refused)")


def uid(*p):
    return str(uuid.uuid5(identity.NS_HOD, "test_sharedchars/" + "/".join(p)))


MOD = uid("mod")
GAME_NAMES = {"axearmor": "axe-armor"}   # (its template has another name)
ITEMS = [("blade", "weapon"), ("second", "weapon"), ("card", "soul")] + [("sub-%d" % i, "subweapon") for i in range(6)]
# (item ids as the Mod Loader would number them; the card's is an extension id)
NUMBERS = {uid("blade"): ("weapon", 300, 0x33 + 300), uid("second"): ("weapon", 301, 0x33 + 301),
           uid("card"): ("soul", 205, 0x10000 + (6 << 20) + 5)}
NUMBERS.update({uid("sub-%d" % i): ("subweapon", 40 + i, 0x60F + 40 + i) for i in range(6)})


HUD = "files/hud.png"


def char(host, files=None, key="hero", **more):
    """The hodmod2.Character of a one-character mod."""
    names = dict(files or {})
    if not {"menu_art", "hud_icon"} & set(more):   # (every character has one: built() brings the picture)
        more["hud_icon"], names[HUD] = HUD, b""
    m = {"format": "hodmod", "format_version": 2, "uuid": MOD, "id": "test-mod", "version": 1, "title": "Test",
         "items": [{"id": i, "uuid": uid(i), "kind": k, "blank": True, "name": i} for i, k in ITEMS],
         "characters": [dict({"id": key, "uuid": uid("char", key), "name": "TC Alpha", "host": GAME_NAMES.get(host, host)}, **more)]}
    return hodmod2.parse(m, names).characters[0]


def built(c, files, read, *more, **kw):
    """sharedchars.parts with the picture of char()'s hud_icon among the mod's files."""
    return sc.parts(c, dict(files, **{HUD: testmods2.png((9, 99, 9))}) if c.hud_icon == HUD else files, read, *more, **kw)


def u(b, at, fmt=">I"):
    return struct.unpack_from(fmt, b, at)[0]


def tone(seconds=0.2, hz=440):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(32000)
        w.writeframes(b"".join(struct.pack("<h", 8000 if int(i * hz * 2 / 32000) % 2 else -8000)
                               for i in range(int(32000 * seconds))))
    return out.getvalue()


# ------------------------------------------------------------------ without the game
def rules():
    print("-- rules")
    limits = {h: sc.skill_limit(char(h)) for h in charbuild.CHARACTERS}
    check(limits == {"axearmor": 0, "fuma": 3, "yoko": 3, "maria": 4, "shanoa": 4, "simon": 5, "alucard": 5, "julius": 6,
                     "richter": 6, "jonathan": 12, "charlotte": 22, "soma": 50}, "skill list limits per host: %s" % limits)
    subs = ["sub-%d" % i for i in range(6)]
    refused(lambda: sc.check(char("simon", skill_list=subs)), "has 6 skills, and a character made on Simon has room for 5",
            "a list past Simon's 5")
    refused(lambda: sc.check(char("axearmor", skill_list=subs[:1])), "room for none", "Axe Armor takes no list")
    sc.check(char("julius", skill_list=subs))
    check(True, "Julius takes 6")
    # the order the def holds the stats in, against the status page's own order as LUCK.md section 2 has it from the game
    f = {h: behaviourmod.host_template(h)["def"]["fields"] for h in ("charlotte", "jonathan")}
    got = {h: {k: d[sc.STAT_FIELDS[k]]["stock"] for k in ("str", "int", "con", "mnd", "lck")} for h, d in f.items()}
    check(got["charlotte"] == {"str": 4, "int": 7, "con": 3, "mnd": 6, "lck": 5} and
          got["jonathan"] == {"str": 5, "int": 3, "con": 7, "mnd": 4, "lck": 6}, "stat bytes: STR INT CON MND LCK")


def entries():
    print("-- openhod_ids.json entry")
    simon = identity.official("character", 10)
    c = char("simon", start={"main_hand": "blade"}, skill_list=["sub-0"])
    e = sc.entry(c, MOD, NUMBERS)
    tag = uid("char", "hero")[:8].upper()
    check(e == {"def": "data/player/player_c%s.def" % tag, "uuid": c.uuid, "name": "TC Alpha", "hidden": False, "owner": MOD,
                "equips": {"like": simon, "items": sorted([uid("blade"), uid("sub-0")]), "kinds": []},
                "weapon_sprites": {"like": simon}, "module": {"template": "simon"}, "tag": tag},
          "no equips: like the host, with its start items and skills")
    check(sc.entry(c, MOD, NUMBERS, title="Hero Mod") == dict(e, mod_title="Hero Mod"), "its mod's title, for players without the mod")
    c = char("alucard", equips={"items": ["card"], "kinds": ["armor"]}, start={"skill": "game:subweapon/knife"}, hidden=True)
    e = sc.entry(c, MOD, NUMBERS)
    knife = gamenames.find("subweapon", "knife").uuid
    check(e["equips"] == {"items": sorted([uid("card"), knife]), "kinds": ["armor"]} and e["hidden"] and
          e["weapon_sprites"] == {"like": identity.official("character", 2)}, "equips without like stays without it; Alucard")
    for h, has in (("shanoa", True), ("fuma", True), ("simon", False), ("julius", False)):
        e = sc.entry(char(h, start={"main_hand": "second"}), MOD, NUMBERS)
        check(e.get("host_values") == ({"weapon_index": 301} if has else None), "%s: host_values %s" % (h, e.get("host_values")))
        e = sc.entry(char(h, start={"main_hand": "second"}), MOD, NUMBERS, {uid("second")})
        check(e.get("host_values") == ({"weapon_index": 301} if h == "fuma" else None),
              "%s with a glyph weapon: host_values %s (Shanoa's states would take it for her rapier)" % (h, e.get("host_values")))
    e = sc.entry(char("shanoa"), MOD, NUMBERS)
    check("host_values" not in e, "Shanoa with her own weapon: no host_values")
    other = char("shanoa", start={"main_hand": {"uuid": uid("elsewhere"), "name": "Their Sword"}})
    refused(lambda: sc.entry(other, MOD, NUMBERS), "start.main_hand: Their Sword is from a mod that isn't on", "an item of a mod that is off")


# ------------------------------------------------------------------ with the game
# The files the format 1 writer gave for the same Simon character (as work/fork_two_chars' TC Alpha) with testmods2.png((200,
# 60, 40), 64) as its picture, by the first 16 digits of their sha256, made on 2026-12-16 before that writer went.
OLD_ROUTE = {
    "data/menu/chara/ba200895c53c5bcba0af2cf9c812c2b9/chara_SEL.dds": "30f9050713991fdf",
    "data/menu/chara/ba200895c53c5bcba0af2cf9c812c2b9/g_face.dds": "fed8f6ea648f493c",
    "data/menu/chara/ba200895c53c5bcba0af2cf9c812c2b9/ui_chara.dds": "67d3260ba47ec428",
    "data/menu/chara/ba200895c53c5bcba0af2cf9c812c2b9/ui_face.dds": "be6fd39f08eabf12",
    "data/opd/player/c/BA200895000.col": "c78606c9353d31cc",
    "data/opd/player/c/BA200895001.csr": "59d5924ac4075ac7",
    "data/opd/player/c/BA200895002.csr": "81dddfd704130b61",
    "data/opd/player/c/p_cBA200895.opd": "e53b248c1dfa1cef",
    "data/player/player_cBA200895.def": "b9f89f8efb2ecd78",
    "data/sound/VXJ_CBA200895.xsb": "31d53a8722e7e45b",
    "data/sound/VXJ_CBA200895.xwb": "7192445c14dbf025",
    "data/sound/VX_CBA200895.xsb": "1d17c4ae208115c7",
    "data/sound/VX_CBA200895.xwb": "0610b139c27f2384",
}


def simon_equal(read):
    print("-- Simon, against the format 1 route")
    png = testmods2.png((200, 60, 40), 64)
    files = {"files/art/menu/face.png": png}
    c = char("simon", files, stats={"hp": 510, "mp": 210, "int": 9}, start={"main_hand": "blade"}, menu_art="files/art/menu/",
             hud_icon={"portrait": list(nathan_menu_art.CROPS["face"])},
             menu_boxes={k: list(nathan_menu_art.CROPS[k]) for k in hodmod2.MENU_BOXES})   # (the boxes the format 1 route always used)
    p = built(c, files, read)
    mine = dict(p.files)
    rel, d = sc.def_file(c, read, 41, 0, NUMBERS)
    mine[rel] = d
    check(set(mine) == set(OLD_ROUTE), "the same %d files: %s" % (len(OLD_ROUTE), sorted(set(mine) ^ set(OLD_ROUTE))))
    for k, want in OLD_ROUTE.items():
        check(hashlib.sha256(mine.get(k, b"")).hexdigest().startswith(want), "byte-equal: %s" % k)
    _rel, d7 = sc.def_file(c, read, 63, 7, NUMBERS)
    check([u(d7, o) for o in (8, 12, 16)] == [0xFC060007, 0xFC070007, 0xFC080007] and d7[:8] == d[:8] and d7[20:] == d[20:],
          "another package and text index change the three text ids only")
    check(p.inputs and all(v and len(v) == 64 for v in p.inputs.values()) and "dlc:15/data/opd/player/simon/p_simon.opd" in
          p.inputs, "the %d game files read are listed with their sha256" % len(p.inputs))
    check(built(c, files, read).files == p.files, "made twice: the same bytes")


def hosts(read):
    print("-- all hosts")
    seen = set()
    for h in charbuild.CHARACTERS:
        mute = h in ("fuma", "axearmor")
        n = min(3, sc.skill_limit(char(h)))
        c = char(h, key="hero-" + h, stats={"hp": 400, "mp": 90, "str": 11, "int": 12, "con": 13, "mnd": 14, "lck": 15},
                 start={"main_hand": "blade", "special": "card", "skill": "game:subweapon/knife"},
                 skill_list=["sub-%d" % i for i in range(n)], equips={"rows": ["special", "enchanted"]})
        p = built(c, {}, read)
        rel, d = sc.def_file(c, read, 41, 3, NUMBERS)
        tag = c.uuid[:8].upper()
        seen |= set(p.files) | {rel}
        hud = "data/menu/chara/%s/g_face.dds" % c.uuid.replace("-", "")
        check(all(os.path.basename(k).startswith((tag, "p_c" + tag, "VX_C" + tag, "VXJ_C" + tag)) or k == hud for k in p.files) and
              rel == "data/player/player_c%s.def" % tag, "%s: %d files, all named by tag (its HUD head by uuid)" % (h, len(p.files)))
        body = p.files["data/opd/player/c/p_c%s.opd" % tag]
        pages, cols = hostparts.opd_names(body)
        have = {k.rpartition("/")[2] for k in p.files}
        check(all((x if x.lower().endswith(".csr") else x + ".csr") in have for x in pages) and cols[0] in have,
              "%s: the body's %d pages and palette are there by the names it has" % (h, len(pages)))
        banks = [k for k in p.files if k.startswith("data/sound/")]
        check(len(banks) == (0 if mute else 4), "%s: %d voice files" % (h, len(banks)))
        stock = behaviourmod.host_template(h)["def"]["fields"]
        check((u(d, 4), u(d, 0x20, ">H"), u(d, 0x22, ">H"), list(d[0x26:0x2B])) == (32, 400, 90, [11, 12, 13, 14, 15]) and
              d[0x6C:0x7C].rstrip(b"\0") == b"H" + h.encode() and d[0x7C:0x8C].rstrip(b"\0") == b"c/p_c" + tag.encode(),
              "%s: id, HP, MP, stats, module and body names" % h)
        check(u(d, 0x30) == NUMBERS[uid("blade")][2] and u(d, 0x60) == NUMBERS[uid("card")][2] and
              u(d, 0x50) == gamenames.find("subweapon", "knife").number and
              u(d, 0x2C, ">H") == int(str(stock["permission_bits"]["stock"]), 0) | 0x3000, "%s: start items and shown rows" % h)
        if n:
            check((d[0x8C], d[0x8D]) == (2, n) and [u(d, 0x90 + 4 * i) for i in range(n)] == [0x60F + 40 + i for i in range(n)],
                  "%s: skill list of %d, growing by mastery" % (h, n))
        texts = [u(d, o) for o in (8, 12, 16)]
        check(texts == ([0xFFFFFFFF] * 3 if h == "axearmor" else [0xA4060003, 0xA4070003, 0xA4080003]), "%s: text ids" % h)
    check(len({x.lower() for x in seen}) == len(seen), "12 characters, %d files, no name twice" % len(seen))
    c = char("soma", skill_list=["sub-0", "card"])
    d = sc.def_file(c, read, 41, 1, NUMBERS)[1]
    check((d[0x8C], d[0x8D]) == (1, 2), "a soul in the list: growth by copies owned (mode 1)")
    kinds(read)
    c = char("soma", skill_list=["sub-0"], start={"main_hand": {"uuid": uid("x"), "name": "X"}})
    refused(lambda: sc.def_file(c, read, 41, 1, NUMBERS), "isn't on", "a start item of a mod that is off")


def kinds(read):
    print("-- another mod's items")
    far = {uid("far", "sword"): ("weapon", 600, 0x10000 + (3 << 20) + 100), uid("far", "axe"): ("subweapon", 72, 0x60F + 72),
           uid("far", "bomb"): ("subweapon", 130, 0x10000 + (5 << 20) + 30), uid("far", "soul"): ("soul", 150, 0x673 + 150)}
    nums = dict(NUMBERS, **far)

    def ref(n):
        return {"uuid": uid("far", n), "name": "Far " + n}

    def made(slots=None, **more):
        return sc.def_file(char("simon", **more), read, 41, 1, nums, slots)[1]
    refused(lambda: made(start={"skill": ref("sword")}), "start.skill: Far sword is a weapon, and this slot takes subweapon",
            "a weapon in the skill slot")
    refused(lambda: made(start={"main_hand": ref("axe")}), "start.main_hand: Far axe is a subweapon", "a subweapon in the hand")
    refused(lambda: made(start={"special": ref("axe")}), "start.special: Far axe is a subweapon", "a subweapon as the special")
    refused(lambda: made({uid("far", "soul"): "enchant"}, start={"special": ref("soul")}), 'its "slot" is enchant',
            "a soul that declares another slot")
    d = made({uid("far", "axe"): "special"}, start={"special": ref("axe"), "main_hand": ref("sword"), "skill": ref("bomb")})
    check([u(d, o) for o in (0x60, 0x30, 0x50)] == [far[uid("far", n)][2] for n in ("axe", "sword", "bomb")],
          "what fits goes in, and an item's own slot decides")
    refused(lambda: made(skill_list=["sub-0", ref("sword")]), "skill_list[1]: Far sword is a weapon, and a skill list takes",
            "another mod's weapon in the skill list")
    refused(lambda: made(skill_list=["blade"]), "skill_list[0]: blade is a weapon", "the mod's own weapon in the skill list",
            hodmod2.Mod2Error)   # (its kind is known when the mod is read: refused there)
    d = made(skill_list=[ref("axe"), ref("bomb"), "sub-5"])
    check((d[0x8C], d[0x8D]) == (2, 3) and [u(d, 0x90 + 4 * i) for i in range(3)] == [0x60F + 72, 0x10000 + (5 << 20) + 30,
          0x60F + 45], "subweapons 72 and 130 (an extension id) grow by mastery like the rest")


def own_art(read):
    print("-- own folders")
    under = charbuild._under(read)
    stock = hostparts.body_files("yoko", under)
    files = {"files/hero/" + k: v for k, v in stock.items()}
    files["files/hero/readme.txt"] = b"x"
    c = char("simon", files, body="files/hero/")
    p = built(c, files, read)
    ref = built(char("yoko"), {}, read).files
    check({k: v for k, v in p.files.items() if "/opd/" in k} == {k: v for k, v in ref.items() if "/opd/" in k} and
          any("readme.txt" in n for n in p.notes), "Yoko's body as the mod's own folder: as hers; a stray file is left out, with a note")
    one = next(k for k in files if k.lower().endswith(".csr"))
    less = {k: v for k, v in files.items() if k != one}
    refused(lambda: built(c, less, read), "isn't in the folder", "a page missing")
    refused(lambda: built(c, {"files/hero/a.csr": b""}, read), "needs one .opd", "no .opd")
    refused(lambda: built(char("simon", {"files/hero/a.opd": b""}, body="files/hero/"), {"files/hero/a.opd": b"junk"}, read),
            "can't be read", "a broken .opd")

    got = built(c, files, read).files
    import dataclasses
    by_art = dataclasses.replace(c, body=hodmod2.Asset("art", art="body"))
    check(built(by_art, {}, read, {"body": {"package/" + k: v for k, v in stock.items()}}).files == got, "the same from an art recipe")
    refused(lambda: built(by_art, {}, read), "has made nothing", "an art recipe without output")

    # the head in the HUD is what the mod says (B-fork-mod-hud-face-crop): a part of the portrait, or a picture of its own
    own = testmods2.png((10, 200, 30), 40)
    face = {"files/menu/me.png": charbuild.portrait("Vlad"), "files/menu/hud.png": own, "files/head.png": own}
    head, green = [200, 190, 185], [10, 200, 30]

    def pictures(have=face, **more):
        more = dict({"menu_art": "files/menu/"}, **more)
        return {n.rpartition("/")[2]: b
                for n, b in sc.parts(char("simon", have, **more), have, read).files.items() if n.startswith("data/menu/")}

    def middle(b):
        a = hdds.decode(b)
        return a[a.shape[0] // 2, a.shape[1] // 2, :3].astype(int).tolist()
    one = {n: b for n, b in face.items() if n != "files/menu/hud.png"}
    box = {"portrait": list(charbuild.PORTRAIT_HEAD)}
    got = pictures(one, hud_icon=box)
    check(middle(got["g_face.dds"]) == head and middle(got["ui_face.dds"]) == head,
          "hud_icon: the marked head is the HUD's, and the face panel is cut around it: %s" % middle(got["g_face.dds"]))
    navy = pictures(one, hud_icon={"portrait": [0.0, 0.0, 0.25, 0.1]})
    check(max(middle(navy["g_face.dds"])) < 120, "hud_icon: the box is used as it is, where no head is too: nothing is searched")
    check(pictures(one, hud_icon=box, menu_boxes={"panel": [0, 0, 0.2, 0.1]})["g_face.dds"] == got["g_face.dds"], "menu_boxes doesn't change the HUD")
    a, b = pictures(one, hud_icon="files/head.png"), pictures(face, hud_icon="files/menu/hud.png")
    check(len(a) == 4 and middle(a["g_face.dds"]) == green and a == b, "hud_icon: a picture of its own, also beside the portrait: %s" % middle(a["g_face.dds"]))
    alone = {
        n: b for n, b in sc.parts(char("simon", one, hud_icon="files/head.png"), one, read).files.items() if n.startswith("data/menu/")}
    check([n.rpartition("/")[2] for n in alone] == ["g_face.dds"] and middle(*alone.values()) == green, "without menu_art: only the HUD's head: %s" % list(alone))
    less = lambda rel: None if rel.replace("\\", "/").lower().startswith("dlc:15") else read(rel)  # noqa: E731
    soma = sc.parts(char("soma", one, hud_icon="files/head.png"), one, less).files
    check(any(n.endswith("g_face.dds") for n in soma), "a head alone needs no DLC")
    refused(lambda: pictures(face, hud_icon=box), "needs one .png", "two portraits")
    for bad, why in ((b"GIF89a", "not a .png"), (own[:16] + b"\0" * 8 + own[24:], "empty picture")):
        refused(lambda: pictures(dict(one, **{"files/head.png": bad}), hud_icon="files/head.png"), why, "hud_icon: " + why)
        refused(lambda: pictures(dict(one, **{"files/menu/me.png": bad}), hud_icon=box), why, "menu_art: " + why)
    by_recipe = dataclasses.replace(char("simon", one, menu_art="files/menu/", hud_icon=box), menu_art=hodmod2.Asset("art", art="menu"), hud_icon=None)
    refused(lambda: sc.parts(by_recipe, one, read, {"menu": {"x.png": one["files/menu/me.png"]}}), "hud_icon is missing",
            "a portrait from a recipe needs it too")

    dds = {"files/menu/%s.dds" % n: b"DDS " + n.encode() for n in ("CHARA_sel", "ui_chara", "ui_face", "g_face")}
    c = char("simon", dds, menu_art="files/menu/")
    p = built(c, dds, read)
    folder = "data/menu/chara/%s/" % c.uuid.replace("-", "")
    check({k[len(folder):]: v for k, v in p.files.items() if k.startswith("data/menu/")} == {
        "chara_SEL.dds": b"DDS CHARA_sel", "ui_chara.dds": b"DDS ui_chara", "ui_face.dds": b"DDS ui_face",
        "g_face.dds": b"DDS g_face"}, "four ready menu pictures")
    refused(lambda: built(char("simon", dds, menu_art="files/menu/", hud_icon=box), dds, read), "no portrait", "four pictures and a part of a portrait")
    over = dict(dds, **{"files/head.png": own})
    p4 = sc.parts(char("simon", over, menu_art="files/menu/", hud_icon="files/head.png"), over, read).files
    check(middle(p4[folder + "g_face.dds"]) == green and p4[folder + "ui_face.dds"] == b"DDS ui_face", "a hud_icon beside the four pictures is the HUD's")
    short = "data/menu/chara/c%s_" % c.uuid[:8].upper()
    q = built(c, dds, read, short_art=True)
    check({k.replace(short, folder): v for k, v in q.files.items()} == p.files and not any(k.startswith(folder) for k in q.files) and
          all(14 + len(k) <= 63 for k in q.files if k.startswith(short)),
          "a build with the short names: only those, and they fit the record's slot behind a package's prefix")
    refused(lambda: built(c, dict(list(dds.items())[:3]), read), "menu_art needs", "three of the four")


def menu_recipes(read):
    """menu_art from an art recipe (B-tools-mod2-menu-art-recipe): the same four pictures as a folder with the portrait."""
    print("-- menu_art from an art recipe")
    from hodlib import sharedpack
    portrait = testmods2.png((200, 100, 50), 64)
    files = {"files/p.png": portrait, "files/menu/p.png": portrait}
    boxes = {"select": [0, 0, 1, 1], "panel": [0.1, 0, 0.9, 0.6], "face": [0.3, 0.05, 0.7, 0.3]}

    def mod(kind, params, **more):
        m = {"format": "hodmod", "format_version": 2, "uuid": MOD, "id": "test-mod", "version": 1, "title": "Test",
             "art": [{"id": "menu", "kind": kind, "params": params}],
             "characters": [dict({"id": "hero", "uuid": uid("char", "hero"), "name": "TC", "host": "simon", "menu_art": {"art": "menu"}}, **more)]}
        return hodmod2.parse(m, files)

    def pictures(m):
        got = sharedpack.make_part(sharedpack.Want(m, files, "a" * 64), sharedpack.tags_of([m]), read)[0]
        return {n.rpartition("/")[2]: b for n, b in got.items() if n.startswith("data/menu/")}

    def folder(crops):
        return pictures(mod("character-menu-art", {"files": {"portrait.png": "files/p.png"}, "crops": boxes},   # (the recipe unused)
                            menu_art="files/menu/", menu_boxes={k: list(crops[k]) for k in ("select", "panel")},
                            hud_icon={"portrait": list(crops["face"])}))
    names = ["chara_SEL.dds", "g_face.dds", "ui_chara.dds", "ui_face.dds"]
    for kind, params, crops in (("character-menu-art", {"files": {"portrait.png": "files/p.png"}, "crops": boxes}, boxes),
                                ("nathan-menu-art", {"files": {"nathan_menu_art.png": "files/p.png"}}, nathan_menu_art.CROPS)):
        try:
            got = pictures(mod(kind, params))
        except sharedpack.PackError as e:
            check(False, "%s in menu_art: %s" % (kind, e))
            continue
        check(sorted(got) == names and got == folder(crops), "%s in menu_art: the four pictures a folder with the portrait gives" % kind)
    try:
        pictures(mod("character-menu-art", {"files": {"portrait.png": "files/p.png"}, "reference": "base", "crops": boxes}))
        check(False, "character-menu-art: a reference without its menu number is refused (not refused)")
    except sharedpack.PackError as e:
        check("leave \"reference\" out" in str(e), "character-menu-art: a reference without its menu number is refused: %s" % e)


def cues(blob):
    sb = xact.read_soundbank(blob)
    return sb, {c.name: sb.sounds[c.sound] for c in sb.cues if c.sound is not None}


def own_voice(read):
    print("-- own voices")

    def folder(*names):
        return {"files/voice/" + n: (tone(hz=300 + 50 * i) if n.endswith(".wav") else b"") for i, n in enumerate(names)}

    def made(host, files, **more):
        c = char(host, files, voice="files/voice/", **more)
        return c.uuid[:8].upper(), built(c, files, read)
    tag, plain = made("soma", folder("select.wav"))
    tag, p = made("soma", folder("hurt.wav", "Select.wav", "atk2.wav", "dam1.wav", "recover.wav"))
    key = next(k for k in p.files if k.startswith("data/sound/VX_K"))
    stem = key.rpartition("/")[2][:-4]
    check(p.select_voice == {"bank": key, "cue": stem + "_SELECT", "cue_ja": "VXJ_" + stem[3:] + "_SELECT"} and
          set(cues(p.files[key])[1]) == {stem + "_SELECT"} and "data/sound/VXJ_" + stem[3:] + ".xwb" in p.files,
          "select.wav: a small bank of its own, %s" % stem)
    for lang in ("VX", "VXJ"):
        bank = "data/sound/%s_C%s" % (lang, tag)
        sb, by = cues(p.files[bank + ".xsb"])
        wb = xact.read_wavebank(p.files[bank + ".xwb"])
        name = lambda line, n="": "%s_C%s%s_%s" % (lang, tag, n, line)   # noqa: E731
        t = {x: by[name(x)].track for x in ("DAM1", "DAM2", "DAM3", "ATK1", "ATK2", "RECOVER")}
        first = len(wb.entries) - 4
        check(sb.name == wb.name == "%s_C%s" % (lang, tag) and t["DAM2"] == t["DAM3"] != t["DAM1"] and
              min(t["DAM1"], t["DAM2"], t["ATK2"], t["RECOVER"]) >= first > t["ATK1"],
              "%s: hurt on every DAM line but dam1's own; atk2, recover; ATK1 stays the host's" % lang)
        check(all(by[name("DAM2", n)].category == 23 + n for n in range(1, 7)), "%s: the six players' cues" % lang)
    check(plain.files["data/sound/VX_C%s.xsb" % tag] == built(char("soma"), {}, read).files["data/sound/VX_C%s.xsb" % tag],
          "only select.wav: the host's bank is untouched")
    tag, p = made("simon", folder("hurt.wav"))
    check("VX_C%s3_DAM" % tag in cues(p.files["data/sound/VX_C%s.xsb" % tag])[1] and p.select_voice is None, "Simon: hurt is his one line")
    refused(lambda: made("simon", folder("attack.wav")), "made on Simon has no such line (it has hurt, dam)", "Simon has no attack line")
    refused(lambda: made("axearmor", folder("hurt.wav")), "plays no voices", "Axe Armor plays none")
    _t, p = made("axearmor", folder("select.wav"))
    check(p.select_voice and len([k for k in p.files if "/sound/" in k]) == 4, "Axe Armor with select.wav alone")
    refused(lambda: made("soma", folder("hurt.txt")), "voice needs", "neither .wav nor banks")

    # ready banks: one made for a seat (as format 1 mods carry), one of plain names
    seat = hostparts.voice_banks({"from": "soma", "host": "soma", "seat": 13}, charbuild._under(read))
    both = {"files/voice/%s13%s" % (n[:-4], n[-4:]): b for n, b in seat.items()}
    tag, p = made("soma", both)
    ref = built(char("soma"), {}, read).files
    check({k: v for k, v in p.files.items() if "/sound/" in k} == {k: v for k, v in ref.items() if "/sound/" in k},
          "a ready English and Japanese bank with seat cues: as the host's own")
    # ... and Simon's own ATK cue, which his code asks for by its own name: it looks like a tag's cue, but isn't one
    seat = hostparts.voice_banks({"from": "simon", "host": "simon", "seat": sc.SEAT}, charbuild._under(read))
    tag, p = made("simon", {"files/voice/" + n: b for n, b in seat.items()})
    ref = built(char("simon"), {}, read).files
    check("VX_CIM_ATK" in cues(p.files["data/sound/VX_C%s.xsb" % tag])[1] and
          {k: v for k, v in p.files.items() if "/sound/" in k} == {k: v for k, v in ref.items() if "/sound/" in k},
          "Simon's ready banks: as his own, with VX_CIM_ATK under its name")
    sb = xact.SoundBank("mine", ["mine"], [xact.Sound(0, 7, 90, 0, 0, track=0), xact.Sound(0, 7, 90, 0, 0, track=1)], [
        xact.Cue("hurt", 0, simple=True), xact.Cue("select", 1, simple=True), xact.Cue("MY_ROAR_X", 1, simple=True)])
    wb = xact.WaveBank("mine", [hostparts.own_wave(tone(), "a"), hostparts.own_wave(tone(hz=200), "b")], flags=0x80000)
    ready = {"files/voice/Mine.xsb": xact.write_soundbank(sb), "files/voice/mine.xwb": xact.write_wavebank(wb)}
    tag, p = made("soma", ready)
    for lang in ("VX", "VXJ"):
        s, by = cues(p.files["data/sound/%s_C%s.xsb" % (lang, tag)])
        check(by["%s_C%s_DAM1" % (lang, tag)].category == 30 and by["%s_C%s4_DAM2" % (lang, tag)].category == 27 and
              "%s_C%s_SELECT" % (lang, tag) in by and "MY_ROAR_X" in by and s.wavebank_names == ["%s_C%s" % (lang, tag)],
              "%s: one bank with cues hurt, select and its own" % lang)
        check([(x.sounds[c.sound].flags & 2, x.sounds[c.sound].volume) for x in (s,) for n in ("%s_C%s_DAM1" % (lang, tag), "%s_C%s_SELECT" % (
            lang, tag)) for c in x.cues if c.name == n] == [(2, 114), (0, 90)], "%s: its hurt line fades with the distance, its select voice doesn't" % lang)
    check(p.select_voice == {"bank": "data/sound/VX_C%s.xsb" % tag, "cue": "VX_C%s_SELECT" % tag,
                             "cue_ja": "VXJ_C%s_SELECT" % tag}, "its select cue is the select voice")
    refused(lambda: made("soma", {"files/voice/mine.xsb": ready["files/voice/Mine.xsb"]}), "mine.xwb is missing", "half a bank")
    refused(lambda: made("soma", dict(ready, **{"files/voice/mine.xwb": b"x"})), "not an Xbox 360 wave bank", "a broken wave bank")


def record(read):
    """The def record of what the Character Builder sets: empty and fixed slots, the growth list, MP 0."""
    print("-- the record")
    f = behaviourmod.host_template("simon")["def"]["fields"]

    def val(d, k):
        return u(d, int(str(f[k]["offset"]), 0), ">" + {"u8": "B", "u16": "H", "u32": "I"}[f[k]["type"]])

    def made(host="simon", **more):
        return sc.def_file(char(host, **more), read, 41, 0, NUMBERS)[1]
    stock = made()
    d = made(start={"main_hand": "blade", "head": None, "skill": None}, stats={"mp": 0})
    check([u(d, sc.SLOT_AT + 4 * n) for n in (0, 2, 8)] == [0x33 + 300, 0, 0] and val(d, "mp") == 0, "empty slots, MP 0")
    d = made(fixed_slots=["main_hand", "enchanted"])
    check(val(d, "permission_bits") == 0x7FFF & ~(1 | 1 << 13), "the slots the player can't change: 0x%X" % val(d, "permission_bits"))
    check(val(made(fixed_slots=[]), "permission_bits") == 0x7FFF and
          val(made(equips={"rows": ["enchanted"]}), "permission_bits") == val(stock, "permission_bits") | 1 << 13, "none, or one opened")

    def growth(d, n=0):
        return [val(d, "collection_mode"), val(d, "collection_count")] + [val(d, "collection_%d" % i) for i in range(n)]
    subs = ["sub-0", "card", "blade"]
    check(growth(made(growth={"by": "owned", "items": subs}), 3) == [1, 3] + [NUMBERS[uid(i)][2] for i in subs], "a growth list of other kinds")
    check(growth(made(growth={"by": "none"})) == [0, 0], "an empty one")
    check(growth(made(growth={"by": "owned", "items": ["sub-0"]}), 1)[0] == 1 and growth(made(skill_list=["sub-0"]), 1)[0] == 2,
          "the rule it names, and the one a skill list picks")
    other = {"uuid": uid("card"), "name": "Their Card"}
    m = char("simon", growth={"by": "mastery", "items": ["sub-0"]})
    far = dataclasses.replace(m, skill_list=(hodmod2.Ref("mod", None, other["name"], other["uuid"]),))
    refused(lambda: sc.def_file(far, read, 41, 0, NUMBERS), "growth.items[0]: Their Card is a soul, and growth by mastery",
            "mastery of another mod's item without it")


def banks():
    """Sound banks named by their recipe."""
    print("-- sound banks")
    def bank(stem, *cues):
        sb = xact.SoundBank(stem, [stem], [], [])
        wb = xact.WaveBank(stem, [], flags=0x80000)
        return {stem + ".xsb": xact.write_soundbank(sb), stem + ".xwb": xact.write_wavebank(wb)}
    b = sc.sound_bank(dict(bank("VX_Mine"), **bank("VXJ_Mine")), "x")
    check(b.path == "data/sound/VX_Mine.xsb" and len(b.files) == 4, "an English and a Japanese bank keep their names")
    check(len(sc.sound_bank(bank("VX_Mine"), "x").files) == 2, "or an English one")
    bare = {n: b[:8] + b"\0\0" + b[10:] if n.endswith(".xsb") else b for n, b in bank("VX_Mine").items()}   # (as rom-sound's shared layout)
    check(len(sc.sound_bank(bare, "x").files) == 2, "or one whose checksum was never set: the game doesn't look at it")
    for made, words, what in (({}, "makes nothing", "nothing made"), (bank("Mine"), "VX_<name>", "another name"),
                              (dict(bank("VX_A"), **bank("VX_B")), "one sound bank", "two banks"),
                              ({"VX_A.xsb": b"x"}, "alone", "half a bank"),
                              ({"VX_A.xsb": b"x", "VX_A.xwb": b"x"}, "can't be read", "no bank at all"),
                              (bank("VX_" + "a" * 37), "VX_<name>", "a name past the engine's 40")):
        refused(lambda: sc.sound_bank(made, "the recipe"), words, what)


def main():
    rules()
    banks()
    entries()
    if not os.path.exists(EXE):
        print("skip: the game's files are not in this checkout")
    else:
        read = charbuild.game_reader(EXE)
        missing = [h for h in charbuild.CHARACTERS if read(behaviourmod.host_template(h)["def"]["path"]) is None]
        check(not missing, "every host's game files are here %s" % missing)
        simon_equal(read)
        hosts(read)
        own_art(read)
        menu_recipes(read)
        own_voice(read)
        record(read)
    print("\n%d checks, %s" % (COUNT[0], "%d FAILED: %s" % (len(FAILS), FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
