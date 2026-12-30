"""hodlib/artbrowse.py, the Mod Loader's Art & Sounds page's side (ROM_ART_RECIPES.md section 20).

Synthetic (always): a DxLib game folder and a png-game folder made in a temp folder (a .bmp sheet, a .wav, a .png
page): the source list, the games, the catalog (found items and the known recipes' items), sprite frames as PNG, a
sound as WAV, an icon from a frame, the snippets (each checked by resources.parse and its kind's parse) and merging
a snippet into a mod (a source the mod already has for that game reused).
Golden (the player's own dumps, read only, each skipped when absent): every dump in the checkout's root (or
HOD_DUMPS_DIR) that the
readers know, and the Steam installs in X:/STEAM/steamapps/common: its games, the catalog, the first and last sprite,
sound and icon previewed, a snippet merged into a mod that the Mod Loader's check takes.

  .venv/Scripts/python.exe -I tools/hodlib/test_artbrowse.py [--quick]
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import artbrowse as ab  # noqa: E402
from hodlib import hodmod2, modpackage, resources, resrecipes, romart  # noqa: E402

FAILS = []
STEAM = "X:/STEAM/steamapps/common"
DUMPS = os.environ.get("HOD_DUMPS_DIR", ROOT)   # (where the dumps are: the checkout's root)


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(f, words, what):
    try:
        f()
    except (ab.BrowseError, ValueError) as e:
        check(words in str(e), "%s (refused: %s)" % (what, e))
        return
    check(False, what + " (not refused)")


# ------------------------------------------------------------------------------------------------ synthetic games

def bmp8(w, h, pixels, palette):
    """An 8-bit .bmp (bottom-up rows)."""
    row = (w + 3) & ~3
    body = b"".join(bytes(pixels[y * w:(y + 1) * w]) + bytes(row - w) for y in range(h - 1, -1, -1))
    pal = b"".join(bytes((b, g, r, 0)) for r, g, b in palette) + bytes(4 * (256 - len(palette)))
    off = 14 + 40 + 1024
    return (b"BM" + struct.pack("<IHHI", off + len(body), 0, 0, off) +
            struct.pack("<IiiHHIIiiII", 40, w, h, 1, 8, 0, len(body), 2835, 2835, 256, 0) + pal + body)


def wav_bytes(n=4000, rate=11025):
    buf = io.BytesIO()
    w = wave.open(buf, "wb")
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(b"".join(struct.pack("<h", (i * 97 % 2000) - 1000) for i in range(n)))
    w.close()
    return buf.getvalue()


def png_bytes(w, h, cells):
    from PIL import Image
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for (x, y, cw, ch), col in cells:
        for yy in range(y + 2, y + ch - 2):
            for xx in range(x + 2, x + cw - 2):
                im.putpixel((xx, yy), col)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def make_games(tmp):
    """(dxlib exe, png-game exe): two small game folders."""
    dx = os.path.join(tmp, "dxgame")
    os.makedirs(os.path.join(dx, "data", "graphic"))
    with open(os.path.join(dx, "mygame.exe"), "wb") as f:
        f.write(b"MZ synthetic dxlib game")
    px = [((x // 16) + 1 if 3 <= x % 16 <= 12 and 3 <= y <= 12 else 0) for y in range(16) for x in range(32)]
    with open(os.path.join(dx, "data", "graphic", "sheet.bmp"), "wb") as f:
        f.write(bmp8(32, 16, px, [(0, 0, 0), (255, 0, 0), (0, 0, 255)]))
    with open(os.path.join(dx, "data", "bell.wav"), "wb") as f:
        f.write(wav_bytes())
    pg = os.path.join(tmp, "pnggame")
    os.makedirs(os.path.join(pg, "data", "sub"))
    with open(os.path.join(pg, "Game.exe"), "wb") as f:
        f.write(b"MZ synthetic png game")
    with open(os.path.join(pg, "data", "sub", "page.png"), "wb") as f:
        f.write(png_bytes(48, 24, [((0, 0, 24, 24), (0, 200, 0, 255)), ((24, 0, 24, 24), (200, 200, 0, 255))]))
    return os.path.join(dx, "mygame.exe"), os.path.join(pg, "Game.exe")


def frag_ok(frag, kind):
    try:
        resources.parse(frag["resources"])
        if kind == "rom-sprite":
            romart.parse(next(iter(frag["make"].values()))["params"])
        return True
    except Exception as e:  # noqa: BLE001
        print("   ", e)
        return False


def manifest(packages=True):
    m = {"format": "hodmod", "format_version": 1, "id": "art-browser-test", "uuid": "5e1b7c2a-3f4d-4a8e-9b6c-1d2e3f4a5b6c",
         "version": 1, "title": "Art browser test", "author": "test", "online": "safe", "needs": []}
    if packages:
        m["packages"] = [{"id": "p1", "uuid": "5e1b7c2a-3f4d-4a8e-9b6c-1d2e3f4a5b6d", "title": "Art",
                          "built_package": 17, "make": {}}]
    return m


def synthetic(tmp):
    ab.configure(os.path.join(tmp, "data"))
    dx, pg = make_games(tmp)
    check(any(k["kind"] == "dxlib-game" for k in ab.kinds()) and all(k["games"] for k in ab.kinds()),
          "kinds: every source kind a reader table names, with its games")
    refused(lambda: ab.add_source("nds-rom", os.path.join(tmp, "none.nds")), "no file", "a path that isn't there")
    refused(lambda: ab.add_source("dxlib-game", os.path.join(tmp, "dxgame", "data", "bell.wav")), "",
            "a file that isn't the game's program")
    s1 = ab.add_source("dxlib-game", dx)
    s2 = ab.add_source("png-game", pg)
    check(ab.add_source("dxlib-game", dx)["id"] == s1["id"] and len(ab.list_sources()) == 2,
          "the same file again is the entry it has")
    with open(os.path.join(tmp, "data", "game_library.json"), encoding="utf-8") as f:
        st = json.load(f)
    check(st["format"] == "hod-game-library" and {x["path"] for x in st["files"]} == {dx, pg},
          "the list is kept in the loader's data folder (Your games)")

    games = ab.games_of(s1["id"])
    check({g["code"] for g in games} == {"RKS-STEAM", "RKSF-STEAM"}, "a codeless folder no pin tells apart: every game "
          "of its kind offered (%s)" % [g["code"] for g in games])
    cat = ab.catalog(s1["id"], -1, "RKS-STEAM")
    found = [x for x in cat["sprites"] if x["from"] == "found"]
    check([x["spec"]["file"] for x in found] == ["data/graphic/sheet.bmp"], "found: the folder's .bmp sheet")
    check(any(x["from"] == "recipe" for x in cat["sprites"]), "the known recipes' sources for that game are listed")
    check([x["spec"] for x in cat["sounds"] if x["from"] == "found"] == [{"format": "dxlib-wav", "file": "data/bell.wav"}],
          "found: the folder's .wav")
    check(cat["icon_from_frames"], "an icon can be cut from a frame (DxLib)")

    o = ab.open_sprite(s1["id"], -1, "RKS-STEAM", found[0]["spec"])
    check(o["spec"]["cell"] == [32, 16] and len(o["frames"]) == 1, "cell null: the sheet's own size (%s)" % o["spec"]["cell"])
    o = ab.open_sprite(s1["id"], -1, "RKS-STEAM", dict(found[0]["spec"], cell=[16, 16]))
    check(len(o["frames"]) == 2 and all(f["w"] for f in o["frames"]), "an edited spec: two 16x16 cells (%s)" % o["frames"])
    png = ab.frame_png(o["key"], 1)
    from PIL import Image
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    check(im.size[0] > 0 and any(p[3] for p in im.getdata()), "a frame as a PNG with drawn pixels")
    refused(lambda: ab.frame_png("nope", 0), "no longer open", "a frame of a sprite never opened")
    refused(lambda: ab.open_sprite(s1["id"], -1, "RKS-STEAM", {"format": "ooe-sprite"}), "format",
            "a format the game has no reader for")
    w = ab.sound_wav(s1["id"], -1, "RKS-STEAM", {"format": "dxlib-wav", "file": "data/bell.wav"})
    check(w[:4] == b"RIFF" and w[8:12] == b"WAVE" and len(w) > 2000, "a sound as WAV (%d bytes)" % len(w))
    ic = ab.icon_spec_of_frame(o["spec"], 1, (32, 16))
    check(ic == {"file": "data/graphic/sheet.bmp", "rect": [16, 0, 16, 16]}, "an icon from frame 1: its cell (%s)" % ic)
    ip = ab.icon_png(s1["id"], -1, "RKS-STEAM", ic)
    check(Image.open(io.BytesIO(ip)).size == (16, 16), "the icon as a 16x16 PNG")

    sn = ab.snippet({"source": s1["id"], "member": -1, "code": "RKS-STEAM", "what": "sprite", "spec": o["spec"],
                     "frames": [1, 0], "palette": 0, "name": "sht"})
    fr = sn["fragment"]
    check(frag_ok(fr, "rom-sprite") and "rks-convert" in fr["needs"], "sprite snippet: a resources block and a rom-sprite "
          "make entry that parse")
    acc = fr["resources"]["sources"][0]["accept"][0]
    check(list(acc["files"])[0] == "mygame.exe" and acc["game_code"] == "RKS-STEAM",
          "a folder's release is pinned by its program first")
    params = fr["make"]["data/sht/"]["params"]
    check([f["frame"] for f in params["sprites"][0]["frames"]] == [1, 0], "the frames in the order picked")
    refused(lambda: ab.snippet({"source": s1["id"], "member": -1, "code": "RKS-STEAM", "what": "sprite",
                                "spec": o["spec"], "frames": [0], "name": "toolong"}), "name", "a sprite name too long")
    sn2 = ab.snippet({"source": s1["id"], "member": -1, "code": "RKS-STEAM", "what": "sound", "name": "VX_TEST",
                      "sounds": [{"format": "dxlib-wav", "file": "data/bell.wav"}]})
    check(frag_ok(sn2["fragment"], "rom-sound") and set(sn2["fragment"]["make"]) == {
        "data/sound/VX_TEST.xsb", "data/sound/VX_TEST.xwb"},
          "sound snippet: a rom-sound bank in the package")
    sn3 = ab.snippet({"source": s1["id"], "member": -1, "code": "RKS-STEAM", "what": "icon", "spec": ic,
                      "sheet": "sub", "cell": 100})
    ov = sn3["fragment"]["overlay"]
    check(ov["target"] == "data/gimmick/icon/icon00_sub.dds" and ov["build"]["params"]["icons"][0]["cell"] == 100,
          "icon snippet: an overlay on the sub sheet, cell 100")

    m = ab.merge_fragment(manifest(), fr)
    m = ab.merge_fragment(m, sn2["fragment"])
    srcs = m["resources"]["sources"]
    check(len(srcs) == 1 and len(m["resources"]["files"]) == 2 and {"data/sht/", "data/sound/VX_TEST.xwb"} <=
          set(m["packages"][0]["make"]), "two snippets of one game: one source, both files, both make entries")
    try:
        resources.parse(m["resources"])
        ok = True
    except resources.ResourceError as e:
        ok = str(e)
    check(ok is True, "the merged resources block parses (%s)" % ok)
    # (the Mod Loader's own rule: every file a run makes goes in the package)
    made = {"p_sht.opd": b"o", "f_sht00.csr": b"p", "c_sht.col": b"c", "VX_TEST.xsb": b"b", "VX_TEST.xwb": b"w"}
    keep = modpackage._resource_run, resrecipes.package_outputs, resrecipes.header_outputs
    try:
        modpackage._resource_run = lambda spec, r, *a: {n: b for n, b in made.items() if n.startswith("VX") == (r["kind"] == "rom-sound")}
        resrecipes.package_outputs = lambda k, p, outs: {("data/sound/" if k == "rom-sound" else "data/sht/") + n: b for n, b in outs.items()}
        resrecipes.header_outputs = lambda k, p, outs: {}
        got = modpackage.assemble(dict(m["packages"][0], own=[], add={}, seat=None), {}, None, 17)
        got = sorted(got if isinstance(got, dict) else got[0])
    except (modpackage.ModPackageError, KeyError, TypeError) as e:
        got = "%s: %s" % (type(e).__name__, e)
    finally:
        modpackage._resource_run, resrecipes.package_outputs, resrecipes.header_outputs = keep
    check(isinstance(got, list) and {"data/sht/f_sht00.csr", "data/sht/c_sht.col", "data/sound/VX_TEST.xsb"} <= set(got),
          "the snippets' package takes every file the recipes make (%s)" % got)
    # (a format 2 draft: recipes are "art" entries, with no needs, packages, sheet or cell)
    two = {"format": "hodmod", "format_version": 2, "id": "art-two", "uuid": "5e1b7c2a-3f4d-4a8e-9b6c-1d2e3f4a5b6e", "version": 1,
           "title": "Art two", "author": "test", "scripts": [{"id": "main", "lua": "files/main.lua"}]}
    for s in (fr, fr, sn2["fragment"], sn3["fragment"]):
        two = ab.merge_fragment(two, s)
    check([a["id"] for a in two["art"]] == ["sht", "sht-2", "vx-test", "icon"] and two["sounds"] == [{"id": "vx-test", "art": "vx-test"}]
          and not {"needs", "packages", "overlays"} & set(two), "a format 2 draft gets art entries (%s)" % [a["id"] for a in two["art"]])
    try:
        from hodlib import sharedpack
        mod = hodmod2.parse(two)
        for a in mod.art:
            sharedpack.recipe_params(a)
        ok = True
    except (hodmod2.Mod2Error, sharedpack.PackError) as e:
        ok = str(e)
    check(ok is True, "and it reads as format 2 (%s)" % ok)
    refused(lambda: ab.merge_fragment(m, fr), "already makes", "the same make entry twice")
    refused(lambda: ab.merge_fragment(manifest(False), fr), "no package", "a sprite into a mod without a package")
    m2 = ab.merge_fragment(manifest(False), sn3["fragment"])
    check(len(m2["overlays"]) == 1 and "file-overlay" in m2["needs"], "an icon into a mod: its overlay")
    m3 = ab.merge_fragment(m2, sn3["fragment"])
    check([o["id"] for o in m3["overlays"]] == ["icon-sub-100", "icon-sub-100-2"], "overlay ids stay distinct")

    games = ab.games_of(s2["id"])
    check({g["code"] for g in games} == {"CSPLUS-STEAM", "LAMULANA-STEAM"}, "png-game: both games offered")
    cat = ab.catalog(s2["id"], -1, "CSPLUS-STEAM")
    pf = [x for x in cat["sprites"] if x["from"] == "found"]
    check([x["spec"]["file"] for x in pf] == ["data/sub/page.png"] and pf[0]["group"] == "data/sub", "found: the .png page")
    o = ab.open_sprite(s2["id"], -1, "CSPLUS-STEAM", dict(pf[0]["spec"], cell=[24, 24]))
    check(len(o["frames"]) == 2, "png-sheet cut in two cells")
    sn = ab.snippet({"source": s2["id"], "member": -1, "code": "CSPLUS-STEAM", "what": "sprite", "spec": o["spec"],
                     "frames": [0, 1], "palette": 0, "name": "pg"})
    check(frag_ok(sn["fragment"], "rom-sprite"), "png-game sprite snippet parses")

    ab.remove_source(s2["id"])
    check([x["id"] for x in ab.list_sources()] == [s1["id"]], "a source taken off the list")
    refused(lambda: ab.games_of(s2["id"]), "not in the list", "a source no longer listed")


# ------------------------------------------------------------------------------------------------ golden

def golden(tmp, quick):
    ab.configure(os.path.join(tmp, "gdata"))
    cands = []
    for f in sorted(os.listdir(DUMPS)):
        low = f.lower()
        kind = ("nds-rom" if any(w in f for w in ("Ecclesia", "Sorrow", "Portrait", "Ubawareta", "Sougetsu", "Gallery"))
                and not "Aria" in f else None)
        if low.endswith(".zip") and ("Aria" in f or "Harmony" in f or "Circle" in f or "Byakuya" in f or "Akatsuki" in f
                                     or "Double Pack" in f):
            kind = "gba-rom"
        if low.endswith(".chd") and "Symphony" in f:
            kind = "ps1-disc"
        if "Rusty" in f and low.endswith(".zip"):
            kind = "pc98-hdi"
        if kind:
            cands.append((kind, os.path.join(DUMPS, f)))
    for kind, exe in (("dxlib-game", "Rosenkreuzstilette/rks.exe"), ("dxlib-game", "Rosenkreuzstilette Freudenstachel/rksf.exe"),
                      ("png-game", "Cave Story+/CaveStory+.exe"), ("png-game", "La-Mulana/LaMulanaWin.exe")):
        cands.append((kind, os.path.join(STEAM, exe)))
    if quick:
        cands = cands[:3]
    seen = 0
    for kind, path in cands:
        if not os.path.isfile(path):
            print("skip (absent): %s" % path)
            continue
        try:
            s = ab.add_source(kind, path)
        except ab.BrowseError as e:
            check(False, "%s: added (%s)" % (os.path.basename(path), e))
            continue
        games = ab.games_of(s["id"])
        name = os.path.basename(path)
        check(bool(games), "%s: a game the readers know (%s)" % (name, [g["code"] for g in games]))
        for g in games:
            seen += 1
            cat = ab.catalog(s["id"], g["member"], g["code"])
            tag = "%s %s" % (name, g["code"])
            print("     %s: %d sprites, %d sounds, %d icons%s" % (tag, len(cat["sprites"]), len(cat["sounds"]),
                                                               len(cat["icons"]), "; " + "; ".join(cat["notes"]) if cat["notes"] else ""))
            check(cat["sprites"] or cat["sounds"] or cat["icons"], "%s: something to browse" % tag)
            for it in (cat["sprites"][:1] + cat["sprites"][-1:]):
                try:
                    o = ab.open_sprite(s["id"], g["member"], g["code"], it["spec"])
                    n = next((f["n"] for f in o["frames"] if f["w"]), None)
                    check(n is not None and ab.frame_png(o["key"], n)[:4] == b"\x89PNG",
                          "%s: sprite %s drawn (%d frames)" % (tag, it["label"], len(o["frames"])))
                except ab.BrowseError as e:
                    check(False, "%s: sprite %s (%s)" % (tag, it["label"], e))
            for it in (cat["sounds"][:1] + cat["sounds"][-1:]):
                try:
                    check(ab.sound_wav(s["id"], g["member"], g["code"], it["spec"])[:4] == b"RIFF",
                          "%s: sound %s played" % (tag, it["label"]))
                except ab.BrowseError as e:
                    check(False, "%s: sound %s (%s)" % (tag, it["label"], e))
            for it in cat["icons"][:1]:
                try:
                    check(ab.icon_png(s["id"], g["member"], g["code"], it["spec"])[:4] == b"\x89PNG",
                          "%s: icon %s drawn" % (tag, it["label"]))
                except ab.BrowseError as e:
                    check(False, "%s: icon (%s)" % (tag, e))
            if cat["sprites"]:
                o = ab.open_sprite(s["id"], g["member"], g["code"], cat["sprites"][-1]["spec"])
                fr = [f["n"] for f in o["frames"] if f["w"]][:3]
                sn = ab.snippet({"source": s["id"], "member": g["member"], "code": g["code"], "what": "sprite",
                                 "spec": o["spec"], "frames": fr, "palette": 0, "name": "gold"})
                m = ab.merge_fragment(manifest(), sn["fragment"])
                err = _check(m)
                check(not err, "%s: a sprite snippet in a mod passes the Mod Loader's check%s" % (tag, (": " + err) if err else ""))
            if cat["sounds"]:
                sn = ab.snippet({"source": s["id"], "member": g["member"], "code": g["code"], "what": "sound",
                                 "name": "VX_GOLD", "sounds": [cat["sounds"][0]["spec"]]})
                err = _check(ab.merge_fragment(manifest(), sn["fragment"]))
                check(not err, "%s: a sound snippet in a mod passes the check%s" % (tag, (": " + err) if err else ""))
            if cat["icons"]:
                sn = ab.snippet({"source": s["id"], "member": g["member"], "code": g["code"], "what": "icon",
                                 "spec": cat["icons"][0]["spec"], "sheet": "sub", "cell": 100})
                if "expect_sha256" in sn["fragment"]["overlay"]:
                    err = _check(ab.merge_fragment(manifest(False), sn["fragment"]))
                    check(not err, "%s: an icon snippet in a mod passes the check%s" % (tag, (": " + err) if err else ""))
                else:
                    print("     (the game's files are not set up: the icon overlay's sha256 not made)")
    print("golden games: %d" % seen)
    # Konami's Steam collections: each held game listed, previews made or refused in the readers' words (a copy the
    # collection changed, ROM_ART_RECIPES.md section 19), never a crash
    for kind, exe in (("gba-rom", "Castlevania Advance Collection/game.exe"),
                      ("nes-rom", "Castlevania Anniversary Collection/game.exe"),
                      ("nds-rom", "Castlevania Dominus Collection/game.exe")):
        path = os.path.join(STEAM, exe)
        if quick or not os.path.isfile(path):
            print("skip (absent): %s" % path)
            continue
        s = ab.add_source(kind, path)
        games = ab.games_of(s["id"])
        check(games and all(g["member"] >= 0 for g in games), "%s: its games (%s)" % (exe, [g["code"] for g in games]))
        made = refused_n = 0
        for g in games:
            cat = ab.catalog(s["id"], g["member"], g["code"])
            for what, it in [("s", x) for x in cat["sprites"][:2]] + [("a", x) for x in cat["sounds"][:1]]:
                try:
                    if what == "s":
                        ab.open_sprite(s["id"], g["member"], g["code"], it["spec"])
                    else:
                        ab.sound_wav(s["id"], g["member"], g["code"], it["spec"])
                    made += 1
                except ab.BrowseError:
                    refused_n += 1
        check(made > 0 or kind == "nds-rom", "%s: previews made (%d) or refused in words (%d)" % (exe, made, refused_n))


def _check(m):
    """The Mod Loader's own reader over a mod made of this manifest alone (modedit's check)."""
    from hodlib import modedit
    d = modedit.Draft({"hodmod.json": json.dumps(m).encode()}, "new")
    did = modedit._register(d)
    try:
        r = modedit.check(did)
    finally:
        modedit.discard(did)
    return "" if r.get("ok") else r.get("error", "?")


def main():
    quick = "--quick" in sys.argv
    tmp = tempfile.mkdtemp(prefix="hod-artbrowse-")
    try:
        synthetic(tmp)
        golden(tmp, quick)
    finally:
        for k in list(ab._OPEN):
            ab._close(k)
        shutil.rmtree(tmp, ignore_errors=True)
    print("failures:", len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
