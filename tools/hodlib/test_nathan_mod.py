"""The Nathan mod (tools/modloader/mods/nathan.hodmod, made by tools/make_hodmods.py --only nathan) in the Mod Loader,
outside the game: the loader's policy for a character's package next to overlays and features (hodmod.CHARACTER_PACKAGES),
the dlc.NN conditions, the base text banks as a text-add target, the manifest as built, its overlays on the real game
files (read only), its package assembled (the host-only Nathan since the release after 0.5.5: no module, no HoD proxy
feature; his dss-text from the package's number, his card icon a menu_icons row), and Familiars + Nathan together
(menu_icons merged, the shared EnemyParam.dat and Hard chests holding both mods' entries, no conflict). The synthetic
part still checks the loader's rules for the compiled form (player modules, nathan-dss and card-icon settings).

  .venv/Scripts/python.exe -I tools/hodlib/test_nathan_mod.py [a .hodmod to check instead of the shipped one]

Synthetic checks always; the real-file part needs the dev game (recomps/gamefiles, read only: never
copied, changed or committed), the player's CotM USA ROM zip in the checkout's root (taken into a temp loader folder
only), the built nathan.hodmod and familiars.hodmod and, for Familiars, the SotN USA CHD. Never starts the game.
"""
import hashlib
import json
import os
import shutil
import struct
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import (forkidentity, gamenames, gamepaths, hodmod, itemslots, modpackage, nathan_dss_data as nd, nathan_text, playerhost,  # noqa: E402
                    recipes, resources, resrecipes, saveremap, stage, txrc)
from hodlib import gamefiles  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []
GAME = gamefiles.GAME
EXE = os.path.join(GAME, "harmonyrecomp.exe")
CONTENT = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
MODS = os.path.join(TOOLS, "dana_mods")   # (Dana's mods, built for pull requests to her: no longer shipped, 2026-12-02)
BUILT = os.path.join(MODS, "nathan.hodmod")
FAM_BUILT = os.path.join(MODS, "familiars.hodmod")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
CHD = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
CARD_FILE = "files/card/card_slot_icon_source.png"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", exc=hodmod.PatchError):
    try:
        fn()
    except exc as e:
        check(part.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# =========================================================================== synthetic: the loader's rules
def base_manifest(**kw):
    m = {"format": "hodmod", "format_version": 1, "id": "char-test", "uuid": "00000002-0000-4000-8000-000000000002", "version": 1, "title": "t",
         "needs": ["packages"], "packages": [{"id": "c", "title": "C", "built_package": 17, "uuid": "aaaaaaaa-0000-4000-8000-000000000002"}]}
    m.update(kw)
    return m


def overlay(target="data/enemy/enemyparam.dat", **kw):
    o = {"id": "drops", "target": target, "build": {"kind": "enemy-drops", "params": {"drops": [["ya_skl", 0x6005A, 25]]}},
         "expect_sha256": "0" * 64, "sha256": "1" * 64}
    o.update(kw)
    return o


def synthetic(tmp):
    files = {"files/packages/c/data/item/x.dat": b"x"}   # (the module made on the PC: a .hodmod carries no .dll)
    pm = {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll"}
    char_pkg = [{"id": "c", "uuid": "aaaaaaaa-0000-4000-8000-000000000002", "title": "C", "built_package": 17, "player_module": pm,
                 "make": {"data/player/dllTest12.dll": {"kind": "nathan-module", "params": {}}}}]
    plain_pkg = [{"id": "c", "uuid": "aaaaaaaa-0000-4000-8000-000000000002", "title": "C", "built_package": 17}]
    needs = ["packages", "file-overlay", "table-edit", "card-icon"]
    feats = [{"id": "card-icon", "families": ["harmonyrecomp"], "settings": {"character": 12}}]
    p = hodmod.Patch(hodmod.build_patch(base_manifest(needs=needs, packages=char_pkg, overlays=[overlay()],
                                                      features=feats), files))
    check(p.m["character"] and len(p.m["overlays"]) == 1 and p.m["features"][0]["id"] == "card-icon",
          "a mod whose package brings a player character (player_module) may have overlays and features too")
    raises(lambda: hodmod.build_patch(base_manifest(needs=needs, packages=plain_pkg, overlays=[overlay()],
                                                    features=feats), files),
           "a package without a player module next to overlays is refused as before", "only one whose package brings")
    raises(lambda: hodmod.build_patch(base_manifest(needs=["packages", "card-icon"], packages=plain_pkg, features=feats),
                                      files), "... and next to features alone", "can't also change")
    grp = [{"id": "g", "when": "early", "writes": [{"id": "w", "target": {"kind": "host-rva", "rva": {"x": "0x1000"}},
                                                    "expect": "00", "write": "01"}]}]
    raises(lambda: hodmod.build_patch(base_manifest(needs=needs + ["code-patch"], packages=char_pkg,
                                                    overlays=[overlay()], groups=grp), files),
           "a character's mod with code writes (groups) is refused", "never game code or memory")
    check(not hodmod.Patch(hodmod.build_patch(base_manifest(packages=plain_pkg), files)).m["character"],
          "a plain package mod is no character mod")

    # dlc.NN conditions
    dl = hodmod.Patch(hodmod.build_patch(base_manifest(needs=needs, packages=char_pkg, overlays=[
        overlay(), overlay("dlc:07/data/enemy/enemyparam07.dat", id="d7", enabled_if="dlc.07=installed")]), files))
    check(dl.m["overlays"][1]["if"] == [("dlc.07", "installed")], "an overlay may name dlc.07=installed")
    raises(lambda: hodmod.build_patch(base_manifest(needs=needs, packages=char_pkg, overlays=[
        overlay(enabled_if="dlc.05=installed")]), files), "dlc.05 (no official package) is refused",
        "not an official DLC")
    raises(lambda: hodmod.build_patch(base_manifest(needs=needs, packages=char_pkg, overlays=[
        overlay(enabled_if="dlc.07=gone")]), files), "a dlc condition other than installed/absent is refused",
        "dlc.<NN>=installed|absent")
    raises(lambda: hodmod.parse_manifest({"format": "hodmod", "format_version": 1, "id": "g", "uuid": "00000003-0000-4000-8000-000000000003", "needs": ["code-patch"],
                                          "groups": [dict(grp[0], enabled_if="dlc.02=installed")]}),
           "a group can't name a DLC", "only overlays may")

    class FakeStack:
        def __init__(self, have):
            self.have = have

        def dlc_folder(self, n):
            return "F%02d" % n if n in self.have else None

        def dlc_claimed(self, n):
            return 1 if n in self.have else 0
    check(hodmod.dlc_values(dl, FakeStack({7})) == {"dlc.07": "installed"} and
          hodmod.dlc_values(dl, FakeStack(set())) == {"dlc.07": "absent"} and
          hodmod.dlc_values(dl, None) == {"dlc.07": "absent"}, "dlc_values: installed or absent as the content folder holds")
    sp = hodmod.Patch(hodmod.build_patch(base_manifest(needs=["packages"], packages=[dict(char_pkg[0], make=dict(char_pkg[0]["make"], **{
        "data/player/player_test12.def": {"kind": "def-clone", "params": {
            "from": "dlc:15/data/player/player_simon.def", "from_sha256": "0" * 64, "size": 164, "check": [],
            "set": [[4, "u32", 12]]}}}))]), files))
    check(hodmod.package_dlc(sp) == {15}, "package_dlc: the official packages a package's make reads (15)")
    res = hodmod.check(sp, None, None, None, None, os.path.join(tmp, "no_content"))
    check(res["status"] == "incompatible" and "Simon Belmont DLC" in res["reason"],
          "a package made from Simon's files without his DLC installed is refused (%s)" % res["reason"])

    # base text banks are a text-add target now (the Tackle, D14); a numbered bank outside its package is not
    tp = hodmod.parse_manifest({"format": "hodmod", "format_version": 1, "id": "t", "uuid": "00000004-0000-4000-8000-000000000004", "needs": ["file-overlay", "table-edit"],
                                "overlays": [{"id": "t", "target": "data/text/textres_en.txrc", "build": {
                                    "kind": "text-add", "params": {"lang": "en", "strings": [[13, 166, "Tackle"]]}},
                                    "expect_sha256": "0" * 64, "sha256": "1" * 64}]})
    check(tp["overlays"][0]["target"] == "data/text/textres_en.txrc", "text-add on a base text bank")
    raises(lambda: hodmod.parse_manifest({"format": "hodmod", "format_version": 1, "id": "t", "uuid": "00000005-0000-4000-8000-000000000005",
                                          "needs": ["file-overlay", "table-edit"], "overlays": [dict(
                                              tp["overlays"][0], target="data/text/textres_de.txrc", build={
                                                  "kind": "text-add", "params": {"lang": "en", "strings": [[13, 1, "x"]]}},
                                              expect_sha256="0" * 64, sha256="1" * 64, enabled_if=None)]}),
           "a text-add's lang must be its bank's", "lang is its text bank")

    # the Mod Loader: a character mod only from the tools; settings merged; computed settings
    data = os.path.join(tmp, "loader")
    os.makedirs(os.path.join(data, "hodmods"))
    with open(os.path.join(data, "hodmods", "char-test.hodmod"), "wb") as f:
        f.write(hodmod.build_patch(base_manifest(needs=["packages", "file-overlay", "table-edit"], packages=char_pkg,
                                                 overlays=[overlay()]), files))
    mods = hodmods.Mods(os.path.join(tmp, "none"), data, lambda n, d: d, lambda n, v: None, lambda cfg: None)
    m = next(x for x in mods.scan({}, {})[0] if x["id"] == "char-test")
    check(m["status"] == "incompatible" and "only the mods that come with the tools" in m["reason"],
          "an added (not built-in) character mod with game file changes is refused (%s)" % m["reason"])

    class P:
        def __init__(self, mid, features, packages=()):
            self.m = {"features": features, "packages": list(packages)}
            self.id = mid
    nat = {"id": "nathan", "title": "Nathan", "patch": P("nathan", [
        {"id": "nathan-dss", "families": ["harmonyrecomp"], "settings": {"character_id": 12}},
        {"id": "card-icon", "families": ["harmonyrecomp"], "settings": {"character": 12}}],
        [{"id": "nathan", "player_module": {"code": "nathan"}}]),
        "check": {"plan": {"features": ["nathan-dss", "card-icon"],
                           "feature_values": {"card-icon": {"card_frame": 180, "card_dim_frame": 181}}}}}
    fam = {"id": "familiars", "title": "Familiars", "patch": P("familiars", [
        {"id": "card-icon", "families": ["harmonyrecomp"], "settings": {"character": 2}}]),
        "check": {"plan": {"features": ["card-icon"],
                           "feature_values": {"card-icon": {"card_frame": 180, "card_dim_frame": 181}}}}}
    ids = ["card-icon", "nathan-dss"]
    st = hodmods.Mods.hub_settings([fam, nat], ids)
    check(st == {"card-icon": {"character_1": 2, "character_2": 12}, "nathan-dss": {"character_id": 12}},
          "hub_settings: card-icon merged from both mods (no 'other settings' refusal), nathan-dss as the mod's")
    inst = {("nathan", "nathan"): {"package": 42}}
    comp = hodmods.Mods.hub_computed([fam, nat], ids, inst)
    check(comp == {"card-icon": {"card_frame": 180, "card_dim_frame": 181},
                   "nathan-dss": {"pair_text_first": nd.pair_text_first(42)}},
          "hub_computed: nathan-dss's from its package's number (42), card-icon's frames from the checks")
    raises(lambda: hodmods.Mods.hub_computed([nat], ids, {}), "nathan-dss without its package installed stops the start",
           "is not installed")
    other = dict(fam, check={"plan": {"features": ["card-icon"],
                                      "feature_values": {"card-icon": {"card_frame": 190, "card_dim_frame": 191}}}})
    raises(lambda: hodmods.Mods.hub_computed([other, nat], ids, inst), "two mods' card frames that differ stop it",
           "other values")
    mods.built = os.path.join(data, "built")
    folder = mods.write_feature_data(st, {}, comp)
    txt = {fid: open(os.path.join(folder, fid, fid + ".txt"), encoding="utf-8").read() for fid in ids}
    got, log = nd.parse_settings(txt["nathan-dss"])
    check(got["pair_text_first"] == nd.pair_text_first(42) and got["character_id"] == 12,
          "nathan-dss.txt names package 42's text bank, through the proxy's reader (log %s)" % (log or "none"))
    check(txt["card-icon"].splitlines()[1:] == ["card_frame 180", "card_dim_frame 181", "character_1 2", "character_2 12"],
          "card-icon.txt: the frames, then both characters")
    raises(lambda: mods.write_feature_data(st, {}, {}), "settings files without the computed values are refused",
           "own settings")


# =========================================================================== real files
class HidingStack(hodmod.Stack):
    """The game's files as a Stack, but with some official DLC packages taken out (as if not installed)."""

    def __init__(self, gd, content, hide):
        super().__init__(gd, None, content)
        self.hide = set(hide)

    def dlc_folder(self, n):
        return None if n in self.hide else super().dlc_folder(n)

    def dlc_claimed(self, n):
        return 0 if n in self.hide else super().dlc_claimed(n)


def chest_items(b, style=4):
    out = []
    for gm in stage.SetFile.parse(b).gimmicks:
        if gm.name == "treasureBox" and struct.unpack_from(">I", gm.params, 0)[0] == style:
            out.append([struct.unpack_from(">HHI", gm.params, 16 + k) for k in range(0, len(gm.params) - 16, 8)])
    return out


def enemy_drops(b):
    return {b[12 + 96 * k + 0x50:12 + 96 * k + 0x60].split(b"\0")[0].decode("latin-1"):
            struct.unpack_from(">II", b, 12 + 96 * k + 0x1C) for k in range(struct.unpack_from(">I", b, 8)[0])}


def real(tmp, built=BUILT):
    """The real-file checks on built (a .hodmod path, the shipped one): the host-only Nathan (version 7, the release
    after 0.5.5: Nathan on the Simon character host, his DSS in Lua; no player module, no HoD proxy feature)."""
    import make_hodmods   # (the host Nathan's names, H6)
    from hodlib import kinds as kd
    need = [p for p in (EXE, built, COTM_ZIP) if not os.path.isfile(p)]
    if need:
        print("(not here: %s: the real-file checks were skipped)" % need[0])
        return
    gd = hodmod.exe_game_data(EXE)
    watch = [os.path.join(gd, "data", d) for d in ("player", "enemy", "text", "stage", "opd/menu", "opd/weapon")] + \
        [CONTENT]
    before = {w: sorted((os.path.relpath(os.path.join(d, n), w), os.path.getsize(os.path.join(d, n)))
                        for d, _s, ns in os.walk(w) for n in ns) for w in watch}
    g = hodmod.Patch(built)
    m = g.m
    hu = make_hodmods.nathan_host_uuid()
    print("  (the shipped nathan.hodmod: the host-only Nathan)")
    # ---- the manifest as built
    check(g.id == "nathan" and m["online"] == "safe" and m["backup"] == ["saves"] and
          set(m["needs"]) == {"packages", "resources", "cotm-convert", "file-overlay", "table-edit", "sprite-edit",
                              "item-slots", "behaviour"} and
          len(m["item_slots"]) == 20 and m["version"] == 10,
          "nathan.hodmod v10: online safe, saves backed up, needs %s (no nathan-dss, no card-icon)" %
          ", ".join(m["needs"]))
    check({f["id"] for f in m["features"]} == {"behaviour", "kinds"},
          "features: only the engine's (behaviour, kinds): no HoD proxy feature of his own (%s)" %
          [f["id"] for f in m["features"]])
    check(all(it.get("characters") == [{"character": hu}] and [12, "u32", 0] in it["set"] for it in m["item_slots"]),
          "his 20 cards: the host Nathan named, mask set 0 (his seat's bit at each start, HOST_CARDS_RE P2)")
    from hodlib import charseats
    for other, bits in ((False, 0x1000), (True, 0x800)):   # (his seat 13, or 12 when another mod holds 13: pooled)
        seats = charseats.assign([(g.uuid, "nathan", m["characters"])] + ([(
            "00000000-0000-4000-8000-0000000000c0", "other", [{"uuid": "00000000-0000-4000-8000-0000000000c1",
                                                              "name": "Other", "seat": 13, "pin": None}])]
            if other else []))
        sl = itemslots.Slots()
        sl.items = {it["uuid"]: it for it in m["item_slots"]}
        sl.owner = {it["uuid"]: g.uuid for it in m["item_slots"]}
        itemslots.seat_bits(sl, seats, {g.uuid: m["characters"]})
        check(not sl.errors and len(sl.bits) == 20 and set(sl.bits.values()) == {bits},
              "a start with him on %d: every card's mask 0x%X" % (12 if other else 13, bits))
    check(len(m["packages"]) == 1, "one package (the compiled Nathan's is gone)")
    spec = m["packages"][0]
    check(spec["id"] == make_hodmods.NATHAN_HOST_PKG and spec["player_module"] is None and
          spec["seat"] == make_hodmods.NATHAN_HOST_SEAT and set(spec["seat_files"]) == set(make_hodmods.NATHAN_HOST_TAKES)
          and spec["max_package"] == 63,
          "his package: no module, seat 13, its body sprite and voice banks at the seat's names, loader-numbered")
    check(len(m["characters"]) == 1 and m["characters"][0]["uuid"] == hu and m["characters"][0]["pin"] is None and
          m["behaviour"]["characters"]["nathan"]["host"] == "simon",
          "characters: the host Nathan only (no pin), with his behaviour host entry on simon")
    kinds_of = {k: v["kind"] for k, v in spec["make"].items()}
    check("data/player/dllTest12.dll" not in kinds_of and "nathan-module" not in kinds_of.values() and
          kinds_of.get(make_hodmods.NATHAN_HOST_DEF) == "def-clone" and kinds_of.get("data/menu/") == "nathan-menu-art"
          and all(spec["make"][k]["params"] == make_hodmods.NATHAN_HOST_ART for k, v in kinds_of.items()
                  if v == "cotm-nathan-art"),
          "its make: def from host simon, menu art, the art run with weapon \"game\" (one run); no module")
    rs = m["resources"]
    check(rs["sources"][0]["kind"] == "gba-rom" and rs["sources"][0]["accept"][0]["game_code"] == "AAME" and
          rs["files"] == [{"name": "raw/cotm/rom.gba", "from": "cotm", "get": {"offset": 0, "size": 8 << 20},
                           "sha256": rs["sources"][0]["accept"][0]["sha256"], "size": 8 << 20}],
          "resources: the whole CotM USA ROM, sha256-pinned")
    names = set(zipfile.ZipFile(built).namelist())
    check(names == {"hodmod.json", CARD_FILE, "files/nathan/graves_down_spike.png",
                    "files/nathan/graves_diagonal_spike.png", "files/nathan/nathan_menu_art.png",
                    *make_hodmods.NATHAN_HOST_FILES.values()} and not any(n.lower().endswith((".dll", ".h")) for n in names),
          "it carries Dana's own art and the host Nathan's script and data only: no game, ROM or module file")
    bh = m["behaviour"]
    comp = {d["name"]: d.get("computed") for d in bh["data"] if "computed" in d}
    check(comp == {"dss-text": "package-text"}, "dss-text is the loader's package-text (no nathan-dss feature)")
    icons = bh["kinds"].get("menu_icons") or []
    check(len(icons) == 1 and icons[0]["characters"] == [{"character": hu, "as": "id"}] and
          icons[0]["frame"] == "card-icon/card_frame",
          "his card icon: a menu_icons row naming him by reference, the card-icon recipe's frames")
    ov_kinds = [o["build"]["kind"] for o in m["overlays"]]
    dlc_ov = {o["id"]: o["if"] for o in m["overlays"] if hodmod.split_dlc(o["target"])}
    host_ov = [o for o in m["overlays"] if o["id"].startswith("host-equip-bits-")]
    host_dlc = sum(1 for o in host_ov if hodmod.split_dlc(o["target"]))
    wp_ov = [o for o in m["overlays"] if o["id"].startswith("host-weapon-")]
    check(len(host_ov) == 8 and host_dlc == 6 and m["overlays"][-len(host_ov):] == host_ov,
          "his equipment bits: 8 tables (6 on DLC), last")
    check(sorted(o["target"] for o in wp_ov) == sorted("data/opd/weapon/wp/" + n
                                                       for n in make_hodmods.NATHAN_HOST_WEAPON_FILES) and
          all(o["new"] and o["build"]["params"] == make_hodmods.NATHAN_HOST_ART for o in wp_ov),
          "p_wpf0 (its palette and pages p_wpf1-2, c_wpf0, f_wpf0) as new game files from his own art run")
    check(ov_kinds.count("table-row") == 1 and ov_kinds.count("text-add") == 6 and ov_kinds.count("table-bits") == 8
          and ov_kinds.count("enemy-drops") == 2 and ov_kinds.count("chest-items") == 10 and
          ov_kinds.count("card-icon-art") == 2 and ov_kinds.count("cotm-nathan-art") == 5,
          "overlays: the Tackle, its text in six base banks, 2 drop tables, 10 Hard boss chests, the card icon, his 8 "
          "bits tables, his 5 weapon files; no compiled Nathan's permission bits (%d)" % len(ov_kinds))
    tackle = next(o for o in m["overlays"] if o["id"] == "tackle")
    check(tackle.get("raw_params") is not None and
          [0x2C, "u32", {"character": hu, "as": "bit"}] in tackle["raw_params"]["set"],
          "the Tackle's mask is his seat bit by reference")
    check(all(c == [("dlc.%02d" % hodmod.split_dlc(next(o["target"] for o in m["overlays"] if o["id"] == oid))[0],
                     "installed")] for oid, c in dlc_ov.items()) and len(dlc_ov) == 6 + host_dlc and
          not any(o["if"] for o in m["overlays"] if not hodmod.split_dlc(o["target"])),
          "every overlay on an official DLC's file is on only where that DLC is installed (6 + %d)" % host_dlc)

    # ---- the ROM taken into a temp loader folder, as the gear would
    res = resources.Resources(os.path.join(tmp, "loader", "hodmods"), g.id, rs)
    t0 = time.time()
    st = res.extract("cotm", COTM_ZIP)
    check(st["ready"], "the ROM taken from the zip into the temp loader folder (%.1f s)" % (time.time() - t0))
    # ---- the overlays on the real game (read only)
    stack = hodmod.Stack(gd, None, CONTENT)
    t0 = time.time()
    r = hodmod.check(g, EXE, gd, None, None, CONTENT, stack, res.reader())
    check(r["status"] == "compatible", "nathan.hodmod on the dev game: %s (%s), %.1f s" % (r["status"], r["reason"],
                                                                                         time.time() - t0))
    if not r["plan"]:
        return
    files = r["plan"]["files"]
    last = {o["target"]: o for o in m["overlays"]}
    check(len(files) == len(last) and all(sha(files[t]) == o["sha256"] for t, o in last.items()),
          "every overlay's file comes out as the mod's sha256 says (%d files)" % len(files))
    check(all(t in files and stack.original(t) is None for t in ("data/opd/weapon/wp/" + n for n in
                                                               make_hodmods.NATHAN_HOST_WEAPON_FILES)) and
          files["data/opd/weapon/wp/p_wpf0.opd"][:4] != b"\0\0\0\0",
          "p_wpf0.opd and its files are served as new game files (dss.lua's hod.sprite finds them)")
    check(r["plan"]["feature_data"] == {} and r["plan"]["feature_values"] == {"card-icon": {"card_frame": 180,
                                                                                            "card_dim_frame": 181}},
          "no feature data; the card icon run's frames (180/181, Dana's) for the menu_icons row")
    check(r["plan"]["behaviour"].get("menu_icons") == [dict(icons[0], characters=[13])],
          "the menu_icons row's character resolves to his seat (13 as made)")
    from hodlib import charmodules
    less = charmodules.seatless_seats([(g.uuid, "Nathan", m["characters"])], {hu: "simon"})   # (OpenHoD: no seats)
    rs = hodmod.check(g, EXE, gd, None, None, CONTENT, hodmod.Stack(gd, None, CONTENT), res.reader(), seats=less)
    check(rs["status"] != "incompatible" and rs["plan"]["behaviour"].get("menu_icons") == [dict(icons[0], characters=[hu])],
          "on OpenHoD the same file goes in and the row names him by UUID (%s %s)" % (rs["status"], rs["reason"]))
    # (no seat bit there: his own "equips" has to open what the 8 tables open, B-fork-nathan-skill-list-empty)
    equips = charmodules.equips_with_items(m["characters"][0].get("equips"), rs["plan"]["seatless_items"][hu]) or {}
    missing = []
    for o in host_ov:
        items = charmodules.seat_edit_items(o, stack.original)
        missing += ["%s (can't be read)" % o["id"]] if items is None else set(items) - set(equips.get("items") or [])
    bible, axe, plate = (gamenames.find(k, n).uuid for k, n in (("subweapon", "bible"), ("subweapon", "axe"),
                                                                ("armor", "leather-plate")))
    check(not missing and {bible, axe, plate} <= set(equips.get("items") or []),
          "on OpenHoD he may use every armour and sub-weapon his tables open, Bible, Axe and Leather Plate among them "
          "(%d missing)" % len(missing))
    check(gamenames.find("weapon", "vampire-killer").uuid not in (equips.get("items") or []) and "like" not in equips,
          "and not Simon's own whip")
    check(len(equips.get("items") or []) == 180,
          "179 items of the game and the Tackle (his cards and whip are added by the start)")
    tackle_u = itemslots.pin_uuid(g.uuid, "martial", 11)   # (B-fork-nathan-tackle-not-listed)
    numbers = saveremap.current_numbers({})
    check(("item", itemslots.value("martial", 11, "id"), tackle_u) in forkidentity.entries(numbers) and
          tackle_u in (equips.get("items") or []), "the Tackle's UUID, as the start gives it to the game, is one he may use")
    check(not [n for n in rs.get("notes") or [] if "character-permission" in n],
          "no note that his permission edits are left out: \"equips\" covers them")
    mart = files["data/player/martialartsset.dat"]
    check(struct.unpack_from(">I", mart, 8)[0] == 12 and
          struct.unpack_from(">IIII", mart, 16 + 60 * 11)[1:3] == (166, 166) and
          struct.unpack_from(">I", mart, 16 + 60 * 11 + 0x2C)[0] == 0x1000,
          "the Tackle is Martial Art 11 (text 166, his seat 13's bit)")
    en = txrc.read(files["data/text/textres_en.txrc"])[1][0]
    check(en[13][166] == "Tackle" and len(en[13]) == len(en[14]) == 167, "the base English skill text gets the Tackle "
          "at 166")
    guard = files["data/player/guardset.dat"]
    rows = struct.unpack_from(">I", guard, 8)[0]
    masks = [struct.unpack_from(">I", guard, 16 + 78 * k + 0x14)[0] for k in range(rows)]
    orig = hodmod.Stack(gd).get("data/player/guardset.dat")
    omasks = [struct.unpack_from(">I", orig, 16 + 78 * k + 0x14)[0] for k in range(rows)]
    check(all((a | (0x1000 if a & 0x200 else 0)) == b for a, b in zip(omasks, masks)) and any(a & 0x200 for a in omasks),
          "guardset.dat: his bit (seat 13) on every one of Simon's armour rows, no seat 12 bit, nothing else")
    drops = enemy_drops(files["data/enemy/enemyparam.dat"])
    check(0x6005A in drops["ya_skl"] and 0x6005F in drops["medusa"] and 0x6005B in drops["honeb"],
          "EnemyParam.dat: Skeleton drops Mercury (90), Medusa Head Cockatrice (95), Bone Pillar Salamander (91)")
    c1 = chest_items(files["data/stage/stage00_01_set_hard.dat"])
    check(sum((6, 108, 10) in c for c in c1) == 1, "Hard boss chest: Chapter 2 Saturn (108), chance 10 (1%)")
    # ---- without optional DLC: those overlays off, the mod still on; without Simon: refused
    r2 = hodmod.check(g, EXE, gd, None, None, CONTENT, HidingStack(gd, CONTENT, {3, 7}), res.reader())
    off = {o["id"] for o in m["overlays"]} - {o["id"] for o in r2["plan"]["overlays"]} if r2["plan"] else None
    check(r2["status"] == "compatible" and off == {"drops-dlc07", "chest-stage00-09", "chest-stage00-11",
                                                   "host-equip-bits-guardset-dlc03", "host-equip-bits-guardset-dlc07"},
          "without Lord of Flies and Legend of Fuma: their 5 overlays are off, the rest on (%s)" % r2["reason"])
    r3 = hodmod.check(g, EXE, gd, None, None, CONTENT, HidingStack(gd, CONTENT, {15}), res.reader())
    check(r3["status"] == "incompatible" and "Simon Belmont" in r3["reason"],
          "without the Simon Belmont DLC: %s" % r3["reason"])

    # ---- the package, assembled at package 43 as the loader would
    def read(rel):
        b = stack.original(rel)
        if b is None:
            raise OSError("the game's %s is missing" % rel)
        return b
    t0 = time.time()
    hp = modpackage.assemble(spec, g.files, res, 43, read, mod_id=g.id)
    print("     package assembled: %d files in %.1f s" % (len(hp), time.time() - t0))
    hd = hp.get("data/player/player_test13.def", b"")
    check(len(hd) == 164 and struct.unpack_from(">I", hd, 4)[0] == 13 and hd[0x7C:0x8C].rstrip(b"\0") == b"chost13/p_ch13"
          and struct.unpack_from(">I", hd, 0x30)[0] == 0x33 + make_hodmods.NATHAN_HOST_WEAPON,
          "player_test13.def: from host simon, seat 13, chost13/p_ch13, his own weapon row's item")
    check(struct.unpack_from(">H", hd, 0x2C)[0] == 0x7FFC and
          struct.unpack_from(">II", hd, 0x60) == (make_hodmods.NATHAN_ITEM["mercury"],
                                                  make_hodmods.NATHAN_ITEM["salamander"]),
          "player_test13.def: equipment rows 0x7FFC (RB and Enchanted on), Mercury + Salamander at words 12/13")
    check([struct.unpack_from(">I", hd, o)[0] for o in (0x08, 0x0C, 0x10)] == [0xAC060000, 0xAC070000, 0xAC080000],
          "player_test13.def: name, biography and short name are package 43's groups 6-8")
    ok = True
    for lang in nathan_text.LANGS:
        gr = txrc.read(hp["data/text/textres43_%s.txrc" % lang])[1][0]
        ok = ok and len(gr) == 17 and [gr[k][0] for k in (6, 7, 8)] == list(make_hodmods.NATHAN_NAME[lang]) and \
            gr[13] == nathan_text.names(lang) and gr[14] == nathan_text.descriptions(lang) and \
            gr[0][0] == (make_hodmods.NATHAN_HOST_WHIP_TEXT.get(lang) or make_hodmods.NATHAN_HOST_WHIP_TEXT["en"])[0]
    check(ok, "textres43_*: 17 groups; whip, name (6-8), card names, rules, 100 pair descriptions and the Tackle (13/14)")
    pt = hodmod.package_text_computed(43)
    first = pt["text_bank"] | 0x0E << 16 | 20   # (dss.lua's PAIR_TEXT)
    gr = txrc.read(hp["data/text/textres43_en.txrc"])[1][0]
    check(pt == {"package": 43, "text_bank": 0xAC000000} and first == nd.pair_text_first(43) and
          gr[14][first & 0xFFFF].startswith("Mercury + Salamander"),
          "package-text (0x%08X): dss.lua's pair text names the first pair's description in package 43's bank" % first)
    hw = hp.get("data/item/weaponset_dlc43.dat", b"")
    check(hw[:4] == b"WEPN" and struct.unpack_from(">II", hw, 8) == (2, make_hodmods.NATHAN_HOST_WEAPON) and
          struct.unpack_from(">I", hw, 16 + 0x38)[0] == 0x1000 and struct.unpack_from(">I", hw, 166 + 0x38)[0] == 0x1000
          and struct.unpack_from(">II", hw, 166 + 0x3C) == (1, 1),
          "weaponset_dlc43.dat: the whip at 0x95 and Card Swap at 0x96 (text index 1), seat 13's bit")
    gr = txrc.read(hp["data/text/textres43_en.txrc"])[1][0]
    check(gr[0][1] == make_hodmods.CARD_SWAP_TEXT[0] and gr[1][1] == make_hodmods.CARD_SWAP_TEXT[1] and
          struct.unpack_from(">I", hd, 0x34)[0] == 0xC9, "Card Swap: named at index 1 of groups 0/1, his def's word 1")
    check("data/opd/player/chost13/p_ch13.opd" in hp and "data/sound/VX_CH13.xwb" in hp and "data/menu/ui_face12.dds" in hp
          and not any("nathan/" in k or "NATHN" in k or k.endswith((".dll", ".h", "nathan-dss.dat")) or
                      k.startswith("data/opd/weapon/wp/p_wpf") for k in hp),
          "body sprite, voice banks and menu art at seat 13's names; no module, headers, feature data or weapon copy")
    clash = [k for k in hp if k.startswith("data/") and stack.original(k.lower()) is not None]
    check(not clash, "no package file is a game file (%s)" % clash[:3])
    # ---- the behaviour data the loader writes at Start: dss-text from the package's number
    act = [{"id": "nathan", "title": "Nathan", "patch": g, "check": r}]
    bm = hodmods.Mods.behaviour_mods(act, {("nathan", make_hodmods.NATHAN_HOST_PKG): {"package": 43}})
    dt = json.loads(bm[0][1]["built"]["data"]["dss-text"]) if bm else None
    check(dt == {"package": 43, "text_bank": 0xAC000000}, "behaviour_mods: dss-text {package, text_bank} (%s)" % dt)
    raises(lambda: hodmods.Mods.behaviour_mods(act, {}), "without his package installed the start is refused",
           "is not installed")

    # ---- Familiars + Nathan together
    if not (os.path.isfile(FAM_BUILT) and os.path.isfile(CHD)):
        print("(no familiars.hodmod or SotN CHD: the together checks were skipped)")
    else:
        fam = hodmod.Patch(FAM_BUILT)
        fres = resources.Resources(os.path.join(tmp, "loader", "hodmods"), fam.id, fam.m["resources"])
        fres.extract("sotn", CHD)
        outs = {}
        for order in (("familiars", "nathan"), ("nathan", "familiars")):
            s = hodmod.Stack(gd, None, CONTENT)
            plans = {}
            for mid in order:
                p, rd = (fam, fres) if mid == "familiars" else (g, res)
                rr = hodmod.check(p, EXE, gd, None, None, CONTENT, s, rd.reader())
                plans[mid] = rr
                if rr["plan"]:
                    s.commit(mid, rr, p.m["title"])
            ok = all(plans[x]["status"] in ("compatible", "potential") for x in order)
            check(ok, "%s: both on (%s)" % (" > ".join(order), "; ".join("%s %s: %s" % (x, plans[x]["status"],
                                                                                       plans[x]["reason"]) for x in order)))
            if not ok:
                continue
            second = plans[order[1]]["reason"] or ""
            check("tested with" not in second and "'s version" not in second,
                  "%s: the second mod has no \"made on another mod's version\" note (%s: %s)" % (
                      " > ".join(order), plans[order[1]]["status"], second))
            check(not hodmod.conflicts([fam, g]), "no conflict between them (touches, requires)")
            act2 = [{"id": x, "title": x, "patch": fam if x == "familiars" else g, "check": plans[x]} for x in order]
            import modloader.modloader as ml
            kp = ml._kinds_plan(act2, {}, lambda f: True)
            merged = kd.merge(kp["mods"])
            got = sorted((ic["character"], ic["frame"], ic["dim_frame"]) for ic in merged["menu_icons"])
            check(got == [(2, 180, 181), (13, 180, 181)],
                  "menu_icons merged: Alucard (2) and Nathan on his seat (13), one set of frames (%s)" % got)
            ep = enemy_drops(s.data["data/enemy/enemyparam.dat"])
            check(0x6006F in ep["armc02"] and 0x6005A in ep["ya_skl"] and 0x60072 in ep["imp"],
                  "EnemyParam.dat holds both mods' drops (Bat Card, Mercury, Demon Card)")
            ch7 = s.data["dlc:01/data/stage/stage00_04_set_hard.dat"]
            check(sum((6, 99, 10) in c for c in chest_items(ch7)) == 1 and
                  sum((6, 113, 30) in c for c in chest_items(ch7, 5)) == 5,
                  "Chapter 7 Hard: Nathan's Unicorn in the boss chest, the Faerie Card in the 5 purple chests")
            outs[order] = {t: s.data[t] for t in ("data/enemy/enemyparam.dat", "dlc:01/data/stage/stage00_04_set_hard.dat",
                                                  "dlc:02/data/stage/stage00_03_set_hard.dat",
                                                  "data/opd/menu/p_ui_equip0.opd")}
        if len(outs) == 2:
            a, b = outs.values()
            check(a == b, "the shared files come out the same in either order")
    after = {w: sorted((os.path.relpath(os.path.join(d, n), w), os.path.getsize(os.path.join(d, n)))
                       for d, _s, ns in os.walk(w) for n in ns) for w in watch}
    check(after == before, "the game's folders are as they were (nothing written)")


def main():
    tmp = tempfile.mkdtemp(prefix="nathan_mod_")
    built = sys.argv[1] if len(sys.argv) > 1 else BUILT   # (a build to check instead of the shipped one)
    try:
        synthetic(os.path.join(tmp, "s"))
        real(os.path.join(tmp, "r"), built)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        resrecipes._MEM.clear()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
