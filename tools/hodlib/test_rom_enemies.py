"""Checks for the Enemy Maker's ROM enemy tables (hodlib/rom_enemies/*.json, made by tools/rom_enemy_tables.py).

  python tools/hodlib/test_rom_enemies.py

Offline: every table's shape (game, kind, one accept entry, enemies with distinct ids, a resources block per enemy
that hodlib/resources.parse takes, sources romart takes for the table's game, frames, palette, animations whose keys
name listed frames, sounds romsound takes).
With the author's ROMs at the checkout root (or in the folder HOD_ROM_DIR names; read only; skipped when absent): every enemy's files match their
sha256, every frame draws from those files alone (romart's readers, the listed palette), every listed sound decodes,
and the generator makes the same tables again.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import dumps, resources, resrecipes, romart, romsound  # noqa: E402
from hodlib.scratch import ownedit, ownrom  # noqa: E402

TABLES = os.path.join(HERE, "rom_enemies")
ROMS = os.environ.get("HOD_ROM_DIR") or REPO
ZIPS = {"ACBE": ("nds-rom", "Castlevania - Portrait of Ruin (USA).zip"),
        "AAME": ("gba-rom", "Castlevania - Circle of the Moon (USA).zip"),
        "ACHE": ("gba-rom", "Castlevania - Harmony of Dissonance (USA).zip"),
        "A2CE": ("gba-rom", "Castlevania - Aria of Sorrow (USA).zip"),
        "YR9E": ("nds-rom", "Castlevania - Order of Ecclesia (USA) (En,Fr).zip"),
        "OOS-J2ME": ("j2me-jar", "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar")}
ANIMS_IN_CODE = ("j2me-jar",)   # (kinds whose games step their enemies' frames in code: tables list no animations)
EMPTY = {("ooe", "scarecrow"): [6], ("ooe", "werebat"): [131], ("ooe", "lilith"): [130]}
FAILS = []


def check(cond, what):
    if not cond:
        print("FAIL " + what)
        FAILS.append(what)
    return cond


def load():
    out = {}
    for n in sorted(os.listdir(TABLES)):
        if n.endswith(".json"):
            with open(os.path.join(TABLES, n), encoding="utf-8") as f:
                out[n[:-5]] = json.load(f)
    return out


def key_of(f):
    g = f["get"]
    return g["path"] if "path" in g else romart.range_key(g["offset"], g["size"])


def block(t, e):
    return {"sources": [{"id": "rom", "label": t["label"], "kind": t["kind"], "required": True,
                         "accept": t["accept"]}], "files": e["files"], "make": []}


def shape(name, t):
    what = "table %s" % name
    check(set(t) - {"shared", "code"} == {"game", "table", "label", "kind", "accept", "enemies", "sounds"}, what + ": keys")
    snd = t.get("sounds") or {}   # (2026-12-05: the sounds an author may add, ownrom.table_sounds)
    if snd.get("format") == "m4a-song":
        check(set(snd) == {"format", "songs", "files"} and isinstance(snd["songs"], int) and snd["songs"] > 0
              and snd["files"] == [], what + ": sounds: m4a songs (the whole ROM is every enemy's file)")
    elif snd.get("format") == "j2me-midi":
        check(set(snd) == {"format", "midi", "files"} and snd["midi"] and len(snd["files"]) == len(snd["midi"])
              and [key_of(f) for f in snd["files"]] == snd["midi"], what + ": sounds: the .jar's MIDI files, listed")
    elif name == "por":
        check(t["sounds"] is None, what + ": no list of its sounds yet")
    else:
        check(snd.get("format") == "sdat-strm" and set(snd) - {"ssar", "gain_db"} == {"format", "sdat", "strm", "files"}
              and len(snd["files"]) == 1 and key_of(snd["files"][0]) == snd["sdat"] and snd["strm"]
              and all(romsound.SYMBOL_RE.match(n) and n.startswith(("STRM_EN_", "STRM_GM_")) for n in snd["strm"]),
              what + ": sounds: the sdat's enemy streams, its file listed")
    check(t.get("table") == name, what + ": table is its file's name")
    game = t.get("game")
    if not check(game in romart.ROMS, what + ": a game romart reads"):
        return
    check(t["kind"] == romart.ROMS[game]["source"], what + ": kind is the game's ROM kind")
    check(isinstance(t["accept"], list) and len(t["accept"]) == 1 and t["accept"][0].get("game_code") == game,
          what + ": one accept entry for its game")
    ids = [e.get("id") for e in t["enemies"]]
    check(ids and len(set(ids)) == len(ids), what + ": enemies with distinct ids")
    for e in t["enemies"]:
        w = "%s %s" % (name, e.get("id"))
        check(set(e) <= {"id", "name", "note", "files", "sources", "frames", "palette", "anims", "sounds", "parts"} and
              {"id", "name", "files", "sources", "frames", "palette", "anims"} <= set(e), w + ": keys")
        check(isinstance(e["name"], str) and 0 < len(e["name"]) <= 40, w + ": a name")
        check(romart.SRC_RE.match(e["id"]) is not None, w + ": id is a lower-case slug")
        try:
            resources.parse(block(t, e))
        except resources.ResourceError as x:
            check(False, "%s: resources block: %s" % (w, x))
        check(all(f["from"] == "rom" for f in e["files"]), w + ": files come from the rom source")
        try:
            srcs = {k: romart._source(k, s, game, False) for k, s in e["sources"].items()}
            check(srcs == {k: romart._source(k, s, game, False) for k, s in srcs.items()},
                  w + ": sources parse again as romart normalised them")
            for s in srcs.values():
                if s["format"] == "ds-sprite":
                    keys = sorted({k for q in srcs.values() if q["format"] == "ds-sprite" for k in romart._ds_inputs(q)})
                    check(keys == sorted(key_of(f) for f in e["files"]), w + ": files are exactly the sprites' inputs")
            if t.get("shared"):                 # (the sheet all share: a block with it holds all its files, and still parses)
                both = ownrom.enemy_rom(dict(t, id=t["table"]), e, tuple(t["shared"]["sources"]))
                need = {k for s in both["sources"].values() for k in romart._ds_inputs(romart._source("s", s, game, False))}
                check(need == {key_of(f) for f in both["resources"]["files"]}, w + ": with the shared sheet, all files it needs")
                ownrom.clean(both, w)
        except romart.RomArtError as x:
            check(False, "%s: sources: %s" % (w, x))
            continue
        fr = e["frames"]
        # (a frame may name another row of colours than the enemy's, or be made of parts: enemy_looks.json)
        check(isinstance(fr, list) and 0 < len(fr) <= romart.MAX_FRAMES and all(
            set(f) == {"parts"} or set(f) - {"palette"} == {"src", "frame"} and f["src"] in srcs and isinstance(f["frame"], int) and f["frame"] >= 0
            and f.get("palette") != e["palette"] for f in fr), w + ": frames are {src, frame} refs, with a palette only where it differs, or parts")
        for f in fr:
            if "parts" in f:
                try:
                    check(ownedit._parts(f["parts"], srcs, w) == f["parts"], w + ": a frame of parts as an enemy's own section keeps it")
                except ownedit.OwnEditError as x:
                    check(False, str(x))
        check(isinstance(e["palette"], int) and 0 <= e["palette"] <= 255, w + ": palette index")
        an = e["anims"]
        check(isinstance(an, list) and (0 if t["kind"] in ANIMS_IN_CODE else 1) <= len(an) <= romart.MAX_ANIMS,
              w + ": animations")
        for a in an:
            check(set(a) == {"name", "keys", "loop"} and isinstance(a["loop"], bool) and a["keys"] and all(
                isinstance(k, list) and len(k) == 2 and 0 <= k[0] < len(fr) and isinstance(k[1], int) and
                1 <= k[1] <= 0x7FFF for k in a["keys"]) and len(a["keys"]) <= romart.MAX_STEPS,
                "%s anim %s: keys [[frame, ticks]] on listed frames" % (w, a.get("name")))
        for k, s in e.get("sounds", {}).items():
            check(k in ("hurt", "death"), w + ": sounds are hurt and death")
            try:
                romsound._sound(k, s, game)
            except romsound.RomSoundError as x:
                check(False, "%s sound %s: %s" % (w, k, x))


class Files:
    """Only an enemy's own files, by the keys romart reads (as the resources Reader serves them)."""

    def __init__(self, data):
        self.data = data

    def read_file(self, key):
        if key not in self.data:
            raise romart.RomArtError("%s is not one of the enemy's files" % key)
        return self.data[key]


def with_rom(name, t):
    kind, zname = ZIPS.get(t["game"], (None, None))
    path = os.path.join(ROMS, zname) if zname else None
    if not path or not os.path.isfile(path):
        print("skip %s: its ROM is not here (%s)" % (name, zname))
        return
    d = dumps.open_dump(path, kind)
    try:
        rom = resrecipes.RomFiles(d)
        for e in t["enemies"]:
            w = "%s %s" % (name, e["id"])
            data = {}
            for f in e["files"]:
                b = rom.read_file(key_of(f))
                check(hashlib.sha256(b).hexdigest() == f["sha256"], "%s: %s matches its sha256" % (w, f["name"]))
                data[key_of(f)] = b
            for path_, h in t["accept"][0]["files"].items():
                check(hashlib.sha256(rom.read_file(path_)).hexdigest() == h, "%s: the accept check holds" % name)
            if "sha256" in t["accept"][0]:
                check(hashlib.sha256(rom.read_file(romart.range_key(0, romart.ROMS[t["game"]]["whole"]))).hexdigest()
                      == t["accept"][0]["sha256"], "%s: the whole ROM's sha256" % name)
            try:
                srcs = romart._open_sources({k: romart._source(k, s, t["game"], False) for k, s in e["sources"].items()},
                                            Files(data), {}, t["game"])
                drawn = 0
                empty = []
                for n, fr in enumerate(e["frames"]):      # (as an install draws them, each in its colours)
                    fr = dict(fr)
                    try:
                        img, _ = ownrom.draw(srcs, fr, fr.pop("palette", e["palette"]))
                    except ownrom.RomError:
                        img = None
                    if img is not None and (img[..., 3] >= 128).any():
                        drawn += 1
                    else:
                        empty.append(n)
                check(drawn > 0, w + ": frames draw")
                # (Ecclesia's three stay: Enemy Import has read its enemies by this table; own_rom_use leaves such a frame out)
                check(e.get("parts") or empty == EMPTY.get((name, e["id"]), []), w + ": no frame but the known ones shows nothing (%s)" % empty)
                check(e["anims"] == [] or e["anims"][0]["keys"][0][0] not in empty, w + ": its first animation begins with a picture")
                for s in srcs.values():
                    check(len(s.palette(e["palette"])) == 16, w + ": its palette reads")
                print("ok   %s: %d frames drawn (%d with pixels), %d animations" % (
                    w, len(e["frames"]), drawn, len(e["anims"])))
            except romart.RomArtError as x:
                check(False, "%s: %s" % (w, x))
            if e.get("sounds"):
                p = {"rom": t["game"], **romsound.DEFAULTS,
                     "sounds": {k: romsound._sound(k, s, t["game"]) for k, s in e["sounds"].items()},
                     "banks": [{"cues": [{"sound": k} for k in e["sounds"]]}]}
                try:
                    clips = romsound.sounds(p, rom)
                    check(all(len(c) for c in clips.values()), w + ": sounds decode")
                except romsound.RomSoundError as x:
                    check(False, "%s: sounds: %s" % (w, x))
        snd = t["sounds"]   # (the picker's sounds: a few decode from the ROM, the sdat matches its sha256)
        if not snd:         # (Portrait of Ruin: no list of its sounds yet)
            return
        for f in snd["files"]:
            check(hashlib.sha256(rom.read_file(key_of(f))).hexdigest() == f["sha256"], "%s: %s matches its sha256"
                  % (name, f["name"]))
        if snd["format"] == "m4a-song":
            picks = [{"format": "m4a-song", "song": n} for n in (0x163, 0x170)]
        elif snd["format"] == "j2me-midi":
            picks = [{"format": "j2me-midi", "file": n, "seconds": 2} for n in (snd["midi"][0], snd["midi"][-1])]
        else:
            picks = [{"format": "sdat-strm", "sdat": snd["sdat"], "strm": n} for n in (snd["strm"][0], snd["strm"][-1])]
        p = {"rom": t["game"], **romsound.DEFAULTS, "sounds": {"s%d" % i: x for i, x in enumerate(picks)},
             "banks": [{"cues": [{"sound": "s%d" % i} for i in range(len(picks))]}]}
        try:
            clips = romsound.sounds(romsound.parse(dict(p, banks=[{"name": "T", "to": "file:data/sound/",
                                                                   "cues": [{"name": "C%d" % i, "sound": "s%d" % i}
                                                                            for i in range(len(picks))]}])), rom)
            check(all(len(c) for c in clips.values()), "%s: picker sounds decode (%s)" % (name, ", ".join(
                str(x.get("song", x.get("strm", x.get("file")))) for x in picks)))
        except romsound.RomSoundError as x:
            check(False, "%s: picker sounds: %s" % (name, x))
    finally:
        d.close()


def sisters(tables):
    """Enemies that share a sheet are told apart: what enemy_looks.json says stands in the tables (measured in the test room, 28 Dec 2026)."""
    e = {(t, x["id"]): x for t in ("por", "hodis", "aos") for x in tables[t]["enemies"]}
    for a, b in (("axe_armor", "red_axe_armor"), ("skeleton", "gold_skeleton"), ("zombie", "ghoul"), ("succubus", "lilith"), ("slime", "tanjelly"), ("skelerang", "vice_beetle")):
        check(e["por", a]["sources"]["body"]["sprite"] == e["por", b]["sources"]["body"]["sprite"] and e["por", a]["palette"] != e["por", b]["palette"],
              "por: %s and %s: one sheet, two rows of colours" % (a, b))
    first = [e["por", x]["anims"][0]["name"] for x in ("fake_trevor", "fake_grant", "fake_sypha")]
    check(len(set(first)) == 3, "por: the three heroes' fakes begin with three animations")
    check(e["aos", "balore"]["palette"] == 0, "aos: Balore in his own colours, not in the dark he comes out of")
    check(e["hodis", "pazuzu"]["sources"]["body"]["pages"] == ["0x11BE10", "0x11BE18"] and len(e["hodis", "pazuzu"]["frames"]) == 50, "hodis: Pazuzu's two pages")
    check({p["palette"] for f in e["aos", "legion"]["frames"] if "parts" in f for p in f["parts"]} == {0, 1}, "aos: Legion whole, shell and core in their colours")


def regenerate(tables):
    import rom_enemy_tables as ret
    for name, make, zname in (("cotm", ret.cotm_table, ZIPS["AAME"][1]), ("hodis", ret.hodis_table, ZIPS["ACHE"][1]), ("aos", ret.aos_table, ZIPS["A2CE"][1]),
                              ("ooe", ret.ooe_table, ZIPS["YR9E"][1]), ("por", ret.por_table, ZIPS["ACBE"][1]),
                              ("oos", ret.oos_table, ZIPS["OOS-J2ME"][1])):
        path = os.path.join(ROMS, zname)
        if name in tables and os.path.isfile(path):
            check(make(path) == tables[name], "%s: the generator makes the same table again" % name)


def main():
    tables = load()
    check(set(tables) >= {"cotm", "hodis", "aos", "ooe", "por", "oos"}, "the cotm, hodis, aos, ooe, por and oos tables are there")
    for name, t in tables.items():
        shape(name, t)
        print("shape %s: %d enemies checked" % (name, len(t["enemies"])))
    sisters(tables)
    for name, t in tables.items():
        with_rom(name, t)
    regenerate(tables)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
