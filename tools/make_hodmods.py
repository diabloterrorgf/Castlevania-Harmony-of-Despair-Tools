"""Build the Mod Loader's own game mods (tools/modloader/mods/*.hodmod), checked against the game files on this machine.

  python tools/make_hodmods.py [--dojutsu EXE] [--wrexxial EXE] [--game-data DIR] [--stage-list] [--only ID]

stage-list-99        room for 99 stages in the chapter list (docs/research/DLC_99_AND_HODPATCH.md section 7.2)
charlotte-jump-kick  Charlotte: dive kick, the dive kick every character's code has, switched on (docs/research/CHARLOTTE_DIVE_KICK.md,
                     section 8 of the above)
yoko-dive-kick       Yoko: dive kick, the same dive kick in Yoko's code, switched on, with frames of her own (her DLC, package 14; the
                     sprite through the HoD proxy's redirects; docs/research/YOKO_DIVE_KICK.md)
charlotte-triple-jump  two air jumps for Charlotte instead of one: three changes to her code (one a 57-byte rewrite)
                     (harmonyrecomp_dllCharlotte.dll; for Wrexxial's builds) turn her double-jump flag into a count
                     (docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md for water)
sound-heap           Bigger sound and object memory: a bigger sound heap (32-192 MiB) for longer music, and more object
                     memory (32, 48 or 64 MiB, stock 24) for busy stages, and a bigger file table (8192 records,
                     stock 2048) for mods' art: numbers in the game's boot code
                     (docs/research/SOUND_HEAP.md, OBJECT_HEAP.md; for Wrexxial's builds)
collision-shapes     Extended collision: half and quarter blocks (cell codes 0x11-0x16) for the levels that use
                     them, run by the HoD proxy (docs/research/COLLISION_SHAPES.md); no bytes of its own
glyphs               Dana's Refectio and Arma Custos glyphs for Shanoa (CVHDmods, docs/research/GLYPHS_PORT.md): two
                     items the Mod Loader numbers and tables at each start (item slots), Chapter 7 chest entries made
                     from the player's own files (recipes, checked here against the Wrexxial game's), and the HoD
                     proxy's refectio / arma-custos features (--content DIR: the game's user content folder, when it
                     isn't found from the exe)
shield-rod           Dana's Shield Rod for Alucard (CVHDmods, docs/research/SHIELD_ROD_PORT.md): a weapon item (item slots:
                     the Mod Loader makes its row and text in official package 02), a Chapter 8 Hard chest entry
                     (recipe), the rod's sprite, the
                     shield spells' art and data and the sound bank (resource recipes, from the player's own SotN USA
                     disc: --sotn IMAGE, checked here against the repo's CHD), and the HoD proxy's shield-rod feature
familiars            Dana's Familiars for Alucard (CVHDmods, docs/research/FAMILIARS_PORT.md): five familiar card souls in a
                     new soul table in official package 01, their text, enemy drops, Chapter 7/8 Hard chest entries and
                     Alucard's Enchanted row (recipes), the familiars' art, frame map and sound bank (resource recipes,
                     from the player's own SotN USA disc), and the HoD proxy's familiars and card-icon features
nathan               Dana's Nathan Graves, a 12th character (CVHDmods, docs/research/NATHAN_PORT.md): his own package
                     (def, weapon and card tables, text, art, banks and game module made from the player's CotM USA
                     ROM and Simon Belmont DLC: --cotm ROM), the Tackle, equipment permissions, card drops and Hard boss
                     chests (recipes), and the HoD proxy's nathan-dss and card-icon features
cotm-enemies         Dana's Circle of the Moon enemies for the Catacombs port (CVHDmods, docs/research/CATACOMBS_PORT.md):
                     the Poison Worm, Cerberus and the Skeleton Bomber as mod enemies levels place; its kit package
                     (souls 116-118, the Lightning Orb, text, shot modules and the sprites they draw, all made from the
                     player's CotM USA ROM and official DLC 02 and 04: --cotm ROM) and its enemy kit (hodlib/cotmkit.py)

--only ID builds just that mod (each build rewrites its file with a new time inside, so leave the others alone).

The chapter-list patch is made from each build's exe: every site is checked against its expected bytes in that exe,
and each gets a byte pattern that finds it again in a newer build of the same family. The jump kick needs an extended
p_tpf.opd (Charlotte's sprite: three frames and two animations added); the mod carries only the recipe for it, and the
Mod Loader makes the file from the player's own copy. It is made here too, to check it and to record its sha256.
"""
import argparse
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hodlib import gamepaths, hodmod, itemslots, ooe_glyphs, opd, recipes, resrecipes, stagetime, survivalarena, txrc, version  # noqa: E402
from hodlib.hodmod import Exe  # noqa: E402

MADE_WITH = version.made_with("make_hodmods.py")   # (the tool that writes these .hodmod files, and its version)

ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "modloader", "mods")
# Dana's five CVHDmods ports no longer ship with the tools (the user, 2026-12-02): their builders stay here so our fixes
# can go to Dana as pull requests (github.com/DanaCrysalis/CVHDmods), and they are built into DANA_OUT, a development
# folder the package never takes, never into OUT or its shipped.json (hodlib/shippedmods.py FORMER).
DANA_MODS = ("glyphs", "shield-rod", "familiars", "nathan", "cotm-enemies")
DANA_OUT = os.path.join(HERE, "dana_mods")

# ---------------------------------------------------------------- stored UUIDs (docs/research/UUID_IDENTITY_DESIGN.md
# §9.1, piece B1). Every built-in mod (Dana's ports among them), its items and its packages, by their entry paths ("" the
# mod, "item/<kind>/<item id>", "package/<id>"). The values are the migration UUIDs these mods had before they stored
# one (hodlib/identity.py v5 rules, so a player's catalog and item_slots.json agree), written out once: they are
# ordinary stored UUIDs now and are never recomputed from an id, title or author, so renaming any of them breaks
# nothing. A new mod, item or package gets a new random one (identity.py --mint) added here; a copy made to start
# another mod gets new ones. stamp_uuids() refuses a manifest with an entry missing here.
from hodlib import identity  # noqa: E402
from hodlib import shippedmods  # noqa: E402   (tools/modloader/mods/shipped.json: the mods the tools ship)

BUILTIN_UUIDS = {
    "stage-list-99": {"": "2c15d781-a501-52c6-a7a5-985c0de25ee7"},
    "charlotte-jump-kick": {"": "ca96b9bd-05e7-59b9-a027-118a91bd7e61"},
    "yoko-dive-kick": {"": "2d43171f-69b5-4474-abc6-61bbc1a28d85"},
    "charlotte-triple-jump": {"": "448a435e-cb8a-5b3b-b8c0-5373e1d85cae"},
    "sound-heap": {"": "75731f05-3129-53d0-b26a-d0a4a71f6d92"},
    "collision-shapes": {"": "0269e513-dc78-5ec0-896b-21ec5404af07",   # (Enhanced Level Editor Features)
                         "item/consumable/jump-boots": "baba0f77-e5ec-4b96-bbc5-0a0252485b81",
                         "item/consumable/speed-boots": "dc63a87a-cf30-4920-bee4-ded3f0825280"},
    "time-limit": {"": "c1aecf54-2b89-568d-bb23-656c766fd572"},   # (folded into collision-shapes 2026-12-06: no
    # longer built; kept so the uuid is never reused: levelrefs.FOLDED_UUIDS)
    "survival-arena": {"": "131f25c7-ad81-5d56-90fa-abfdab4e49ea"},
    "music-zones": {"": "1970ea17-e4ed-4613-9a06-ca0bbf80bea5"},   # (folded into collision-shapes 2026-12-06, as above)
    "hitbox-overlay": {"": "5b0e8c2a-7d41-4f39-9a6e-2c1f0b7d3e84"},
    "pad-message-box": {"": "0c537d3d-ab34-4451-a16c-3d8ecad5ed33"},
    "voice-language": {"": "fe377901-2812-4454-bf2f-14d6241afe92"},
    "practice-mode": {"": "d6dd4503-227e-4376-b2ac-961da7e6fc0f"},
    "glyphs": {"": "9e10c84c-f890-58aa-b863-e1243c9c6b46",
               "item/glyph/refectio": "b13f8b09-daa8-535d-96e0-7649388a674e",
               "item/glyph/arma-custos": "c58f9173-ee07-5a2e-a167-3384b99ca4fb"},
    "shield-rod": {"": "f1e44835-7d51-5ac2-8150-fc467dbe4b53",
                   "item/weapon/shield-rod": "c9b59d9e-014e-4a08-8c44-7b0fa7f3a3ab"},
    "familiars": {"": "8c2f6b14-9eed-5c18-b1d1-76cce0d910d0",
                  "item/soul/bat": "db7a09ad-75e0-55bc-a5db-35b248a809a8",
                  "item/soul/ghost": "0d680d9b-1f26-5c95-a146-e591f25fa17a",
                  "item/soul/faerie": "3b123093-fb0a-5861-90b6-71faee5703a8",
                  "item/soul/demon": "e6a19593-ecf1-5606-b42b-bf704f00e79b",
                  "item/soul/sword": "65755b66-9c8f-5f92-99bd-8627d957990f"},
    "nathan": {"": "bdfa65ec-5776-56e0-aff3-5faf57048e5b",
               "package/nathan": "141c64de-bddd-5be9-8489-059de81bbe85",
               "character/nathan": "6e55c659-a89a-5382-a312-6a40a141cc7b",   # (charseats.NATHAN: retired, was pinned to 12)
               # (Nathan on the Simon character host, H6: his own character and package beside the compiled one)
               "package/nathan-host": "5b47e02c-66c3-4e38-825f-7bb55a9f06bb",
               "character/nathan-host": "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676",
               # (his cards, souls 90-110 but 101: item_slots items at fixed indexes, itemslots.FIXED_IDS)
               "item/soul/mercury": "bb886799-f44e-46c8-926d-65bae11f91a3",
               "item/soul/salamander": "d893bbb7-479c-41da-ae26-a05a228ed18d",
               "item/soul/serpent": "b86930da-3329-4720-9002-92133f456e0e",
               "item/soul/mandragora": "f9fdf6fb-0a20-43f9-a23c-7b08fd35187c",
               "item/soul/golem": "52c47b79-54dc-4280-8412-be8af35e57bb",
               "item/soul/cockatrice": "38eb1f79-27bf-409c-8805-7c097fb6c4ef",
               "item/soul/manticore": "0241524f-1c3a-4b0d-a6e5-0610e803d6e1",
               "item/soul/griffin": "eccd9649-d391-4d25-a08a-c4493473e091",
               "item/soul/thunderbird": "73a35617-62f7-4a8b-94f0-0c04a5784b92",
               "item/soul/unicorn": "167694d1-a35a-4219-b650-6e4975f9ad04",
               "item/soul/black-dog": "e21afade-dad6-41d8-a779-bb34b59c784b",
               "item/soul/venus": "29c109bb-9c06-4ee0-86f9-093a62cac220",
               "item/soul/jupiter": "50de85f7-af2b-4ca3-9057-a58a5bf857c1",
               "item/soul/mars": "af82013d-626c-4fea-9269-0b8469362d20",
               "item/soul/diana": "67128cae-ae60-486d-9e38-8c48e8036547",
               "item/soul/apollo": "0b52b63a-0656-4e4c-8de0-24af641bd487",
               "item/soul/neptune": "31ddf0d6-b9e2-4f39-8f69-c254884c5dfc",
               "item/soul/saturn": "1f8c5b31-c683-443c-be4b-0233c7254779",
               "item/soul/uranus": "a1253e4e-2097-446b-88d1-828042036f87",
               "item/soul/pluto": "54bb973f-4298-4abe-af05-5c2acf3e636a"},
    "cotm-enemies": {"": "df6aba9f-4ba9-5eed-968b-bc070f0fe895",
                     "package/cotm-kit": "1c891267-210f-52c5-9936-4ab1a41ba2f3",
                     # (the scripted build's item_slots items, cotmkit.SCRIPTED: at their pinned indexes 116-118 / 26)
                     "item/soul/poison-worm": "56e4d462-09ea-464a-9569-eab72e96087d",
                     "item/soul/cerberus": "571608db-43c0-4d94-b799-21541ca4db15",
                     "item/soul/skeleton-bomber": "f0c03f20-7a3c-4b2c-bc9c-7dedd4c5df1c",
                     "item/spell/lightning-orb": "c96cf5e0-125a-448b-8a27-727098bb2a60"},
}


def _own_item_uuid_refs(v, own, what):
    """v with each reference to one of the mod's own items by id ({"item": "<item id>"}) naming it by its UUID."""
    if hodmod._is_ref_like(v):
        it = v.get("item")
        if isinstance(it, str) and identity.is_uuid(it):
            return v
        if it not in own:
            raise SystemExit("%s: %r is not one of the mod's items (a built-in mod names its own items only)" % (what, it))
        return dict(v, item=own[it])
    if isinstance(v, dict):
        return {k: _own_item_uuid_refs(x, own, what) for k, x in v.items()}
    if isinstance(v, list):
        return [_own_item_uuid_refs(x, own, what) for x in v]
    return v

# Entries a build may leave out on purpose (kept for the builds that have them: JUMP_BOOTS_IN_MOD, cotmkit.SCRIPTED)
DORMANT_UUIDS = {"collision-shapes": {"item/consumable/jump-boots", "item/consumable/speed-boots"},
                 "nathan": {"package/nathan", "character/nathan",   # (the compiled Nathan's, retired: kept for its
                            "package/nathan-host", "character/nathan-host"},   # saves; NATHAN_HOST_IN_MOD picks the build)
                 "cotm-enemies": {"item/soul/poison-worm", "item/soul/cerberus", "item/soul/skeleton-bomber",
                                  "item/spell/lightning-orb"}}   # (the scripted build's, cotmkit.SCRIPTED)


def stamp_uuids(m):
    """The manifest with its stored UUIDs (BUILTIN_UUIDS) on the mod, each item_slots entry, package and character, and its
    own items named by UUID wherever it references them (recipe params, feature settings, behaviour items and rows)."""
    table = BUILTIN_UUIDS.get(m["id"])
    if table is None:
        raise SystemExit("%s: no stored UUIDs in make_hodmods.BUILTIN_UUIDS (add one: identity.py --mint)" % m["id"])

    def get(path):
        if path not in table:
            raise SystemExit("%s: no stored UUID for %s in make_hodmods.BUILTIN_UUIDS (add one: identity.py --mint)" % (
                m["id"], path or "the mod"))
        return table[path]
    m = dict(m, uuid=get(""))
    if m.get("item_slots"):
        m["item_slots"] = [dict(it, uuid=get("item/%s/%s" % (it["kind"], it["id"]))) for it in m["item_slots"]]
    if m.get("packages"):
        m["packages"] = [dict(s, uuid=get("package/%s" % s["id"])) for s in m["packages"]]
    if m.get("characters"):   # (a built-in character's entry path is "character/<its package id>": one per package)
        paths = ["character/%s" % c["package"] for c in m["characters"]]
        if len(set(paths)) != len(paths):
            raise SystemExit("%s: two characters in one package (give BUILTIN_UUIDS a path for each)" % m["id"])
        m["characters"] = [dict(c, uuid=get(path)) for c, path in zip(m["characters"], paths)]
    used = {"", *("item/%s/%s" % (it["kind"], it["id"]) for it in m.get("item_slots") or []),
            *("package/%s" % s["id"] for s in m.get("packages") or []),
            *("character/%s" % c["package"] for c in m.get("characters") or [])}
    extra = sorted(set(table) - used - DORMANT_UUIDS.get(m["id"], set()))
    if extra:   # (an entry renamed or dropped: its UUID moves with it by hand, never silently)
        raise SystemExit("%s: make_hodmods.BUILTIN_UUIDS has %s, which the mod no longer has" % (m["id"], ", ".join(extra)))
    own = {it["id"]: it["uuid"] for it in m.get("item_slots") or []}
    if m.get("overlays"):
        m["overlays"] = [dict(o, build=dict(o["build"], params=_own_item_uuid_refs(o["build"]["params"], own,
                                                                                    "overlay %s" % o["id"])))
                         if isinstance(o.get("build"), dict) and "params" in o["build"] else o for o in m["overlays"]]
    if m.get("features"):
        m["features"] = [dict(f, settings=_own_item_uuid_refs(f["settings"], own, "feature %s" % f["id"]))
                         if "settings" in f else f for f in m["features"]]
    bh = m.get("behaviour")
    if isinstance(bh, dict):
        bh = dict(bh)
        if "items" in bh:
            bh["items"] = _own_item_uuid_refs(bh["items"], own, "behaviour.items")
        if isinstance(bh.get("rows"), list):
            bh["rows"] = [dict(r, item=_own_item_uuid_refs(r["item"] if isinstance(r["item"], dict) else
                                                           {"item": r["item"]}, own, "behaviour.rows"))
                          if isinstance(r, dict) and "item" in r else r for r in bh["rows"]]
        m["behaviour"] = bh
    return m


def restamp(path):
    """Write the stored UUIDs into a built .hodmod as it is (its files unchanged): for the mods that need the dev game,
    a disc or a ROM to build."""
    import zipfile
    with zipfile.ZipFile(path) as z:
        m = json.loads(z.read("hodmod.json").decode("utf-8"))
        files = {n: z.read(n) for n in z.namelist() if n.startswith("files/") and not n.endswith("/")}
    data = hodmod.build_patch(stamp_uuids(m), files)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)
    if os.path.normcase(os.path.abspath(os.path.dirname(path))) == os.path.normcase(os.path.abspath(OUT)):
        shippedmods.note(OUT, hodmod.Patch(data).m)   # (Dana's, in DANA_OUT, are never recorded as shipped)
    return len(data)


DOJUTSU = "dojutsu-release-v2026.10.18"
WREXXIAL = "wrexxial-v0.3.1-9255d5a"
WREXXIAL_051 = "wrexxial-v0.5.1-f966936"   # (our source build, by its hash)
WREXXIAL_051_SETUP = "wrexxial-v0.5.1"       # (built by Wrexxial's setup on a player's PC, by its release tag)
WREXXIAL_060 = "wrexxial-v0.6.0-2d977c2"   # (v0.6.0: our source build, and as Wrexxial's setup builds it)
WREXXIAL_060_SETUP = "wrexxial-v0.6.0"

# ---------------------------------------------------------------- stage-list-99 sites
# (guest function, pattern = the instruction to change and the next one, n of m matches in the function, expect, write)
# for each build, from the research's scratch build (mkpatch.py) and checked again here against the exe.
SHIFT = 67 * 24   # (99 - 32) slots of 24 bytes: the fields after the slots move from +884..+923 to +2492..+2531


def load_research(path):
    doc = json.load(open(path))
    out = {}
    for t in doc["targets"]:
        out[t["build"]] = t["patches"]
    return out


def unique_pattern(e, rva, n_min=6, n_max=32):
    """A pattern starting at rva that matches exactly once in the exe's code (grown until it does)."""
    for n in range(n_min, n_max + 1):
        aob = list(e.read(rva, n))
        hits = []
        for _, va, vs, _r, _rs, x in e.sections:
            if x:
                hits += e.find(aob, va, va + vs)
                if len(hits) > 1:
                    break
        if hits == [rva]:
            return aob
    raise SystemExit("no unique pattern for rva %X" % rva)


def stage_list_99(dojutsu_exe, wrexxial_exe, research):
    groups = []
    for build, family, exe_path in ((DOJUTSU, "dojutsu", dojutsu_exe), (WREXXIAL, "wrexxial", wrexxial_exe)):
        e = Exe(exe_path)
        if e.build != build:
            raise SystemExit("%s is not %s (sha256 %s)" % (exe_path, build, e.sha256))
        writes = []
        for k, p in enumerate(research[build], 1):
            t = p["target"]
            rva = int(p["rva"], 16)
            expect, write = bytes.fromhex(p["expect"]), bytes.fromhex(p["write"])
            if e.read(rva, len(expect)) != expect:
                raise SystemExit("%s site %d: bytes at %X are not %s" % (build, k, rva, p["expect"]))
            if t["kind"] == "host-func":
                tgt = {"kind": "host-func", "guest_func": t["guest_func"], "aob": t["aob"], "occurrence": t["occurrence"],
                       "of": t["of"], "rva": {build: p["rva"]}}
                # the research's pattern must find this very site in this exe
                w = {"id": "x", "target": hodmod._target(tgt, "x", len(expect)), "expect": expect}
                got = hodmod.resolve_host(e, None, w)
                if got != rva:
                    raise SystemExit("%s site %d: pattern finds %X, not %X" % (build, k, got, rva))
            else:   # (Dojutsu's own C++ unlock hooks: no guest function) a pattern unique in the exe's code
                aob = unique_pattern(e, rva)
                tgt = {"kind": "host-aob", "aob": bytes(aob).hex(), "occurrence": 1, "of": 1, "rva": {build: p["rva"]}}
            writes.append({"id": "%02d" % k, "target": tgt, "expect": p["expect"], "write": p["write"],
                           "what": p["what"]})
        groups.append({"id": "chapter-select-" + family, "when": "early", "families": [family], "writes": writes})
    return {
        "format": "hodmod", "format_version": 1, "id": "stage-list-99", "version": 1,
        "title": "Chapter list: room for 99 stages",
        "summary": "The chapter-select screen holds 32 stages; this gives it room for 99, so more chapters can be "
                   "installed. Chapter numbers still end at 32 (the save has room for 32): stages past that share a "
                   "chapter number with another, and share its records (best time, high score) and default music. "
                   "Start the game from the Mod Loader whenever more than 32 stages are installed: without this patch "
                   "the game crashes at Select a Chapter.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "same-set", "touches": ["chapter-select-layout"], "needs": ["code-patch"],
        "loader": {"max_stages": 46, "max_packages": 63, "shared_chapters": True},
        "builds": [{"name": DOJUTSU, "family": "dojutsu", "tested": True},
                   {"name": WREXXIAL, "family": "wrexxial", "tested": False}],
        "groups": groups,
    }


# ---------------------------------------------------------------- charlotte-jump-kick: the sprite file
# The mod carries no game file: it carries this recipe, and the Mod Loader makes the extended p_tpf.opd from the
# player's own (hodlib/opd.py run_recipe); the result must be the file made here, byte for byte (its sha256).
# New frames 238-240: copies of her blown-back frames 139-141 with box 0 = hurt, box 1 = leg attack (pivot-relative
# x, y, w, h); new animations 53 and 54, as chosen in CHARLOTTE_DIVE_KICK.md section 3.
TPF = "data/opd/player/tpf/p_tpf.opd"
KICK_RECIPE = {
    "kind": "opd-append",
    "frames": [{"copy": 139, "boxes": [[-10, -42, 16, 20], [-7, -18, 14, 26]]},
               {"copy": 140, "boxes": [[-12, -38, 16, 18], [-5, -16, 18, 22]]},
               {"copy": 141, "boxes": [[-12, -38, 16, 18], [-5, -16, 18, 22]]}],
    "anims": [{"like": 25, "keys": [["new:0", 12]]},   # action 45 (straight down): the copy of 139 held
              # action 46 (diagonal): the copies of 140/141 alternating, timed like Soma's dive (his animation 40)
              {"like": 25, "frames": ["new:1", "new:2"],
               "timing_from": {"file": "data/opd/player/soma/p_soma.opd", "anim": 40}}],
}


def kick_opd(game_data):
    def read(rel):
        with open(os.path.join(game_data, *rel.split("/")), "rb") as f:
            return f.read()
    tpf = read(TPF)
    if (len(opd.records(tpf, "frame")), len(opd.records(tpf, "anim"))) != (238, 53):
        raise SystemExit("p_tpf.opd is not the game's own (%d frames, %d animations)" %
                         (len(opd.records(tpf, "frame")), len(opd.records(tpf, "anim"))))
    new, info = opd.build(tpf, KICK_RECIPE, read)
    assert info == {"frames": [238, 239, 240], "anims": [53, 54]}, info   # (on the game's own file)
    return tpf, new


CHARLOTTE_KICK_DIR = os.path.join(HERE, "modloader", "builtin", "charlotte-jump-kick")
CHARLOTTE_KICK_SCRIPT = "files/behaviour/jump_kick.lua"
CHARLOTTE_KICK_TESTED = {WREXXIAL_060}   # (version 6: the version 5 script, game-checked 2026-12-05 side by side with v4)


def charlotte_jump_kick(game_data):
    stock, new = kick_opd(game_data)
    # check the result with the editor's own reader
    tmp = os.path.join(os.environ.get("TEMP", HERE), "p_tpf_kick_check.opd")
    open(tmp, "wb").write(new)
    from hodlib.sprites import Opd
    o = Opd(tmp)
    os.remove(tmp)
    assert len(o.frames) == 241 and len(o.anims) == 55, (len(o.frames), len(o.anims))
    assert [f.hitboxes for f in o.frames[238:241]] == [[tuple(b) for b in f["boxes"]] for f in KICK_RECIPE["frames"]]
    assert o.anims[53].keys == [(238, 12)] and o.anims[54].keys[:2] == [(239, 5), (240, 5)]
    assert [len(f.parts) for f in o.frames[238:241]] == [len(f.parts) for f in o.frames[139:142]]
    with open(os.path.join(CHARLOTTE_KICK_DIR, "jump_kick.lua"), "rb") as f:
        files = {CHARLOTTE_KICK_SCRIPT: f.read()}
    # (version 5, 2026-12-05, Behaviour API follow-up A: a behaviour script instead of the memory writes of versions
    #  1-4. Her "may kick" answer through the engine's generic can_kick modifier; motions 45/46 through the block's
    #  "motions", written into each player's own motion table copy by the HoD proxy; the sprite recipe is unchanged)
    manifest = {
        "format": "hodmod", "format_version": 1, "id": "charlotte-jump-kick", "version": 7,   # (raise it with any change)
        "title": "Charlotte: dive kick",
        "summary": "Gives Charlotte a dive kick. Her character code has the dive kick every character has, switched off. "
                   "This switches it on and gives it frames of her "
                   "own (her knocked-back pose with a kick hitbox), in whatever costume she wears. In the air after a "
                   "double jump, hold Down and press Jump: she dives diagonally, or straight down with no direction "
                   "held; bouncing off an enemy gives her double jump back. Mods above this one that change her sprite "
                   "are built on. A behaviour script: nothing of her code is changed.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["behaviour", "file-overlay", "sprite-edit"],
        "options": [{"id": "frames", "label": "Kick frames", "default": "new",
                     "choices": [{"value": "new", "label": "Her own kick frames (an extended copy of her sprite file, made from yours)"},
                                 {"value": "slide", "label": "Her slide frames (a test: no game file changed)"}]}],
        # (versions 1-4 were tried in the game on the Dojutsu and Wrexxial builds; version 5, the script, not yet)
        "builds": [{"name": b, "family": "wrexxial", "tested": b in CHARLOTTE_KICK_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "overlays": [{"id": "frames", "build": KICK_RECIPE, "target": TPF, "enabled_if": "frames=new",
                      "expect_sha256": hashlib.sha256(stock).hexdigest(), "sha256": hashlib.sha256(new).hexdigest()}],
        # Her motion table (image 0x831B2390, 8 bytes a motion; each player's copy at entity+0x74) holds Jonathan's
        # animations 30 (a landing in her sprite) at 45, the straight-down kick, and 29 (her air book attack) at 46,
        # the diagonal one: they become the recipe's two new animations (53 and 54 on the game's own file), or her
        # slide (16) for the test choice.
        "behaviour": {"api": 1, "families": ["wrexxial"],
                      "scripts": [{"id": "jump-kick", "lua": CHARLOTTE_KICK_SCRIPT}],
                      "motions": [{"base": "charlotte", "action": 45,
                                   "anim": {"frames=new": {"overlay": "frames", "new_anim": 0}, "frames=slide": 16}},
                                  {"base": "charlotte", "action": 46,
                                   "anim": {"frames=new": {"overlay": "frames", "new_anim": 1}, "frames=slide": 16}}]},
        "groups": [],
    }
    return manifest, files


# ---------------------------------------------------------------- yoko-dive-kick: Charlotte's mod, for Yoko
# Yoko's module (official package 14) has the same jump kick as every character (TryJumpKick 8340D008, state 22),
# switched off the same way: ctrl vtable entry 150 (vt+0x258, image rva 0x2F08) points at her shared `li r3,0; blr`
# 8340CC28, and actions 45/46 hold two of her own animations (22: standing, 21: a crouching attack). Her module file
# is the one the recompiled code was made from (every vtable word is a recompiled function), so the words here are
# checked against the player's own file. Her `li r3,1; blr` is 8340B0F8. No straight-down leg pose in her sprite:
# both kicks use her spell-cast lunge (frames 100-102: one leg thrust down and forward, the body back; drawn from
# x -6..21, y -41..-4 about the pivot): box 0 the body (hurt), box 1 the leg (attack), reaching a little below her
# as Charlotte's does. Animation 8 (her fall, two frames) is the shape the new animations copy.
YOKO_OPD = "dlc:14/data/opd/player/yoko/p_yoko.opd"
YOKO_DLL = "dlc:14/data/player/dllYoko.dll"
YOKO_BOXES = [[-8, -42, 18, 22], [-2, -16, 24, 20]]
YOKO_KICK_RECIPE = {
    "kind": "opd-append",
    "frames": [{"copy": 100, "boxes": YOKO_BOXES}, {"copy": 101, "boxes": YOKO_BOXES},
               {"copy": 102, "boxes": YOKO_BOXES}],
    "anims": [{"like": 8, "keys": [["new:0", 12]]},   # action 45 (straight down): the copy of 100 held
              {"like": 8, "frames": ["new:1", "new:2"],   # action 46 (diagonal): 101/102 timed like Soma's dive
               "timing_from": {"file": "data/opd/player/soma/p_soma.opd", "anim": 40}}],
}
YOKO_VT150_RVA, YOKO_RET0, YOKO_RET1 = 0x2F08, 0x8340CC28, 0x8340B0F8
YOKO_ACT45_RVA, YOKO_ACT45, YOKO_ACT46 = 0x2318, 22, 21   # (her motion table at rva 0x21B0, 8 bytes per motion)


def yoko_dive_kick(exe, content):
    read, _stack = glyph_reader(exe, content)
    dll, sprite = read(YOKO_DLL), read(YOKO_OPD)
    if dll is None or sprite is None:
        raise SystemExit("the Yoko Belnades DLC (official package 14) is not installed")
    base = hodmod.MODULES["dllyoko.dll"][0]
    from hodlib import xexclone
    img = xexclone.unpack_bytes(dll, "dllYoko.dll")
    w = lambda rva: struct.unpack_from(">I", img, rva)[0]   # noqa: E731
    assert w(YOKO_VT150_RVA) == YOKO_RET0, "Yoko's ctrl vt+0x258 is %08X" % w(YOKO_VT150_RVA)
    assert (w(YOKO_RET0 - base), w(YOKO_RET0 - base + 4)) == (0x38600000, 0x4E800020), "8340CC28 is not li r3,0; blr"
    assert (w(YOKO_RET1 - base), w(YOKO_RET1 - base + 4)) == (0x38600001, 0x4E800020), "8340B0F8 is not li r3,1; blr"
    assert (w(YOKO_ACT45_RVA), w(YOKO_ACT45_RVA + 8)) == (YOKO_ACT45, YOKO_ACT46), "her actions 45/46 moved"
    if (len(opd.records(sprite, "frame")), len(opd.records(sprite, "anim"))) != (160, 40):
        raise SystemExit("p_yoko.opd is not the game's own (%d frames, %d animations)" %
                         (len(opd.records(sprite, "frame")), len(opd.records(sprite, "anim"))))
    new, info = opd.build(sprite, YOKO_KICK_RECIPE, read)
    assert info == {"frames": [160, 161, 162], "anims": [40, 41]}, info
    manifest = {
        "format": "hodmod", "format_version": 1, "id": "yoko-dive-kick", "version": 2,   # (raise it with any change)
        "title": "Yoko: dive kick",
        "summary": "Gives Yoko a dive kick. Her character code has the dive kick every character has, switched off. This switches "
                   "it on and gives it frames of her own (her spell-cast lunge, one leg thrust out, with a kick "
                   "hitbox), made from your copy of her sprite. In the air after a double jump, hold Down and press "
                   "Jump: she dives diagonally, or straight down with no direction held; bouncing off an enemy gives "
                   "her double jump back. Needs the Yoko Belnades DLC.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["memory-patch", "file-overlay", "sprite-edit"],
        "touches": ["dllYoko.vt+0x258", "dllYoko.actions[45]", "dllYoko.actions[46]"],
        "builds": [{"name": WREXXIAL_060, "family": "wrexxial", "tested": False},   # (not tried in the game yet)
                   {"name": WREXXIAL_060_SETUP, "family": "wrexxial", "tested": False}],
        "overlays": [{"id": "frames", "build": YOKO_KICK_RECIPE, "target": YOKO_OPD,
                      "expect_sha256": hashlib.sha256(sprite).hexdigest(), "sha256": hashlib.sha256(new).hexdigest()}],
        "groups": [{"id": "kick", "when": "module:dllYoko.dll", "families": ["wrexxial"],
                    "writes": [
                        {"id": "can-kick", "target": {"kind": "guest-module", "module": "dllYoko.dll",
                                                      "rva": "0x%X" % YOKO_VT150_RVA},
                         "value_kind": "u32be", "expect": "0x%08X" % YOKO_RET0, "write": "0x%08X" % YOKO_RET1,
                         "what": "ctrl vt+0x258 (may this character kick): her shared 'return 0' -> her 'return 1'"},
                        {"id": "act45", "target": {"kind": "guest-module", "module": "dllYoko.dll",
                                                   "rva": "0x%X" % YOKO_ACT45_RVA},
                         "value_kind": "u32be", "expect": YOKO_ACT45, "write": {"overlay": "frames", "new_anim": 0},
                         "what": "action 45 (straight-down kick): her standing animation 22 -> the recipe's first "
                                 "(40 on the game's own file)"},
                        {"id": "act46", "target": {"kind": "guest-module", "module": "dllYoko.dll",
                                                   "rva": "0x%X" % (YOKO_ACT45_RVA + 8)},
                         "value_kind": "u32be", "expect": YOKO_ACT46, "write": {"overlay": "frames", "new_anim": 1},
                         "what": "action 46 (diagonal kick): her crouching attack 21 -> the recipe's second (41 on "
                                 "the game's own file)"}]}],
    }
    return manifest, {}


# ---------------------------------------------------------------- charlotte-triple-jump: her jump count
# Her double jump is a yes/no byte (ctrl+598): TryDoubleJump (sub_831CB278) allows a jump while it is 0 or she is in
# water; the double jump's enter sets it to 1 (0 in water); landing, a new jump and the kick's bounce set it to 0
# (docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md). Versions 1-5 rewrote that code (x86 in her recompiled library). From
# version 6 (2026-12-05, Behaviour API follow-up A) it is a behaviour script on the engine's generic "air_jumps"
# modifier (spec "Equipment moves"), which counts her air-jump state's enters and frees the byte while the count is
# below 2; nothing of her code is changed.
CHARLOTTE_TJ_DIR = os.path.join(HERE, "modloader", "builtin", "charlotte-triple-jump")
CHARLOTTE_TJ_SCRIPT = "files/behaviour/triple_jump.lua"
TRIPLE_BUILDS = {   # build name -> its exe here (only Wrexxial's: Dojutsu's release is being dropped)
    WREXXIAL_060: r"recomps\wrexxial\game\harmonyrecomp.exe",
    WREXXIAL_060_SETUP: r"recomps\wrexxial\game_v060_tag\harmonyrecomp.exe",
    WREXXIAL_051: r"recomps\wrexxial\backup_v0.5.1_bin\harmonyrecomp.exe",
    WREXXIAL_051_SETUP: r"test_release\wrexxial-v0.5.1\HarmonyRecomp\harmonyrecomp.exe",
}
# (the builds the old code-rewrite versions were checked against; still the four Wrexxial builds other patches use)
CHARLOTTE_TJ_TESTED = {WREXXIAL_060}   # (version 7: the version 6 script, game-checked 2026-12-05 side by side with v5)


def charlotte_triple_jump():
    """(manifest, carried files)."""
    with open(os.path.join(CHARLOTTE_TJ_DIR, "triple_jump.lua"), "rb") as f:
        files = {CHARLOTTE_TJ_SCRIPT: f.read()}
    m = {
        "format": "hodmod", "format_version": 1, "id": "charlotte-triple-jump", "version": 8,   # (raise it with any change)
        "title": "Charlotte: triple jump",
        "summary": "Idea: Dana (Discord: danacrysalis) from the HarmonyRecomp Discord. Charlotte can jump twice in the "
                   "air instead of once: a jump and two more. Landing, a new jump, the dive kick's bounce and a swim "
                   "stroke in water give both back (with the Charlotte: dive kick mod, Down + Jump kicks once she has used an air "
                   "jump). A behaviour script on the HoD proxy's air jumps modifier: nothing of her code is changed. "
                   "Needs the HoD proxy that comes with these tools.",
        "author": "Dana (danacrysalis) for the idea, made by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["behaviour"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in CHARLOTTE_TJ_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "behaviour": {"api": 1, "families": ["wrexxial"],
                      "scripts": [{"id": "triple-jump", "lua": CHARLOTTE_TJ_SCRIPT}]},
        "groups": [],
    }
    return m, files


# ---------------------------------------------------------------- sound-heap: a bigger heap for music
# All game sound (effects, voices and the music banks, which are read whole into it) shares one heap that the boot
# function sub_82221030 allocates with XPhysicalAlloc(0x1000000) and describes to the sound heap's setup
# (sub_82590ED0) as {name, base, size}; nothing else knows its size (docs/research/SOUND_HEAP.md). In the host code
# both 0x1000000s are immediates of their own: the size the guest stores at 0x8291E35C (folded into a constant
# store, so it is the byte-swapped 0x00000001) and the size passed to XPhysicalAlloc (the guest's r3).
# Sizes offered (MiB; the format allows 8 choices). The ceiling is the game's 512 MiB of guest physical memory, which
# the heap shares with everything a stage loads (textures, models). About 99 MiB of it is already taken when the heap
# is made (a dump has the stock heap at 0xF89FC000, below the 4 KB view's end 0xFFD00000; allocations go top-down) and
# the bottom 16 MiB is the GPU's, so about 394 MiB is free for it then, and whatever the heap takes is gone for stages:
# 256 MiB would leave about 138 MiB, and crashed chapter 6 in the game (2026-11-22): 192 is the largest choice. The console kept part of its 512 MB for the system, which the recomp gives to the
# game, so a small step up (+16 MiB) should stay inside what the game had; above that a choice is marked experimental until a stage's own use has
# been measured in the game (SOUND_HEAP.md sections 2.4 and 6). Every size changes one byte of each write.
SOUND_HEAP_MIB = (32, 48, 64, 96, 128, 160, 192)
SOUND_HEAP_SAFE_MIB = 32            # (the largest size not marked experimental)
SOUND_HEAP_SIZES = {str(m): m << 20 for m in SOUND_HEAP_MIB}   # option value -> heap size in bytes
SHIPPED_BGM_MAX = 5138432           # (tools/import_music.py: the largest shipped stage music bank, fits the stock heap)


def sound_heap_label(mib):
    """A choice's label: the size, the music it holds (all the extra goes to music: SOUND_HEAP.md section 5)."""
    music = SHIPPED_BGM_MAX + ((mib - 16) << 20)
    mins = (music - 0x800) / (44100 * 4) / 60
    return "%d MiB: music up to %d MB (%s min at CD quality)%s" % (
        mib, round(music / 1e6), ("%.0f" if mins >= 10 else "%.1f") % mins,
        ", experimental" if mib > SOUND_HEAP_SAFE_MIB else "")
SOUND_HEAP_WRITES = [
    # (id, pattern, offset, expect, write for a size, what). Written in this order: the allocation runs after the
    # stored size in the game's code, so with the allocation's size written first, a write landing while the game is
    # booting can only give a heap bigger than the size it is told (wasted, harmless), never the other way round.
    ("alloc", "48 c7 07 00 00 00 01 b8 e4 17 22 82", 3, "00000001", lambda n: n.to_bytes(4, "little").hex(),
     "XPhysicalAlloc size (guest r3 at 0x822217DC): 0x1000000 -> the chosen size"),
    ("size", "b8 5c e3 91 82 c7 04 06 01 00 00 00", 8, "01000000", lambda n: n.to_bytes(4, "big").hex(),
     "heap size the sound heap is told (guest stw to 0x8291E35C, big-endian): 0x1000000 -> the chosen size"),
]
SOUND_HEAP_BUILDS = TRIPLE_BUILDS   # (the same four Wrexxial builds)
# (tried in the game 2026-11-22 on our v0.6.0 source build: 32 loads a 10.6 MB track with Charlotte's voices; 128
# and 192 run chapter 6; 256 crashed chapter 6 about 10 s into the stage, twice, and was dropped)
SOUND_HEAP_TESTED = {WREXXIAL_060, WREXXIAL_060_SETUP}   # (the release-tagged build: 2026-11-29, with the object memory runs)


def sound_heap():
    rvas = {wid: {} for wid, *_ in SOUND_HEAP_WRITES}
    for build, rel in SOUND_HEAP_BUILDS.items():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            print("  (no %s here: no offset for it, its patterns still find the places)" % build)
            continue
        e = Exe(path)
        rng = e.func_bounds(0x82221030)
        for wid, aob, off, expect, _write, _what in SOUND_HEAP_WRITES:
            hits = e.find(hodmod._aob(aob, wid), *rng)
            assert len(hits) == 1, (build, wid, len(hits))
            rva = hits[0] + off
            assert e.read(rva, 4) == bytes.fromhex(expect), (build, wid)
            rvas[wid][build] = "0x%X" % rva
    writes = [{"id": wid, "what": what, "expect": expect,
               "write": {"size=" + k: write(n) for k, n in SOUND_HEAP_SIZES.items()},
               "target": {"kind": "host-func", "guest_func": "0x82221030", "aob": aob.replace(" ", ""),
                          "occurrence": 1, "of": 1, "offset": off, "rva": rvas[wid]}}
              for wid, aob, off, expect, write, what in SOUND_HEAP_WRITES]
    obj_option, obj_group = object_heap_parts()
    ft_option, ft_group = file_table_parts()
    return {
        "format": "hodmod", "format_version": 1, "id": "sound-heap", "version": 5,   # (raise it with any change; 2: 256 MiB dropped after the game tests; 3: object memory joined it; 4: tested on the release-tagged build; 5: the file table joined it, from the HoD proxy)
        "title": "Bigger sound and object memory",
        "summary": "Three memory limits, each set on its own. Sound (effects, voices, music) shares 16 MiB, so "
                   "imported music had to be short: this makes it 32 to 192 MiB, the extra all for music. Objects "
                   "(enemies, gimmicks, shots, drops) share 24 MiB, and a stage that needs more crashes as it loads: "
                   "this makes it 32, 48 or 64 MiB. The game holds 2048 loaded files, and mods' art past that is "
                   "skipped: this makes it 8192. Experimental above 32 MiB of sound and for more objects. It changes "
                   "numbers in the game's code as it starts (Wrexxial's builds): start the game from the Mod Loader.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe", "needs": ["code-patch"],
        "touches": ["sound-heap-size", "object-heap-size", "file-table-size"],
        "options": [{"id": "size", "label": "Sound memory", "default": "32",
                     "choices": [{"value": str(m), "label": sound_heap_label(m)} for m in SOUND_HEAP_MIB]}, obj_option, ft_option],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in SOUND_HEAP_TESTED} for b in SOUND_HEAP_BUILDS],
        "groups": [{"id": "sound-heap", "when": "early", "families": ["wrexxial"], "writes": writes,
                    # (the heap descriptor's size, in zero-filled data: the boot code stores it just before it
                    # allocates the heap, so once it is set these writes come too late to change anything)
                    # (once set it holds exactly the "size" write's bytes; the heap's base follows at once, or stays 0
                    # when the game could not get that much memory)
                    "late_if_set": {"guest": "0x8291E35C", "size": 4, "what": "its sound memory", "equals": "size",
                                    "then_nonzero": "0x8291E358",
                                    "fail": "the game could not get that much sound memory, so it has no sound (or hangs while starting): "
                                            "choose a smaller size and start the game again"}}, obj_group, ft_group],
    }


# ---------------------------------------------------------------- object memory (part of sound-heap): busy stages
# Stage objects (enemies, gimmicks, block grids, shots, drops) come from the game's 24 MiB general heap (kt_dlheap at
# 0x8291A0B0, allocator table slot +0x2C). The boot code sub_82220BD8 makes it with sub_825C30F0(heap, 0x1800000), and
# that one register is the request, the dlmalloc segment and the size it records (docs/research/OBJECT_HEAP.md). The
# memory is malloc'd from the guest's virtual 64 KB-page range, not the 512 MiB physical pool, so a bigger heap takes
# nothing from textures or the sound heap. In the host code the size is the immediate of `mov qword [ctx.r4]`.
OBJECT_HEAP_MIB = (32, 48, 64)
OBJECT_HEAP_STOCK_MIB = 24
OBJECT_HEAP_FREE_STOCK = 18394432   # (static/enemy_costs.json free_after_empty_stage: the stock heap after an empty stage)
OBJECT_HEAP_SIZES = {str(m): m << 20 for m in OBJECT_HEAP_MIB}
OBJECT_HEAP_GUEST = 0x8291A0B0      # (the heap object: +0x0C its size, +0x24 its base, both zero until the ctor sets them)


def object_heap_label(mib):
    free = OBJECT_HEAP_FREE_STOCK + ((mib - OBJECT_HEAP_STOCK_MIB) << 20)
    return "%d MiB: about %.1f MB for a stage's objects (the game has 18.4), experimental" % (mib, free / 1e6)
OBJECT_HEAP_WRITES = [
    # (id, pattern, offset, expect, write for a size, what): anchored on the heap's guest address (ctx.r29 = 0x8291A0B0)
    ("size", "48 c7 87 e8 00 00 00 b0 a0 91 82 48 c7 47 20 00 00 80 01", 15, "00008001",
     lambda n: n.to_bytes(4, "little").hex(),
     "object heap size (guest r4 at 0x82220E20, the heap ctor's size): 0x1800000 -> the chosen size"),
]
OBJECT_HEAP_BUILDS = TRIPLE_BUILDS
OBJECT_HEAP_TESTED = {WREXXIAL_060, WREXXIAL_060_SETUP}   # (tried in the game 2026-11-29 on copies of both v0.6.0 builds:
# 160 bone pillars crash at the stock 24 MiB and load at 32; 50 fifteen-segment pillars crash at 48 and load at 64)


def object_heap_parts():
    """The object memory part of the sound-heap mod ("Bigger sound and object memory"): its option and its group. The
    game's own 24 MiB is a choice too, the default: the write has no value for it, so nothing is written then."""
    rvas = {wid: {} for wid, *_ in OBJECT_HEAP_WRITES}
    for build, rel in OBJECT_HEAP_BUILDS.items():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            print("  (no %s here: no offset for it, its pattern still finds the place)" % build)
            continue
        e = Exe(path)
        rng = e.func_bounds(0x82220BD8)
        for wid, aob, off, expect, _write, _what in OBJECT_HEAP_WRITES:
            hits = e.find(hodmod._aob(aob, wid), *rng)
            assert len(hits) == 1, (build, wid, len(hits))
            rva = hits[0] + off
            assert e.read(rva, 4) == bytes.fromhex(expect), (build, wid)
            rvas[wid][build] = "0x%X" % rva
    writes = [{"id": wid, "what": what, "expect": expect,
               "write": {"objects=" + k: write(n) for k, n in OBJECT_HEAP_SIZES.items()},
               "target": {"kind": "host-func", "guest_func": "0x82220BD8", "aob": aob.replace(" ", ""),
                          "occurrence": 1, "of": 1, "offset": off, "rva": rvas[wid]}}
              for wid, aob, off, expect, write, what in OBJECT_HEAP_WRITES]
    option = {"id": "objects", "label": "Object memory", "default": str(OBJECT_HEAP_STOCK_MIB),
              "choices": [{"value": str(OBJECT_HEAP_STOCK_MIB), "label": "%d MiB: the game's own (18.4 MB for a stage's objects)"
                           % OBJECT_HEAP_STOCK_MIB}] +
                         [{"value": str(m), "label": object_heap_label(m)} for m in OBJECT_HEAP_MIB]}
    group = {"id": "object-heap", "when": "early", "families": ["wrexxial"], "writes": writes,
             # (the heap's size field, zero in the xex image: the ctor sets it right after allocating, so once
             # it is set the write comes too late. No "equals": the write is a little-endian immediate, the
             # guest stores the size big-endian, and the loader compares raw bytes. The base, +0x24, stays 0
             # when the game could not get that much memory.)
             "late_if_set": {"guest": "0x%X" % (OBJECT_HEAP_GUEST + 0x0C), "size": 4,
                             "what": "its object memory",
                             "then_nonzero": "0x%X" % (OBJECT_HEAP_GUEST + 0x24),
                             "fail": "the game could not get that much object memory, so it will crash: choose a "
                                     "smaller size and start the game again"}}
    return option, group


# ---------------------------------------------------------------- file table (part of sound-heap): room for mod art
# The game keeps every file it has loaded (sprites, collision, sounds, data) in one table, gc::kFileManager at
# 0x8291D9E8, made once by the boot setup sub_82221030 with a fixed count (`li r4, 0x800` at 0x822210EC, read only by
# its constructor sub_825B45E0: records found by s32 index and two growing hash maps, nothing compares with 0x800). With
# none free sub_825B5568 writes record -1, so the behaviour engine's guard (bh_art.h) skips mod sprites near the end.
# Both record vectors (0x34 + 0x90 bytes a record) come from heap A (kt_dlheap 0x8291A148, allocator slot +0x20), made
# 4 MiB by sub_82220BD8 (`lis r4, 0x40` at 0x82220E04; the same heap constructor as the object heap, CRT malloc, not
# the 512 MiB pool). 8192 records take 1.53 MiB (stock 392 KiB), so heap A goes to 8 MiB: both writes or neither (a
# bigger count without the bigger heap could fail its allocation). sub_82221030 calls sub_82220BD8 first, so heap A is
# made before the table: the group's late check is heap A's size field. (T-api-file-table-raise.)
FILE_TABLE_STOCK = 2048
FILE_TABLE_NEW = 8192
FILE_TABLE_HEAP_A = 0x8291A148      # (the heap object: +0x0C its size, +0x24 its base, both zero until the ctor sets them)
FILE_TABLE_WRITES = [
    # (id, guest function, pattern, offset, expect, write, what). In the game's order: heap A is made first.
    ("heap-a", 0x82220BD8, "48 c7 47 20 00 00 40 00 48 c7 07 48 a1 91 82", 4, "00004000", (8 << 20).to_bytes(4, "little").hex(),
     "heap A size (guest r4 at 0x82220E04, where the file table's records live): 4 MiB -> 8 MiB"),
    ("records", 0x82221030, "48 c7 47 20 00 08 00 00 b8 f4 10 22 82", 4, "00080000", FILE_TABLE_NEW.to_bytes(4, "little").hex(),
     "file table records (guest r4 at 0x822210EC, sub_825B45E0's count): 2048 -> 8192"),
]
FILE_TABLE_BUILDS = TRIPLE_BUILDS
# (offline only so far, game check owed: C-api-sprite-total, kit work/hodsense_1206/kits/sprite_total.json; the mod's
# "tested" flags are its sound and object memory's)


def file_table_parts():
    """The file table part of the sound-heap mod: its option ("files": 2048, the game's, writes nothing; 8192, the
    default, writes both) and its group."""
    rvas = {wid: {} for wid, *_ in FILE_TABLE_WRITES}
    for build, rel in FILE_TABLE_BUILDS.items():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            print("  (no %s here: no offset for it, its patterns still find the places)" % build)
            continue
        e = Exe(path)
        for wid, func, aob, off, expect, _write, _what in FILE_TABLE_WRITES:
            hits = e.find(hodmod._aob(aob, wid), *e.func_bounds(func))
            assert len(hits) == 1, (build, wid, len(hits))
            rva = hits[0] + off
            assert e.read(rva, 4) == bytes.fromhex(expect), (build, wid)
            rvas[wid][build] = "0x%X" % rva
    writes = [{"id": wid, "what": what, "expect": expect, "write": {"files=%d" % FILE_TABLE_NEW: write},
               "target": {"kind": "host-func", "guest_func": "0x%X" % func, "aob": aob.replace(" ", ""),
                          "occurrence": 1, "of": 1, "offset": off, "rva": rvas[wid]}}
              for wid, func, aob, off, expect, write, what in FILE_TABLE_WRITES]
    option = {"id": "files", "label": "File table", "default": str(FILE_TABLE_NEW),
              "choices": [{"value": str(FILE_TABLE_STOCK), "label": "%d files: the game's own (mod art past it is skipped)"
                           % FILE_TABLE_STOCK},
                          {"value": str(FILE_TABLE_NEW), "label": "%d files: room for mods' art (4 MiB more PC memory)"
                           % FILE_TABLE_NEW}]}
    group = {"id": "file-table", "when": "early", "families": ["wrexxial"], "writes": writes,
             # (heap A's size field, zero in the xex image: its ctor sets it before the table is made, so once it is
             # set both writes come too late; no "equals": little-endian immediate, big-endian field. The base, +0x24,
             # stays 0 when the game could not get the memory.)
             "late_if_set": {"guest": "0x%X" % (FILE_TABLE_HEAP_A + 0x0C), "size": 4,
                             "what": "its file table",
                             "then_nonzero": "0x%X" % (FILE_TABLE_HEAP_A + 0x24),
                             "fail": "the game could not get the file table's memory, so it will crash: choose 2048 "
                                     "files and start the game again"}}
    return option, group


# ---------------------------------------------------------------- collision-shapes: half and quarter blocks
COLLISION_SHAPES_TESTED = {WREXXIAL_060}   # (tried in the game 2026-11-22 on our v0.6.0 source build, proxy bd4ff976;
# the release-tagged build, which setup installs make, is not yet)


# Jump Boots (version 6, user 2026-11-30): a pickup a level places with setItem (the editor's item pickers list it
# while this mod is on). A consumable lying in a stage is used the moment it is touched (docs/research/ITEM_EVENTS_RE.md
# §3.2); the mod's script answers the HoD proxy's pickup event for it and doubles that player's jump height for the
# rest of the stage. The item is a blank consumable row (no native effect) numbered by the Mod Loader; its icon (ours:
# builtin/jump-boots/draw_icon.py) goes into free cell 120 of the player's own item icon sheet (item-icon-art), and the
# row's icon word (game record +48, table-row +52) names that cell. Not sold in the shop, never in chests.
# On in the default build since the release that ships the HoD proxy with the behaviour engine and the pickup event
# (2026-12-01): with a script inside, the whole mod is incompatible with a proxy that lacks the engine.
# Speed Boots (user 2026-11-30) are the Jump Boots' twin and ride the same switch (and --speed-boots, the same thing):
# builtin/speed-boots/speed_boots.lua adds the "speed" modifier at x2 (walking speed 100 -> 200 %) for 10 seconds,
# the item is a second blank consumable (tested index 65), and its icon (red arrows forward, speed-boots/draw_icon.py)
# goes into cell 121 of the same item-icon-art overlay as the Jump Boots' (its second drawing, resrecipes ITEM_DRAWING2).
JUMP_BOOTS_IN_MOD = True
JUMP_BOOTS_DIR = os.path.join(HERE, "modloader", "builtin", "jump-boots")
JUMP_BOOTS_ICON_CELL = 120
JUMP_BOOTS_ICON = "files/jump-boots/jump_boots_icon.png"
JUMP_BOOTS_SCRIPT = "files/behaviour/jump_boots.lua"
SPEED_BOOTS_DIR = os.path.join(HERE, "modloader", "builtin", "speed-boots")
SPEED_BOOTS_ICON_CELL = 121
SPEED_BOOTS_ICON = "files/speed-boots/speed_boots_icon.png"
SPEED_BOOTS_SCRIPT = "files/behaviour/speed_boots.lua"
JUMP_BOOTS_ICON_PARAMS = {"files": {"item_icon.png": JUMP_BOOTS_ICON, "item_icon2.png": SPEED_BOOTS_ICON},
                          "sheet": "item", "cell": JUMP_BOOTS_ICON_CELL, "cell2": SPEED_BOOTS_ICON_CELL}   # (both boots' icons)
JUMP_BOOTS_ITEM = {
    "id": "jump-boots", "kind": "consumable", "tested_index": 64, "blank": True,
    "set": [[0x34, "u16", JUMP_BOOTS_ICON_CELL]],   # (the icon word: game record +48)
    "text": {"en": ["Jump Boots", "Doubles your jump height\nfor 10 seconds."],
             "de": ["Sprungstiefel", "Verdoppelt die Sprunghöhe\nfür 10 Sekunden."],
             "es": ["Botas de salto", "Duplica la altura del salto\ndurante 10 segundos."],
             "fr": ["Bottes de saut", "Double la hauteur des sauts\npendant 10 secondes."],
             "it": ["Stivali del salto", "Raddoppia l'altezza del salto\nper 10 secondi."],
             "ja": ["ジャンプブーツ", "１０秒間\nジャンプの高さが２倍になる"]}}


SPEED_BOOTS_ITEM = {
    "id": "speed-boots", "kind": "consumable", "tested_index": 65, "blank": True,
    "set": [[0x34, "u16", SPEED_BOOTS_ICON_CELL]],
    "text": {"en": ["Speed Boots", "Doubles your walking speed\nfor 10 seconds."],
             "de": ["Geschwindigkeitsstiefel", "Verdoppelt das Lauftempo\nfür 10 Sekunden."],
             "es": ["Botas de velocidad", "Duplica la velocidad al andar\ndurante 10 segundos."],
             "fr": ["Bottes de vitesse", "Double la vitesse de marche\npendant 10 secondes."],
             "it": ["Stivali della velocità", "Raddoppia la velocità di camminata\nper 10 secondi."],
             "ja": ["スピードブーツ", "１０秒間\n歩く速さが２倍になる"]}}


def jump_boots_files():   # (the Jump Boots' and the Speed Boots' icons and scripts)
    out = {}
    for d, name, key in ((JUMP_BOOTS_DIR, "jump_boots_icon.png", JUMP_BOOTS_ICON),
                         (JUMP_BOOTS_DIR, "jump_boots.lua", JUMP_BOOTS_SCRIPT),
                         (SPEED_BOOTS_DIR, "speed_boots_icon.png", SPEED_BOOTS_ICON),
                         (SPEED_BOOTS_DIR, "speed_boots.lua", SPEED_BOOTS_SCRIPT)):
        with open(os.path.join(d, name), "rb") as f:
            out[key] = f.read()
    return out


def jump_boots_overlay(read, files):
    """The item-icon-art overlay (the player's item icon sheet with the boots in their cell), on the player's files."""
    from hodlib import resrecipes
    outputs, _inputs = resrecipes.made("item-icon-art", JUMP_BOOTS_ICON_PARAMS, None, read, files=files)
    (name, made), = outputs.items()
    target = resrecipes.output("item-icon-art", JUMP_BOOTS_ICON_PARAMS, name)[1]
    src = read(target)
    if src is None:
        raise SystemExit("the game's %s is not here" % target)
    return {"id": "jump-boots-icon", "target": target,
            "build": {"kind": "item-icon-art", "params": JUMP_BOOTS_ICON_PARAMS, "output": name},
            "expect_sha256": hashlib.sha256(src).hexdigest(), "sha256": hashlib.sha256(made).hexdigest()}


# Engine kinds (version 7, plan COMPILED_MODS_TO_LUA_PLAN.md §3.1, spec v0.28): the six blocks and the HIDE / AUTO /
# DOOR mirror tags become markup in the behaviour block (hodlib/kinds.py ELEF_SHAPES / ELEF_TAGS), the features
# collision-shapes / hidden-warp go. Same id and UUID, so chapters that need the mod keep resolving. On in the default
# build since the release that ships the kinds proxy (kinds.PROXY_MARK, "hodkinds 1"; 2026-12-01): the Mod Loader
# refuses a start with kinds on a proxy without it.
KINDS_IN_MOD = True


def collision_shapes(exe, content=None, jump_boots=JUMP_BOOTS_IN_MOD, kinds_markup=KINDS_IN_MOD):
    """(manifest, carried files); with Jump Boots, its icon overlay is made on the player's own item icon sheet."""
    if not jump_boots:
        return collision_shapes_manifest(None, kinds_markup), None
    read, _stack = glyph_reader(exe, content)
    files = jump_boots_files()
    if kinds_markup:
        files.update(music_zones_files())
    return collision_shapes_manifest(jump_boots_overlay(read, files), kinds_markup), files


def music_zones_files():   # (the music zones' script: folded in from the Music zones game mod, 2026-12-06)
    with open(os.path.join(MUSIC_ZONES_DIR, "music_zones.lua"), "rb") as f:
        return {MUSIC_ZONES_SCRIPT: f.read()}


def collision_shapes_manifest(icon, kinds_markup=KINDS_IN_MOD):
    """The manifest; with the Jump Boots icon overlay (jump_boots_overlay; tests pass their own), Jump Boots too
    (version 6); with None, the mod as it was (version 5). kinds_markup: the blocks and mirror tags as engine kinds
    (version 7 without Jump Boots, 8 with them) instead of the HoD proxy features."""
    m = {
        "format": "hodmod", "format_version": 1, "id": "collision-shapes", "version": 7,   # (raise it with any change)
        "title": "Enhanced Level Editor Features",   # (was "Extended collision (half and quarter blocks)" to version 2)
        "summary": "What the level editor's extras need. Extended collision: half blocks (left or right half of a "
                   "cell) and quarter blocks (8 by 8 px), run by the HoD proxy. Hidden warp mirrors: mirrors that "
                   "warp but are not drawn (doors, teleporters). Jump Boots, Speed Boots: pickups; each doubles "
                   "jump height, or walking speed, for 10 seconds. Several bosses: Target tags and enemies that "
                   "must all be beaten before the stage clears. Only in games started from the Mod Loader or "
                   "Play. Needs Wrexxial v0.6.0. Extended collision suggested by 尺🝗ᗪ尺ㄩ爪 (Discord: redrum0127).",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["collision-shapes", "hidden-warp", "item-slots", "behaviour", "file-overlay", "sprite-edit"],
        "touches": ["collision-checks"],
        # (the builds the HoD proxy's part runs on: it checks their collision code and stays off on any other)
        "builds": [{"name": b, "family": "wrexxial", "tested": b in COLLISION_SHAPES_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "item_slots": [JUMP_BOOTS_ITEM, SPEED_BOOTS_ITEM],
        "overlays": [icon],
        "behaviour": {"api": 1, "scripts": [{"id": "jump-boots", "lua": JUMP_BOOTS_SCRIPT},
                                            {"id": "speed-boots", "lua": SPEED_BOOTS_SCRIPT}],
                      "items": {"boots": {"item": "jump-boots"}, "speed-boots": {"item": "speed-boots"}},
                      "families": ["wrexxial"]},
        "features": [{"id": "collision-shapes", "families": ["wrexxial"]},
                     {"id": "hidden-warp", "families": ["wrexxial"]}],   # (hodmod.OPTIONAL_FEATURES)
        "groups": [],
    }
    if icon is None:   # (no Jump Boots: version 5 as released)
        for k in ("item_slots", "overlays", "behaviour"):
            del m[k]
        m["needs"] = ["collision-shapes", "hidden-warp"]
        m["version"] = 5
        m["summary"] = ("What the level editor's extras need. Extended collision: half blocks (the left or right half "
                        "of a cell) and quarter blocks (8 by 8 px), run by the HoD proxy with its own floor, wall "
                        "and ceiling checks (compared with the game's when it starts; off if they differ). Hidden "
                        "warp mirrors: mirrors that warp but are not drawn (custom doors, teleporters). Only in "
                        "games started from the Mod Loader or Play; other stages don't change. Needs Wrexxial "
                        "v0.6.0. Extended collision suggested by 尺🝗ᗪ尺ㄩ爪 (Discord: redrum0127).")
    if kinds_markup:
        from hodlib import kinds
        del m["features"]
        m["needs"] = [n for n in m["needs"] if n not in kinds.LEGACY_FEATURES]
        if "behaviour" not in m["needs"]:
            m["needs"].append("behaviour")
        bh = m.setdefault("behaviour", {"api": 1, "families": ["wrexxial"]})
        bh["collision_shapes"] = [dict(s) for s in kinds.ELEF_SHAPES]
        bh["gimmick_tags"] = [dict(t) for t in kinds.ELEF_TAGS]
        # (Custom time limit and Music zones, folded in 2026-12-06, in the build that ships (with the boots): the Mod
        # Loader's stage-time watcher sets a chapter's own time limit as its stages start; the music-zones script
        # switches the music in a level's zones)
        if icon is not None:
            from hodlib import musiczones
            m["needs"].append("stage-time")
            m["touches"] = m["touches"] + ["stage-time-limit", "stage-music"]
            m["stage_time"] = {"families": ["wrexxial"]}
            bh.setdefault("scripts", []).append({"id": "music-zones", "lua": MUSIC_ZONES_SCRIPT})
            bh.setdefault("data", {})["zones"] = {"computed": musiczones.COMPUTED}
        m["version"] = 11 if icon is not None else 8   # (9: one-way walls, ceiling, floor, player-only stairs: kinds 4;
        #  10: the SWON mirror tag, off until switched on, ENEMY_GATES.md; 11: Custom time limit and Music zones in)
        m["summary"] = ("The level editor's extras (engine kinds). Collision shapes: half and quarter "
                        "blocks. Warp mirror tags: not drawn (HIDE), warp on touch (AUTO), Enter prompt (DOOR), off "
                        "until switched on (SWON)." + (
                            " Jump Boots, Speed Boots: pickups, jump height or speed x2 for 10 s."
                            if icon is not None else "") +
                        " Time limit: a level's own (%d-%d min instead of 30:00), set as its stages start: keep the "
                        "Mod Loader open. Music zones: places that switch the music when walked into. Only in games "
                        "started from the Mod Loader or Play. Needs Wrexxial v0.6.0 and a HoD proxy with engine kinds. "
                        "Extended collision suggested by 尺🝗ᗪ尺ㄩ爪 (Discord: redrum0127)." % (stagetime.MIN_MINUTES,
                                                                                         stagetime.MAX_MINUTES))
    return m


# ---------------------------------------------------------------- glyphs: Refectio + Arma Custos (CVHDmods port)
# DanaCrysalis's two Order of Ecclesia glyphs for Shanoa (CVHDmods mods/glyphs, with Dana's permission; design review
# docs/research/GLYPHS_PORT.md). The glyphs are data: two glyph rows cloned from Luminatio's (official package 07)
# with Dana's values, their text, and chest entries in Chapter 7 (official package 01); the HoD proxy's hub features
# refectio and arma-custos do what a cast does. No package (user 2026-11-23). Since version 5 the two glyphs are
# items (hodlib/itemslots.py, docs/research/ITEM_SLOTS_SPEC.md): the Mod Loader gives them their numbers at each start
# and makes their table (a new glyphset_dlcNN.dat in an installed official package with no glyph table) and their text
# in that package's banks; the chests and the features' glyph_index name them. The mod carries only recipes, Dana's
# numbers and text, and the sha256 of the files it was made from.
GLYPH_SOURCE = "dlc:07/data/item/glyphset_dlc07.dat"   # (Luminatio's one-row table)
GLYPH_FIRST = 8            # (the indexes the mod was made and tested with, Dana's: Refectio 8, Arma Custos 9; the
#                            loader's registry starts with them, itemslots.SEED)
GLYPH_CATEGORY = 9         # (chest category of glyphs)
GLYPH_LANGS = ("de", "en", "es", "fr", "it", "ja")
# Luminatio's row as Dana checks it (offsets from the row's start, file +16): its first word 0 (so rows one after another
# read the same), text 0/0, Shanoa only (mask 0x20), the glyph icon 26, Luminatio's cast motion 111.
LUMINATIO_CHECK = [[0x00, "u32", 0], [0x04, "u32", 0], [0x08, "u32", 0], [0x2E, "u32", 0x20], [0x32, "u16", 26],
                   [0x38, "u16", 111]]
# Dana's config: mods/glyphs/config/refectio.json, arma_custos.json (power: s16, negative heals)
REFECTIO = {"power_l1": -60, "power_max": -150, "mp": 40, "rarity": 4,
            "text": {"en": ["Refectio", "Slowly restores HP over\n20 seconds."],
                     "de": ["Refectio", "Regeneriert 20 Sekunden lang\nnach und nach HP."],
                     "es": ["Refectio", "Restablece poco a poco el\nPoder Sanador durante 20 s."],
                     "fr": ["Refectio", "Restaure peu à peu les PV\npendant 20 secondes."],
                     "it": ["Refectio", "Ripristina gradualmente i PS\nper 20 secondi."],
                     "ja": ["レフェクティオ", "20秒かけて少しずつ\nダメージを回復する印術"]}}
ARMA_CUSTOS = {"power_l1": 0, "power_max": 0, "mp": 80, "rarity": 4,
               "text": {"en": ["Arma Custos", "The third head of Cerberus raises\nSTR for 60 s, more at low HP."],
                        "de": ["Arma Custos", "Der dritte Kopf des Zerberus erhöht\n60 Sek. lang STR, mehr bei wenig HP."],
                        "es": ["Arma Custos", "La tercera cabeza de Cerbero\naumenta la FZA 60 s, más si\nqueda poco Poder Sanador."],
                        "fr": ["Arma Custos", "La troisième tête de Cerbère\naugmente FOR 60 s, plus si\nles PV sont bas."],
                        "it": ["Arma Custos", "La terza testa di Cerbero aumenta\nFOR per 60 s, di più con pochi PS."],
                        "ja": ["アルマ・クストス", "６０秒間ＳＴＲアップ\nＨＰが少ないほど効果大"]}}
# Chests: Refectio in Chapter 7's 5 purple chests (style 5) and its boss chest (style 4), Normal and Hard; Arma Custos
# drops from Cerberus's boss chest in Dana's Catacombs, which we don't have: instead Chapter 7's boss chest. A chest
# entry's chance counts in thousandths: the game multiplies it by 10 (sub_823AA600: mulli r11,r11,10) and rolls out of
# max(total weight, 10000), before luck (docs/research/CHEST_POOLS.md section 2). Dana's numbers (refectio.json 300 and
# 1000; Cerberus 2500) were written as if the roll used them raw ("300 is about 3%"), which made them ten times as
# likely: here they are the chances Dana meant, 30 (3% a purple chest), 100 (10% a boss chest) and 50 for Arma Custos
# (5% a boss chest). The roll filters by character, so only Shanoa gets either.
CH7_SETS = ("dlc:01/data/stage/stage00_04_set.dat", "dlc:01/data/stage/stage00_04_set_hard.dat")
GLYPH_CHESTS = [(5, 5, [("refectio", 30)]), (4, 1, [("refectio", 100), ("arma-custos", 50)])]   # (style, chests, adds:
# items by name, numbered by the Mod Loader: hodlib/itemslots.py)
# The proxy features' settings, as Dana's config (glyphs.h reads them): refectio.json / arma_custos.json, the art's
# frame layout (refectio_fx.py, arma_custos.py: the art recipes check it, hodmod._glyph_layouts) and how it is drawn
# (refectio.json "fx", arma_custos.json "head" and arma_custos.py's HEAD_LOOP, HEAD_STEP, kRingStep 2, kRingBDelay 4)
REFECTIO_SETTINGS = dict({"glyph_index": {"item": "refectio"}, "ticks": 20, "tick_seconds": 1.0}, **ooe_glyphs.REFECTIO_LAYOUT,
                         ring_step_frames=2, wisp_step_frames=3, ring_b_delay_frames=2, wisp_every_frames=4,
                         ring_offset_y=-6, wisp_offset_y=4, wisp_spread_x=8, wisp_spread_y=4, wisp_rise_min=2,
                         wisp_rise_max=3, wisp_drift=0.5)
ARMA_CUSTOS_SETTINGS = dict({"glyph_index": {"item": "arma-custos"}, "seconds": 60, "str_level1": 10, "str_max": 25,
                             "missing_hp_bonus": 1.5, "custos_pair_multiplier": 1.5, "custos_item_a": 188,
                             "custos_item_b": 189, "mastery_every_seconds": 1.5}, **ooe_glyphs.ARMA_LAYOUT,
                            ring_step=2, ring_b_delay=4, head_step=3, head_offset_x=-20, head_offset_y=-42,
                            head_opacity=0.75, **{"head_loop_%d" % i: v for i, v in enumerate((0, 1, 0, 1, 0, 1, 2, 1,
                                                                                                0, 1, 0, 1))})
# The art (hodlib/ooe_glyphs.py, resource kinds ooe-refectio-art and ooe-arma-custos-art): new files under the base
# data root, served by the HoD proxy's redirects. With the player's Order of Ecclesia (USA) ROM (an OPTIONAL resources
# source): OoE's own art for both; without it, Dana's generated art for Refectio and no Arma Custos art (the proxy
# then draws nothing for it). The mod pins the ROM's files and the two 68-byte palette blocks by sha256 (hashes only).
OOE_ZIP = os.path.join(ROOT, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
OOE_PINS = {"so/p_rbc05.dat": "92f89e6e3386fd119ca3fa602f9aa098fb295f69e476b796bb2259030464c185",
            "sc2/f_rbc05.dat": "4af4d65eee9d4f8de3d11bf83753076975c0d54a50a916d570e7cce7723db895",
            "so/p_rbc09.dat": "16112135ad11243860e51b72b426494e15aadbfe8cd4e44053c2e6ddab976a57",
            "sc2/f_rbc09.dat": "f2795a5365563228d65c96f9df1c6ae61ea05b903bcdd53e2ffad74046111672",
            ooe_glyphs.range_key(*ooe_glyphs.PALETTE_BLOCKS["refectio"]):
                "c330017470b65d370753acb9cff6b22b020b8928844b0786c748c9af0aecf6ca",
            ooe_glyphs.range_key(*ooe_glyphs.PALETTE_BLOCKS["arma-custos"]):
                "36ae7fbd9a3f2d76cc90acb9759b1634f1b817a300a624983784de0e93b98038"}
GLYPH_ART = [("ooe-refectio-art", ooe_glyphs.REFECTIO_LAYOUT), ("ooe-arma-custos-art", ooe_glyphs.ARMA_LAYOUT)]
# (since version 6 the art overlays are the generic rom-sprite kind with these params, docs/research/ROM_ART_RECIPES.md:
# the old kinds above only check, at each build, that it makes their files byte for byte. Refectio's own art without
# the ROM is the mod's carried PNG pages, Dana's generated art as data)
ROM_ART_DIR = os.path.join(ROOT, "tools", "hodlib", "rom_art")
GLYPH_RECIPES = {"ooe-refectio-art": "refectio.json", "ooe-arma-custos-art": "arma_custos.json"}


def glyph_recipe(kind):
    """(the rom-sprite params as written in rom_art/, {files/...: bytes} the mod carries for them)."""
    with open(os.path.join(ROM_ART_DIR, GLYPH_RECIPES[kind]), encoding="utf-8") as f:
        raw = json.load(f)
    carried = {}
    for name in resrecipes.carried("rom-sprite", resrecipes.parse("rom-sprite", raw)):
        with open(os.path.join(ROM_ART_DIR, name.rpartition("/")[2]), "rb") as f:
            carried[name] = f.read()
    return raw, carried
GLYPHS_TESTED = set()      # (not yet cast in the game)

PROOF_DIR = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "proof")


def behaviour_form(m, files, scripts, proofs, items, bins=None, native_rows=(), menu_icons=None, extra_settings=None):
    """The built-in mod `m` (built with its compiled features) switched to its behaviour form (plan K7; the HoD proxy
    retires the compiled features): the features go (their settings become one data file, item references left out: the
    scripts read those numbers from the loader's items file), the mod needs "behaviour", and its behaviour block runs the
    Lua `scripts` ([(id, proof folder name)], read in place from tools/hodproxy/behaviour/proof/ like Familiars' always
    were). Item UUIDs, item_slots, overlays, resources and backup stay exactly the mod's own: saves keep their items.
    proofs: the proof folders whose settings.json must equal this data (what their game tests ran with); items:
    {behaviour item name: the mod's item id}; bins: {name: the feature data file name} (a recipe output the compiled
    feature read as its data file: the script reads the same bytes with hod.bytes, made at each start); native_rows: item
    ids whose cast row stays native; menu_icons: kinds rows. -> (m, files) with the behaviour files added."""
    from hodlib import behaviourmod
    feats = list(m.get("features") or [])
    settings = {}
    for f in feats:
        for k, v in (f.get("settings") or {}).items():
            if isinstance(v, dict) and "item" in v:
                continue   # (an item's number: the loader's items file)
            if k in settings and settings[k] != v:
                raise SystemExit("%s: setting %s: %r vs %r" % (m["id"], k, v, settings[k]))
            settings[k] = v
    settings.update(extra_settings or {})
    for folder in proofs:
        with open(os.path.join(PROOF_DIR, folder, "settings.json"), encoding="utf-8") as fh:
            proof = json.load(fh)
        off = sorted(k for k, v in proof.items() if settings.get(k) != v)
        if off:
            raise SystemExit("%s: %s: %s differ from the compiled feature's settings" % (m["id"], folder, ", ".join(off)))
    files = dict(files or {})
    block_scripts = []
    for sid, folder in scripts:
        name = behaviourmod.FOLDER + "%s.lua" % sid
        with open(os.path.join(PROOF_DIR, folder, "main.lua"), "rb") as fh:
            files[name] = fh.read()
        block_scripts.append({"id": sid, "lua": name})
    files[behaviourmod.FOLDER + "settings.json"] = (json.dumps(settings, indent=1, sort_keys=True) + "\n").encode("ascii")
    block = {"api": 1, "families": ["wrexxial"], "scripts": block_scripts,
             "data": {"settings": behaviourmod.FOLDER + "settings.json"},
             "items": {k: {"item": v} for k, v in items.items()}}
    bin_blocks = {}
    for name, fname in (bins or {}).items():
        d = next((d for f in feats for d in f.get("data", []) if d["file"] == fname), None)
        if d is None:
            raise SystemExit("%s: no feature data file %s" % (m["id"], fname))
        bin_blocks[name] = {"build": dict(d["build"], output=d["build"].get("output", fname)), "sha256": d["sha256"]}
    if bin_blocks:
        block["bins"] = bin_blocks
    if native_rows:
        block["rows"] = [{"item": {"item": i}, "default": "native"} for i in native_rows]
    if menu_icons:
        block["menu_icons"] = menu_icons
    m = dict(m)
    m["features"] = []
    gone = {f["id"] for f in feats}
    m["needs"] = [x for x in m["needs"] if x not in gone] + ["behaviour"]
    ovs = []
    for o in m.get("overlays") or []:
        bld = o.get("build") or {}
        if bld.get("kind") == "rom-sprite" and "settings" in (bld.get("params") or {}):   # (names a compiled feature)
            o = dict(o, build=dict(bld, params={k: v for k, v in bld["params"].items() if k != "settings"}))
        ovs.append(o)
    m["overlays"] = ovs
    m["behaviour"] = block
    parsed = behaviourmod.parse_block({k: v for k, v in block.items() if k not in ("items", "rows")},
                                      set(files), ["wrexxial"])
    behaviourmod.check_files(parsed, files)
    return m, files


def _s16(v):
    return v & 0xFFFF


def glyph_items(read):
    """The glyphs mod's two items (hodlib/itemslots.py: the Mod Loader numbers them and makes their table and text at
    each start), cloned from Luminatio's row of the player's own package 07 with Dana's values -> items block."""
    src = read(GLYPH_SOURCE)
    if src is None:
        raise SystemExit("official package 07 (Luminatio's glyph table) is not installed here")
    sha = hashlib.sha256(src).hexdigest()
    check = [c for c in LUMINATIO_CHECK if c[0] >= 4]   # (+0..+3 is the row before's: the loader's rows start at +4)

    def item(iid, spec, tested):
        return {"id": iid, "kind": "glyph", "tested_index": tested, "from": GLYPH_SOURCE, "from_sha256": sha, "row": 0,
                "check": check, "set": [[0x10, "u16", 0], [0x20, "u16", _s16(spec["power_l1"])],
                                        [0x22, "u16", _s16(spec["power_max"])], [0x28, "u16", spec["mp"]],
                                        [0x3C, "u16", spec["rarity"]]],
                "text": {lang: list(spec["text"][lang]) for lang in GLYPH_LANGS}}
    return [item("refectio", REFECTIO, GLYPH_FIRST), item("arma-custos", ARMA_CUSTOS, GLYPH_FIRST + 1)]


def glyph_overlays(read):
    """The glyphs mod's items and chest overlays made on the player's files (read(target) -> bytes or None), each
    checked and with its sha256s (made with the items' tested indexes, 8 and 9): -> (items, overlays, {target: final
    bytes}, info)."""
    items = glyph_items(read)
    for it in items:   # (the rows as the loader makes them, checked here)
        itemslots.item_row(read, itemslots.parse_block([it])[0])
    overlays, made = [], {}

    def add(oid, target, kind, params):
        p = recipes.parse(kind, itemslots.probe(params, "glyphs", itemslots.parse_block(items), oid))
        before = made.get(target, read(target))
        data = recipes.run(kind, p, read, before, read(target) if kind == "chest-items" else None)
        overlays.append({"id": oid, "target": target, "build": {"kind": kind, "params": params},
                         "expect_sha256": hashlib.sha256(before).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()})
        made[target] = data
        return data
    for target in CH7_SETS:
        hard = target.endswith("_hard.dat")
        for style, n, adds in GLYPH_CHESTS:
            add("chests-%s-%s" % ("hard" if hard else "normal", "purple" if style == 5 else "boss"), target, "chest-items",
                {"style": style, "expect_chests": n, "add": [[GLYPH_CATEGORY, {"item": i}, w] for i, w in adds]})
    return items, overlays, made, {"tested": {it["id"]: it["tested_index"] for it in items}}


def glyph_resources():
    """The resources block: the optional Order of Ecclesia (USA) ROM, the files and palette blocks the art reads."""
    files = []
    for key, h in OOE_PINS.items():
        r = resrecipes._range(key)
        name = "raw/ooe/" + (key if not r else "palette_%X.bin" % r[0])
        get = {"path": key} if not r else {"offset": "0x%X" % r[0], "size": r[1]}
        files.append({"name": name, "from": "ooe", "get": get, "size": r[1] if r else None, "sha256": h})
    for f in files:
        if f["size"] is None:
            del f["size"]
    return {"sources": [{"id": "ooe", "label": "Castlevania: Order of Ecclesia (USA) ROM", "kind": "nds-rom",
                         "required": False,
                         "hint": "Optional: your own USA ROM (.nds, or a .zip holding it) gives both glyphs Order of "
                                 "Ecclesia's own art. Without it Refectio gets Dana's drawn art and Arma Custos none.",
                         "accept": [{"id": "usa", "label": "USA (YR9E)", "game_code": ooe_glyphs.OOE_GAME_CODE,
                                     "files": {k: v for k, v in OOE_PINS.items() if not k.startswith("@")}}]}],
            "files": files}


def glyph_art_overlays(read, ooe_zip=OOE_ZIP, files=None):
    """The art overlays (rom-sprite): for each glyph, its outputs without the ROM (enabled_if res.ooe=absent) and with
    it (res.ooe=ready), each with the sha256 it was made with, refused unless the old kind makes the same bytes. The
    ROM is read only here, never carried; files: the carried pages are added to it."""
    from hodlib import dumps
    if not os.path.isfile(ooe_zip):
        raise SystemExit("the Order of Ecclesia (USA) ROM %s was not found (glyphs needs it to pin its art)" % ooe_zip)
    d = dumps.open_dump(ooe_zip, "nds-rom")
    try:
        if d.game_code != ooe_glyphs.OOE_GAME_CODE:
            raise SystemExit("%s is not Order of Ecclesia (USA) (%s)" % (ooe_zip, d.game_code))
        rom = resrecipes.RomFiles(d)
        for key, h in OOE_PINS.items():
            if rom.sha256(key) != h:
                raise SystemExit("%s: %s is not the USA ROM's" % (ooe_zip, key))
        overlays = []

        def hod_read(rel):
            b = read("data/" + rel.lower())
            if b is None:
                raise SystemExit("the game's data/%s is not here" % rel)
            return b
        for kind, layout in GLYPH_ART:
            raw, carried = glyph_recipe(kind)
            params = resrecipes.parse("rom-sprite", raw)
            if files is not None:
                files.update(carried)
            for state, src in (("absent", None), ("ready", rom)):
                outputs = resrecipes.run("rom-sprite", params, src, hod_read, carried) if src or \
                    resrecipes.fallback("rom-sprite", params) else {}
                if outputs != resrecipes.run(kind, layout, src, hod_read):
                    raise SystemExit("%s: rom-sprite (%s) does not make %s's files byte for byte (%s)" % (
                        kind, GLYPH_RECIPES[kind], kind, state))
                for name in sorted(outputs):
                    target = resrecipes.output("rom-sprite", params, name)[1]
                    if read(target) is not None:
                        raise SystemExit("the game already has a %s" % target)
                    overlays.append({"id": "art-%s-%s" % ("ooe" if src else "own", name), "target": target, "new": True,
                                     "build": {"kind": "rom-sprite", "params": raw, "output": name},
                                     "sha256": hashlib.sha256(outputs[name]).hexdigest(),
                                     "enabled_if": "res.ooe=%s" % state})
    finally:
        d.close()
    return overlays


def glyph_reader(exe, content=None):
    """read(target) over the player's files (game data and installed official DLC), through the Mod Loader's Stack."""
    gd = hodmod._wrexxial_game_data(exe)
    if not content:   # (the game's own "user" folder next to it: never another install's content)
        own = os.path.join(os.path.dirname(os.path.abspath(exe)), "user")
        content = own if os.path.isdir(os.path.join(own, "0000000000000000")) else None
    if not gd or not content:
        raise SystemExit("the game's data or content folder was not found next to %s" % exe)
    stack = hodmod.Stack(gd, None, os.path.join(content, "0000000000000000", gamepaths.TITLE_ID, "00000002"))
    return stack.get, stack


# Shanoa's weapon glyph gate (Dana's request of 2026-12-01, HoD_glyphs_weapon_gate_request.md; checked 2026-12-02 in
# the generated dllShanoa code): her module sorts a weapon index into "glyph-shot weapon" or not by a chain of
# compares, 121 / <=132 / <=134 / <=136 / <=138, with 133-134 and 137-138 the glyph-shot ones and everything above 138
# a plain weapon. The chain is a leaf function (83251310: which kind), the motion picker (832513A8: motion 30 for
# 137-138) and inlined in her three attack states (83251680, 832518D8, 83251BA0). Raising the last bound from 138 to 163
# makes weapons 139-163 take 137-138's path (a shot through the game's own weapon lookup, no table indexed by the
# weapon), so Dana's weapon glyphs (Arcus, Ascia, Scutum) can sit at 161-163 in a glyphs update. Harmless alone: no
# weapon 139-163 has Shanoa's bit 0x20 today (official 139-144, the Nathan and test rows, the Shield Rod are other
# characters'). Each x86 pattern is `cmp eax/edx, 0x8A` with the cr6 eq/gt stores after it, which nothing reads; found
# once in its own function on both v0.6.0 builds (rvas 0xAF0F, 0xB0C3, 0xC977, 0xDA43, 0xE76C).
SHANOA_GATE_WRITES = [   # (id, guest function, pattern, offset, what); each "8A" (138) -> "A3" (163)
    ("w83251310", 0x83251310, "3D8A0000000F94813E0100000F86", 1, "Shanoa: weapons up to 163 are glyph-shot weapons (was 138)"),
    ("w832513a8", 0x832513A8, "81FA8A0000000F94813E0100000F97", 2, "Shanoa: motion 30/31 for weapons up to 163 (was 138)"),
    ("w83251680", 0x83251680, "3D8A0000000F87F0010000", 1, "Shanoa: attack state 1, weapons up to 163 (was 138)"),
    ("w832518d8", 0x832518D8, "3D8A0000000F87F0010000", 1, "Shanoa: attack state 2, weapons up to 163 (was 138)"),
    ("w83251ba0", 0x83251BA0, "3D8A0000000F87F0010000", 1, "Shanoa: attack state 3, weapons up to 163 (was 138)"),
]
SHANOA_GATE_BUILDS = {WREXXIAL_060: TRIPLE_BUILDS[WREXXIAL_060], WREXXIAL_060_SETUP: TRIPLE_BUILDS[WREXXIAL_060_SETUP]}


def shanoa_gate_group():
    """The glyphs mod's code-patch group: SHANOA_GATE_WRITES, each found once in its function on the v0.6.0 builds here
    (as charlotte_triple_jump's), with their rvas as the known offsets."""
    rvas = {wid: {} for wid, *_ in SHANOA_GATE_WRITES}
    for build, rel in SHANOA_GATE_BUILDS.items():
        exe = os.path.join(ROOT, rel)
        if not os.path.isfile(exe):
            print("  (no %s here: no offset for it, its patterns still find the places)" % build)
            continue
        _lib, e = hodmod.module_library(exe, "dllshanoa.dll")
        for wid, guest, aob, off, _what in SHANOA_GATE_WRITES:
            rng = e.func_bounds(guest, hodmod.MODULES["dllshanoa.dll"][2])
            hits = e.find(hodmod._aob(aob, wid), *rng)
            assert len(hits) == 1, (build, wid, len(hits))
            rva = hits[0] + off
            assert e.read(rva, 1) == b"\x8a", (build, wid)
            rvas[wid][build] = "0x%X" % rva
    writes = [{"id": wid, "what": what, "expect": "8A", "write": "A3",
               "target": {"kind": "host-module-func", "module": "dllShanoa.dll", "guest_func": "0x%08X" % guest,
                          "aob": aob, "occurrence": 1, "of": 1, "offset": off, "rva": rvas[wid]}}
              for wid, guest, aob, off, what in SHANOA_GATE_WRITES]
    return {"id": "shanoa-weapon-glyphs", "when": "early", "families": ["wrexxial"], "writes": writes}


def glyphs(exe, content=None, ooe_zip=OOE_ZIP):
    read, _stack = glyph_reader(exe, content)
    items, overlays, _made, info = glyph_overlays(read)
    files = {}
    art = glyph_art_overlays(read, ooe_zip, files)
    print("  items %s (numbered by the Mod Loader; tested as %s); chest overlays %d; art overlays %d (own art %d, "
          "from the OoE ROM %d)" % (", ".join(it["id"] for it in items), info["tested"], len(overlays), len(art),
                                    sum(o["enabled_if"].endswith("absent") for o in art),
                                    sum(o["enabled_if"].endswith("ready") for o in art)))
    m = {
        "format": "hodmod", "format_version": 1, "id": "glyphs", "version": 9,   # (raise it with any change; 9: the
        # weapon glyph gate, above Dana's own v8 update so it takes over from it)
        "title": "Glyphs: Refectio and Arma Custos (Shanoa)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Two Order of Ecclesia glyphs for "
                   "Shanoa: Refectio heals her over 20 s; Arma Custos raises her STR for 60 s (more at low HP, more "
                   "with Dextro and Sinestro Custos). Both drop from Chapter 7's chests, Normal and Hard (Refectio: "
                   "purple and boss chests; Arma Custos: boss chest). Made from your own Luminatio glyph and Chapter 7 "
                   "files; scripts in the HoD proxy's behaviour engine run what a cast does. Optional: your OoE (USA) ROM for "
                   "OoE's cast art. Needs the Pyramid Map Pack and Legend of Fuma DLC.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (the glyphs end up in saves)
        "warning": "Saves that hold Refectio or Arma Custos may not load right once this mod is off. Your saves are "
                   "backed up each time you turn it on.",
        "needs": ["file-overlay", "table-edit", "resources", "ooe-convert", "refectio", "arma-custos", "item-slots",
                  "code-patch"],
        "touches": ["dllShanoa.weaponGlyphShot", "dllShanoa.weaponMotion", "dllShanoa.attackStates"],
        "item_slots": items,
        "builds": [{"name": b, "family": "wrexxial", "tested": b in GLYPHS_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": glyph_resources(),
        "overlays": overlays + art,
        "features": [{"id": "refectio", "families": ["wrexxial"], "settings": REFECTIO_SETTINGS},
                     {"id": "arma-custos", "families": ["wrexxial"], "settings": ARMA_CUSTOS_SETTINGS}],
        "groups": [shanoa_gate_group()],
    }
    # (plan K7 C1: the Lua glyphs in place of the compiled features; the items, chests and art stay as they were)
    return behaviour_form(m, files, [("refectio", "proof-refectio"), ("arma-custos", "proof-arma-custos")],
                          ["proof-refectio", "proof-arma-custos"], {"refectio": "refectio", "arma-custos": "arma-custos"})


# ---------------------------------------------------------------- shield-rod: Alucard's Shield Rod (CVHDmods port)
# DanaCrysalis's Shield Rod (CVHDmods mods/shield-rod, with Dana's permission; design review
# docs/research/SHIELD_ROD_PORT.md). No package (user 2026-11-23): the weapon row is an item_slots item (version 5;
# before, the mod made its own weaponset_dlc02.dat): the Mod Loader's item step makes its table and text at each start,
# in official package 02 (One Who is Many, Chapter 8: the item's "package", since the game looks a DLC weapon's sprite
# up in the package of its row; it has a data/item folder, no weapon table of its own, and the chest the rod drops
# from). Its text is the game's own cut "Shield Rod" strings (base text 68, in every language: {"game": [group, 68]}),
# so the mod carries no game text. Its index is tested 0xA0 (Dana's; saves made before keep it: the registry's old pin
# is taken over, itemslots._take_over_pin). Its sprite, the shield spells' art, the
# spell data the HoD proxy's shield-rod feature reads (shield-rod.dat) and the sound bank are made on the player's
# machine from their own SotN USA disc (the mod's resources) and their game files: hodlib/resrecipes.py.
ROD_HOST = 2
ROD_WEAPON = 0xA0          # (Dana's global weapon index, the item's tested_index; official weapons: base 0-134, DLC 135-144)
ROD_ITEM = ROD_WEAPON + 0x33   # (a weapon's item id, as the proxy compares equipment: 0xD3, Dana's, when tested)
ROD_SPRITE = 0x1B          # (Dana's Alucard weapon sprite id: ar/P_ARSW1B; the game's go up to 0x1A)
ROD_SOURCE = "data/player/weaponset.dat"
ROD_TEXT_BASE = 68         # (the game's own "Shield Rod" name and description, base weapon text 68)
ROD_LANGS = GLYPH_LANGS
WEAPON_CATEGORY = 3        # (chest category of weapons)
ALUCARD = 2
# Dana's config/shield_rod.json: the Mace row 65 (category 11, text 69) with ATK 16, DEF 2, icon 66, price 25000,
# Alucard only, sprite 0x1B, rarity 4; its pool word 0 (a DLC row); Dana's shield_rod.py weapon_row()
MACE_ROW = 65
MACE_CHECK = [[0x0A, "u16", 11], [0x3C, "u32", 69]]
ROD_ROW = {"attack": 16, "defense": 2, "icon": 66, "price": 25000, "rarity": 4}
# Dana's boss chest: Chapter 8 Hard (Legion), the treasureBox of style 4 with pool words [0, 208], chance 5: 0.5% a
# chest before luck, as Dana meant (Dana's 50 assumed a raw roll; the game multiplies a chance by 10 and rolls out of
# max(total weight, 10000): GLYPH_CHESTS' note). Added entries go in the chest-items recipe's
# canonical order (souls 6, glyphs 9, then other categories: the rod, 3, comes after both).
ROD_CHEST = ("dlc:02/data/stage/stage00_03_set_hard.dat", {"style": 4, "pools": [0, 208], "expect_chests": 1,
                                                           "add": [[WEAPON_CATEGORY, {"item": "shield-rod"}, 5]]})
SOTN_CHD = os.path.join(ROOT, "Castlevania - Symphony of the Night (USA).chd")
SOTN_FILES = ("SLUS_000.67", "DRA.BIN", "BIN/WEAPON0.BIN", "BIN/F_GAME.BIN")   # (what the converters read: resrecipes)
SOTN_EXE_SHA256 = "8f3e09b5b607a49aab94a5516ca742a3a1ca93b086d0e91a8067c79faeaeab08"   # (SLUS_000.67 of the USA disc)
# (the rod's sprite goes inside the package that holds its weapon row: the game looks a DLC weapon's sprite up
# there, in-game test 2026-11-23; Dana's shield_rod.py writes it into the package's data/opd/weapon/ar too)
SHIELD_ROD_RECIPES = [("sotn-rod-sprite", {"sprite_id": ROD_SPRITE, "package": ROD_HOST}), ("sotn-shield-spells", {}),
                      ("sotn-shield-rod-bank", {})]
SHIELD_ROD_TESTED = set()   # (not yet tried in the game)


def shield_rod_resources(disc):
    """The resources block: the SotN USA disc, the four files the converters read (sha256-pinned)."""
    return sotn_resources(disc, SOTN_FILES)


def sotn_resources(disc, paths):
    """A resources block of the SotN USA disc taking these files (SLUS_000.67 first: it tells the disc), each
    sha256-pinned."""
    files = []
    for path in paths:
        b = disc.read_file(path)
        files.append({"name": "raw/sotn/" + path, "from": "sotn", "get": {"path": path}, "size": len(b),
                      "sha256": hashlib.sha256(b).hexdigest()})
    assert files[0]["sha256"] == SOTN_EXE_SHA256, "not the SotN USA disc"
    return {"sources": [{"id": "sotn", "label": "Castlevania: Symphony of the Night (USA) disc", "kind": "ps1-disc",
                         "required": True,
                         "hint": "Your own USA disc image (.cue + .bin, .iso or .chd). Other regions are not supported.",
                         "accept": [{"id": "usa", "label": "USA (SLUS-00067)", "volume_id": "SLUS_00067",
                                     "files": {"SLUS_000.67": SOTN_EXE_SHA256}}]}],
            "files": files}


def shield_rod_item(read):
    """The rod as an item_slots weapon item: Dana's Mace row 65 of the player's weaponset.dat with Dana's values, the
    game's own Shield Rod text, in package ROD_HOST (its sprite's)."""
    src = read(ROD_SOURCE)
    if src is None:
        raise SystemExit("the game's %s is not here" % ROD_SOURCE)
    r = ROD_ROW   # (+0x00-0x03 is the row before's, the text +0x3C/+0x40 and the shop class the loader's: not set here)
    return {"id": "shield-rod", "kind": "weapon", "tested_index": ROD_WEAPON, "package": ROD_HOST,
            "from": ROD_SOURCE, "from_sha256": hashlib.sha256(src).hexdigest(), "row": MACE_ROW, "check": MACE_CHECK,
            "fill": [[0x54, 44, 0xFF]],   # (no sprite for any character but Alucard: the 11 x 4-byte character block 0x54..0x7F only)
            "set": [[0x20, "u16", r["attack"]], [0x22, "u16", r["attack"]], [0x24, "u16", r["defense"]],
                    [0x30, "u16", r["icon"]], [0x34, "u32", r["price"]], [0x38, "u32", 1 << (ALUCARD - 1)],
                    [0x54 + 4 * (ALUCARD - 1) + 3, "u8", ROD_SPRITE], [0x94, "u16", r["rarity"]],
                    [0x98, "u16", 0]],   # (the record's last u16, a number of its own in each official row, the
            #   Mace's 98: 0 as in the table the mod made itself up to version 4, whose closing word it was)
            "text": {lang: [{"game": [0, ROD_TEXT_BASE]}, {"game": [1, ROD_TEXT_BASE]}] for lang in ROD_LANGS}}


def shield_rod_files(read, disc, host=ROD_HOST):
    """The shield-rod mod's item, overlays and feature data made on the player's files (read(target) -> bytes or None)
    and the disc, each checked and with its sha256s: -> (item, overlays, feature data [{file, build, sha256}],
    {target: bytes}, {data file: bytes}, info)."""
    from hodlib import resrecipes
    src = read(ROD_SOURCE)
    if src is None:
        raise SystemExit("the game's %s is not here" % ROD_SOURCE)
    tops = {}
    for n in sorted(gamepaths.OFFICIAL_NAMES):
        t = read("dlc:%02d/data/item/weaponset_dlc%02d.dat" % (n, n))
        if t is not None:
            count, first = struct.unpack_from(">II", t, 8)
            tops[n] = (first, count)
    if host in tops:
        raise SystemExit("official package %d already has a weapon table: it can't host the new one" % host)
    top = max([i + c - 1 for i, c in tops.values()] + [struct.unpack_from(">I", src, 8)[0] - 1])
    if ROD_WEAPON <= top:
        raise SystemExit("weapon index %d is not above the official weapons (up to %d)" % (ROD_WEAPON, top))
    base_en = read("data/text/textres_en.txrc")
    assert txrc.read(base_en)[1][0][0][ROD_TEXT_BASE] == "Shield Rod", "base text 68 is not the Shield Rod"
    item = shield_rod_item(read)
    parsed = itemslots.parse_block([item])
    row = itemslots.item_row(read, parsed[0])   # (the record as the loader makes it, checked here)
    assert len(row) == 150 and row[0x5B - 4] == ROD_SPRITE and struct.unpack_from(">I", row, 0x38 - 4)[0] == 2
    overlays, made = [], {}

    def add(oid, target, kind, params):
        p = recipes.parse(kind, itemslots.probe(params, "shield-rod", parsed, oid))
        before = made.get(target, read(target))
        data = recipes.run(kind, p, read, before, read(target) if kind == "chest-items" else None)
        overlays.append({"id": oid, "target": target, "build": {"kind": kind, "params": params},
                         "expect_sha256": hashlib.sha256(before).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()})
        made[target] = data
        return data
    add("chest", ROD_CHEST[0], "chest-items", ROD_CHEST[1])
    # the files made from the disc: one run per kind, every output an overlay or the feature's data
    data_files, feature_data = {}, []
    for kind, params in SHIELD_ROD_RECIPES:
        if kind == "sotn-rod-sprite":
            params = dict(params, package=host)
        outputs, _inputs = resrecipes.made(kind, params, disc, read)
        for name in sorted(outputs):
            dst = resrecipes.output(kind, params, name)
            b = {"kind": kind, "params": params, "output": name}
            if dst[0] == "feature":
                feature_data.append({"file": name, "build": b, "sha256": hashlib.sha256(outputs[name]).hexdigest()})
                data_files[name] = outputs[name]
                continue
            target = dst[1].lower()
            o = {"id": "%s-%s" % (kind[5:], name.lower()), "target": target, "build": b,
                 "sha256": hashlib.sha256(outputs[name]).hexdigest()}
            if dst[2]:
                if read(target) is not None:
                    raise SystemExit("the game already has a %s" % target)
                o["new"] = True
            else:
                o["expect_sha256"] = hashlib.sha256(read(target)).hexdigest()
            overlays.append(o)
            made[target] = outputs[name]
    return item, overlays, feature_data, made, data_files, {"host": host, "official_weapons": tops, "top": top}


def shield_rod(exe, content=None, chd=SOTN_CHD, host=ROD_HOST):
    from hodlib import dumps, resrecipes, sotn_shieldrod
    if not os.path.isfile(chd):
        raise SystemExit("the SotN USA disc image %s was not found" % chd)
    read, _stack = glyph_reader(exe, content)
    d = dumps.open_dump(chd, "ps1-disc")
    try:
        if d.volume_id != "SLUS_00067":
            raise SystemExit("%s is not the SotN USA disc (%s)" % (chd, d.volume_id))
        disc = resrecipes.DiscFiles(d)
        res_block = shield_rod_resources(disc)
        item, overlays, feature_data, _made, _data, info = shield_rod_files(read, disc, host)
    finally:
        d.close()
    print("  weapon item for package %02d (tested weapon %d, item 0x%X; official weapon tables %s); %d overlays,"
          " shield-rod.dat %s" % (host, ROD_WEAPON, ROD_ITEM, info["official_weapons"], len(overlays),
                                  feature_data[0]["sha256"][:12]))
    settings = {k: v for k, v, *_ in sotn_shieldrod.SETTINGS}   # (Dana's values)
    settings.update(rod_item={"item": "shield-rod", "as": "id"}, rod_weapon={"item": "shield-rod"})   # (numbered by the loader)
    m = {
        "format": "hodmod", "format_version": 1, "id": "shield-rod", "version": 7,   # (raise it with any change;
        # 7: the Alucard Shield's leech strikes while its button is held, over the last guard rectangle learned)
        "title": "Shield Rod (Alucard)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Symphony of the Night's Shield "
                   "Rod for Alucard: hold a shield in one hand and the rod in the other, guard with the shield and "
                   "press the rod's button to cast that shield's SotN spell (13 spells). Rarely drops from Chapter 8 "
                   "Hard's boss chest. Its sprite, spell art and sounds are made on your machine from your own SotN "
                   "USA disc and game files; a script in the HoD proxy's behaviour engine runs the spells. Needs the One Who is Many "
                   "DLC.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (the rod, item 0xD3 when tested, ends up in saves)
        "warning": "Saves that hold the Shield Rod may not load right once this mod is off. Your saves are backed up "
                   "each time you turn it on.",
        "needs": ["file-overlay", "table-edit", "resources", "sotn-convert", "shield-rod", "item-slots"],
        "touches": ["alucard-weapon-sprite-%02x" % ROD_SPRITE, "alucard-shield-sprites"],   # (its index: item slots)
        "builds": [{"name": b, "family": "wrexxial", "tested": b in SHIELD_ROD_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": res_block,
        "item_slots": [item],
        "overlays": overlays,
        "features": [{"id": "shield-rod", "families": ["wrexxial"], "settings": settings, "data": feature_data}],
        "groups": [],
    }
    # (plan K7 C2: the Lua Shield Rod in place of the compiled feature; its spell data is a bin the script reads with
    # hod.bytes, the swing stays native; the item, chest and sprite overlays stay as they were)
    return behaviour_form(m, {}, [("shield-rod", "proof-shield-rod")], ["proof-shield-rod"], {"shield-rod": "shield-rod"},
                          bins={"spells": "shield-rod.dat"}, native_rows=["shield-rod"])


# ---------------------------------------------------------------- familiars: Alucard's familiar cards (CVHDmods port)
# DanaCrysalis's Familiars (CVHDmods mods/familiars, with Dana's permission; design review docs/research/FAMILIARS_PORT.md).
# No package (user 2026-11-23): the five card souls are a NEW soulset_dlcNN.dat served inside official package 01
# (Chapter 7), which the mod needs for the Faerie Card's chests and which has no soul table (CVHDMODS_PLAN.md section
# 10.2, option 1; package 02 has one). Its first global index is Dana's 111, above every official soul (base 0-52, DLC
# 53-89), so the cards keep Dana's item ids 0x6E2-0x6E6 (save bytes match Dana's build); souls 90-110 stay empty (Dana's
# Nathan range: the gap is an in-game test). A DLC soul row's text index points into its package's textresNN groups 13
# and 14, which package 01 shares with the Glyphs mod's two glyph rows (glyphs and souls share those groups, as package
# 02's Globus and souls do): the Glyphs mod takes the first two free indexes, so this mod appends those same two
# strings first (a text-add leaves a string that is already there as it is) and its cards after them, so both mods
# build the same text in either order, and without Glyphs the two strings are unused. The card text is Dana's own
# (the game has no card names; its only matching lines are the Bat and Ghost souls' first lines); the Sword Card's
# command is written with Dana's arrows, which the Latin fonts get from a font-glyphs recipe on the player's own
# font.arc (hodlib/font_glyphs.py, Dana's font_arrows.py; the Japanese text uses its fonts' own). Drops as Dana's
# config: Bat, Ghost and Imp drop their cards (EnemyParam.dat, a new enemy-drops recipe), the purple chests of
# Chapter 7 Hard (Faerie) and Chapter 8 Hard (Sword). Alucard's Enchanted row (13) is switched on in
# player_default.def (def-field). The art, the frame map (familiars.dat) and the sound bank are made on the player's
# machine from their SotN USA disc and game files (hodlib/resrecipes.py).
FAM_FIRST = 111            # (Dana's first global soul index: Bat 111, Ghost 112, Faerie 113, Demon 114, Sword 115)
SOUL_ITEM_BASE = 0x673     # (a soul's item id: 0x673 + its global index, Dana's 821D4878 note; souls end before 0x73B)
SOUL_CATEGORY = 6          # (chest and drop category of souls)
SOUL_SOURCE = "data/player/soulset.dat"
SOUL_NAME_GROUP, SOUL_DESC_GROUP = 13, 14
FAM_LANGS = GLYPH_LANGS
ENCHANTED_TYPE = 3         # (soul type 3: equipment row 13, the Enchanted row)
ENCHANTED_ICON = 22        # (the game's own Enchanted soul icon: the source row's, checked)
FAM_ICON = 81              # (Dana's card icon: SotN's familiar card in free cell 81 of the base item sub sheet, made from
#                            the player's disc by the sotn-card-icon recipe, hodlib/item_icons.py; no official package
#                            ships icon sheets, so the base sheets are the ones the game draws from)
FAM_TIERS = 9
# The base table's Aliorumnas row (10), an Enchanted soul, as the recipe slices rows (file +16: offsets are the game's
# + 4, the game's row pointer being file +20): type 3 at +0x10, icon 22 at +0x34. The row is then zeroed and gets
# Dana's fields only (Dana's soul_table() writes zero rows too). A row's last word (game +0x38 chest weight, +0x3A
# rarity) is the next sliced row's first word, and the last row's the table's 4 closing zero bytes.
SOUL_ROW, SOUL_SIZE = 10, 60
SOUL_CHECK = [[0x10, "u16", ENCHANTED_TYPE], [0x34, "u16", ENCHANTED_ICON]]
# Dana's config/alucard_familiars.json: the cards in Dana's order, rarity stars, text (Dana's)
SWORD_COMMAND = "↓↘→↗↑↓+X/Y"   # (Dana's, with the arrows the font-glyphs overlay adds to the Latin fonts)
SWORD_MP = "\n" + " " * 34 + "MP 30"   # (Dana's layout: the cost under the command)
FAMILIARS = [
    ("bat", 1, {"en": ["Bat Card", "Summon a Bat as a familiar.\nIt attacks nearby enemies."],
                "de": ["Fledermauskarte", "Ruft eine Fledermaus als\nVertraute. Greift Gegner an."],
                "es": ["Carta Murciélago", "Invoca un murciélago como\nfamiliar. Ataca a enemigos."],
                "fr": ["Carte Chauve-souris", "Invoque une chauve-souris\nfamilière qui attaque."],
                "it": ["Carta Pipistrello", "Evoca un pipistrello famiglio.\nAttacca i nemici vicini."],
                "ja": ["コウモリのカード", "使い魔「コウモリ」を呼ぶ\n近くの敵を攻撃する"]}),
    ("ghost", 1, {"en": ["Ghost Card", "Summon a Ghost as a familiar.\nIt drains HP from enemies."],
                  "de": ["Geisterkarte", "Ruft einen Geist als Vertrauten.\nEntzieht Gegnern HP."],
                  "es": ["Carta Fantasma", "Invoca un fantasma como\nfamiliar. Absorbe PS."],
                  "fr": ["Carte Fantôme", "Invoque un fantôme familier\nqui absorbe des PV."],
                  "it": ["Carta Fantasma", "Evoca un fantasma famiglio.\nAssorbe PS dai nemici."],
                  "ja": ["ゴーストのカード", "使い魔「ゴースト」を呼ぶ\n敵のHPを吸収する"]}),
    ("faerie", 0, {"en": ["Faerie Card", "Summon a Faerie as a familiar.\nShe cures ailments and heals."],
                   "de": ["Feenkarte", "Ruft eine Fee als Vertraute.\nHeilt Zustände und HP."],
                   "es": ["Carta Hada", "Invoca un hada como familiar.\nCura estados y PS."],
                   "fr": ["Carte Fée", "Invoque une fée familière qui\nsoigne états et PV."],
                   "it": ["Carta Fata", "Evoca una fata famiglio.\nCura stati alterati e PS."],
                   "ja": ["フェアリーのカード", "使い魔「フェアリー」を呼ぶ\n状態異常とHPを回復する"]}),
    ("demon", 0, {"en": ["Demon Card", "Summon a Demon as a familiar.\nIt casts elemental spells."],
                  "de": ["Dämonenkarte", "Ruft einen Dämon als Vertrauten.\nWirkt Elementzauber."],
                  "es": ["Carta Demonio", "Invoca un demonio como\nfamiliar. Lanza hechizos."],
                  "fr": ["Carte Démon", "Invoque un démon familier qui\nlance des sorts."],
                  "it": ["Carta Demone", "Evoca un demone famiglio.\nLancia incantesimi elementali."],
                  "ja": ["デーモンのカード", "使い魔「デーモン」を呼ぶ\n属性魔法で攻撃する"]}),
    ("sword", 0, {"en": ["Sword Card", "Summon a Sword as a familiar.\nSword Brothers: " + SWORD_COMMAND + SWORD_MP],
                  "de": ["Schwertkarte", "Ruft ein Schwert als Vertrauten.\nSchwertbrüder: " + SWORD_COMMAND + SWORD_MP],
                  "es": ["Carta Espada", "Invoca una espada como familiar.\nHermanos Espada: " + SWORD_COMMAND + SWORD_MP],
                  "fr": ["Carte Épée", "Invoque une épée familière.\nFrères d'épée : " + SWORD_COMMAND + SWORD_MP],
                  "it": ["Carta Spada", "Evoca una spada famiglio.\nFratelli Spada: " + SWORD_COMMAND + SWORD_MP],
                  "ja": ["ソードのカード", "使い魔「ソード」を呼ぶ\nソードブラザーズ：↓＼→／↑↓＋ＸかＹ\n"
                                           "　　　　　　　　　　ＭＰ３０"]}),
]
FAM_INDEX = {key: FAM_FIRST + i for i, (key, _r, _t) in enumerate(FAMILIARS)}
FAM_ITEM = {key: SOUL_ITEM_BASE + i for key, i in FAM_INDEX.items()}
# Dana's drops: enemies by resource name (English name checked here), rate out of 1000 before luck (Bat and Ghost 10,
# the rest Dana's default 25); chests: every purple chest (style 5) of the two Hard stages, chance 30: 3% a chest
# before luck, as Dana meant (Dana's 300 assumed a raw roll; the game multiplies a chance by 10 and rolls out of
# max(total weight, 10000): GLYPH_CHESTS' note). The roll filters by character: only Alucard gets a card.
FAM_ENEMIES = "data/enemy/enemyparam.dat"
FAM_DROPS = [("armc02", "Bat", "bat", 10), ("sf_bor", "Ghost", "ghost", 10), ("imp", "Imp", "demon", 25)]
FAM_CHESTS = [("dlc:01/data/stage/stage00_04_set_hard.dat", 5, 5, "faerie", 30),    # (Chapter 7 Hard, Astarte)
              ("dlc:02/data/stage/stage00_03_set_hard.dat", 5, 4, "sword", 30)]     # (Chapter 8 Hard, Legion)
# Alucard's equipment-row mask in player_default.def (his record: "Alucard\0" - 0x6C, character 2 at +4): rows 12 and
# 13 off (0x4FFF); 0x6FFF turns on row 13 (Dana's alucard_familiars.py)
DEF_TARGET = "data/player/player_default.def"
FONT_TARGET = "data/arc/font.arc"   # (the Latin fonts get Dana's arrows: font-glyphs)
ROW_MASK_OFF, ROW_MASK_ON = 0x4FFF, 0x6FFF
FAMILIARS_RECIPES = [("sotn-familiar-art", {}), ("sotn-familiar-bank", {}), ("sotn-card-icon", {})]
FAMILIARS_TESTED = set()   # (not yet tried in the game)


def familiars_disc_files():
    """The disc files the two familiar kinds read, SLUS_000.67 first (it tells the disc)."""
    from hodlib import resrecipes
    out = []
    for kind, _p in FAMILIARS_RECIPES:
        for path in resrecipes.KINDS[kind]["disc"]:
            if path not in out:
                out.append(path)
    out.remove("SLUS_000.67")
    return ["SLUS_000.67"] + out


def familiars_files(read, disc, behaviour=False):
    """The familiars mod's items (the five cards: souls the Mod Loader numbers, hodlib/itemslots.py), overlays and
    feature data made on the player's files (read(target) -> bytes or None) and the disc, each checked and with its
    sha256s (made with the cards' tested indexes): -> (items, overlays, feature data, {target: bytes}, {data file:
    bytes}, info). behaviour: the Lua build's sotn-familiar-art run ({"behaviour": true}: art.json, a behaviour data
    file, in place of the feature's familiars.dat; feature data then empty)."""
    from hodlib import resrecipes
    src = read(SOUL_SOURCE)
    if src is None:
        raise SystemExit("the game's %s is not here" % SOUL_SOURCE)
    sha = hashlib.sha256(src).hexdigest()
    items = []
    for k, (key, rarity, text) in enumerate(FAMILIARS):   # (offsets 4 .. 63: the row and the word after it, the
        # record's chest weight +0x3C and rarity +0x3E; the record is zeroed and gets Dana's fields only)
        items.append({"id": key, "kind": "soul", "tested_index": FAM_FIRST + k, "from": SOUL_SOURCE, "from_sha256": sha,
                      "row": SOUL_ROW, "check": SOUL_CHECK, "fill": [[0x04, SOUL_SIZE, 0]],
                      "set": [[0x0C, "u32", 1 << (ALUCARD - 1)], [0x10, "u16", ENCHANTED_TYPE], [0x30, "u16", 1],
                              [0x34, "u16", FAM_ICON], [0x38, "u16", FAM_TIERS], [SOUL_SIZE + 2, "u16", rarity]],
                      "text": {lang: list(text[lang]) for lang in FAM_LANGS}})
    parsed = itemslots.parse_block(items)
    overlays, made = [], {}

    def add(oid, target, kind, params, new=False):   # (item references: built with the cards' tested indexes)
        p = recipes.parse(kind, itemslots.probe(params, "familiars", parsed, oid))
        before = made.get(target, read(target))
        data = recipes.run(kind, p, read, None if new else before,
                           read(target) if kind == "chest-items" else None)
        o = {"id": oid, "target": target, "build": {"kind": kind, "params": params}, "sha256": hashlib.sha256(data).hexdigest()}
        if new:
            o["new"] = True
        else:
            o["expect_sha256"] = hashlib.sha256(before).hexdigest()
        overlays.append(o)
        made[target] = data
        return data
    for target, style, n, key, weight in FAM_CHESTS:
        add("chests-%s" % key, target, "chest-items",
            {"style": style, "expect_chests": n, "add": [[SOUL_CATEGORY, {"item": key}, weight]]})
    enemies = read(FAM_ENEMIES)
    if enemies is None:
        raise SystemExit("the game's %s is not here" % FAM_ENEMIES)
    en = txrc.read(read("data/text/textres_en.txrc"))[1][0][9]   # (enemy names, Dana's check)
    rows_at = {enemies[12 + 96 * k + 0x50:12 + 96 * k + 0x60].split(b"\0")[0].decode("latin-1"): 12 + 96 * k
               for k in range(struct.unpack_from(">I", enemies, 8)[0])}
    for enemy, english, _key, _rate in FAM_DROPS:
        if enemy not in rows_at:
            raise SystemExit("the game's enemy table has no %s (%s)" % (enemy, english))
        ni = struct.unpack_from(">I", enemies, rows_at[enemy] + 0x28)[0]
        if ni >= len(en) or en[ni] != english:
            raise SystemExit("%s is not the %s here (%r)" % (enemy, english, en[ni] if ni < len(en) else ni))
    drops = add("enemy-drops", FAM_ENEMIES, "enemy-drops",
                {"drops": [[enemy, {"item": key, "as": "ref"}, rate] for enemy, _e, key, rate in FAM_DROPS]})
    d = read(DEF_TARGET)
    if d is None:
        raise SystemExit("the game's %s is not here" % DEF_TARGET)
    at = d.find(b"Alucard\0") - 0x6C
    if at < 0 or struct.unpack_from(">I", d, at + 4)[0] != ALUCARD or \
            struct.unpack_from(">H", d, at + 0x2C)[0] != ROW_MASK_OFF:
        raise SystemExit("%s: Alucard's record is not where the game's own has it (row mask 0x%X)" % (DEF_TARGET, ROW_MASK_OFF))
    add("enchanted-row", DEF_TARGET, "def-field", {"record": 0, "size": 0x30, "header": at, "offset": 0x2C, "type": "u16",
                                                 "expect": ROW_MASK_OFF, "value": ROW_MASK_ON})
    if read(FONT_TARGET) is None:
        raise SystemExit("the game's %s is not here" % FONT_TARGET)
    add("font-arrows", FONT_TARGET, "font-glyphs", {"set": "arrows"})   # (the Sword Card's command)
    # the files made from the disc: one run per kind, every output an overlay or the feature's data
    data_files, feature_data = {}, []
    for kind, params in FAMILIARS_RECIPES:
        if behaviour and kind == "sotn-familiar-art":
            params = dict(FAMILIARS_ART_BUILD["params"])
        outputs, _inputs = resrecipes.made(kind, params, disc, read)
        for name in sorted(outputs):
            dst = resrecipes.output(kind, params, name)
            b = {"kind": kind, "params": params, "output": name}
            if dst[0] == "data":   # (a behaviour data file: the Lua block's data names this build, familiars())
                data_files[name] = outputs[name]
                continue
            if dst[0] == "feature":
                feature_data.append({"file": name, "build": b, "sha256": hashlib.sha256(outputs[name]).hexdigest()})
                data_files[name] = outputs[name]
                continue
            target = dst[1].lower()
            o = {"id": "%s-%s" % (kind[5:], name.lower()), "target": target, "build": b,
                 "sha256": hashlib.sha256(outputs[name]).hexdigest()}
            if dst[2]:
                if read(target) is not None:
                    raise SystemExit("the game already has a %s" % target)
                o["new"] = True
            else:
                o["expect_sha256"] = hashlib.sha256(read(target)).hexdigest()
            overlays.append(o)
            made[target] = outputs[name]
    # (read back: the soul records as the game reads them (the loader's rows; text set by it), the drops, the def)
    for (key, rarity, _text), it in zip(FAMILIARS, parsed):
        r = itemslots.item_row(read, it)
        assert struct.unpack_from(">IIIHH", r, 0) == (0, 0, 2, ENCHANTED_TYPE, 0), key
        assert struct.unpack_from(">8H", r, 0x2C) == (1, 0, FAM_ICON, 0, FAM_TIERS, 0, 0, rarity), key
        assert not any(r[0x10:0x2C]), key
    for enemy, _e, key, rate in FAM_DROPS:
        at_row = rows_at[enemy]
        assert struct.unpack_from(">I", drops, at_row + 0x1C)[0] == SOUL_CATEGORY << 16 | FAM_INDEX[key] and \
            struct.unpack_from(">H", drops, at_row + 0x46)[0] == rate, enemy
    assert struct.unpack_from(">H", made[DEF_TARGET], at + 0x2C)[0] == ROW_MASK_ON
    from hodlib import font_glyphs
    assert font_glyphs.has(made[FONT_TARGET], "arrows")
    assert sorted(x["file"] for x in feature_data) == ([] if behaviour else ["familiars.dat"])
    assert sorted(data_files) == ([FAMILIARS_ART_BUILD["output"]] if behaviour else ["familiars.dat"])
    return items, overlays, feature_data, made, data_files, {"tested": {k: FAM_INDEX[k] for k in FAM_INDEX}}


# The Lua Familiars (FAMILIARS_BEHAVIOUR_PLAN.md §5 step 4, the side-by-side check; dev builds only): the same mod with
# a behaviour block (tools/hodproxy/behaviour/proof/proof-familiars: main.lua, settings.json, and art, the frame map)
# in place of the compiled "familiars" feature row. The frame map is made on the player's PC: the block's data "art"
# names sotn-familiar-art {"behaviour": true}'s art.json (the same run as the sprites the mod serves; audit C3, A7),
# so the .hodmod carries no art from the builder's disc. This is the mod's only form since version 8 (plan K7 C3).
FAMILIARS_LUA_DIR = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "proof", "proof-familiars")
FAMILIARS_ART_BUILD = {"kind": "sotn-familiar-art", "params": {"behaviour": True}, "output": "art.json"}


def familiars_behaviour(art):
    """(behaviour block, {zip name: bytes}) of the Lua Familiars whose data "art" is the recipe output art.json (`art`:
    its bytes as this build made them, for the sha256 the Mod Loader compares), checked as the Mod Loader checks it."""
    from hodlib import behaviourmod
    files = {}
    for name in ("main.lua", "settings.json"):
        with open(os.path.join(FAMILIARS_LUA_DIR, name), "rb") as f:
            files["files/behaviour/familiars/" + name] = f.read()
    block = {"api": 1, "families": ["wrexxial"],
             "scripts": [{"id": "familiars", "lua": "files/behaviour/familiars/main.lua"}],
             "data": {"settings": "files/behaviour/familiars/settings.json",
                      "art": {"build": dict(FAMILIARS_ART_BUILD, params=dict(FAMILIARS_ART_BUILD["params"])),
                              "sha256": hashlib.sha256(art).hexdigest()}},
             "items": {key: {"item": key} for key, _r, _t in FAMILIARS}}
    parsed = behaviourmod.parse_block({k: v for k, v in block.items() if k != "items"}, set(files), ["wrexxial"])
    behaviourmod.check_files(parsed, files)
    return block, files


def familiars(exe, content=None, chd=SOTN_CHD):
    from hodlib import dumps, resrecipes, sotn_familiars
    if not os.path.isfile(chd):
        raise SystemExit("the SotN USA disc image %s was not found" % chd)
    read, _stack = glyph_reader(exe, content)
    d = dumps.open_dump(chd, "ps1-disc")
    try:
        if d.volume_id != "SLUS_00067":
            raise SystemExit("%s is not the SotN USA disc (%s)" % (chd, d.volume_id))
        disc = resrecipes.DiscFiles(d)
        res_block = sotn_resources(disc, familiars_disc_files())
        items, overlays, feature_data, _made, data, info = familiars_files(read, disc, behaviour=True)
    finally:
        d.close()
    card_files = card_icon_files()   # (C1, FAMILIARS_PORT.md #28-29: the Enchanted row's card icon, character 2)
    card, card_frames = card_icon_overlays(read, card_files)
    settings = {k: v for k, v, *_ in sotn_familiars.SETTINGS}   # (Dana's values)
    settings.update({key + "_item": {"item": key, "as": "id"} for key, _r, _t in FAMILIARS})   # (numbered by the loader)
    sotn_familiars.settings_text(**itemslots.probe(settings, "familiars", itemslots.parse_block(items), "settings"))
    # (the proxy's rules, on the tested numbers: five different ids, every range)
    # (art.json in familiars.dat's place: the same frame numbers, made on the player's PC)
    name, made_data = FAMILIARS_ART_BUILD["output"], data[FAMILIARS_ART_BUILD["output"]]
    frames = {k: v for k, v in json.loads(made_data).items() if k in dict(sotn_familiars.FRAMES)}
    print("  items %s (souls numbered by the Mod Loader; tested as %s); %d overlays, %s %s (frames %s); "
          "card icon frames %s" % (", ".join(it["id"] for it in items), info["tested"], len(overlays), name,
                                   hashlib.sha256(made_data).hexdigest()[:12], frames, card_frames))
    m = {
        "format": "hodmod", "format_version": 1, "id": "familiars", "version": 8,   # (raise it with any change)
        "title": "Familiars (Alucard)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Five Symphony of the Night "
                   "familiar cards for Alucard's Enchanted row: the equipped card's familiar (Bat, Ghost, Faerie, "
                   "Demon or Sword) follows him and fights or heals; more copies make it stronger. The Bat, Ghost and "
                   "Imp drop cards; Faerie and Sword are in Chapter 7 and 8 Hard's purple chests. Art and sounds are "
                   "made from your own SotN USA disc and game files; scripts in the HoD proxy's behaviour engine run the "
                   "familiars and show the card icon on the Enchanted row. "
                   "Needs the Pyramid Map Pack and One Who is Many DLC.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (the cards end up in saves, one maybe in Alucard's Enchanted slot)
        "warning": "Saves that hold a familiar card (or one in Alucard's Enchanted slot) may not load right once this "
                   "mod is off. Your saves are backed up each time you turn it on.",
        "needs": ["file-overlay", "table-edit", "resources", "sotn-convert", "familiars", "sprite-edit", "card-icon",
                  "item-slots"],
        "item_slots": items,
        "touches": ["alucard-equip-row-13", "alucard-familiar-art"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in FAMILIARS_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": res_block,
        "overlays": overlays + card,
        "features": [{"id": "familiars", "families": ["wrexxial"], "settings": settings, "data": feature_data},
                     {"id": "card-icon", "families": ["wrexxial"], "settings": {"character": ALUCARD}}],
        "groups": [],
    }
    # (plan K7 C3: the Lua Familiars in place of the compiled features: the familiars feature and the card-icon feature
    # (the Enchanted row's icon is now a menu_icons row naming the card-icon-art values, audit A9) are both gone)
    bh_block, bh_files = familiars_behaviour(data[FAMILIARS_ART_BUILD["output"]])
    bh_block["menu_icons"] = [{"slot": "enchanted", "characters": [ALUCARD], "frame": "card-icon/card_frame",
                               "dim_frame": "card-icon/card_dim_frame"}]
    m["features"] = []
    m["needs"] = [x for x in m["needs"] if x not in ("familiars", "card-icon")] + ["behaviour"]
    m["behaviour"] = bh_block
    card_files = dict(card_files, **bh_files)
    print("  Lua Familiars (proof-familiars): %d behaviour files, menu icon for character %d" % (len(bh_files), ALUCARD))
    return m, card_files


# ---------------------------------------------------------------- card-icon: Dana's Enchanted-row card icon (shared)
# Dana's core/art/equip_slot/card_slot_icon_source.png (CVHDmods, his drawing: user decision 2026-11-23,
# FAMILIARS_PORT.md #28-29 and NATHAN_PORT.md C1), carried by Familiars and Nathan alike; card-icon-art appends it to the
# player's own equipment-menu sprite (both mods make the same file: the second finds it there and changes nothing) and
# gives the HoD proxy's card-icon feature its frames. Each mod names its one card character (2 Alucard, 12 Nathan); the
# Mod Loader merges them into one settings file (hodmod.merge_settings).
DANA_CORE = os.path.join(ROOT, "work", "cvhdmods_dl", "x", "CVHDmods-main", "core")
CARD_PNG = os.path.join(DANA_CORE, "art", "equip_slot", "card_slot_icon_source.png")
CARD_FILE = "files/card/card_slot_icon_source.png"
CARD_PARAMS = {"files": {"card_slot_icon_source.png": CARD_FILE}}


def card_icon_files():
    if not os.path.isfile(CARD_PNG):
        raise SystemExit("Dana's card icon drawing %s was not found" % CARD_PNG)
    with open(CARD_PNG, "rb") as f:
        return {CARD_FILE: f.read()}


def card_icon_overlays(read, files):
    """The two overlays card-icon-art makes (the equipment menu's sprite and page), on the player's files."""
    outputs, _inputs = resrecipes.made("card-icon-art", CARD_PARAMS, None, read, files=files)
    overlays = []
    for name in sorted(outputs):
        dst = resrecipes.output("card-icon-art", CARD_PARAMS, name)
        if dst[0] != "file":
            continue
        target = dst[1].lower()
        src = read(target)
        if src is None:
            raise SystemExit("the game's %s is not here" % target)
        overlays.append({"id": "card-icon-%s" % name.lower().replace("_", "-").split(".")[0], "target": target,
                         "build": {"kind": "card-icon-art", "params": CARD_PARAMS, "output": name},
                         "expect_sha256": hashlib.sha256(src).hexdigest(),
                         "sha256": hashlib.sha256(outputs[name]).hexdigest()})
    vals = resrecipes.values("card-icon-art", CARD_PARAMS, outputs)
    assert len(overlays) == 2 and set(vals.get("card-icon", {})) == set(hodmod.COMPUTED_SETTINGS["card-icon"]), vals
    return overlays, vals["card-icon"]


# ---------------------------------------------------------------- nathan: Nathan Graves, a 12th character (CVHDmods port)
# DanaCrysalis's Nathan (CVHDmods mods/nathan, with Dana's permission; design review docs/research/NATHAN_PORT.md, user
# decisions §8). One package of his own (Q1, the one exception to "no packages for patch mods": a character is
# standalone content, hodmod.CHARACTER_PACKAGES), numbered by the Mod Loader: his def cloned from Simon (8-bit)'s
# player_simon.def (official package 15), the Hunter Whip and Card Swap rows (Q2: in his package's weapon table), 21
# card soul rows (souls 90-110, D3), his text (Dana's, hodlib/nathan_text.py), his body, DSS art and invisible whip
# sprites and the HoD proxy's nathan-dss.dat (one cotm-nathan-art run, from the player's own CotM USA ROM), his voice
# banks (cotm-nathan-bank: our gba-m4a render, Q3), his game module dllTest12.dll (Simon's, rebased and patched) and
# menu art (Dana's portrait); the module's host library is built on the player's PC (Q4: "needs clone building").
# Outside the package (overlays, D12-D16): the Tackle as Martial Art 11 in the base martialartsset.dat and its text in
# the base text banks, Nathan's permission bit on the hunters' armour and sub-weapons (base and DLC 02/03/04/07 guard,
# 02/04 sub-weapon tables), card drops on enemies (base and DLC 07's Hellmont) and in ten Hard boss chests; the overlays
# on optional DLC take effect only where that DLC is installed (dlc.NN=installed). Values are the ones of the spike
# that was played (work/nathan_spike/build_install.py) and of Dana's tools and config (read, never run).
NATHAN_DANA = os.path.join(ROOT, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan")
COTM_ZIP = os.path.join(ROOT, "Castlevania - Circle of the Moon (USA).zip")
NATHAN_BUILT = 17          # (Dana's package number: the mod's files are named for it, the loader renames them)
NATHAN_PKG = "nathan"
# The release after 0.5.5 ships no compiled Dana mods and nothing mod-specific in the HoD proxy (user, 2026-12-01): True
# builds the host-only Nathan (version 7: Nathan on the Simon character host, H6, his DSS in Lua, nathan_host_only);
# False (--nathan-compiled) builds version 5 as released up to 0.5.5 (the compiled Nathan, his player module and the
# proxy's nathan-dss and card-icon features, which the release proxy leaves out: HOD_RETIRED_NATHAN).
NATHAN_HOST_IN_MOD = True
NATHAN = 12                # (character id)
NATHAN_MASK = 1 << (NATHAN - 1)   # (0x800, equipment permission bit)
HUNTERS, CLASSIC = 0x21C, 0x18    # (Jonathan, Julius, Richter, Simon's armour; Julius and Richter's sub-weapons)
CARD_FIRST = 90            # (souls 90-110: Mercury, ten Attribute Cards, a retired row, nine Action Cards)
NATHAN_ITEM = {"mercury": SOUL_ITEM_BASE + CARD_FIRST, "salamander": SOUL_ITEM_BASE + CARD_FIRST + 1, "venus": 0x6D9}
CARD_ITEMS = (NATHAN_ITEM["mercury"], *range(NATHAN_ITEM["salamander"], NATHAN_ITEM["salamander"] + 10),
              *range(NATHAN_ITEM["venus"], NATHAN_ITEM["venus"] + 9))
HUNTER_WHIP, HUNTER_WHIP_ITEM, SIMON_WHIP_ITEM, CARD_SWAP_ITEM = 0x91, 0xC4, 0xC2, 0xC5
TACKLE_ART, TACKLE_TEXT, TACKLE_MP = 11, 166, 15   # (Martial Art 11; base skill text 166; config tackle.mp)
# nathan_cards.py:241, 285-307 (with the game's two soul icons, 23 Action, 22 Attribute): (text index, icon, soul type,
# permission); row 11 is Dana's retired Card Swap row (no text, nobody may equip it); all chest ranks 0 (his config)
CARD_RECORDS = tuple((i, 23 if i == 0 else 22, 14 if i == 0 else 3, NATHAN_MASK) for i in range(11)) + ((0, 0, 0, 0),) + \
    tuple((11 + i, 23, 14, NATHAN_MASK) for i in range(9))
# (Dana's nathan_card_drops.py CARDS: a card's global soul index is CARD_FIRST + its place here)
CARDS = ("Mercury", "Salamander", "Serpent", "Mandragora", "Golem", "Cockatrice", "Manticore", "Griffin", "Thunderbird",
         "Unicorn", "Black Dog", None, "Venus", "Jupiter", "Mars", "Diana", "Apollo", "Neptune", "Saturn", "Uranus", "Pluto")
# config enemy_cards (rate 25 out of 1000, Cockatrice 5): (target, enemy resource name, Dana's name for it, card, rate)
NATHAN_DROPS = [("data/enemy/enemyparam.dat", e, n, c, r) for e, n, c, r in (
    ("ya_skl", "Skeleton", "Mercury", 25), ("sf_une", "Une", "Venus", 25), ("disk00", "Disc Armor", "Jupiter", 25),
    ("troop", "Gurkha Master", "Mars", 25), ("fu_sg", "Skeleton Gunman", "Diana", 25),
    ("frdm", "Fire Demon", "Apollo", 25), ("sedm", "Sea Demon", "Neptune", 25), ("honeb", "Bone Pillar", "Salamander", 25),
    ("oferia", "Frozen Shade", "Serpent", 25), ("syoku", "Man-eating Plant", "Mandragora", 25),
    ("ent", "Treant", "Golem", 25), ("medusa", "Medusa Head", "Cockatrice", 5),
    ("grasha", "Glasya Labolas", "Manticore", 25), ("harpy", "Harpy", "Griffin", 25),
    ("thdm", "Thunder Demon", "Thunderbird", 25))] + \
    [("dlc:07/data/enemy/enemyparam07.dat", "DLL_FuSimon", "Hellmont", "Mercury", 25)]
# config boss_chests: the Hard boss chest (treasureBox style 4) of each stage file, by its two loot ranks; chance 10
# (1% a chest before luck: Dana's 100 assumed a raw roll; the game multiplies a chance by 10, GLYPH_CHESTS' note)
NATHAN_CHESTS = [("data/stage/stage00_01_set_hard.dat", (4, 5), "Saturn"),
                 ("data/stage/stage00_02_set_hard.dat", (3, 4), "Unicorn"),
                 ("data/stage/stage00_05_set_hard.dat", (2, 3), "Uranus"),
                 ("data/stage/stage00_07_set_hard.dat", (1, 2), "Black Dog"),
                 ("data/stage/stage00_08_set_hard.dat", (0, 1), "Pluto"),
                 ("dlc:01/data/stage/stage00_04_set_hard.dat", (0, 1), "Unicorn"),
                 ("dlc:02/data/stage/stage00_03_set_hard.dat", (0, 208), "Uranus"),
                 ("dlc:03/data/stage/stage00_09_set_hard.dat", (0, 209), "Saturn"),
                 ("dlc:04/data/stage/stage00_10_set_hard.dat", (0, 306), "Pluto"),
                 ("dlc:07/data/stage/stage00_11_set_hard.dat", (0, 403), "Black Dog")]
BOSS_WEIGHT = 10
# nathan_equipment_access.py: guard rows 78 bytes, mask +0x14; sub-weapon rows 70 bytes, mask +0x22 (D12: the DLC
# tables listed explicitly, each only where its DLC is installed)
NATHAN_BITS = [("data/player/guardset.dat", 78, 0x14, HUNTERS), ("data/player/subweaponset.dat", 70, 0x22, CLASSIC)] + \
    [("dlc:%02d/data/item/guardset_dlc%02d.dat" % (n, n), 78, 0x14, HUNTERS) for n in (2, 3, 4, 7)] + \
    [("dlc:%02d/data/item/subweaponset_dlc%02d.dat" % (n, n), 70, 0x22, CLASSIC) for n in (2, 4)]
# legacy/rename_testchar.py (groups 6-8), nathan_whip.py:34-41 (groups 0/1 index 0), nathan_cards.py:276-277 (Card Swap,
# English in every language, as Dana's)
NATHAN_NAME = {
    "en": ("Nathan Graves", "Morris Baldwin's student,\na vampire hunter armed\nwith the Hunter Whip.", "Nathan"),
    "de": ("Nathan Graves", "Schüler von Morris Baldwin,\nein Vampirjäger mit\nder Jägerpeitsche.", "Nathan"),
    "fr": ("Nathan Graves", "Élève de Morris Baldwin,\nchasseur de vampires armé\ndu Fouet du chasseur.", "Nathan"),
    "es": ("Nathan Graves", "Discípulo de Morris Baldwin,\ncazavampiros armado con\nel Látigo del cazador.", "Nathan"),
    "it": ("Nathan Graves", "Allievo di Morris Baldwin,\ncacciatore di vampiri\ncon la Frusta del cacciatore.", "Nathan"),
    "ja": ("ネイサン・グレーブス", "モーリス・ボールドウィンの弟子。\nハンターウィップを操る\nヴァンパイアハンター。", "ネイサン"),
}
NATHAN_WHIP = {
    "en": ("Hunter Whip", "A sturdy leather whip, the\nweapon of a trained vampire\nhunter."),
    "de": ("Jägerpeitsche", "Eine robuste Lederpeitsche,\ndie Waffe eines geübten\nVampirjägers."),
    "fr": ("Fouet du chasseur", "Un solide fouet de cuir,\narme d'un chasseur de\nvampires aguerri."),
    "es": ("Látigo del cazador", "Un sólido látigo de cuero,\nel arma de un cazador de\nvampiros experto."),
    "it": ("Frusta del cacciatore", "Una robusta frusta di cuoio,\narma di un esperto\ncacciatore di vampiri."),
    "ja": ("ハンターウィップ", "丈夫な革の鞭。\n熟練したヴァンパイアハンターの武器。"),
}
CARD_SWAP_TEXT = ("Card Swap", "Hold Y to show equipped cards.\nLeft/Right: Action Card.\nUp/Down: Attribute Card.")
TEXT_GROUPS = 17           # (Simon's textres15 has 17 groups; Dana's package bank is that one, its strings replaced)
# the mod's own files: Dana's dive kick poses, his menu portrait (and the card icon, CARD_FILE)
NATHAN_FILES = {"files/nathan/graves_down_spike.png": os.path.join(NATHAN_DANA, "art", "dive_kick", "graves_down_spike.png"),
                "files/nathan/graves_diagonal_spike.png": os.path.join(NATHAN_DANA, "art", "dive_kick",
                                                                       "graves_diagonal_spike.png"),
                "files/nathan/nathan_menu_art.png": os.path.join(NATHAN_DANA, "art", "menu", "nathan_menu_art.png")}
NATHAN_ART = {"files": {"graves_down_spike.png": "files/nathan/graves_down_spike.png",
                        "graves_diagonal_spike.png": "files/nathan/graves_diagonal_spike.png"}}
NATHAN_MENU = {"files": {"nathan_menu_art.png": "files/nathan/nathan_menu_art.png"}}
NATHAN_MODULE = {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll", "code": "nathan"}
NATHAN_TESTED = set()      # (the package as the N2 spike was played; the whole mod not yet in the game)


def card_soul(name):
    return CARD_FIRST + CARDS.index(name)


def nathan_def_params(sha256):
    """def-clone of Simon's player_simon.def (make_nathan_package.py:64-72, nathan_cards.py:320-332, nathan_whip.py:84-88:
    the starting weapon at +0x30 is the Hunter Whip), the spike's."""
    return {"from": "dlc:15/data/player/player_simon.def", "from_sha256": sha256, "size": 164,
            "check": [[0x00, "u32", 1], [0x04, "u32", 10], [0x2C, "u16", 0x4FFC], [0x6C, "ascii:16", "Simon"],
                      [0x7C, "ascii:16", "simon/p_simon"], [0x8B, "u8", 0], [0x8C, "u8", 2],
                      [0x30, "u32", SIMON_WHIP_ITEM]],
            "set": [[0x04, "u32", NATHAN], [0x6C, "ascii:16", "Test12"], [0x7C, "ascii:16", "nathan/p_nathan"],
                    [0x60, "u32", NATHAN_ITEM["mercury"]], [0x64, "u32", NATHAN_ITEM["salamander"]],
                    [0x34, "u32", CARD_SWAP_ITEM], [0x30, "u32", HUNTER_WHIP_ITEM]],
            "bits": [[0x2C, "u16", 0x3300, 0x3]], "text_ids": [0x08, 0x0C, 0x10],
            "cut": 0x8C, "append": [["u8", 1], ["u8", len(CARD_ITEMS)], ["u16", 0]] + [["u32", i] for i in CARD_ITEMS]}


def nathan_weapon_params(sha256):
    """Dana's weaponset_dlc17.dat from Simon's one row (nathan_whip.py:47-58, nathan_cards.py:308-319), the spike's."""
    sprites = 0xFF000000 | 0xF2 << 16 | 0xF1 << 8 | 0xF0
    whip = {"row": 0, "check": [[0x38, "u32", 0x200], [0x54 + 4 * 9, "u32", 0xFFACABAA]], "fill": [[0x54, 64, 0xFF]],
            "set": [[0x38, "u32", NATHAN_MASK], [0x54 + 4 * 9, "u32", sprites], [0x54 + 4 * 11, "u32", sprites]]}
    utility = {"row": 0, "check": [[0x38, "u32", 0x200]],
               "fill": [[0x0C, 4, 0], [0x12, 0x18, 0], [0x44, 0x10, 0], [0x54, 0x40, 0xFF]],
               "set": [[0x38, "u32", NATHAN_MASK], [0x3C, "u32", 1], [0x40, "u32", 1]]}
    return {"from": "dlc:15/data/item/weaponset_dlc15.dat", "from_sha256": sha256, "magic": "WEPN", "version": 3,
            "size": 150, "first": HUNTER_WHIP, "rows": [whip, utility]}


def nathan_soul_params():
    """Dana's soulset_dlc17.dat: 21 rows built from nothing (nathan_cards.py:285-307), text ids in the package's own."""
    return {"magic": "SOUL", "version": 1, "size": 60, "first": CARD_FIRST,
            "rows": [{"blank": True, "text_ids": [4, 8],
                      "set": [[0, "u32", 1], [4, "u32", 0x0D0000 | i], [8, "u32", 0x0E0000 | i], [12, "u32", perm],
                              [0x10, "u16", st], [0x30, "u16", 1], [0x34, "u16", icon], [0x38, "u16", 1]]}
                     for i, icon, st, perm in CARD_RECORDS]}


def nathan_items(host=NATHAN_HOST_IN_MOD):
    """His 20 cards as item_slots items (S8, ITEM_SLOTS §10c): souls 90-110 but Dana's retired row 101, at indexes
    itemslots.FIXED keeps, their table and text made by the Mod Loader's step. Each record is the one his package's
    soulset_dlc17.dat had (Dana's, nathan_soul_params): checked byte for byte here but the text fields, the loader's.
    host (the host-only build, HOST_CARDS_RE P2): each card names the host Nathan ("characters") and its mask is set
    0, so the mask is his seat's bit on that start (never a fixed 0x800, which would open the cards to whoever gets
    seat 12 now the compiled Nathan is retired); the mask is then the loader's and left out of the record check."""
    from hodlib import nathan_text
    names = {lang: nathan_text.names(lang) for lang in GLYPH_LANGS}
    descs = {lang: nathan_text.descriptions(lang) for lang in GLYPH_LANGS}
    items = []
    for j, (ti, icon, st, perm) in enumerate(CARD_RECORDS):
        if CARDS[j] is None:
            continue
        items.append({"id": CARDS[j].lower().replace(" ", "-"), "kind": "soul", "tested_index": CARD_FIRST + j,
                      "blank": True,
                      "set": [[12, "u32", 0 if host else perm], [0x10, "u16", st], [0x30, "u16", 1],
                              [0x34, "u16", icon], [0x38, "u16", 1]] + ([[60, "u32", 1]] if j < len(CARD_RECORDS) - 1
                                                                        else []),
                      "text": {lang: [names[lang][ti], descs[lang][ti]] for lang in GLYPH_LANGS}})
        if host:   # (the host Nathan, by UUID: each start puts his seat's bit in the mask, itemslots.seat_bits)
            items[-1]["characters"] = [{"character": nathan_host_uuid()}]
    # (read back: the same records as Dana's table (its row j+1's +0 word is record j's last: 1 but the last), the same
    # fixed indexes and UUIDs as itemslots')
    old = recipes.run("table-row", recipes.parse("table-row", nathan_soul_params()), lambda _p: None, pkg=NATHAN_BUILT)
    k = itemslots.KINDS["soul"]
    parsed = itemslots.parse_block(items)
    for it in parsed:
        j = it["tested_index"] - CARD_FIRST
        mine = bytearray(itemslots.item_row(lambda _p: None, it))
        was = bytearray(old[20 + j * k.size:20 + (j + 1) * k.size])
        for off in k.text + ((k.mask,) if host else ()):   # (the text fields; with host the mask too, the loader's)
            mine[off - 4:off] = was[off - 4:off] = bytes(4)
        assert mine == was, "card %s: not Dana's record" % it["id"]
        assert itemslots.FIXED_IDS["item/soul/%s" % it["id"]][1:] == ("soul", it["tested_index"]), it["id"]
        assert BUILTIN_UUIDS["nathan"]["item/soul/%s" % it["id"]] == itemslots.FIXED_IDS["item/soul/%s" % it["id"]][0]
    assert len(parsed) == len(itemslots.FIXED_IDS) == len(CARD_ITEMS) and \
        sorted(k.base + it["tested_index"] for it in parsed) == sorted(CARD_ITEMS), "his card ids"
    return items


def card_ref(name, as_="index"):
    """A reference to one of his cards (resolved to this start's number by the Mod Loader; fixed at CARD_FIRST + its
    place): {"item": "<item id>"} (make_hodmods.stamp_uuids names it by UUID)."""
    return {"item": name.lower().replace(" ", "-"), **({"as": as_} if as_ != "index" else {})}


def own_probe(v):
    """v with references to his own cards (and to the host Nathan, at the seat he is made with) replaced by their
    tested numbers (the recipes run here with these)."""
    from hodlib import charseats
    if hodmod._is_ref_like(v):
        i = CARD_FIRST + [c and c.lower().replace(" ", "-") for c in CARDS].index(v["item"])
        return itemslots.value("soul", i, v.get("as", "index"))
    if charseats.is_ref(v):
        assert v["character"] == nathan_host_uuid() and set(v) <= {"character", "as"}, v
        return charseats.value(NATHAN_HOST_SEAT, v.get("as", "id"))
    if isinstance(v, dict):
        return {k: own_probe(x) for k, x in v.items()}
    if isinstance(v, list):
        return [own_probe(x) for x in v]
    return v


def nathan_text_params(lang):
    """Nathan's package text bank (nathan_cards.py:262-283): whip and Card Swap (groups 0/1), name, biography and short
    name (6-8), the cards' names (13) and rules and pair descriptions (14), the Tackle at 20/120."""
    from hodlib import nathan_text
    full, bio, short = NATHAN_NAME[lang]
    wn, wd = NATHAN_WHIP[lang]
    strings = [[0, {"text": wn}], [0, {"text": CARD_SWAP_TEXT[0]}], [1, {"text": wd}], [1, {"text": CARD_SWAP_TEXT[1]}],
               [6, {"text": full}], [7, {"text": bio}], [8, {"text": short}]]
    strings += [[13, {"text": t}] for t in nathan_text.names(lang)]
    strings += [[14, {"text": t}] for t in nathan_text.descriptions(lang)]
    return {"lang": lang, "groups": TEXT_GROUPS, "strings": strings}


def nathan_tackle_params(host=False):
    """Richter's Tackle row (Martial Art 1) appended as Martial Art 11 with Nathan's text, mask and MP
    (nathan_card_drops.patch_martial). host: the mask is the host Nathan's seat bit on each start (a reference)."""
    mask = {"character": nathan_host_uuid(), "as": "bit"} if host else NATHAN_MASK
    return {"mode": "append", "magic": "MART", "version": 1, "size": 60, "first": TACKLE_ART, "row": 1,
            "check": [[0x04, "u32", 0x9A], [0x08, "u32", 0x9A], [0x2C, "u32", 0x10]],
            "set": [[0x04, "u32", TACKLE_TEXT], [0x08, "u32", TACKLE_TEXT], [0x2C, "u32", mask],
                    [0x26, "u16", TACKLE_MP]],
            "text_ids": [0x04, 0x08]}


def nathan_package(read):
    """Nathan's packages block, its make checked against the player's files where it reads them (Simon's)."""
    simon_def = read("dlc:15/data/player/player_simon.def")
    simon_w = read("dlc:15/data/item/weaponset_dlc15.dat")
    if simon_def is None or simon_w is None:
        raise SystemExit("the Simon Belmont DLC (official package 15) is not installed")
    make = {"data/player/player_test12.def": {"kind": "def-clone",
                                              "params": nathan_def_params(hashlib.sha256(simon_def).hexdigest())},
            "data/item/weaponset_dlc%02d.dat" % NATHAN_BUILT: {"kind": "table-row", "params": nathan_weapon_params(
                hashlib.sha256(simon_w).hexdigest())}}   # (his cards: item_slots, nathan_items)
    for lang in GLYPH_LANGS:
        make["data/text/textres%02d_%s.txrc" % (NATHAN_BUILT, lang)] = {"kind": "text-bank",
                                                                       "params": nathan_text_params(lang)}
    make.update({"data/player/dllTest12.dll": {"kind": "nathan-module", "params": {}},
                 "data/menu/": {"kind": "nathan-menu-art", "params": NATHAN_MENU},
                 "data/opd/player/nathan/": {"kind": "cotm-nathan-art", "params": NATHAN_ART},
                 "data/opd/weapon/wp/": {"kind": "cotm-nathan-art", "params": NATHAN_ART},
                 "data/sound/": {"kind": "cotm-nathan-bank", "params": {}}})
    for rel, r in make.items():   # (each table-edit recipe made once here: a wrong param stops the build)
        if r["kind"] in recipes.KINDS:
            recipes.run(r["kind"], recipes.parse(r["kind"], r["params"]), read, pkg=NATHAN_BUILT)
    return [{"id": NATHAN_PKG, "title": "Nathan Graves", "built_package": NATHAN_BUILT, "max_package": 63,
             "make": make, "player_module": dict(NATHAN_MODULE)}]


def nathan_resources():
    """The resources block: the player's CotM USA ROM, taken whole (the converters read and trace all of it)."""
    from hodlib import cotm_nathan as cn
    return {"sources": [{"id": "cotm", "label": "Castlevania: Circle of the Moon (USA) ROM", "kind": "gba-rom",
                         "required": True,
                         "hint": "Your own USA ROM (.gba, or a .zip holding it). Other regions are not supported.",
                         "accept": [{"id": "usa", "label": "USA (AAME)", "game_code": cn.GAME_CODE,
                                     "sha256": cn.COTM_SHA256}]}],
            "files": [{"name": "raw/cotm/rom.gba", "from": "cotm", "get": {"offset": 0, "size": cn.ROM_SIZE},
                       "sha256": cn.COTM_SHA256, "size": cn.ROM_SIZE}]}


class _RomBytes:
    """A whole ROM in memory, for resrecipes.RomFiles (the author's side)."""

    def __init__(self, rom):
        self.rom = rom

    def read_range(self, offset, size):
        return self.rom[offset:offset + size]

    def read_file(self, path):
        raise resrecipes.RecipeError("a GBA ROM has no files (%s)" % path)


def cotm_rom(path=COTM_ZIP):
    """The player's CotM USA ROM bytes from a .gba or a .zip holding one, checked."""
    from hodlib import cotm_nathan as cn
    import zipfile
    if not os.path.isfile(path):
        raise SystemExit("the CotM USA ROM %s was not found" % path)
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            gba = [n for n in z.namelist() if n.lower().endswith(".gba")]
            if len(gba) != 1:
                raise SystemExit("%s holds %d .gba files" % (path, len(gba)))
            rom = z.read(gba[0])
    else:
        with open(path, "rb") as f:
            rom = f.read()
    if hashlib.sha256(rom).hexdigest() != cn.COTM_SHA256:
        raise SystemExit("%s is not the CotM USA ROM" % path)
    return rom


def nathan_files(read, rom, files, host=False):
    """The nathan mod's overlays, card-icon frames and nathan-dss data entry, made on the player's files and ROM: ->
    (overlays, [feature data], {target: bytes}, {data file: bytes}, info). host (the host-only build): the Tackle's
    mask names the host Nathan, no compiled Nathan's permission bits, no feature data; the art run is NATHAN_HOST_ART
    and the data files hold its weapon sprite files too (nathan_host_weapon_overlays)."""
    from hodlib import nathan_text
    overlays, made = [], {}

    def add(oid, target, kind, params, enabled_if=None):
        p = recipes.parse(kind, own_probe(params))   # (references to his cards: made with their tested numbers)
        before = made.get(target, read(target))
        if before is None:
            raise SystemExit("the game's %s is not here" % target)
        d = hodmod.split_dlc(target)
        data = recipes.run(kind, p, read, before, read(target) if kind == "chest-items" else None,
                           pkg=d[0] if d else 0)
        o = {"id": oid, "target": target, "build": {"kind": kind, "params": params},
             "expect_sha256": hashlib.sha256(before).hexdigest(), "sha256": hashlib.sha256(data).hexdigest()}
        if enabled_if:
            o["enabled_if"] = enabled_if
        overlays.append(o)
        made[target] = data
        return data

    def dlc_if(target):
        d = hodmod.split_dlc(target)
        return "dlc.%02d=installed" % d[0] if d else None
    # D13 + D14: the Tackle, Martial Art 11, and its text at the base skill groups' next index (166)
    mart = add("tackle", "data/player/martialartsset.dat", "table-row", nathan_tackle_params(host))
    for lang in GLYPH_LANGS:
        g = txrc.read(read("data/text/textres_%s.txrc" % lang))[1][0]
        if not len(g[13]) == len(g[14]) == TACKLE_TEXT:
            raise SystemExit("the game's %s skill text has %d/%d strings, not %d" % (lang, len(g[13]), len(g[14]),
                                                                                    TACKLE_TEXT))
        name, desc = nathan_text.tackle(lang)
        add("tackle-text-" + lang, "data/text/textres_%s.txrc" % lang, "text-add",
            {"lang": lang, "strings": [[13, TACKLE_TEXT, name], [14, TACKLE_TEXT, desc]]})
    # D12: Nathan's bit on the hunters' armour and sub-weapons (the host Nathan's: nathan_host_overlays)
    for target, size, offset, test in [] if host else NATHAN_BITS:
        t = read(target)
        if t is None:
            raise SystemExit("the game's %s is not here" % target)
        add("bits-" + target.rsplit("/", 1)[1][:-4].replace("_", "-"), target, "table-bits",
            {"magic": t[:4].decode("latin-1"), "version": struct.unpack_from(">I", t, 4)[0], "size": size,
             "offset": offset, "type": "u32", "test": test, "set": NATHAN_MASK}, dlc_if(target))
    # D15: card drops (the enemies' names checked against the game's English names, as Familiars' are)
    names = txrc.read(read("data/text/textres_en.txrc"))[1][0][9]
    by_target = {}
    for target, enemy, english, card, rate in NATHAN_DROPS:
        by_target.setdefault(target, []).append((enemy, english, card, rate))
    for target, drops in by_target.items():
        table = read(target)
        if table is None:
            raise SystemExit("the game's %s is not here" % target)
        rows_at = {table[12 + 96 * k + 0x50:12 + 96 * k + 0x60].split(b"\0")[0].decode("latin-1"): 12 + 96 * k
                   for k in range(struct.unpack_from(">I", table, 8)[0])}
        for enemy, english, _card, _rate in drops:
            if enemy not in rows_at:
                raise SystemExit("%s has no %s (%s)" % (target, enemy, english))
            ni = struct.unpack_from(">I", table, rows_at[enemy] + 0x28)[0]
            if not hodmod.split_dlc(target) and (ni >= len(names) or names[ni] != english):
                raise SystemExit("%s is not the %s here (%r)" % (enemy, english, names[ni] if ni < len(names) else ni))
        out = add("drops" + ("-dlc%02d" % hodmod.split_dlc(target)[0] if hodmod.split_dlc(target) else ""), target,
                  "enemy-drops", {"drops": [[e, card_ref(c, "ref"), r] for e, _n, c, r in drops]},
                  dlc_if(target))
        for enemy, _n, card, rate in drops:
            at = rows_at[enemy]
            slots = [(struct.unpack_from(">I", out, at + a)[0], struct.unpack_from(">H", out, at + b)[0])
                     for a, b in ((0x1C, 0x46), (0x20, 0x48))]
            assert (SOUL_CATEGORY << 16 | card_soul(card), rate) in slots, (target, enemy)
    # D16: the Hard boss chests
    for target, pools, card in NATHAN_CHESTS:
        add("chest-" + target.rsplit("/", 1)[1][:10].replace("_", "-"), target, "chest-items",
            {"style": 4, "pools": list(pools), "expect_chests": 1, "add": [[SOUL_CATEGORY, card_ref(card), BOSS_WEIGHT]]},
            dlc_if(target))
    # C1: the card icon
    card, frames = card_icon_overlays(read, files)
    overlays += card
    # the nathan-dss feature's data: nathan-dss.dat from the same cotm-nathan-art run as the package's art (host: the
    # host package's run, whose nathan-dss.dat no feature takes)
    art = NATHAN_HOST_ART if host else NATHAN_ART
    outputs, _inputs = resrecipes.made("cotm-nathan-art", art, resrecipes.RomFiles(_RomBytes(rom)), read,
                                       files=files)
    dat = outputs["nathan-dss.dat"]
    feature_data = [] if host else [{"file": "nathan-dss.dat", "build": {"kind": "cotm-nathan-art", "params": art,
                                                                         "output": "nathan-dss.dat"},
                                     "sha256": hashlib.sha256(dat).hexdigest()}]
    # (read back: the Tackle row)
    assert struct.unpack_from(">I", mart, 8)[0] == TACKLE_ART + 1 and \
        struct.unpack_from(">IIII", mart, 16 + 60 * TACKLE_ART)[1:3] == (TACKLE_TEXT, TACKLE_TEXT)
    data = {"nathan-dss.dat": dat, resrecipes.NATHAN_DSS_ART: outputs[resrecipes.NATHAN_DSS_ART]}
    if host:
        data.update((n, outputs[n]) for n in NATHAN_HOST_WEAPON_FILES)
    return overlays, feature_data, made, data, {"card_frames": frames, "art_files": len(outputs)}


def nathan_characters(host=NATHAN_HOST_IN_MOD):
    """The characters block (docs/research/CHARACTER_SLOTS_DESIGN.md §3, piece S2): the host Nathan, seated per start
    (preferred seat NATHAN_HOST_SEAT), his record made by the package's def-clone recipe. The compiled Nathan (host
    False, version 5) needed seat 12 (his module and nathan.h name its base) through a pin, dropped after 0.7.1
    (charseats.PINS is empty): that build is refused. His UUID stays BUILTIN_UUIDS "character/nathan" (charseats.NATHAN)
    for his saves."""
    from hodlib import charseats
    assert BUILTIN_UUIDS["nathan"]["character/nathan"] == charseats.NATHAN, "Nathan's character UUID is charseats'"
    if host:   # (the host-only build: Nathan on the Simon host, H6, seated per start; the compiled one is retired)
        return [{"name": "Nathan Graves", "seat": NATHAN_HOST_SEAT, "package": NATHAN_HOST_PKG, "def": NATHAN_HOST_DEF}]
    raise SystemExit("the compiled Nathan (version 5) needs his pin to seat 12, dropped after 0.7.1: build the host "
                     "Nathan (NATHAN_HOST_IN_MOD)")


def nathan_settings():
    """nathan-dss's settings: Dana's values for the ids this mod's layout decides (the rest the proxy's own, Dana's;
    pair_text_first is the Mod Loader's, from the package number)."""
    from hodlib import nathan_dss_data as nd
    dana = {k: v for k, v, *_ in nd.SETTINGS}
    s = {"player_vtable": dana["player_vtable"], "character_id": NATHAN, "whip_item": HUNTER_WHIP_ITEM,
         "whip_weapon": HUNTER_WHIP, "mercury_item": card_ref("Mercury", "id"), "salamander_item":
         card_ref("Salamander", "id"), "venus_item": card_ref("Venus", "id"), "martial_art": TACKLE_ART}
    assert all(own_probe(s[k]) == dana[k] for k in s), "a layout value is not Dana's"
    assert (own_probe(s["mercury_item"]), own_probe(s["salamander_item"]), own_probe(s["venus_item"])) == \
        (NATHAN_ITEM["mercury"], NATHAN_ITEM["salamander"], NATHAN_ITEM["venus"])
    return s


# Nathan on the Simon character host (CHARACTER_HOST_DESIGN.md H6; by Dana, ported with permission): his scripts and
# data are H6's proof folder, taken as they are. He is a second character of nathan.hodmod beside the compiled one (a
# player module, pinned to 12; a character can't be both), for the side-by-side test (CH-6) until the compiled one
# retires: his own UUID and package (nathan_host_package: a def-clone `from: {"host": "simon"}`, the template's
# equipment with a Hunter Whip row of his own, his menu art, and the compiled package's body sprite and voice banks
# taken from the same runs at the host's per-seat names) and his behaviour block (nathan_host_behaviour).
NATHAN_HOST_PKG = "nathan-host"
NATHAN_HOST_BUILT = 18     # (the package's number as built: the loader picks its own and renames)
NATHAN_HOST_SEAT = 13      # (his preferred seat; the loader seats him per start, CHARACTER_HOST_DESIGN.md §12d)
NATHAN_HOST_DEF = "data/player/player_test%d.def" % NATHAN_HOST_SEAT
NATHAN_HOST_WEAPON = 0x95  # (his weapon row's index: Nathan's 0x91-0x92, the test characters' 0x93-0x94, Shield Rod 0xA0)
NATHAN_HOST_CARD_SWAP = NATHAN_HOST_WEAPON + 1   # (0x96, item 0xC9: Card Swap, the table's utility row 1)
NATHAN_HOST_CARD_SWAP_TEXT = {"en": list(CARD_SWAP_TEXT)}
NATHAN_HOST_WHIP_TEXT = {"en": ["Hunter Whip", "The whip of the Hunter.\nHeld on the character host."]}
# (the host's per-seat files, taken from his art and voice runs: placeholder name -> (kind, params, output))
# (the art run: NATHAN_ART with weapon "game", so its invisible weapon sprite p_wpf0 and that sprite's palette and page
# are new game files, NATHAN_HOST_WEAPON_FILES (nathan_host_weapon_overlays), which dss.lua loads as a mod sprite
# (hod.sprite: game files only) for its palette_of "p_wpf0": Simon's weapons never load it)
NATHAN_HOST_ART = dict(NATHAN_ART, weapon="game")
NATHAN_HOST_WEAPON_FILES = ("p_wpf0.opd", "p_wpf1.opd", "p_wpf2.opd", "c_wpf0.col", "f_wpf0.csr")
NATHAN_HOST_TAKES = {"data/opd/player/chost/p_body.opd": ("cotm-nathan-art", NATHAN_HOST_ART, "p_nathan.opd"),
                     "data/sound/VX_CH.xsb": ("cotm-nathan-bank", {}, "VX_NATHN.xsb"),
                     "data/sound/VX_CH.xwb": ("cotm-nathan-bank", {}, "VX_NATHN.xwb"),
                     "data/sound/VXJ_CH.xsb": ("cotm-nathan-bank", {}, "VXJ_NATHN.xsb"),
                     "data/sound/VXJ_CH.xwb": ("cotm-nathan-bank", {}, "VXJ_NATHN.xwb")}
# (the body sprite's palette and pages, c_nath.col, f_nathanNN.csr, f_ndssN.csr: every other output of the same art run in
# its nathan/ folder, beside p_body.opd, which seat_names moves to chost<seat>/ with it. An .opd names its pages and
# palette without a folder and the game looks for them beside it; the stock characters' sprites are preloaded by name,
# which is why test13's stand-in drew from simon/, but Nathan's are loaded only when seat 12 plays.)
NATHAN_HOST_PAGES = {"data/opd/player/chost/": ("cotm-nathan-art", NATHAN_HOST_ART, "data/opd/player/nathan/")}


# His cards on the host seat (docs/research/charhost/HOST_CARDS_RE.md P3): the def's equipment-row mask (+0x2C, Simon's
# 0x4FFC) gets the RB (word 12) and Enchanted (word 13) rows, 0x7FFC as the compiled def-clone's (which also clears
# 0x3); a fresh seat starts with Mercury at word 12 (+0x60) and Salamander at word 13 (+0x64), as the compiled def.
# Card Swap (word 1, Y, Dana's request 2026-12-01): his package's utility row NATHAN_HOST_CARD_SWAP (item 0xC9) is his
# start item at +0x34 (equip_1), as the compiled def's; word 1's mask bit stays off there too (0x7FFC: the compiled def
# cleared 0x3), so no bit for it. Y stays the script's (native_off "weapon_y"); the item only fills the slot. Seats
# that played before it get it once at Start (charsave.card_swap_grant). The card ids are fixed (ITEM_SLOTS §10c).
NATHAN_HOST_CARD_BITS = [[0x2C, "u16", 0x3000, 0]]
NATHAN_HOST_CARD_FIELDS = {"equip_60": NATHAN_ITEM["mercury"], "equip_64": NATHAN_ITEM["salamander"],
                           "equip_1": 0x33 + NATHAN_HOST_CARD_SWAP}
# His name (DSS_PLAN G9): the def's name, biography and short name are text ids (+0x08/+0x0C/+0x10, Simon's
# 0x3C060000/07/08: package 15's bank, groups 6-8, index 0). With text_ids the loader puts the host package's number in
# their top byte, so they name groups 6-8 of his package's own banks, which hold NATHAN_NAME there (as the compiled
# package's do). Start items: his whip, Card Swap and the two cards are set above; the collection list (+0x8C) waits
# for Lua (the host def-clone keeps Simon's).
NATHAN_HOST_TEXT_IDS = [0x08, 0x0C, 0x10]


def nathan_host_uuid():
    """The host Nathan's character UUID (stored: BUILTIN_UUIDS "character/nathan-host")."""
    return BUILTIN_UUIDS["nathan"]["character/%s" % NATHAN_HOST_PKG]


def nathan_host_package():
    """The host Nathan's package (CHARACTER_HOST_DESIGN.md §6.2, §12g): the def-clone from host simon at his seat
    (its weapon field naming his own row), the weapon table and text banks (charhost equipment.package_make: Simon's
    whip row with the seat's bit and sprite slot, named Hunter Whip), his select/status art at the seat's names, and
    with seat_names the body sprite and voice banks the compiled package makes (the same kinds and params, so one run
    each) at the host's placeholders, moved to the seat's names (chost<seat>/p_body.opd, VX_CH<seat>, VXJ_CH<seat>),
    with the sprite's palette and pages (c_nath.col, f_nathanNN.csr, f_ndssN.csr: NATHAN_HOST_PAGES) beside it in
    chost<seat>/ (an .opd names them without a folder). The Hunter Whip's art (Simon's p_wpaa-ac and their pages and
    palettes) comes from the player's own DLC 15 (equipment.package_make: host-weapon-art)."""
    from charhost import equipment, template as T
    t = T.load("simon")
    make = {NATHAN_HOST_DEF: {"kind": "def-clone", "params": {
                "from": {"host": "simon"}, "seat": NATHAN_HOST_SEAT,
                "fields": dict(equipment.def_fields(t, NATHAN_HOST_WEAPON), **NATHAN_HOST_CARD_FIELDS),
                "bits": NATHAN_HOST_CARD_BITS, "text_ids": NATHAN_HOST_TEXT_IDS}},
            "data/menu/": {"kind": "nathan-menu-art", "params": dict(NATHAN_MENU, seat=NATHAN_HOST_SEAT)}}
    make.update(equipment.package_make(t, NATHAN_HOST_SEAT, NATHAN_HOST_WEAPON, NATHAN_HOST_BUILT,
                                       NATHAN_HOST_WHIP_TEXT, [NATHAN_HOST_CARD_SWAP_TEXT]))
    from hodlib import nathan_text
    for lang in equipment.LANGS:   # (his name, biography and short name at groups 6-8: NATHAN_HOST_TEXT_IDS; the card
        # names (13) and rules, the 100 pair descriptions and the Tackle (14), as the compiled package's banks: dss.lua's
        # dss-text names the pairs' texts in these banks, the package-text data)
        bank = make["data/text/textres%02d_%s.txrc" % (NATHAN_HOST_BUILT, lang)]["params"]
        bank["strings"] = bank["strings"] + [[g, {"text": x}] for g, x in zip((6, 7, 8), NATHAN_NAME[lang])] + \
            [[13, {"text": t}] for t in nathan_text.names(lang)] + \
            [[14, {"text": t}] for t in nathan_text.descriptions(lang)]
    for rel, (kind, params, out) in list(NATHAN_HOST_TAKES.items()) + list(NATHAN_HOST_PAGES.items()):
        make[rel] = {"kind": kind, "params": params, "take": out}
    return {"id": NATHAN_HOST_PKG, "title": "Nathan Graves (host)", "built_package": NATHAN_HOST_BUILT,
            "max_package": 63, "seat_names": True, "make": make}


def nathan_host_weapon_overlays(read, art):
    """The host Nathan's invisible weapon sprite files as new game files (NATHAN_HOST_ART's run, weapon "game"): art
    {name: bytes} of that run. dss.lua loads p_wpf0 for its palette_of (his Pluto and Black Dog effects)."""
    out = []
    for name in NATHAN_HOST_WEAPON_FILES:
        target = resrecipes.output("cotm-nathan-art", resrecipes.parse("cotm-nathan-art", NATHAN_HOST_ART), name)[1]
        if read(target) is not None:
            raise SystemExit("the game already has a %s" % target)
        out.append({"id": "host-weapon-%s" % name.replace(".", "-").replace("_", "-"), "target": target, "new": True,
                    "build": {"kind": "cotm-nathan-art", "params": NATHAN_HOST_ART, "output": name},
                    "sha256": hashlib.sha256(art[name]).hexdigest()})
    return out


def nathan_host_overlays(read, made):
    """The host Nathan's equipment bits (charhost equipment.bits_overlays: his bit, by reference, on every armour and
    sub-weapon row with Simon's), after the compiled Nathan's own overlays. made: {target: bytes} those leave (with
    their tested numbers). A table both change is pinned to the compiled one's output, so within the mod the second
    overlay is made on the file it was tested on (hodmod: an earlier overlay's tested output is the next one's
    expect_sha256), never "made on another version"."""
    from charhost import equipment, template as T
    out = []
    for o in equipment.bits_overlays(T.load("simon"), nathan_host_uuid(), NATHAN_HOST_SEAT, read,
                                     prefix="host-equip-bits"):
        before = made.get(o["target"])
        if before is not None:
            p = dict(o["build"]["params"], set=T.seat_bit(NATHAN_HOST_SEAT))
            if "copy" in p:
                p["copy"] = dict(p["copy"], index=NATHAN_HOST_SEAT - 1)
            new = recipes.run("table-bits", recipes.parse("table-bits", p), read, before)
            o = dict(o, expect_sha256=hashlib.sha256(before).hexdigest(), sha256=hashlib.sha256(new).hexdigest())
        out.append(o)
    return out


NATHAN_HOST_DIR = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "proof", "proof-nathan-host")
NATHAN_HOST_FILES = {"main.lua": "files/behaviour/nathan_host/main.lua",
                     "dss.lua": "files/behaviour/nathan_host/dss.lua",
                     "dss.json": "files/behaviour/nathan_host/dss.json",
                     "settings.json": "files/behaviour/nathan_host/settings.json",
                     "motions.json": "files/behaviour/nathan_host/motions.json",
                     "commands.json": "files/behaviour/nathan_host/commands.json"}


# (Dana's hold-to-spin, re-made as data, spec v0.29 "held": holding X keeps the whip swinging round after the swing,
# standing (state 23, swing 187) and crouching (24, 188); letting go ends it. The spins are motions.json's whip_spin /
# whip_spin_crouch, Dana's looping remaps of 191/192.)
NATHAN_HOST_HELD = [{"state": 23, "release": 1, "swing": 187, "motion": "whip_spin", "button": "whip"},
                    {"state": 24, "release": 8, "swing": 188, "motion": "whip_spin_crouch", "button": "whip"}]


def nathan_host_dss():
    """dss.json (proof-nathan-host, the host's DSS numbers for dss.lua) as a dict: Dana's balance config as the compiled
    port carries it (nathanmodule: costs, scale, pair growth, MP regen, the Tackle's MP), the per-pair rows of
    nathan_dss_state.h / nathan.h (Mercury STR and elements, Venus STR and DEF, the 16.16 drains, Neptune's physical
    bits, Mars power) and nathan_dss_data.PAIR_MENU_MP. nathan_host_behaviour checks the carried file against it."""
    import importlib
    from hodlib import nathan_dss_data
    nm = importlib.import_module("nathanmodule.nathanmodule")
    return {
        "about": "Nathan's DSS numbers for the host script dss.lua (By Dana (danacrysalis), ported with permission). "
                 "Made by make_hodmods.nathan_host_dss() from nathanmodule (Dana's balance config) and "
                 "nathan_dss_state.h; do not hand-edit.",
        "cotm_hz": 59.72750057, "pulse_ticks": 128, "fade_ticks": 32, "summon_ticks": 448,
        "upkeep_scale": nm.SCALE, "damage_at_max": nm.PAIR_DAMAGE_AT_MAX, "healing_at_max": nm.PAIR_HEALING_AT_MAX,
        "bonus_at_max": nm.PAIR_BONUS_AT_MAX, "card_copy_cap": 9,
        "cost": {name.lower(): [nm.cost(v) for v in vals] for name, vals in nm.COTM_COSTS},
        "mercury_strength": [1.05, .71, 1.10, 1.0, 1.10, .89, .87, 1.0, 1.22, 1.41],
        "mercury_elements": [0x100, 0x200, 0, 0, 0x8000, 0x2000, 0, 0x400, 0x800, 0x1000],
        "venus_strength": [112, 100, 100, 100, 100, 100, 100, 100, 71, 141],
        "drain": {"venus": [4368, 4368, 4368, 17472, 2184, 2184, 4368, 17472, 8736, 8736],
                  "jupiter": [4368, 4368, 17472, 4368, 8736, 4368, 4368, 4368, 8736, 8736],
                  "pluto": [4368, 4368, 4368, 8736, 8736, 0, 4368, 4368, 21840, 5460],
                  "neptune": [3276] * 10},
        "venus_defense": [1, 1.25, 1, 1, 1, 1, 1, 1, 2.0, .5],
        "neptune_physical": [0, 0, 0x20, 0x40, 0, 0, 0x80, 0, 0, 0],
        "mars_power": [1.10, .71, 1.12, 1, 1.22, .89, 1.41, 1, 1.73, 2],
        "pass_through": {a.lower(): list(f) for a, f in nm.PASS_THROUGH},
        "pair_menu_mp": list(nathan_dss_data.PAIR_MENU_MP),
        "mp_regen_per_second": nm.MP_REGEN_PER_SECOND, "native_mp_regen": 1.0,
        "pluto_griffin_boots": 100, "jupiter_cockatrice_penalty": -50,
        "heart_mp_multiplier": 2.0, "mastery_bonus": 0.2,
        "int_lck_bonus": 1.25, "jupiter_invulnerable_seconds": 4, "jupiter_half": 0.5, "neptune_resist": 0.5,
        "neptune_flash_seconds": 0.5, "pluto_kill_damage": 1000000,
        "sounds": {"start": 300, "summon": 349},
        "tackle_mp": nm.TACKLE["mp"],
    }


NATHAN_HOST_DSS_TEXT = "dss-text"   # (the host block's computed data file: package-text, his package's text bank)

# (the DSS script's card keys: his 20 cards' item_slots ids, as nathan_items names them)
NATHAN_HOST_CARD_KEYS = [c.lower().replace(" ", "-") for c in CARDS if c]


def nathan_host_behaviour(character, dss_art=None):
    """(behaviour block, {zip name: bytes}) of Nathan on the Simon host for the character UUID `character` (the mod's
    own top-level characters entry): the proof's script and data files, and the host entry by spec v0.23 B with H5's
    names (bh_character_api.h): "commands" names the martial query's table (Q2), "states" lists the Tackle first
    (Simon's command asks for state 37, the first slot), "native_off" turns his Y (Card Swap) off, "held" is his
    hold-to-spin (NATHAN_HOST_HELD, spec v0.29). No voice_bank:
    his cues are in the seat's own voice bank (VX_CH<seat>, the package's seat_names files), which the game loads
    for the host itself. Checked here as the Mod Loader checks it (behaviourmod.parse_block, check_files)."""
    from hodlib import behaviourmod
    files = {}
    for name, zname in NATHAN_HOST_FILES.items():
        with open(os.path.join(NATHAN_HOST_DIR, name), "rb") as f:
            files[zname] = f.read()
    if json.loads(files[NATHAN_HOST_FILES["dss.json"]]) != json.loads(json.dumps(nathan_host_dss())):
        raise SystemExit("proof-nathan-host/dss.json is not make_hodmods.nathan_host_dss(): write it again")
    data = {n[:-5]: z for n, z in NATHAN_HOST_FILES.items() if n.endswith(".json")}
    data[NATHAN_HOST_DSS_TEXT] = {"computed": "package-text"}   # (the Mod Loader writes {"package", "text_bank"} at
    # each start, from his package's number: dss.lua's pairs' descriptions in its banks, hod.item_text)
    if dss_art is not None:   # (the motion slots from the package's own cotm-nathan-art run: resrecipes.NATHAN_DSS_ART)
        data["dss-art"] = {"build": {"kind": "cotm-nathan-art", "params": NATHAN_HOST_ART,
                                     "output": resrecipes.NATHAN_DSS_ART},
                           "sha256": hashlib.sha256(dss_art).hexdigest()}
    block = {"api": 1, "families": ["wrexxial"],
             "scripts": [{"id": "nathan", "lua": NATHAN_HOST_FILES["main.lua"]},
                         {"id": "dss", "lua": NATHAN_HOST_FILES["dss.lua"]}],
             "data": data,
             "items": {k: {"item": k} for k in NATHAN_HOST_CARD_KEYS},
             "characters": {"nathan": {"character": character, "host": "simon", "scripts": ["nathan", "dss"],
                                       "motions": "motions", "commands": "commands", "states": ["tackle"],
                                       "native_off": ["weapon_y"], "held": NATHAN_HOST_HELD}},
             # (his card icon on the Enchanted row: the engine kind menu_icons at his seat on each start, the card-icon
             # recipe's frames; the proxy's card-icon feature is retired with the compiled Nathan)
             "menu_icons": [{"slot": "enchanted", "characters": [{"character": character, "as": "id"}],
                             "frame": "card-icon/card_frame", "dim_frame": "card-icon/card_dim_frame"}]}
    parsed = behaviourmod.parse_block({k: v for k, v in block.items() if k != "items"}, set(files), ["wrexxial"])
    behaviourmod.check_files(parsed, files)
    return block, files


def nathan(exe, content=None, cotm=COTM_ZIP, host=NATHAN_HOST_IN_MOD):
    """(manifest, carried files); host: the host-only Nathan (version 7, nathan_host_only), else version 5 as released
    up to 0.5.5 (the compiled Nathan)."""
    if host:
        return nathan_host_only(exe, content, cotm)
    read, _stack = glyph_reader(exe, content)
    rom = cotm_rom(cotm)
    files = nathan_carried()
    packages = nathan_package(read)
    overlays, feature_data, _made, _data, info = nathan_files(read, rom, files)
    settings = nathan_settings()
    hodmod.hub_settings_text("nathan-dss", own_probe(settings), hodmod.nathan_dss_computed(NATHAN_BUILT))   # (the proxy's rules)
    items = nathan_items(False)
    print("  package %s (built as %02d): %d made files/folders; %d overlays (%d on optional DLC), nathan-dss.dat %s, "
          "card frames %s" % (NATHAN_PKG, NATHAN_BUILT, len(packages[0]["make"]), len(overlays),
                              sum("enabled_if" in o for o in overlays), feature_data[0]["sha256"][:12],
                              info["card_frames"]))
    m = {
        "format": "hodmod", "format_version": 1, "id": "nathan", "version": 5,   # (as released up to 0.5.5)
        "title": "Nathan Graves (Circle of the Moon)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Nathan Graves as a 12th "
                   "character: the Hunter Whip, Circle of the Moon's Dual Set-up System (10 Action and 10 Attribute "
                   "cards, all 100 pairs, Card Swap) and the Tackle. Cards drop from enemies and Hard boss chests. His "
                   "sprites, sounds and code module are made on your machine from your own CotM USA ROM and Simon "
                   "Belmont DLC; his module's code is compiled on your PC (clone building); the HoD proxy runs his "
                   "DSS. Needs the Simon Belmont DLC.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (his cards, items 0x6CD-0x6E1, the Hunter Whip and a character-12 save block)
        "warning": "Saves that hold Nathan, his cards or the Hunter Whip may not load right once this mod is off. "
                   "Your saves are backed up each time you turn it on.",
        "needs": ["packages", "resources", "cotm-convert", "file-overlay", "table-edit", "sprite-edit", "nathan-dss",
                  "card-icon", itemslots.CAPABILITY],
        "touches": ["character-%d" % NATHAN, "soul-index-%d-%d" % (CARD_FIRST, CARD_FIRST + len(CARDS) - 1),
                    "weapon-index-%d" % HUNTER_WHIP, "weapon-index-%d" % (HUNTER_WHIP + 1),
                    "martial-art-%d" % TACKLE_ART, "permission-bit-0x%x" % NATHAN_MASK],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in NATHAN_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": nathan_resources(),
        "packages": packages,
        "characters": nathan_characters(False),
        "item_slots": items,   # (his cards; the def-clone in his package still names their ids, which are fixed)
        "overlays": overlays,
        "features": [{"id": "nathan-dss", "families": ["wrexxial"], "settings": settings, "data": feature_data},
                     {"id": "card-icon", "families": ["wrexxial"], "settings": {"character": NATHAN}}],
        "groups": [],
    }
    return m, files


def nathan_carried():
    """{zip name: bytes} of the files the nathan mod carries: the card icon's source and Dana's own art."""
    files = card_icon_files()
    for name, path in NATHAN_FILES.items():
        if not os.path.isfile(path):
            raise SystemExit("Dana's %s was not found" % path)
        with open(path, "rb") as f:
            files[name] = f.read()
    return files


def nathan_host_only(exe, content=None, cotm=COTM_ZIP):
    """(manifest, carried files) of the host-only Nathan (version 7; the release after 0.5.5: no compiled Dana mod, no
    mod-specific HoD proxy code, user 2026-12-01): Nathan on the Simon character host (H6), his DSS in Lua (dss.lua),
    seated per start. One package (nathan_host_package: his def, whip row, text banks with the cards' and pairs' texts,
    menu art, the body sprite and voice banks), the base-game overlays the compiled build had but its permission bits
    (the Tackle, its text, card drops, Hard boss chests, the card icon's frames), his equipment bits on Simon's armour
    and sub-weapons, his invisible weapon sprite files as new game files (dss.lua's palette_of "p_wpf0") and the
    behaviour block (scripts, data, host entry, his card icon as a menu_icons row). No player module, no features."""
    read, _stack = glyph_reader(exe, content)
    rom = cotm_rom(cotm)
    files = nathan_carried()
    if read("dlc:15/data/player/player_simon.def") is None:
        raise SystemExit("the Simon Belmont DLC (official package 15) is not installed")
    packages = [nathan_host_package()]
    overlays, _feature_data, made, data, info = nathan_files(read, rom, files, host=True)
    overlays = overlays + nathan_host_weapon_overlays(read, data) + nathan_host_overlays(read, made)
    bh_block, bh_files = nathan_host_behaviour(nathan_host_uuid(), data[resrecipes.NATHAN_DSS_ART])
    files.update(bh_files)
    items = nathan_items(True)
    print("  package %s (built as %02d): %d made files/folders; %d overlays (%d on optional DLC), card frames %s" % (
        NATHAN_HOST_PKG, NATHAN_HOST_BUILT, len(packages[0]["make"]), len(overlays),
        sum("enabled_if" in o for o in overlays), info["card_frames"]))
    m = {
        "format": "hodmod", "format_version": 1, "id": "nathan", "version": 9,   # (raise it with any change; 9: Card
        # Swap row, above Dana's v8 update)
        "title": "Nathan Graves (Circle of the Moon)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Nathan Graves as a new "
                   "character on the Simon character host: the Hunter Whip, Circle of the Moon's Dual Set-up System "
                   "(10 Action and 10 Attribute cards, all 100 pairs) and the Tackle, run as Lua scripts in the HoD "
                   "proxy's behaviour engine. Cards drop from enemies and Hard boss chests. His sprites and sounds are "
                   "made on your machine from your own CotM USA ROM and Simon Belmont DLC. Needs the Simon Belmont DLC.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (his cards, items 0x6CD-0x6E1, his whip and his seat's save block)
        "warning": "Saves that hold Nathan, his cards or the Hunter Whip may not load right once this mod is off. "
                   "Your saves are backed up each time you turn it on.",
        "needs": ["packages", "resources", "cotm-convert", "file-overlay", "table-edit", "sprite-edit",
                  itemslots.CAPABILITY, "behaviour"],
        "touches": ["soul-index-%d-%d" % (CARD_FIRST, CARD_FIRST + len(CARDS) - 1), "martial-art-%d" % TACKLE_ART],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in NATHAN_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": nathan_resources(),
        "packages": packages,
        "characters": nathan_characters(True),
        "item_slots": items,   # (his cards; his def names Mercury and Salamander by their fixed ids)
        "overlays": overlays,
        "behaviour": bh_block,   # (his scripts, data, host entry and card icon, H6)
        "groups": [],
    }
    return m, files


# ---------------------------------------------------------------- cotm-enemies: the Catacombs port's CotM enemies
# Dana's Poison Worm, Cerberus and Skeleton Bomber (CVHDmods mods/catacombs, with Dana's permission; design review
# docs/research/CATACOMBS_PORT.md §3.2-3.3 option B, §5, §9 C3-C7, Q3/Q9 taken): a built-in mod whose levels place the
# enemies as mod enemies (customenemies "mod:cotm-enemies/<module>"). It carries no file of another game and no native
# code: its kit package (souls 116-118, the Lightning Orb, their text, the seven shot/soul/spell modules and the sprites
# they draw) is made on the player's PC from the CotM USA ROM and official DLC 02 and 04, and its enemy kit and every
# host library by the Mod Loader's build of it (hodlib/cotmkit.py).
COTM_BUILT = 10            # (Dana's package number: the kit's file names carry it, the loader renames them)
COTM_TEXT_GROUPS = 17      # (Dana's package text bank, as the DLC's)
COTM_SOUL_ROW = 73 - 60    # (R. Zombie, soulset_dlc04 row 13; the table's first index 60)
COTM_SPELL_ROW = 25 - 23   # (R. Deathscythe, learningset_dlc04 row 2; first index 23)
COTM_TESTED = set()        # (not yet in the game as a mod)


def cotm_soul_params(sha256):
    """soulset_dlcNN.dat rows 116-118 from DLC 04's R. Zombie row (Dana's poison_worm_soul.soul_table, cerberus_soul.
    soul_row, skeleton_bomber_soul.soul_row). Dana reads rows 4 bytes later than the table's 16-byte header (his
    offsets are ours - 4) and writes 4 zero bytes before them: his first row's +0 word is 0, and each row's last word
    (+0x38, ours the next row's +0) is the template's (3), the bomber's (row 118) too: the table's last word ("last",
    the word after R. Zombie's row in DLC 04's table, the soul's rarity)."""
    from hodlib import cotmkit as ck
    base = [[0x04, "u32", 13], [0x08, "u32", 13], [0x10, "u16", 1], [0x12, "u16", 26], [0x14, "u16", 100]]

    def row(prev_end, text, power, element, mp, extra=()):
        s = [[0x00, "u32", prev_end], [0x04, "u32", text], [0x08, "u32", text], [0x0C, "u32", 1], [0x10, "u16", 1],
             [0x12, "u16", 26], [0x14, "u16", power & 0xFFFF], [0x2E, "u16", mp], [0x34, "u16", 0x15]]
        if element is not None:
            s.append([0x16, "u16", element])
        return {"row": COTM_SOUL_ROW, "check": base, "set": s + list(extra)}
    t = ck.TEXT_INDEX
    return {"from": "dlc:04/data/item/soulset_dlc04.dat", "from_sha256": sha256, "magic": "SOUL", "version": 1,
            "size": 60, "first": ck.SOULS[0], "last": 3,
            "rows": [row(0, t["worm"], 100, None, 8, [[0x3A, "u16", 0]]),    # (worm: never in chests, Dana's +0x36)
                     row(3, t["cerberus"], 40, 0x20, 24),                       # (Cerberus: lightning)
                     row(3, t["bomber"], 90, 0x08, 12)]}                         # (bomber: fire)


def cotm_spell_params(sha256):
    """learningset_dlcNN.dat row 26, the Lightning Orb, from DLC 04's R. Deathscythe row (cerberus_soul.spell_table;
    Dana's offsets + 4): Charlotte only (checked), lightning, power 8 / 40, MP 24; the table's last word (the row's
    rarity, Dana's +0x38: the word after R. Deathscythe's row in DLC 04's table) 2."""
    from hodlib import cotmkit as ck
    return {"from": "dlc:04/data/item/learningset_dlc04.dat", "from_sha256": sha256, "magic": "LERN", "version": 1,
            "size": 58, "first": ck.SPELL, "last": 2,
            "rows": [{"row": COTM_SPELL_ROW, "check": [[0x2E, "u32", 0x40], [0x04, "u32", 0x1A]],
                      "set": [[0x00, "u32", 0], [0x04, "u32", ck.TEXT_INDEX["spell"]],
                              [0x08, "u32", ck.TEXT_INDEX["spell"]], [0x10, "u16", 0x20], [0x20, "u16", 8],
                              [0x22, "u16", 40], [0x28, "u16", 24]]}]}


def cotm_text_params(lang):
    from hodlib import cotmkit as ck
    pairs = ck.texts(lang)
    return {"lang": lang, "groups": COTM_TEXT_GROUPS,
            "strings": [[13, {"text": n}] for n, _ in pairs] + [[14, {"text": d}] for _, d in pairs]}


def _cotm_scripted():
    """cotmkit.SCRIPTED: the scripted build by default (on since 2026-12-01: CotM ships as scripts)."""
    from hodlib import cotmkit as ck
    return ck.SCRIPTED


def cotm_clone_params(name):
    """The generic module-clone params (audit A2) of one of the CotM modules (moduleclone.MODULES), for the scripted
    build: its renames as the template's named strings, its word patches as the template's named numbers, minus the
    words only the compiled port needs ("scripted_drop": Cerberus's vtable slot 103 pointer); the same module bytes as
    moduleclone.clone_module(..., scripted=True)."""
    from hodlib import moduleclone as mc
    m = mc.MODULES[name]
    t = m["template"]
    by_text = {text: k for k, text in mc.TEMPLATE_STRINGS[t].items()}
    strings = {by_text[old]: new for old, new in m["renames"]}
    kw = mc.TEMPLATE_WORDS.get(t, {})
    by_addr = {v[0]: k for k, v in kw.items()}
    sets = {}
    for addr, old, new, _what, _ptr in m["words"]:
        if addr in m.get("scripted_drop", ()):
            continue
        k = by_addr[addr]
        _a, reg, op, before = kw[k]
        v = new & 0xFFFF
        if op == "li" and v >= 0x8000:
            v -= 0x10000
        if mc._word(op, reg, v) != new or mc._word(op, reg, before) != old:
            raise SystemExit("%s: word patch at 0x%08X is not the template's %s number %s" % (name, addr, t, k))
        sets[k] = v
    p = {"template": t, "name": name, "slot": "0x%08X" % m["slot"], "what": m["what"]}
    if strings:
        p["strings"] = strings
    if sets:
        p["set"] = sets
    return p


# (the scripted build's item_slots items: the kit's souls and the Lightning Orb at their pinned indexes,
# itemslots.PINS; (id, kind, row params' index in cotm_soul_params / cotm_spell_params, texts() index, tested index))
COTM_ITEMS = (("poison-worm", "soul", 0, "worm", 116), ("cerberus", "soul", 1, "cerberus", 117),
              ("skeleton-bomber", "soul", 2, "bomber", 118), ("lightning-orb", "spell", 0, "spell", 26))


def cotm_items(read):
    """The four item_slots items of the scripted build, from the kit package's table-row params: the same row and
    field writes but the text indexes (+0x00 belongs to the row before; +0x04/+0x08, the text, are the loader's)."""
    from hodlib import cotmkit as ck
    srcs = {"soul": "dlc:04/data/item/soulset_dlc04.dat", "spell": "dlc:04/data/item/learningset_dlc04.dat"}
    params = {}
    for kind, path in srcs.items():
        b = read(path)
        if b is None:
            raise SystemExit("the official DLC 04 (8-bit) is not installed")
        sha = hashlib.sha256(b).hexdigest()
        params[kind] = cotm_soul_params(sha) if kind == "soul" else cotm_spell_params(sha)
    items = []
    for iid, kind, n, text_key, idx in COTM_ITEMS:
        p, row = params[kind], params[kind]["rows"][n]
        items.append({"id": iid, "kind": kind, "tested_index": idx, "from": p["from"], "from_sha256": p["from_sha256"],
                      "row": row["row"], "check": [list(c) for c in row["check"]],
                      "set": [list(s) for s in row["set"] if s[0] not in (0x00, 0x04, 0x08)],
                      "text": {lang: list(ck.texts(lang)[ck.TEXT_INDEX[text_key]]) for lang in GLYPH_LANGS}})
    return items


def cotm_package(read, scripted=False):
    """The kit package's block, its table recipes made once here on the player's files (DLC 04's tables). scripted: no
    tables or text (the souls and the Lightning Orb are item_slots items, cotm_items) and the seven shot, soul and
    spell modules as generic module-clone recipes (plain clones, cotm_clone_params)."""
    from hodlib import cotmkit as ck
    from hodlib import moduleclone as mc
    souls, spells = read("dlc:04/data/item/soulset_dlc04.dat"), read("dlc:04/data/item/learningset_dlc04.dat")
    if souls is None or spells is None or read("dlc:02/data/enemy/DLL_region/p_region.opd") is None:
        raise SystemExit("the official DLC 04 (8-bit) or 02 (Legion's chapter) is not installed")
    make = {} if scripted else {
        "data/item/soulset_dlc%02d.dat" % COTM_BUILT: {"kind": "table-row", "params": cotm_soul_params(
            hashlib.sha256(souls).hexdigest())},
        "data/item/learningset_dlc%02d.dat" % COTM_BUILT: {"kind": "table-row", "params": cotm_spell_params(
            hashlib.sha256(spells).hexdigest())}}
    for lang in () if scripted else GLYPH_LANGS:
        make["data/text/textres%02d_%s.txrc" % (COTM_BUILT, lang)] = {"kind": "text-bank",
                                                                     "params": cotm_text_params(lang)}
    for kind, enemy in resrecipes.COTM_ART.items():
        make["data/enemy/%s/" % enemy] = {"kind": kind, "params": {}}
    if scripted:
        for n in mc.KIT:
            make["dll/shot/%s.dll" % n] = {"kind": "module-clone", "params": cotm_clone_params(n)}
    else:
        make["dll/shot/"] = {"kind": "cotm-kit-modules", "params": {}}
    for rel, r in make.items():   # (each table recipe made once here: a wrong param stops the build)
        if r["kind"] in recipes.KINDS:
            recipes.run(r["kind"], recipes.parse(r["kind"], r["params"]), read, pkg=COTM_BUILT)
    return [{"id": ck.PACKAGE_ID, "title": "CotM enemies", "built_package": COTM_BUILT, "max_package": 63,
             "make": make}]


# The three enemies, their souls and the Lightning Orb as behaviour scripts (COTM_ENEMIES_BEHAVIOUR_PLAN parts D2, G),
# behind cotmkit.SCRIPTED (on): the proof folder's scripts, its enemy and shot lines as the block's "enemies" and
# "shots" (the pinned clone slots, moduleclone.MODULES). By Dana (danacrysalis), ported with permission.
COTM_BEHAVIOUR_DIR = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "proof", "proof-cotm-enemies")
COTM_BEHAVIOUR_SCRIPTS = ("common", "pworm", "sbomb", "cerbs", "souls")   # (common first: the entry script)


def cotm_behaviour():
    """(behaviour block, {zip name: bytes}) of the scripted CotM enemies, checked as the Mod Loader checks it."""
    from hodlib import behaviourmod
    files = {}
    for sid in COTM_BEHAVIOUR_SCRIPTS:
        with open(os.path.join(COTM_BEHAVIOUR_DIR, sid + ".lua"), "rb") as f:
            files["files/behaviour/cotm/%s.lua" % sid] = f.read()
    block = {"api": 1, "families": ["wrexxial"],
             "scripts": [{"id": sid, "lua": "files/behaviour/cotm/%s.lua" % sid} for sid in COTM_BEHAVIOUR_SCRIPTS],
             "enemies": [{"id": "pworm", "slot": "0x87600000", "think": "instead", "base": "bat",
                          "options": {"poison_touch": True, "no_collision_dying": True},
                          "preload_shots": [{"category": 11, "id": 0x4050}]},
                         {"id": "sbomb", "slot": "0x87D00000", "think": "instead", "base": "bat",
                          "options": {"floor_walker": 8, "no_collision_dying": True},
                          "preload_shots": [{"category": 11, "id": 0x4007}]},
                         {"id": "cerbs", "slot": "0x87900000", "think": "instead", "base": "legion",
                          "options": {"hide_layers": "1-30", "no_corpses": True, "own_shots_only": True,
                                      "bank": "VX_ENEMY_CERBERUS"},
                          "preload_shots": [{"category": 11, "id": 0x4068}, {"category": 8, "id": 26}]}],
             "shots": [{"id": "pworm-small", "slot": "0x87700000", "think": "beside", "base": "legion_body"},
                       {"id": "sbomb-bomb", "slot": "0x87E00000", "think": "instead", "base": "legion_body"},
                       {"id": "cerbs-shot", "slot": "0x87A00000", "think": "instead", "base": "legion_body"},
                       {"id": "pworm-soul", "slot": "0x87800000", "think": "beside", "base": "zombie_soul"},
                       {"id": "cerbs-soul", "slot": "0x87B00000", "think": "instead", "base": "zombie_soul"},
                       {"id": "cerbs-orb", "slot": "0x87C00000", "think": "instead", "base": "zombie_soul"},
                       {"id": "sbomb-soul", "slot": "0x87F00000", "think": "instead", "base": "zombie_soul"}]}
    for e in block["enemies"]:   # (spec v0.30: the old options as their field lines, the same behaviour.txt; only
        opts = e.pop("options")  # own_shots_only and bank stay options, behaviourmod.LINE_OPTIONS)
        parsed_opts = dict(behaviourmod.parse_enemies([dict(e, options=opts)])[0]["options"])
        e["fields"] = [t for n in behaviourmod.FIELD_OPTIONS if n in parsed_opts
                       for t in behaviourmod.old_option_fields(n, parsed_opts[n])]
        keep = {n: v for n, v in opts.items() if n in behaviourmod.LINE_OPTIONS}
        if keep:
            e["options"] = keep
    parsed = behaviourmod.parse_block(block, set(files), ["wrexxial"])
    behaviourmod.check_files(parsed, files)
    return block, files


def cotm_enemy_kit(ck, scripted=False):
    """The enemy_kit block (audit A1) of the CotM mod, from cotmkit's constants: the kit the Mod Loader builds.
    scripted: the three enemy modules as generic module-clone recipes (plain clones) in place of cotm-enemy-modules."""
    from hodlib import moduleclone as mc
    spec = ck.cotm_spec()
    recipes_ = [{"kind": k, "params": {}} for k in ck.KIT_KINDS]
    if scripted:
        recipes_ = [{"kind": k, "params": {}} for k in ck.ART_KINDS + ("cotm-voice-banks",)] + [
            {"kind": "module-clone", "params": cotm_clone_params(n)} for n in mc.ENEMIES]
    return {"package": ck.PACKAGE_ID,
            "recipes": recipes_,
            "enemies": {n: dict({k: v for k, v in e.items() if k != "art"}, slot="0x%08X" % e["slot"])
                        for n, e in spec.enemies.items()},
            "shots": {n: "0x%08X" % s for n, s in spec.shots.items()},
            "items": ck.ITEMS, "templates": list(ck.TEMPLATE_DLC)}


def cotm_enemies(exe, content=None, cotm=COTM_ZIP, scripted=None):
    """The cotm-enemies mod. scripted (the shipped build, cotmkit.SCRIPTED; False only builds version 3, the retired
    compiled port, for comparisons: never ship it): the behaviour scripts with their options as field lines, the souls
    and the Lightning Orb as item_slots items at their pinned indexes, plain module-clone recipes, no compiled code
    (version 4). None: cotmkit.SCRIPTED."""
    from hodlib import cotmkit as ck
    if scripted is None:
        scripted = ck.SCRIPTED
    from hodlib import cotm_nathan as cn
    read, _stack = glyph_reader(exe, content)
    rom = cotm_rom(cotm)
    packages = cotm_package(read, scripted)
    disc = resrecipes.RomFiles(_RomBytes(rom))   # (each kind run once here: the build stops on a converter's error)
    if not scripted:
        made = {}
        for kind in sorted({r["kind"] for r in packages[0]["make"].values()} - set(recipes.KINDS)) + [
                "cotm-voice-banks", "cotm-enemy-modules"]:
            made[kind] = resrecipes.run(kind, {}, None if resrecipes.is_game(kind) else disc, read)
        kit = ck.kit_files({k: v for k, v in made.items() if k in ck.KIT_KINDS}, 1)
    else:   # (every package recipe with its own params; the kit from the parsed manifest's enemy_kit, below)
        for r in packages[0]["make"].values():
            p = resrecipes.parse(r["kind"], r["params"])
            resrecipes.run(r["kind"], p, None if resrecipes.is_game(r["kind"]) else disc, read)
        kit = {}
    print("  package %s (built as %02d): %d made files/folders; kit outputs %d files for %s" % (
        ck.PACKAGE_ID, COTM_BUILT, len(packages[0]["make"]), len(kit), ", ".join(ck.ENEMIES)))
    resources = {"sources": [{"id": "cotm", "label": "Castlevania: Circle of the Moon (USA) ROM", "kind": "gba-rom",
                              "required": True,
                              "hint": "Your own USA ROM (.gba, or a .zip holding it). Other regions are not supported.",
                              "accept": [{"id": "usa", "label": "USA (AAME)", "game_code": cn.GAME_CODE,
                                          "sha256": cn.COTM_SHA256}]}],
                 "files": [{"name": "raw/cotm/rom.gba", "from": "cotm", "get": {"offset": 0, "size": cn.ROM_SIZE},
                            "sha256": cn.COTM_SHA256, "size": cn.ROM_SIZE}]}
    bh_block, bh_files = cotm_behaviour() if scripted else (None, None)
    m = {
        "format": "hodmod", "format_version": 1, "id": ck.MOD_ID, "version": 3,   # (raise it with any change)
        "title": "CotM enemies (Circle of the Moon)",
        "summary": "By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Circle of the Moon's Poison Worm, "
                   "Cerberus (a boss) and Skeleton Bomber as enemies a level can place, their Soma souls and Charlotte's "
                   "Lightning Orb. Their sprites, sounds and code modules are made on your machine from your own CotM USA "
                   "ROM and the official DLC 02 and 04; their code is compiled on your PC (clone building); the HoD "
                   "proxy registers the shot modules. Needs the official DLC 02 and 04.",
        "author": "Dana (danacrysalis), ported by HoD Map Editor",
        "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "backup": ["saves"],   # (souls 116-118 and item 0x75F stay in saves once the mod is off)
        "warning": "Saves that hold its souls or the Lightning Orb may not load right once this mod is off. Your saves "
                   "are backed up each time you turn it on.",
        "needs": ["packages", "resources", "cotm-convert"],
        "touches": ["soul-index-%d-%d" % (ck.SOULS[0], ck.SOULS[-1]), "spell-index-%d" % ck.SPELL,
                    "shot-id-0x4050", "shot-id-0x4068", "shot-id-0x4007"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in COTM_TESTED} for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "resources": resources,
        "packages": packages,
        "items": ck.ITEMS,   # (hodlib/items.py: the editor's chest pickers; the loader ignores it)
        "enemy_kit": cotm_enemy_kit(ck, scripted),
        "groups": [],
    }
    if scripted:   # (the scripted enemies: a new version, the scripts carried, the items on item slots)
        m["version"] = 4
        m["summary"] = ("By Dana (Discord: danacrysalis), CVHDmods, ported with permission. Circle of the Moon's "
                        "Poison Worm, Cerberus (a boss) and Skeleton Bomber as enemies a level can place, their Soma "
                        "souls and Charlotte's Lightning Orb. Their sprites and sounds are made on your machine from "
                        "your own CotM USA ROM and the official DLC 02 and 04; they run as behaviour scripts in the "
                        "HoD proxy (no compiled code). Needs the official DLC 02 and 04.")
        m["needs"] = m["needs"] + ["behaviour", itemslots.CAPABILITY]
        m["item_slots"] = cotm_items(read)
        for it in itemslots.parse_block(m["item_slots"]):   # (each record as the loader makes it: checks pass)
            itemslots.item_row(read, it)
        m["behaviour"] = bh_block
        # (the kit as the Mod Loader builds it from this manifest: every enemy_kit recipe with its params)
        spec = ck.spec_of(hodmod.parse_manifest(stamp_uuids(m), names=set(bh_files)), builtin=True)
        made = [(k, p, resrecipes.run(k, p, None if resrecipes.is_game(k) else disc, read)) for k, p in spec.recipes]
        kit = ck.kit_files(made, 1, spec)
        print("  scripted (cotmkit.SCRIPTED): %d item_slots items, kit outputs %d files, native %s" % (
            len(m["item_slots"]), len(kit), spec.native))
    return m, bh_files


# ---------------------------------------------------------------- (time-limit, music-zones: folded into collision-shapes)
# Custom time limit ("time-limit", version 1) and Music zones ("music-zones", version 3) were built-in game mods of their
# own until 2026-12-06 (the user): they are level editor features, so Enhanced Level Editor Features runs both now
# (collision_shapes_manifest: its stage_time block and the music-zones script). Chapters, packs and loader data that
# name the old ids or uuids mean that mod (kinds.NEED_ALIASES, levelrefs.FOLDED_IDS / FOLDED_UUIDS).
# Time limit: every stage counts down from 30:00: the stage-start code writes 1800.0 into the stage manager, the
# per-frame code compares the elapsed time with it (docs/research/TIME_LIMIT.md). A chapter asks for its own limit
# ("time_limit" in its .hodchapter); the Mod Loader writes it there as each such stage starts (stage_time,
# hodlib/stagetime.py; game-tested 2026-11-29 as the time-limit mod). Music zones: when one of this machine's players
# walks into one, the script switches the music with the HoD proxy's hod.music (docs/research/MUSIC_SWITCH.md); the
# zones come from the installed chapters, written by the Mod Loader at each start (behaviour.data {"computed":
# "music-zones"}; game-tested 2026-12-04/05 as the music-zones mod, version 3).
MUSIC_ZONES_DIR = os.path.join(HERE, "modloader", "builtin", "music-zones")
MUSIC_ZONES_SCRIPT = "files/behaviour/music_zones.lua"


# ---------------------------------------------------------------- survival-arena: a chapter as the Survival stage
# Survival always starts stage list entry 0 (the base game's Chapter 1) and reads that stage's package's
# data/stage/survival_set.dat (docs/research/SURVIVAL_STAGES.md). This mod has the Mod Loader swap entry 0 with the
# arena chapter's entry while the game is in Survival (survival_arena, hodlib/survivalarena.py). No code or file
# changes: two pointers in guest data every Wrexxial build has.
SURVIVAL_ARENA_TESTED = set()   # (not tried in the game yet; the watcher checks the game's own Survival path text)


def survival_arena():
    return {
        "format": "hodmod", "format_version": 1, "id": survivalarena.MOD_ID, "version": 3,   # (raise it with any change)
        "title": "Survival arena",
        "summary": "Makes Survival play a chapter made with the Level Editor that is a Survival arena (its package "
                   "carries data/stage/survival_set.dat and survival_set_hard.dat), in place of the game's own "
                   "Survival stage. With several arenas installed, the one picked in the Mod Loader is played. The Mod "
                   "Loader swaps the arena in while the game is in Survival and puts the game's own order back after, "
                   "so keep it open while you play (Wrexxial's builds; nothing on disk changes). Online, the game "
                   "sends no stage for Survival, so each machine plays its own arena.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["survival-arena"],
        "touches": ["survival-stage"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in SURVIVAL_ARENA_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "survival_arena": {"families": ["wrexxial"]},
    }


# ---------------------------------------------------------------- voice-language: English or Japanese voices per character
# Each character's (and each boss's) voices in English or Japanese, in place of the game's one setting (the user,
# 2026-12-05). A Lua behaviour mod on the HoD proxy's generic hod.voice_language (bh_sound.h; features.h "voice
# language"): a row per character names the tags of its voices ("VX_<tag>" banks, "VX_<tag>_..." cues; the game's
# files and the character templates' RE), the player picks English, Japanese or the game's setting for each. Getsu Fuma
# and Axe Armor have no voices (their modules name no bank: FUMA_TEMPLATE_RE.md, AXEARMOR_TEMPLATE_RE.md).
VOICE_LANGUAGE_DIR = os.path.join(HERE, "modloader", "builtin", "voice-language")
VOICE_LANGUAGE_SCRIPT = "files/behaviour/voice_language.lua"
VOICE_LANGUAGE_DATA = "files/behaviour/voices.json"
VOICE_LANGUAGE_TESTED = {WREXXIAL_060}   # (game check 2026-12-05: select voices, a player bank, enemy voices)
VOICE_ROWS = [   # (option id, label, the tags: bank name's, cues')
    ("soma", "Soma Cruz", ["SOMA", "SOM"]),
    ("alucard", "Alucard", ["ALUCARD", "ALC"]),
    ("jonathan", "Jonathan Morris", ["JONATHAN", "JON"]),
    ("charlotte", "Charlotte Aulin", ["CHARLOTTE", "CHA"]),
    ("shanoa", "Shanoa", ["SHANOA", "SHA"]),
    ("julius", "Julius Belmont", ["JULIUS", "JUL"]),
    ("yoko", "Yoko Belnades", ["YOKO", "YOK"]),
    ("richter", "Richter Belmont", ["RICHTER", "RIC"]),
    ("maria", "Maria Renard", ["MARIA", "MAR"]),
    ("simon", "Simon Belmont", ["CIMON", "CIM"]),
] + [("host%d" % s, "Host character, seat %d (Japanese needs its mod's own Japanese voices)" % s,
      ["CH%d" % s, "C%d" % s]) for s in (12, 13, 14, 15)] + [
    ("dracula", "Boss: Dracula", ["DRA"]),
    ("death", "Boss: Death", ["DEATH"]),
    ("astarte", "Boss: Astarte", ["ASH"]),
    ("brauner", "Boss: Brauner", ["BRONEL", "BRN"]),
    ("puppet", "Boss: Puppet Master", ["PAPPET", "PAPET"]),
    ("others", "Other enemies and bosses", ["*"]),
]
VOICE_CHOICES = [{"value": "game", "label": "The game's setting"}, {"value": "en", "label": "English"},
                 {"value": "ja", "label": "Japanese"}]


def voice_language():
    """(manifest, carried files)."""
    with open(os.path.join(VOICE_LANGUAGE_DIR, "voice_language.lua"), "rb") as f:
        files = {VOICE_LANGUAGE_SCRIPT: f.read()}
    rows = [{"option": o, "tags": t} for o, _, t in VOICE_ROWS]
    files[VOICE_LANGUAGE_DATA] = json.dumps({"rows": rows}, indent=1).encode("utf-8")
    m = {
        "format": "hodmod", "format_version": 1, "id": "voice-language", "version": 1,   # (raise it with any change)
        "title": "Voice language per character",
        "summary": "English or Japanese voices for each character instead of the game's one setting: the playable "
                   "characters, host characters (seats 12-15), the bosses with their own voices and one choice for "
                   "all other enemies. Character Select's voices follow it too. \"The game's setting\" follows the "
                   "game. Getsu Fuma and Axe Armor have no voices. A host character needs its mod's Japanese voices "
                   "for Japanese; without them it is silent, as with the game's Japanese setting. Each machine plays "
                   "its own choice online. Needs the HoD proxy that comes with these tools.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["behaviour"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in VOICE_LANGUAGE_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "options": [{"id": o, "label": label, "default": "game", "choices": VOICE_CHOICES}
                    for o, label, _ in VOICE_ROWS],
        "behaviour": {"api": 1, "families": ["wrexxial"],
                      "scripts": [{"id": "voice-language", "lua": VOICE_LANGUAGE_SCRIPT}],
                      "data": {"voices": VOICE_LANGUAGE_DATA, "options": {"computed": "options"}}},
        "groups": [],
    }
    return m, files


# ---------------------------------------------------------------- practice-mode: full HP/MP, invincibility, one-hit kills
# For learning bosses and testing levels (docs/research/PRACTICE_MODE.md, T-mod-practice-mode): a Lua behaviour mod on
# existing calls (hod.heal, hod.restore_mp, hod.damage_rule, hod.attack_rule, hod.key), with the Hitbox overlay on
# through `depends` (its boxes, its AI view and its bold font for the status line). Local only: off in online sessions.
PRACTICE_MODE_DIR = os.path.join(HERE, "modloader", "builtin", "practice-mode")
PRACTICE_MODE_SCRIPT = "files/behaviour/practice_mode.lua"
PRACTICE_MODE_TESTED = set()   # (not tried in the game yet: C-mod-practice-mode-live)
PRACTICE_KEYS = [("HOME", "Home"), ("PAGEUP", "Page Up"), ("PAGEDOWN", "Page Down"), ("DELETE", "Delete"),
                 ("INSERT", "Insert"), ("NUM1", "Numpad 1"), ("NUM2", "Numpad 2"), ("off", "No key")]   # (8 at most)   # (not F1-F12: the recomp's, Windows', Steam's and the
# hitbox overlay's; not End: the overlay's AI view; not Ctrl + Insert: the debug panel)


def practice_mode():
    """(manifest, carried files)."""
    with open(os.path.join(PRACTICE_MODE_DIR, "practice_mode.lua"), "rb") as f:
        files = {PRACTICE_MODE_SCRIPT: f.read()}

    def key(oid, label, default):
        return {"id": oid, "label": label, "default": default,
                "choices": [{"value": v, "label": t} for v, t in PRACTICE_KEYS]}
    m = {
        "format": "hodmod", "format_version": 1, "id": "practice-mode", "version": 1,   # (raise it with any change)
        "title": "Practice mode",
        "summary": "For learning bosses and testing levels: HP and MP kept full (or refilled on a key), "
                   "invincibility on and off, optional one-hit kills, a status line with the last hit's damage and "
                   "the room; the Hitbox overlay comes on with it. Keys: Home refill, Page Up invincibility, Page Down "
                   "one-hit kills, Delete status line. The mod saves nothing, but what you gain (experience, gold, "
                   "drops, clears) is saved as usual. To start in a room of your level, move Player start 1 there in the "
                   "Level Editor and Play. Off online. Needs the HoD proxy that comes with these tools.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "local-only",   # (its own switch-off online;
        # no online rule for other mods: user)
        "needs": ["behaviour"],
        "depends": [{"uuid": BUILTIN_UUIDS["hitbox-overlay"][""], "name": "Hitbox overlay", "min_version": 3}],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in PRACTICE_MODE_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "options": [{"id": "hp_mp", "label": "HP and MP", "default": "full",
                     "choices": [{"value": "full", "label": "Kept full"},
                                 {"value": "key", "label": "Refilled on its key only"}]},
                    {"id": "invincible", "label": "Invincible when the game starts (its key toggles it)", "default": "on",
                     "choices": [{"value": "on", "label": "On"}, {"value": "off", "label": "Off until its key"}]},
                    {"id": "onehit", "label": "One-hit kills when the game starts (their rewards are saved)",
                     "default": "off",
                     "choices": [{"value": "off", "label": "Off until its key"}, {"value": "on", "label": "On"}]},
                    {"id": "status", "label": "Status line when the game starts", "default": "shown",
                     "choices": [{"value": "shown", "label": "Shown"}, {"value": "hidden", "label": "Hidden"}]},
                    key("key_refill", "Key: refill HP and MP", "HOME"),
                    key("key_invincible", "Key: invincibility on/off", "PAGEUP"),
                    key("key_onehit", "Key: one-hit kills on/off", "PAGEDOWN"),
                    key("key_status", "Key: status line on/off", "DELETE")],
        "behaviour": {"api": 1, "families": ["wrexxial"],
                      "scripts": [{"id": "practice-mode", "lua": PRACTICE_MODE_SCRIPT}],
                      "data": {"options": {"computed": "options"}}},
        "groups": [],
    }
    return m, files


# ---------------------------------------------------------------- hitbox-overlay: hitboxes, hurtboxes and collision drawn
# The game's attack hitboxes, hurtboxes and collision cells drawn over the world in different colours with a legend,
# each layer and the whole overlay turned on and off by keyboard keys (HITBOX_OVERLAY_DESIGN.md). A Lua behaviour mod
# on the HoD proxy's generic debug view (hod.collision_boxes, hod.cell_runs, hod.cell_mask, hod.key); its art (a white
# block and a 5x7 font) is made on the player's own effect sprite container by the debug-font-art recipe (new files).
HITBOX_OVERLAY_DIR = os.path.join(HERE, "modloader", "builtin", "hitbox-overlay")
HITBOX_OVERLAY_SCRIPT = "files/behaviour/hitbox_overlay.lua"
HITBOX_OVERLAY_DATA = "files/behaviour/overlay.json"
HITBOX_OVERLAY_TESTED = set()   # (not tried in the game yet)
HITBOX_KEYS = [("F1", "F1"), ("F5", "F5"), ("F8", "F8"), ("F9", "F9"), ("INSERT", "Insert"), ("HOME", "Home"),
               ("PAGEUP", "Page Up"), ("off", "No key")]
HITBOX_AI_KEYS = [("END", "End"), ("PAGEDOWN", "Page Down"), ("DELETE", "Delete"), ("HOME", "Home"),
                  ("PAGEUP", "Page Up"), ("INSERT", "Insert"), ("off", "No key")]   # (the AI view's key: 2026-12-08,
# AI_VIEW_OVERLAY_DESIGN.md; not F10, the Windows menu key, nor F2-F4, the recomp's)


def hitbox_overlay_manifest(overlays):
    def key(oid, label, default, keys=HITBOX_KEYS):
        return {"id": oid, "label": label, "default": default,
                "choices": [{"value": v, "label": t} for v, t in keys]}
    return {
        "format": "hodmod", "format_version": 1, "id": "hitbox-overlay", "version": 6,   # (raise it with any change)
        "title": "Hitbox overlay",
        "summary": "Draws the game's attack hitboxes, hurtboxes and collision (solid ground, one-way floors, walls, "
                   "half blocks, slopes, hazards, water and Level Editor shapes) over the stage in different colours, "
                   "with a legend. Keys turn it on and off while the game window is in front: F8 everything, F5 "
                   "hitboxes, F9 hurtboxes, F1 collision, End how enemy AI reads the room. The options change the keys, the colours, the box lines and "
                   "fill, and whether it shows at a stage's start. For testing levels, enemies and mods. Needs the HoD proxy that comes with these tools.",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",   # (no online rule by mods: user)
        "needs": ["behaviour", "file-overlay", "sprite-edit"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in HITBOX_OVERLAY_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "options": [key("key_all", "Key: everything on/off", "F8"), key("key_hit", "Key: hitboxes", "F5"),
                    key("key_hurt", "Key: hurtboxes", "F9"), key("key_cells", "Key: collision", "F1"),
                    key("key_ai", "Key: AI view (rooms, targets)", "END", HITBOX_AI_KEYS),
                    {"id": "ai", "label": "AI view at a stage's start", "default": "on",
                     "choices": [{"value": "on", "label": "On (with the rest)"}, {"value": "off", "label": "Off until its key"}]},
                    {"id": "start", "label": "At a stage's start", "default": "shown",
                     "choices": [{"value": "shown", "label": "Shown"}, {"value": "hidden", "label": "Hidden"},
                                 {"value": "shown_pad", "label": "Shown; holding the left stick click 1 s also turns it on/off"},
                                 {"value": "hidden_pad", "label": "Hidden; holding the left stick click 1 s also turns it on/off"}]},
                    {"id": "colors", "label": "Colours", "default": "standard",
                     "choices": [{"value": "standard", "label": "Standard"},
                                 {"value": "contrast", "label": "High contrast"},
                                 {"value": "colorblind", "label": "Colour-blind safe"},
                                 {"value": "pastel", "label": "Pastel"}]},
                    {"id": "line", "label": "Box lines", "default": "2",
                     "choices": [{"value": "1", "label": "Thin"}, {"value": "2", "label": "Normal"},
                                 {"value": "3", "label": "Thick"}, {"value": "5", "label": "Very thick"}]},
                    {"id": "fill", "label": "Boxes", "default": "outline_fill",
                     "choices": [{"value": "outline_fill", "label": "Outline and see-through fill"},
                                 {"value": "outline", "label": "Outline only"},
                                 {"value": "light", "label": "Outline and faint fill"},
                                 {"value": "solid", "label": "Strong fill, no outline"}]}],
        "overlays": overlays,
        "behaviour": {"api": 1, "families": ["wrexxial"],
                      "scripts": [{"id": "hitbox-overlay", "lua": HITBOX_OVERLAY_SCRIPT}],
                      "data": {"overlay": HITBOX_OVERLAY_DATA, "options": {"computed": "options"}}},
        "groups": [],
    }


def hitbox_overlay_overlays(read):
    """The debug-font-art overlays (new files), made on the player's files to pin their sha256."""
    from hodlib import resrecipes

    def hod_read(rel):
        b = read("data/" + rel.lower())
        if b is None:
            raise SystemExit("the game's data/%s is not here" % rel)
        return b
    outputs = resrecipes.run("debug-font-art", {}, None, hod_read)
    out = []
    for name in sorted(outputs):
        target = resrecipes.output("debug-font-art", {}, name)[1]
        if read(target) is not None:
            raise SystemExit("the game already has a %s" % target)
        out.append({"id": "art-" + name.replace("_", "-").replace(".", "-"), "target": target, "new": True,
                    "build": {"kind": "debug-font-art", "params": {}, "output": name},
                    "sha256": hashlib.sha256(outputs[name]).hexdigest()})
    return out


def hitbox_overlay(exe, content=None):
    """(manifest, carried files)."""
    read, _stack = glyph_reader(exe, content)
    files = {}
    for src, dst in (("hitbox_overlay.lua", HITBOX_OVERLAY_SCRIPT), ("overlay.json", HITBOX_OVERLAY_DATA)):
        with open(os.path.join(HITBOX_OVERLAY_DIR, src), "rb") as f:
            files[dst] = f.read()
    return hitbox_overlay_manifest(hitbox_overlay_overlays(read)), files


# ---------------------------------------------------------------- pad-message-box: the pad on the runtime's message boxes
# The recomp runtime shows the game's message boxes (the pause menu's Exit Game "Are you sure?") as an ImGui popup that
# only a mouse click answers. The HoD proxy's host-side feature pad-message-box (tools/hodproxy/padbox.h) lets the pad
# answer it: A the first button (Yes), B the last (No). Nothing else; no files, no game code.
PAD_MESSAGE_BOX_TESTED = {WREXXIAL_060}   # (game check 2026-12-05: Exit Game box, B No, A Yes, on our source build)


def pad_message_box():
    return {
        "format": "hodmod", "format_version": 1, "id": "pad-message-box", "version": 1,   # (raise it with any change)
        "title": "Gamepad on message boxes",
        "summary": "Lets the gamepad answer the message boxes the game shows in its own window, such as the pause "
                   "menu's Exit Game \"Any unsaved data will be lost. Are you sure?\": A picks Yes (the first button) "
                   "and B picks No (the last one), with no mouse. Needs the HoD proxy that comes with these tools; an "
                   "XInput pad (Xbox-style, or one Steam Input shows as one).",
        "author": "HoD Map Editor", "made_with": MADE_WITH, "online": "safe",
        "needs": ["pad-message-box"],
        "builds": [{"name": b, "family": "wrexxial", "tested": b in PAD_MESSAGE_BOX_TESTED}
                   for b in (WREXXIAL_060, WREXXIAL_060_SETUP)],
        "features": [{"id": "pad-message-box", "families": ["wrexxial"]}],
        "groups": [],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dojutsu", default=os.path.join(ROOT, r"runtime\release\HarmonyRecomp-windows-amd64\harmonyrecomp.exe"))
    ap.add_argument("--wrexxial", default=os.path.join(ROOT, r"recomps\wrexxial\game\harmonyrecomp.exe"))
    ap.add_argument("--game-data", default=os.path.join(ROOT, "game", "game-data"))
    ap.add_argument("--research", default=os.path.join(HERE, "hodmod_sites.json"),
                    help="the chapter-list sites per build (expect/write/rva/pattern), checked against the exes")
    ap.add_argument("--stage-list", action="store_true",
                    help="also build stage-list-99.hodmod (research only: it is to become part of a chapters 33-99 mod)")
    ap.add_argument("--content", help="collision-shapes, glyphs, shield-rod, familiars, nathan: the game's user content folder (default: found "
                                      "from --wrexxial)")
    ap.add_argument("--sotn", default=SOTN_CHD,
                    help="shield-rod, familiars: your own SotN USA disc image (.chd, .cue, .bin or .iso; default "
                         "%(default)s)")
    ap.add_argument("--cotm", default=COTM_ZIP,
                    help="nathan: your own Circle of the Moon (USA) ROM (.gba or .zip; default %(default)s), read to "
                         "pin the files made from it (never carried)")
    ap.add_argument("--ooe", default=OOE_ZIP,
                    help="glyphs: your own Order of Ecclesia (USA) ROM (.nds or .zip; default %(default)s), read to "
                         "pin the art made from it (never carried)")
    ap.add_argument("--only", choices=("charlotte-jump-kick", "yoko-dive-kick", "charlotte-triple-jump", "sound-heap",
                                       "collision-shapes", "survival-arena", "hitbox-overlay",
                                       "voice-language", "practice-mode", "pad-message-box", "glyphs", "shield-rod", "familiars", "nathan", "cotm-enemies"),
                    help="build just this mod (each build rewrites its file, with a new time inside)")
    ap.add_argument("--jump-boots", action="store_true",
                    help="collision-shapes: build it with Jump Boots (needs a HoD proxy with the behaviour engine and "
                         "the pickup event; on by default once JUMP_BOOTS_IN_MOD is True)")
    ap.add_argument("--speed-boots", action="store_true",
                    help="collision-shapes: the same as --jump-boots (the Speed Boots ride the Jump Boots' switch: one "
                         "icon overlay, one behaviour block)")
    ap.add_argument("--kinds", action="store_true",
                    help="collision-shapes: build it with its blocks and mirror tags as engine kinds (version 7/8; "
                         "needs a HoD proxy with hodkinds 1; on by default once KINDS_IN_MOD is True)")
    ap.add_argument("--cotm-scripted", action="store_true",
                    help="cotm-enemies: build the scripted CotM enemies (behaviour scripts with field lines, the souls "
                         "and Lightning Orb as item_slots items, plain module clones, no compiled code; the default "
                         "since cotmkit.SCRIPTED is True)")
    ap.add_argument("--nathan-compiled", action="store_true",
                    help="nathan: build version 5 as released up to 0.5.5 (the compiled Nathan: his player module and the "
                         "HoD proxy's nathan-dss and card-icon features, which the release proxy no longer has); dev only, "
                         "never commit the .hodmod it writes. The default build is the host-only Nathan (NATHAN_HOST_IN_MOD)")
    ap.add_argument("--restamp", action="store_true",
                    help="only write the stored UUIDs (BUILTIN_UUIDS) into the built .hodmod files as they are, "
                         "without building them (their files are unchanged)")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if a.restamp:
        for folder in (OUT, DANA_OUT):
            for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
                if name.endswith(hodmod.EXT) and (not a.only or name == a.only + hodmod.EXT):
                    print(name, restamp(os.path.join(folder, name)), "bytes (UUIDs stamped)")
        return
    if a.stage_list:
        m = stage_list_99(a.dojutsu, a.wrexxial, load_research(a.research))
        data = hodmod.build_patch(stamp_uuids(m))
        open(os.path.join(OUT, "stage-list-99.hodmod"), "wb").write(data)
        print("stage-list-99.hodmod", len(data), "bytes,", sum(len(g["writes"]) for g in m["groups"]), "writes")
    makers = {"charlotte-jump-kick": lambda: charlotte_jump_kick(a.game_data),
              "yoko-dive-kick": lambda: yoko_dive_kick(a.wrexxial, a.content),
              "charlotte-triple-jump": charlotte_triple_jump,
              "sound-heap": lambda: (sound_heap(), None),
              "collision-shapes": lambda: collision_shapes(a.wrexxial, a.content, a.jump_boots or a.speed_boots or JUMP_BOOTS_IN_MOD,
                                                           a.kinds or KINDS_IN_MOD),
              "survival-arena": lambda: (survival_arena(), None),
              "hitbox-overlay": lambda: hitbox_overlay(a.wrexxial, a.content),
              "pad-message-box": lambda: (pad_message_box(), None),
              "voice-language": voice_language,
              "practice-mode": practice_mode,
              "glyphs": lambda: glyphs(a.wrexxial, a.content, a.ooe),
              "shield-rod": lambda: shield_rod(a.wrexxial, a.content, a.sotn),
              "familiars": lambda: familiars(a.wrexxial, a.content, a.sotn),
              "nathan": lambda: nathan(a.wrexxial, a.content, a.cotm, NATHAN_HOST_IN_MOD and not a.nathan_compiled),
              "cotm-enemies": lambda: cotm_enemies(a.wrexxial, a.content, a.cotm, a.cotm_scripted or _cotm_scripted())}
    for mid, make in makers.items():
        if a.only and mid != a.only:
            continue
        try:
            m, files = make()
        except SystemExit as e:   # (glyphs, shield-rod and familiars need the dev game and its DLC, the last two the SotN
            # disc too: skipped on a full run without them)
            if a.only or mid not in ("collision-shapes", "yoko-dive-kick", "hitbox-overlay", "glyphs", "shield-rod", "familiars", "nathan", "cotm-enemies") or \
                    not any(w in str(e) for w in ("was not found", "is not installed", "is not here")):
                raise
            print("%s.hodmod skipped:" % mid, e)
            continue
        data = hodmod.build_patch(stamp_uuids(m), files)
        if mid in DANA_MODS:   # (Dana's: for a pull request to her, never shipped; the powers the tools give her file)
            os.makedirs(DANA_OUT, exist_ok=True)
            open(os.path.join(DANA_OUT, mid + ".hodmod"), "wb").write(data)
            why = shippedmods.former_problem(hodmod.Patch(data).m)
            print(mid + ".hodmod", len(data), "bytes, in", DANA_OUT, "(Dana's: not shipped)")
            if why:
                print("  WARNING: the Mod Loader would refuse it as one of Dana's mods:", why)
            continue
        open(os.path.join(OUT, mid + ".hodmod"), "wb").write(data)
        shippedmods.note(OUT, hodmod.Patch(data).m)   # (the Mod Loader tells this file from an update by it)
        print(mid + ".hodmod", len(data), "bytes")


if __name__ == "__main__":
    main()
