"""Build a template (docs/research/charhost/CHARACTER_PARTS_DESIGN.md): tools/charhost/charbuild.py and the resource
kinds host-body-art and host-voice-bank (hodlib/hostparts.py).

  .venv/Scripts/python.exe -I tools/charhost/test_charbuild.py
Always: the frames list, the parts checks and refusals, the kinds' params and outputs, the cue renames. With the
development checkout's game (recomps/wrexxial/game; skipped cleanly without it): the motion plans, a mixed character
(frame Jonathan, Alucard's body and voice) built, read back as the Mod Loader reads it and its package assembled at
seat 13 and re-seated to 14 (body, pages, voice banks and cues, def stats, motions), and the other frames' builds.
"""
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from charhost import charbuild as CB  # noqa: E402
from hodlib import hodmod, hostparts as HP, modpackage, resrecipes, xact  # noqa: E402

FAILS = []
EXE = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")
UU = ["11111111-2222-4333-8444-5555555555%02d" % i for i in (1, 2, 3)]


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(CB.BuildError, resrecipes.RecipeError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def parts(**kw):
    p = {"schema": CB.SCHEMA, "name": "Vlad", "frame": "jonathan", "seat": 13, "stats": {"hp": 320, "mp": 120},
         "move": {"walk_speed": 1.2, "air_jumps_max": 2}, "body": {"from": "alucard"}, "voice": {"from": "alucard"},
         "uuids": list(UU)}
    p.update(kw)
    return p


def test_offline():
    print("-- frames, checks, kinds (no game files)")
    fr = {f["key"]: f for f in CB.frames()}
    check(list(fr) == list(CB.CHARACTERS), "the 12 frames in order")
    check(not fr["fuma"]["plays_voices"] and not fr["axearmor"]["voiced"] and fr["simon"]["plays_voices"] and
          fr["alucard"]["voiced"], "Getsu and Axe Armor have no voices; Simon's frame plays its one cue")
    check(fr["jonathan"]["stats"]["hp"] == 300 and fr["jonathan"]["slots"] == 9, "Jonathan: HP 300, 9 script slots")
    check(not fr["axearmor"]["equipment"], "Axe Armor's frame has no equipment")
    c = CB.check(parts())
    check(c["move"] == {"walk_speed": 1.2, "air_jumps_max": 2} and c["voice"] == {"from": "alucard"} and
          200 <= c["weapon"]["index"] <= 499, "a parts file normalised (default weapon index %d)" % c["weapon"]["index"])
    check(CB.check(parts(uuids=list(UU)))["weapon"]["index"] == c["weapon"]["index"], "the default index is stable")
    check(CB.check(parts(move={"walk_speed": 1.0}))["move"] == {}, "a scale of 1 is left out")
    check(CB.check(parts(frame="fuma", voice=None))["voice"] == {"from": None}, "a mute frame: no voice part")
    check(CB.check(parts(voice=None))["voice"] == {"from": "jonathan"}, "no voice given: the frame's own")
    raises(lambda: CB.check(parts(frame="dracula")), "an unknown frame", "frame")
    raises(lambda: CB.check(parts(frame="fuma")), "a voice on a mute frame", "plays no voices")
    raises(lambda: CB.check(parts(voice={"from": "axearmor"})), "a voice from a mute character", "voice.from")
    raises(lambda: CB.check(parts(move={"walk_speed": 9})), "a walk scale out of range", "move.walk_speed")
    raises(lambda: CB.check(parts(move={"air_jumps_max": 1.5})), "half an air jump", "move.air_jumps_max")
    raises(lambda: CB.check(parts(stats={"hp": 0})), "no HP", "stats.hp")
    raises(lambda: CB.check(parts(stats={"weapon": 3})), "a stat that isn't one", "stats")
    raises(lambda: CB.check(parts(body={"from": "alucard", "pick": {"187": 300}})), "a pick past 254", "body.pick")
    raises(lambda: CB.check(parts(native_off=["glyphs"])), "another frame's group", "native_off")
    raises(lambda: CB.check(parts(weapon={"index": 146})), "a pinned weapon index", "weapon.index")
    raises(lambda: CB.check(parts(weapon={"index": 0x95})), "the host Nathan's weapon index", "weapon.index")
    raises(lambda: CB.check(parts(name="")), "no name", "name")
    raises(lambda: CB.check(dict(parts(), extra=1)), "an unknown part", "unknown part")
    raises(lambda: CB.check(parts(portrait=b"GIF89a")), "a portrait that isn't a PNG", "portrait")
    # the kinds
    sha = "0" * 64
    check(resrecipes.parse("host-body-art", {"from": "alucard", "host": "jonathan", "sha256": sha}) ==
          {"from": "alucard", "host": "jonathan", "sha256": sha}, "host-body-art params")
    raises(lambda: resrecipes.parse("host-body-art", {"from": "alucard", "host": "jonathan"}), "no sha256", "params are")
    raises(lambda: resrecipes.parse("host-body-art", {"from": "dracula", "host": "jonathan", "sha256": sha}),
           "an unknown donor", "params are")
    raises(lambda: resrecipes.parse("host-voice-bank", {"from": "fuma", "host": "jonathan", "seat": 13}),
           "a mute donor", "no voice banks")
    raises(lambda: resrecipes.parse("host-voice-bank", {"from": "alucard", "host": "axearmor", "seat": 13}),
           "a mute frame", "plays no voices")
    raises(lambda: resrecipes.parse("host-voice-bank", {"from": "alucard", "host": "jonathan", "seat": 16}),
           "seat 16", "seat")
    bp = {"from": "alucard", "host": "jonathan", "sha256": sha}
    check(resrecipes.output("host-body-art", bp, "p_aru_00.opd") == ("package", "data/opd/player/hostbody/p_aru_00.opd")
          and resrecipes.output("host-body-art", bp, "T_ARU_3C.CSR")[1] == "data/opd/player/hostbody/T_ARU_3C.CSR",
          "host-body-art outputs: the body by its stock name, pages beside it")
    raises(lambda: resrecipes.output("host-body-art", bp, "p_tpm.opd"), "another body's name", "does not make")
    vp = {"from": "alucard", "host": "jonathan", "seat": 13}
    check(resrecipes.output("host-voice-bank", vp, "VXJ_CH.xwb") == ("package", "data/sound/VXJ_CH.xwb"),
          "host-voice-bank outputs at the frame's placeholders")
    check("host-body-art" in resrecipes.PACKAGE_KINDS and resrecipes.is_game("host-voice-bank") and
          "hostparts.py" in resrecipes.CODE_FILES, "both are game-only package kinds; hostparts is in the code hash")
    jon, sim = HP._template("jonathan"), HP._template("simon")
    check(HP.rename_cue("VX_ALC_ATK1", "VX_ALC_", jon, 13, False) == "VX_C13_ATK1" and
          HP.rename_cue("VXJ_ALC_DAM2", "VX_ALC_", jon, 14, True) == "VXJ_C14_DAM2" and
          HP.rename_cue("VX_ALCX_ATK1", "VX_ALC_", jon, 13, False) is None, "cue renames (en, ja, another prefix kept)")
    check(HP.rename_cue("VX_ALC_DAM1", "VX_ALC_", sim, 13, False) == "VX_CH13_DAM" and
          HP.rename_cue("VX_ALC_ATK1", "VX_ALC_", sim, 13, False) is None,
          "Simon's frame: only the damage cue (DAM1 -> VX_CH13_DAM)")
    check(CB._stand_in(187, {9: 1, 180: 4, 200: 5}) == 180 and CB._stand_in(60, {200: 1}) == 0,
          "stand-ins: the closest id in the group, else the stand")


def test_game(read):
    print("-- with the game: plans and a mixed character")
    pl = CB.plan("jonathan", "alucard", read)
    how = {m: h for m, _a, h in pl["remaps"]}
    check(how.get(0) == "same" and how.get(9) == "same" and how.get(11) == "same" and how.get(187) == "stand-in",
          "Jonathan on Alucard's art: stand, walk, jump his own; the whip a stand-in (%d remaps)" % len(pl["remaps"]))
    check(len(pl["remaps"]) == pl["frame_motions"] == 79 and not pl["dropped"], "every one of the frame's 79 motions")
    pp = CB.plan("jonathan", "alucard", read, {"187": 3})
    check([r for r in pp["remaps"] if r[0] == 187][0][1:] == [3, "picked"], "a pick wins")
    raises(lambda: CB.plan("jonathan", "alucard", read, {"187": len(pl["anims"])}), "a pick past the art's animations",
           "has no animation")
    ps = CB.plan("soma", "alucard", read)
    check(len(ps["remaps"]) == 128 and len(ps["dropped"]) == 6, "Soma's frame: 128 remaps, 6 left as his")
    stab, fine = CB.motion_table("soma", read), []
    for d in CB.CHARACTERS:   # (a dropped motion keeps Soma's index: it must be in the body's art, or the plan refuses)
        try:
            q = CB.plan("soma", d, read)
            fine.append(all(stab[m] < len(q["anims"]) for m in q["dropped"]))
        except CB.BuildError as e:
            fine.append("too few animations" in str(e))
    check(all(fine), "Soma's frame with each body: dropped motions stay in the body's art")
    check(CB.plan("alucard", "alucard", read)["remaps"] == [], "the frame's own art: no remaps")
    data, m, notes = CB.make(parts(), read)
    patch = hodmod.Patch(data)
    check(patch.m["id"] == "charparts-vlad" and patch.m["characters"][0]["seat"] == 13, "the .hodmod reads back")
    check(any("stand-in" in n for n in notes), "the stand-ins are noted")
    nt = {g: d["text"] for k, mk in patch.m["packages"][0]["make"].items() if k.endswith("textres17_en.txrc")
          for g, d in mk["params"]["strings"] if g in (6, 7, 8)}
    check(nt.get(6) == "Vlad" and nt.get(8) == "Vlad" and nt.get(7, "").startswith("Built from parts:"),
          "name texts: full name 6, biography 7, short name 8 (the label the game draws at the top left), %r" % nt)
    import zipfile
    import io
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist()) - {"hodmod.json"}
    files = {n: z.read(n) for n in names}
    mo = json.loads(files["files/behaviour/vlad/motions.json"])
    check(mo["m0"] == {"action": 0, "anim": dict((a, b) for a, b, _h in pl["remaps"])[0]} and len(mo) == 79,
          "the motions file remaps the frame's motions")
    check(not any(n.lower().endswith((".opd", ".csr", ".col", ".xsb", ".xwb")) for n in names),
          "no game file in the mod")
    host = m["behaviour"]["characters"]["vlad"]
    check(host["host"] == "jonathan" and host["motions"] == "motions" and host["move"]["walk_speed"] == 1.2,
          "the host entry: frame, motions, move")
    spec = modpackage.parse(_pkgs(m), names)[0]
    for seat, sp in ((13, spec), (14, modpackage.reseat(spec, 14))):
        out = modpackage.assemble(sp, files, None, 40, read)
        body = read("data/opd/player/aru/p_aru_00.opd")
        check(out.get("data/opd/player/chost%d/p_ch%d.opd" % (seat, seat)) == body,
              "seat %d: Alucard's body at chost%d/p_ch%d.opd" % (seat, seat, seat))
        pages = [k for k in out if k.startswith("data/opd/player/chost%d/" % seat)]
        check(len(pages) == 63 and "data/opd/player/chost%d/T_ARU_3C.CSR" % seat in pages and
              not any(k.startswith(("data/opd/player/chost/", "data/opd/player/hostbody/")) for k in out),
              "seat %d: the body, 61 pages and the palette beside it, nothing elsewhere (%d)" % (seat, len(pages)))
        sb = xact.read_soundbank(out["data/sound/VX_CH%d.xsb" % seat])
        cues = {c.name for c in sb.cues}
        check(sb.name == sb.wavebank_names[0] == "VX_CH%d" % seat and "VX_C%d_ATK1" % seat in cues and
              not any(c.startswith("VX_ALC_") for c in cues), "seat %d: VX_CH%d with Alucard's cues as VX_C%d_" % (
                  seat, seat, seat))
        wb = out["data/sound/VXJ_CH%d.xwb" % seat]
        off = struct.unpack_from(">I", wb, 0x0C)[0]
        check(wb[off + 8:off + 72].rstrip(b"\0") == b"VXJ_CH%d" % seat, "seat %d: the Japanese wave bank renamed" % seat)
        d = out["data/player/player_test%d.def" % seat]
        check(struct.unpack_from(">HH", d, 0x20) == (320, 120) and struct.unpack_from(">I", d, 0x04)[0] == seat,
              "seat %d: the def's id, HP 320 and MP 120" % seat)
        check(any(k.startswith("data/opd/weapon/wp/") for k in out), "seat %d: the frame's whip art" % seat)
    print("-- other frames")
    for fr, body, voice in (("simon", "maria", "julius"), ("soma", "shanoa", "yoko"), ("axearmor", "richter", None),
                            ("fuma", "charlotte", None), ("alucard", "alucard", "alucard")):
        try:
            data, m, _n = CB.make(parts(frame=fr, body={"from": body}, voice={"from": voice} if voice else None,
                                        move={}, name="Mix %s" % fr), read)
            z = zipfile.ZipFile(io.BytesIO(data))
            fl = {n: z.read(n) for n in z.namelist() if n != "hodmod.json"}
            out = modpackage.assemble(modpackage.parse(_pkgs(m), set(fl))[0], fl, None, 40, read)
            bodies = [k for k in out if k.endswith("/p_ch13.opd")]
            check(len(bodies) == 1 and out[bodies[0]] == read(HP.body_path(body)) and
                  (voice is None) == ("data/sound/VX_CH13.xsb" not in out),
                  "frame %s with %s's body%s: assembled" % (fr, body, " and %s's voice" % voice if voice else ""))
        except (CB.BuildError, modpackage.ModPackageError, resrecipes.RecipeError) as e:
            check(False, "frame %s: %s" % (fr, e))
    test_native(read)


def test_native(read):
    print("-- native moves (spec v0.31 borrow): Simon's whip on a Soma frame")
    whip = {"native": {"from": "simon", "state": 23}, "trigger": "up-x"}
    for body in ("simon", "soma", "alucard"):
        data, m, notes = CB.make(parts(frame="soma", body={"from": body}, voice=None, move={}, name="Borrow Test",
                                       moves=[whip]), read)
        host = m["behaviour"]["characters"]["borrow-test"]
        check(host["borrow"] == [{"name": "borrow-simon-23", "from": "simon", "state": 23, "fields": {"0x260": 0},
                                  "attack": 0}]
              and host["scripts"] == ["borrow-test", "borrow-test-moves"],
              "%s's body: the host entry borrows Simon 23 with ctrl+0x260 = 0" % body)
        import zipfile
        import io
        z = zipfile.ZipFile(io.BytesIO(data))
        mo = json.loads(z.read("files/behaviour/borrow-test/motions.json")) if \
            "files/behaviour/borrow-test/motions.json" in z.namelist() else {}
        btab, stab = CB.motion_table(body, read), CB.motion_table("soma", read)
        want = {x: btab[x] if x in btab else btab[CB._stand_in(x, btab)] for x in (187, 239)}
        got = {x: mo["m%d" % x]["anim"] if "m%d" % x in mo else stab.get(x) for x in (187, 239)}
        check(got == want, "%s's body: motions 187 / 239 show the body's own (or the closest id's) %s%s" % (
            body, want, "; noted" if any("motion 187" in n for n in notes) else ""))
        moves = json.loads(z.read("files/behaviour/borrow-test/moves.json"))
        check(moves["moves"][0]["params"] == {"state": "borrow-simon-23"} and any("tested in the game" in n and
              "Simon's DLC (package 15)" in n for n in notes), "%s's body: the runner's entry and the notes" % body)
    data, m, _n = CB.make(parts(frame="soma", body={"from": "simon"}, voice=None, move={}, name="Borrow Test",
                                moves=[dict(whip, anims={"187": 3})]), read)
    mo = json.loads(zipfile_read(data, "files/behaviour/borrow-test/motions.json"))
    check(mo["m187"]["anim"] == 3, "a picked animation for 187 goes in the motions file")
    raises(lambda: CB.make(parts(frame="soma", body={"from": "simon", "pick": {"187": 4}}, voice=None, move={},
                                 moves=[dict(whip, anims={"187": 3})]), read), "two picks for one motion", "pick one")
    raises(lambda: CB.make(parts(frame="soma", body={"from": "simon"}, voice=None, move={},
                                 moves=[dict(whip, anims={"187": 254})]), read), "an animation the body lacks",
           "has no animation")
    raises(lambda: CB.make(parts(frame="soma", voice=None, moves=[{"native": {"from": "jonathan", "state": 23}}]), read),
           "Jonathan 23 on a Soma frame", "ctrl+0x348")


def zipfile_read(data, name):
    import zipfile
    import io
    return zipfile.ZipFile(io.BytesIO(data)).read(name)


def _pkgs(m):
    """The manifest's packages as modpackage.parse takes them (hodmod.parse_manifest takes the "uuid" off first)."""
    return [{k: v for k, v in x.items() if k != "uuid"} for x in m["packages"]]


def main():
    test_offline()
    read = None
    if os.path.exists(EXE):
        try:
            read = CB.game_reader(EXE)
        except CB.BuildError:
            read = None
    if read is None:
        print("-- no game here: the game half skipped")
    else:
        test_game(read)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
