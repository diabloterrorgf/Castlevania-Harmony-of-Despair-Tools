"""Made-up format 2 mods for the tests (docs/research/OPENHOD_100_CHAR_MODS.md section 10): the shapes of two real
character mods, as many copies as a test wants. No mod's own content is in them, only its shape.

  rusty(n)    a character with its own weapon, four sub-weapons, its own art and voice, and a script
  nathan(n)   a character with two weapons, 20 souls that share one icon, a martial art, a slot icon, loot and a script
  with_art(mod, read)  the same mod with art and sounds that can be built (from the player's own game files)
  hundred()   50 of each: [(manifest, {file: bytes})], always the same ones in the same order

Every uuid is made from the mod's name, so a test can build the same mod twice. Every item has its own attack, power or MP
and its own name ("Whip 07"), so a test can tell whose row or text it looks at.
"""
import io
import json
import struct
import uuid
import wave
import zipfile
import zlib

from . import identity

_NS = uuid.uuid5(identity.NS_HOD, "testmods2")
HEAD = [0.3375, 0.1, 0.6625, 0.3167]   # (where the head is in with_art's portrait: charbuild.PORTRAIT_HEAD)


def uid(*parts):
    """The uuid of a part of a test mod: uid("rusty-07", "item", "whip")."""
    return str(uuid.uuid5(_NS, "/".join(parts)))


def png(color, side=16):
    """A one-colour RGBA picture."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\0" + (bytes(color) + b"\xff") * side) * side
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", side, side, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def _color(shape, n, k):
    """The colour of icon k of mod n: a number of 15 bits (5 bits a channel, the most the game's icons hold), so that no
    two icons of up to 128 mods are the same colour once drawn, and a test can tell whose cell it looks at."""
    code = (shape == "nathan") * 1024 + (n % 128) * 8 + k % 8
    return tuple((code >> s & 31) << 3 | 4 for s in (0, 5, 10))


def _base(shape, n):
    mid = "%s-%02d" % (shape, n)
    return mid, {"format": "hodmod", "format_version": 2, "uuid": uid(mid), "id": mid, "version": 1,
                 "title": "%s %02d" % (shape.capitalize(), n), "author": "Test"}


def _files(shape, n, names):
    """The files of a character: each holds its own path, so a test can tell which mod a built file came from."""
    return {f: ("%s-%02d %s" % (shape, n, f)).encode() for f in names}


def rusty(n):
    """(manifest, files) of Rusty-shaped mod n."""
    mid, m = _base("rusty", n)
    subs = ["bomb", "ring", "shot", "flame"]
    files = _files("rusty", n, ["files/art/whip/p_whip.opd", "files/art/hero/p_hero.opd", "files/art/hero/f_hero.csr",
                                "files/art/menu/face.png", "files/sound/hero/select.wav", "files/sound/hero/hurt.wav"])
    files.update({"files/art/%s/rsw.opd" % s: ("%s %s" % (mid, s)).encode() for s in subs})
    files["files/hero.lua"] = ('local bomb = hod.item("bomb")\nhod.claim_skill{item = bomb, result = "handled"}\n'
                               '-- %s\n' % mid).encode()
    files["files/icons/whip.png"] = png(_color("rusty", n, 0))
    m["items"] = [{"id": "whip", "uuid": uid(mid, "item", "whip"), "kind": "weapon", "copy_of": "game:weapon/vampire-killer",
                   "name": "Whip %02d" % n, "description": "The whip of %s." % mid, "icon": "files/icons/whip.png",
                   "art": "files/art/whip/", "set": {"attack": 10 + n}}]
    for k, s in enumerate(subs):
        files["files/icons/%s.png" % s] = png(_color("rusty", n, k + 1))
        m["items"].append({"id": s, "uuid": uid(mid, "item", s), "kind": "subweapon", "copy_of": "game:subweapon/knife",
                           "name": {"en": "%s %02d" % (s.capitalize(), n), "ja": "%s %02d J" % (s.capitalize(), n)},
                           "description": "", "icon": "files/icons/%s.png" % s, "art": "files/art/%s/" % s,
                           "set": {"power": 5 + k, "power_max": 50 + n, "mp": 8 + k, "element": "fire"}})
    m["characters"] = [{"id": "hero", "uuid": uid(mid, "character", "hero"), "name": "Rusty %02d" % n, "title": "Test",
                        "bio": "Character of %s." % mid, "host": "simon", "stats": {"hp": 300 + n},
                        "start": {"main_hand": "whip", "skill": "bomb"}, "skill_list": subs,
                        "equips": {"like": "game:character/simon", "items": ["whip"] + subs},
                        "body": "files/art/hero/", "voice": "files/sound/hero/", "menu_art": "files/art/menu/",
                        "hud_icon": {"portrait": HEAD}, "scripts": ["hero"]}]
    m["scripts"] = [{"id": "hero", "lua": "files/hero.lua"}]
    return m, files


def nathan(n):
    """(manifest, files) of Nathan-shaped mod n."""
    mid, m = _base("nathan", n)
    cards = ["card-%02d" % k for k in range(1, 21)]
    files = _files("nathan", n, ["files/art/hero/p_hero.opd", "files/art/menu/face.png", "files/sound/hero/select.wav",
                                 "files/art/whip/p_whip.opd"])
    files["files/hero.lua"] = ('local first = hod.item("card-01")\nlocal tackle = hod.item("tackle")\n-- %s\n'
                               % mid).encode()
    for k, icon in enumerate(("whip", "swap", "card", "tackle", "slot")):
        files["files/icons/%s.png" % icon] = png(_color("nathan", n, k))
    m["items"] = [{"id": "hunter-whip", "uuid": uid(mid, "item", "hunter-whip"), "kind": "weapon",
                   "copy_of": "game:weapon/vampire-killer", "name": "Hunter Whip %02d" % n, "description": "",
                   "icon": "files/icons/whip.png", "art": "files/art/whip/", "set": {"attack": 60 + n}},
                  {"id": "card-swap", "uuid": uid(mid, "item", "card-swap"), "kind": "weapon", "blank": True,
                   "name": "Card Swap %02d" % n, "description": "", "icon": "files/icons/swap.png"}]
    m["items"] += [{"id": c, "uuid": uid(mid, "item", c), "kind": "soul", "slot": "special" if k < 10 else "enchant",
                    "blank": True, "name": "Card %d of %s" % (k + 1, mid), "description": "", "icon": "files/icons/card.png",
                    "set": {"mp": (n - 1) * 20 + k + 1, "rarity": 1 + k % 5}} for k, c in enumerate(cards)]
    m["items"].append({"id": "tackle", "uuid": uid(mid, "item", "tackle"), "kind": "martial",
                       "copy_of": "game:martial/tackle", "name": "Tackle %02d" % n, "description": "",
                       "icon": "files/icons/tackle.png", "set": {"power": 100 + n}})
    m["characters"] = [{"id": "hero", "uuid": uid(mid, "character", "hero"), "name": "Nathan %02d" % n, "title": "Test",
                        "bio": "", "host": "game:character/simon",
                        "start": {"main_hand": "hunter-whip", "off_hand": "card-swap", "special": cards[0],
                                  "enchanted": cards[10]},
                        "equips": {"like": "game:character/simon", "items": [i["id"] for i in m["items"]]},
                        "slot_icons": {"enchanted": "files/icons/slot.png"}, "body": "files/art/hero/",
                        "voice": "files/sound/hero/", "menu_art": "files/art/menu/",
                        "hud_icon": {"portrait": HEAD}, "scripts": ["hero"]}]
    m["loot"] = {
        "chests": [{"stage": "game:stage/%s" % s, "difficulty": "hard", "chest": "boss", "item": cards[k], "chance": 3.0}
                   for k, s in enumerate(("00-01", "00-02", "00-05", "00-07", "00-08", "00-04", "00-03",
                                          "00-09", "00-10", "00-11"))],
        "drops": [{"enemy": "game:enemy/%s" % e, "item": cards[10 + k], "chance": 2.5}
                  for k, e in enumerate(("skeleton", "zombie", "bat", "axe-knight"))]}
    m["scripts"] = [{"id": "hero", "lua": "files/hero.lua"}]
    return m, files


def moves(n):
    """rusty(n) with a script that means the same in api 1 and 2, and every key of a character's moves, record and voice."""
    from charhost import mechanics
    mid = "rusty-%02d" % n
    m, files = rusty(n)
    mech, borrow = mechanics.host_entry([{"from": "shanoa", "group": "magnes"}], "simon")
    c = m["characters"][0]
    del c["skill_list"]
    c.update(move={"walk_speed": 1.5, "air_jumps_max": 2}, native_off=["whip"], borrow=borrow, mechanics=mech,
             layout={"sets": 2, "groups": [{"name": "cards", "slots": 2, "accepts": ["soul:special"], "title": {"en": "Cards"}}]},
             growth={"by": "owned", "items": ["bomb", "game:armor/leather-plate"]}, fixed_slots=["main_hand"],
             select_voice={"art": "lines"}, motions="files/motions.json")
    c["start"].update(head=None)
    c["stats"]["mp"] = 0
    m["data"] = {"moves": "files/moves.json", "motions-1": "files/more.json"}
    m["sounds"] = [{"id": "voice", "art": "lines"}]
    m["art"] = [{"id": "lines", "kind": "host-voice-lines", "params": {
        "name": "K%08X" % n, "cues": {"SELECT": {"own": "select"}, "HA": {"own": "hurt"}},
        "files": {"select.wav": "files/sound/hero/select.wav", "hurt.wav": "files/sound/hero/hurt.wav"}}}]
    m["charparts"] = {"schema": "hod-charparts/1", "seat": 12, "weapon": {"index": 200}}
    files.update({"files/hero.lua": ("hod.on(\"stage_start\", function() hod.log(\"info\", \"%s\") end)\n" % mid).encode(),
                  "files/moves.json": b'{"a": 1}', "files/more.json": b'{"b": 2}',
                  "files/motions.json": b'{"spin": {"action": 30, "anim": 4}}'})
    return m, files


def hundred(each=50):
    """`each` Rusty-shaped mods, then as many Nathan-shaped ones."""
    return [rusty(n) for n in range(1, each + 1)] + [nathan(n) for n in range(1, each + 1)]


def wav(seconds=0.1, hz=440):
    """A short tone, as a recording."""
    out, n = io.BytesIO(), int(32000 * seconds)
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(32000)
        w.writeframes(b"".join(struct.pack("<h", 8000 if int(i * hz * 2 / 32000) % 2 else -8000) for i in range(n)))
    return out.getvalue()


def with_art(mod, read):
    """The same mod with files the tools can build from, in place of the ones that only hold their path: the player's own
    Simon and one of the game's whips (read("data/..." or "dlc:NN/data/..."), never shipped), a drawn portrait and tones."""
    from charhost import charbuild
    from . import hostparts
    m, files = mod
    files = dict(files)

    def under(rel):
        return read(rel if rel.startswith("dlc:") else "data/" + rel)

    def sprite(path):
        """{file name: bytes} of a game sprite and what it names."""
        folder, blob = path.rpartition("/")[0] + "/", under(path)
        pages, palettes = hostparts.opd_names(blob)
        names = [n if n.lower().endswith((".col", ".csr")) else n + ".csr" for n in pages + palettes]
        return blob, {n: under(folder + n) for n in names}
    body = hostparts.body_files("simon", under)
    for name in [n for n in files if n.endswith((".opd", ".csr"))]:
        del files[name]
        folder = name.rpartition("/")[0] + "/"
        if folder == "files/art/hero/":
            files.update({folder + n: b for n, b in body.items()})
        elif name.endswith(".opd"):
            files[name], more = sprite("opd/weapon/wp/P_wp70.opd")
            files.update({folder + n: b for n, b in more.items()})
    face = charbuild.portrait(m["title"])
    for name in files:
        if name.endswith(".wav"):
            files[name] = wav(hz=300 + zlib.crc32(("%s %s" % (m["id"], name)).encode()) % 600)
        elif name.startswith("files/art/menu/"):
            files[name] = face
    return m, files


def pack(manifest, files):
    """The bytes of a .hodmod with these parts (not checked: hodmod.Patch does that)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("hodmod.json", json.dumps(manifest, indent=1).encode())] + sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name), data)
    return buf.getvalue()
