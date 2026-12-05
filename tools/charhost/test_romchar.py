"""Tests of Character from a ROM (charhost/romchar.py) and the rom-sprite parts it uses (share, pages_max, boxes).

  python tools/charhost/test_romchar.py

Offline: roles, the fallback chain, step sampling, the plan, and the rom-sprite rows packer's shared images, box
lists and page limit. With the player's own dumps in the checkout's root (or HOD_ROM_DIR), as test_ds_sprite.py
finds them: Jonathan (Portrait of Ruin USA) on his own host is the ROM's animations step for step with the host's
boxes, on the Simon host every animation is filled, and each build's .hodmod parses; Soma (Dawn of Sorrow) and Shanoa
(Order of Ecclesia) build on their hosts. Skipped (said so) without them or without the game.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)

from charhost import romchar  # noqa: E402
from hodlib import romart  # noqa: E402

ROMS = {"ACB": "Castlevania - Portrait of Ruin (USA).zip", "ACV": "Castlevania - Dawn of Sorrow (USA).zip",
        "YR9": "Castlevania - Order of Ecclesia (USA) (En,Fr).zip"}
EXE = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")


def check(cond, what):
    if not cond:
        raise AssertionError(what)


def refused(fn, word):
    try:
        fn()
    except (romart.RomArtError, romchar.RomCharError) as e:
        check(word in str(e), "refusal %r lacks %r" % (str(e), word))
        return
    raise AssertionError("not refused (%s)" % word)


def test_roles():
    print("-- roles")
    for name, role in (("attack (ground)", "attack_ground"), ("attack (crouch)", "attack_crouch"),
                       ("attack (air)", "attack_air"), ("hurt (launch, kind 11)", "hurt_launch"),
                       ("hurt (kinds 1-2)", "hurt"), ("double jump", "double_jump"), ("stand up", "stand_up"),
                       ("jump kick", "jump_kick"), ("stand", "stand"), ("command special 1", "special"),
                       ("", None), ("three-part action", None)):
        check(romchar.norm_role(name) == role, "%r -> %r" % (name, romchar.norm_role(name)))
    fb = {"attack_air": "attack_ground", "jump_kick": "attack_air", "a": "b", "b": "a"}
    check(romchar.resolve("jump_kick", {"attack_ground": 7, "stand": 0}, fb) == 7, "two fallbacks")
    check(romchar.resolve("a", {"stand": 3}, fb) == 3, "a fallback loop ends standing")
    check(romchar.resolve(None, {}, fb) == 0, "no role, no stand: animation 0")
    t = romchar.roles()
    check(t["schema"] == "hod-romchar-roles/1" and set(t["characters"]) == set(romchar.CHARACTERS), "roles file")
    check("alucard" not in t["core_hosts"] and "jonathan" in t["core_hosts"], "core hosts (Alucard's layout differs)")
    for c in t["characters"].values():
        check(all(isinstance(a, int) and a >= 0 for a in c.values()) and "stand" in c, "character roles")


def test_sample():
    print("-- sampling")
    check(romchar.sample([3, 4, 5], [9, 9, 9], True) == [0, 1, 2], "twin: step for step")
    check(romchar.sample([40], [2, 2, 2, 30], False) == [3], "one held step: the ROM's last")
    check(romchar.sample([10, 10], [5, 5, 5, 5], False) == [0, 2], "by time, middles")
    check(romchar.sample([1, 1, 1, 1], [8, 8], False) == [0, 0, 1, 1], "more host steps than ROM steps")
    check(romchar.sample([0, 0], [0, 0, 0], False) == [0, 1], "zero ticks count as one")


def test_plan():
    print("-- plan")
    table = {"core_hosts": ["jonathan", "soma"], "fallback": {"attack_air": "attack_ground"},
             "hosts": {"simon": {"0": "stand", "1": "walk", "5": "attack_air"},
                       "soma": {"14": "attack_ground"}},
             "characters": {"jonathan-por": {"stand": 0, "walk": 1, "attack_ground": 17, "hurt": 40}}}
    rom = [[36, 6], [5, 2], [1]] + [[2]] * 14 + [[1, 1, 1]] + [[4]] * 4
    host = [[36, 6], [5, 2], [9]]
    pl = romchar.plan("jonathan", "jonathan-por", host, rom, table)
    check(pl == [(0, 0, "twin"), (1, 1, "twin"), (2, 2, "core")], pl)
    pl = romchar.plan("simon", "jonathan-por", [[1]] * 7, rom, table)
    check([p[1] for p in pl] == [0, 1, 0, 0, 0, 17, 0], pl)
    check(pl[5][2] == "attack_air" and pl[2][2] == "stand", "roles named")
    pl = romchar.plan("soma", "jonathan-por", [[1]] * 15, rom, table)
    check(pl[12] == (12, 12, "core") and pl[14] == (14, 17, "attack_ground"), "a core host past 13: roles")
    small = [[1]] * 10   # (a role whose animation the ROM lacks is not used: hurt 40 of 10)
    table["hosts"]["simon"]["2"] = "hurt"
    pl = romchar.plan("simon", "jonathan-por", [[1]] * 3, small, table)
    check(pl[2][1] == 0, "a role past the ROM's animations falls back")


class _Fake:
    """A rom-sprite source with frames of known pixels: frame n is an n+4 square of colour 1 + n % 3."""

    def image(self, n, flips=True):
        w = h = 4 + n
        return (-w // 2, -h, w, h, [1 + n % 3] * (w * h))


def _sprite(frames, **kw):
    s = {"opd": "p_body.opd", "frames": [dict({"src": "a", "flips": True, "trim": False, "ops": [], "palette": 0}, **f)
                                         for f in frames]}
    s.update(kw)
    return s


def test_rows_share():
    print("-- rom-sprite rows: share, boxes, pages_max")
    srcs = {"a": _Fake()}
    fr, pages, boxes = romart._rows_frames(_sprite([{"frame": 3, "boxes": [[1, 2, 3, 4], [5, 6, 7, 8]]},
                                                    {"frame": 3, "boxes": []}, {"frame": 5}], share=True),
                                           srcs, [romart.MAX_WORK])
    check(len(fr) == 3 and fr[0] == fr[1] and fr[0] != fr[2], "the same image drawn once")
    check(boxes == [[(1, 2, 3, 4), (5, 6, 7, 8)], [], []], boxes)
    fr2, _, _ = romart._rows_frames(_sprite([{"frame": 3}, {"frame": 3}]), srcs, [romart.MAX_WORK])
    check(fr2[0] != fr2[1], "without share each frame has its own place (as before)")
    many = [{"frame": 120} for _ in range(20)]   # (124x124: one a page)
    refused(lambda: romart._rows_frames(_sprite(many), srcs, [romart.MAX_WORK]), "more than 16 pages")
    _, pages, _ = romart._rows_frames(_sprite(many, pages_max=20), srcs, [romart.MAX_WORK])
    check(len(pages) == 20, "pages_max 20")
    _, pages, _ = romart._rows_frames(_sprite(many, share=True, pages_max=20), srcs, [romart.MAX_WORK])
    check(len(pages) == 1, "shared: one page")


def test_parse():
    print("-- rom-sprite parse: the new keys")
    tpl = {"opd": "opd/player/tpm/P_TPM.OPD", "csr": "opd/player/tpm/f_tpm00.csr", "col": "opd/player/tpm/c_tpm.col"}
    src = {"format": "ds-sprite", "sprite": "so/p_tpm.dat", "pages": ["sc2/f_tpm00.dat"],
           "palettes": {"at": "0x100", "size": 68, "skip": 4}}

    def params(sprite, frame):
        sp = dict({"opd": "p_body.opd", "pages": "f_rmchr", "col": "c_rmchr.col", "to": "package:data/opd/player/chost/",
                   "palettes": [{"src": "rom", "index": 0}], "frames": [dict({"src": "rom", "frame": 0}, **frame)]},
                  **sprite)
        return {"rom": "ACBE", "sources": {"rom": src}, "template": tpl, "sprites": [sp]}
    p = romart.parse(params({"share": True, "pages_max": 64}, {"boxes": [[0, -40, 8, 40], [4, -30, 20, 8]]}))
    s = p["sprites"][0]
    check(s["share"] is True and s["pages_max"] == 64 and s["frames"][0]["boxes"] == [[0, -40, 8, 40], [4, -30, 20, 8]],
          "parsed")
    check(romart.parse(p) == p, "the normalised params parse again to themselves")
    outs = romart.outputs(p)
    check("f_rmchr_63.csr" in outs and "f_rmchr_64.csr" not in outs, "page names up to pages_max")
    refused(lambda: romart.parse(params({"pages_max": 65}, {})), "pages_max")
    refused(lambda: romart.parse(params({"share": "yes"}, {})), "share")
    refused(lambda: romart.parse(params({}, {"boxes": [[0, 0, 1]]})), "boxes is a list")
    refused(lambda: romart.parse(params({}, {"box": [0, 0, 1, 1], "boxes": []})), "not with box")
    refused(lambda: romart.parse(params({}, {"boxes": [[0, 0, 1, 1]] * 17})), "boxes is a list")


def _rom(code3):
    folder = os.environ.get("HOD_ROM_DIR") or REPO
    p = os.path.join(folder, ROMS[code3])
    return p if os.path.isfile(p) else None


def test_real():
    print("-- real dumps")
    if not os.path.isfile(EXE):
        print("skip: the game is not here (%s)" % EXE)
        return
    import ds_sprite_info as D
    import make_hodmods
    from hodlib import hodmod
    read, _ = make_hodmods.glyph_reader(EXE)
    por = _rom("ACB")
    if not por:
        print("skip: %s is not in the checkout's root (or HOD_ROM_DIR)" % ROMS["ACB"])
        return
    rom = D.Rom(por)
    params, files, pl, dst = romchar.body_params(rom, "jonathan-por", "jonathan", read)
    _, reader, _ = romchar.rom_source(rom, "jonathan")
    ranims = romchar.rom_anims(reader)
    tpl, _, doc = romchar.host_template("jonathan", read)
    hanims = romchar.host_anims(doc)
    sp = params["sprites"][0]
    check(sum(1 for p in pl if p[2] == "twin") == 80 and len(pl) == 83, "Jonathan: 80 of 83 animations his own")
    for hi, ri, how in pl:
        steps = sp["anims"]["set"][str(hi)]
        check([t for _, t in steps] == [t for _, t in hanims[hi]], "animation %d keeps the host's ticks" % hi)
        for k, ((of, _), (hf, _)) in enumerate(zip(steps, hanims[hi])):
            f = sp["frames"][of]
            check(f["boxes"] == romchar.host_boxes(doc, hf), "animation %d step %d: the host frame's boxes" % (hi, k))
            if how == "twin":
                check(f["frame"] == ranims[ri][k][0], "animation %d step %d: the ROM's frame" % (hi, k))
    check(dst == "data/opd/player/chost/p_body.opd", dst)
    made = romart.run(romart.parse(params), rom.files, lambda p: read(p if p.startswith("dlc:") else "data/" + p))
    check("p_rmchr.opd" in made and "c_rmchr.col" in made and 16 < sum(n.endswith(".csr") for n in made) <= 64,
          sorted(made)[:5])
    for host in ("jonathan", "simon"):
        data, info = romchar.build(por, "jonathan-por", host, read=read, version=3)
        p = hodmod.Patch(data)
        m = p.m
        check(m["id"] == romchar.mod_id("jonathan-por", host) and m["version"] == 3 and
              m["characters"][0]["name"] == "Jonathan Morris", "manifest")
        check(not any(n.startswith("files/packages/") for n in p.files), "no game file carried")
        make = m["packages"][0]["make"]["data/opd/player/chost/"]
        check(make["kind"] == "rom-sprite" and make["take"] == "data/opd/player/chost/", "the body folder's make")
        body = m["packages"][0]["make"]["data/opd/player/chost/p_body.opd"]
        check(body["take"].endswith("/p_rmchr.opd") and body["params"] == make["params"], "the body's .opd by name, one run")
        from hodlib import modpackage
        seat_files, seat_folders = modpackage._seat_maps("test13", True, {}, m["packages"][0]["make"], 13)
        check(seat_files.get("data/opd/player/chost/p_body.opd") == "data/opd/player/chost13/p_ch13.opd" and
              seat_folders.get("data/opd/player/chost/") == "data/opd/player/chost13/", (seat_files, seat_folders))
        check(m["resources"]["sources"][0]["accept"][0]["game_code"] == "ACBE", "the ROM's code")
        check(json.dumps(m).count('"rom-sprite"') == 2, "the body recipe (two entries, one run)")
        print("  %s host: %s" % (host, json.dumps(info)))
    refused(lambda: romchar.build(por, "soma-dos", "soma", read=read), "Dawn of Sorrow")
    for code3, char in (("ACV", "soma-dos"), ("YR9", "shanoa-ooe")):
        path = _rom(code3)
        if not path:
            print("skip: %s" % ROMS[code3])
            continue
        data, info = romchar.build(path, char, read=read)
        hodmod.Patch(data)
        check(info["plan"]["twin"] >= 99, info)
        print("  %s: %s" % (char, json.dumps(info)))


def main():
    test_roles()
    test_sample()
    test_plan()
    test_rows_share()
    test_parse()
    test_real()
    print("\nall passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
