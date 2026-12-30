"""Build a template (docs/research/charhost/CHARACTER_PARTS_DESIGN.md): tools/charhost/charbuild.py and the resource
kinds host-body-art and host-voice-bank (hodlib/hostparts.py).

  .venv/Scripts/python.exe -I tools/charhost/test_charbuild.py
Always: the frames list, the parts checks and refusals, the kinds' params and outputs, the cue renames. With the
development checkout's game (recomps/gamefiles; skipped cleanly without it): the motion plans, a mixed character
(frame Jonathan, Alucard's body and voice) built, read back as the Mod Loader reads it and its part of the shared
package made (body, pages, voice banks and cues, def stats, motions), and the other frames' builds.
"""
import hashlib
import json
import re
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from charhost import charbuild as CB  # noqa: E402
from charhost import charvoice as CV  # noqa: E402
from charhost import template as T  # noqa: E402
from hodlib import (charmodules as CM, hodmod, hodmod2, hostparts as HP, identity, itemslots, mod2check,  # noqa: E402
                    resrecipes, sharedchars, sharedpack, xact)
from hodlib import gamefiles  # noqa: E402

FAILS = []
EXE = gamefiles.EXE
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


def mod_of(m, files):
    return hodmod2.parse(json.loads(json.dumps(m)), set(files))


def packaged(m, files, read, resources=None, numbers=None):
    """(the file names of the mod's character, {path: bytes}) of its part of the shared package and its def, made as the
    Mod Loader makes them at a sync. numbers: other mods' items, as sharedchars.def_file takes them."""
    mod = mod_of(m, files)
    c = mod.characters[0]
    w = sharedpack.Want(mod, files, "0" * 64, resources)
    out = dict(sharedpack.make_part(w, mod2check.item_tags([i.uuid for i in mod.items], [c.uuid]), read)[0])
    path, data = sharedchars.def_file(c, read, 40, 0, dict({i.uuid: ("weapon", 300, itemslots.KINDS["weapon"].base + 300)
                                                           for i in mod.items}, **(numbers or {})))
    out[path] = data
    return CM.names(c.uuid, mod2check.template_of(c.host)), out


def made(p, read, rom=None, **kw):
    """packaged() of the .hodmod that the parts give, read back from its bytes."""
    data, m, _notes = CB.make(p, read, rom)
    return packaged(m, hodmod.Patch(data).files, read, **kw)


def recipe(m, aid):
    """The mod's art recipe of that id, or None."""
    return next((a for a in m.get("art") or [] if a["id"] == aid), None)


def host_entry(data, name):
    """The character's entry in the script block the Mod Loader makes of the mod."""
    return hodmod.Patch(data).m["behaviour"]["characters"][name]


def parts(**kw):
    p = {"schema": CB.SCHEMA, "name": "Vlad", "frame": "jonathan", "stats": {"hp": 320, "mp": 120},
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
          c["weapon"] == {"name": "Vlad's Weapon", "description": "The weapon of Vlad."}, "a parts file normalised")
    old = CB.check(parts(seat=14, weapon={"index": 146, "name": "Whip"}))
    check("seat" not in old and old["weapon"] == {"name": "Whip", "description": "The weapon of Vlad."},
          "a project of an older version: its seat and weapon index are ignored")
    check(CB.check(parts(move={"walk_speed": 1.0}))["move"] == {}, "a scale of 1 is left out")
    got = CB.check(parts(bio="a\tb\r\nc\x01", weapon={"name": "Night\nWhip", "description": "x\ty\nz"}))
    check(got["bio"] == "a b\nc " and got["weapon"] == {"name": "Night Whip", "description": "x y\nz"},
          "control characters become spaces, a text's line breaks stay: %r" % [got["bio"], got["weapon"]])
    for name, want in (("Vlad II", ("vlad-ii", "vlad-ii")), ("Any", ("any", "character-any")), ("COM1", ("com1", "character-com1")),
                       ("aux", ("aux", "character-aux")), ("1999", ("1999", "character-1999")), ("\u30a2", ("character", "character"))):
        check(CB._slug(name) == want, "%r: ids %r" % (name, want))
    check(CB.check(parts(frame="fuma", voice=None))["voice"] == {"from": None}, "a mute frame: no voice part")
    check(CB.check(parts(voice=None))["voice"] == {"from": "jonathan"}, "no voice given: the frame's own")
    raises(lambda: CB.check(parts(frame="dracula")), "an unknown frame", "frame")
    raises(lambda: CB.check(parts(voice={"from": "axearmor"})), "a voice from a mute character", "voice.from")
    raises(lambda: CB.check(parts(move={"walk_speed": 9})), "a walk scale out of range", "move.walk_speed")
    raises(lambda: CB.check(parts(move={"air_jumps_max": 1.5})), "half an air jump", "move.air_jumps_max")
    raises(lambda: CB.check(parts(stats={"hp": 0})), "no HP", "stats.hp")
    raises(lambda: CB.check(parts(stats={"weapon": 3})), "a stat that isn't one", "stats")
    raises(lambda: CB.check(parts(body={"from": "alucard", "pick": {"187": 300}})), "a pick past 254", "body.pick")
    raises(lambda: CB.check(parts(native_off=["glyphs"])), "another frame's group", "native_off")
    raises(lambda: CB.check(parts(weapon={"tag": 1})), "an unknown weapon key", "weapon:")
    raises(lambda: CB.check(parts(name="")), "no name", "name")
    raises(lambda: CB.check(dict(parts(), extra=1)), "an unknown part", "unknown part")
    raises(lambda: CB.check(parts(portrait=b"GIF89a")), "a portrait that isn't a PNG", "portrait")
    pic = CB.portrait("Own")
    raises(lambda: CB.check(parts(portrait=pic)), "a portrait whose head nobody marked", "mark the head")
    raises(lambda: CB.check(parts(portrait=pic, hud_icon=[0.5, 0, 0.4, 1])), "a head that is no box", "hud_icon")
    own = CB.check(parts(portrait=pic, hud_icon=[0.1, 0.2, 0.3, 0.4]))
    check(own["hud_icon"] == [0.1, 0.2, 0.3, 0.4] and not {"portrait", "hud_icon"} & set(CB._charparts(own)), "a marked head; the kept parts hold neither")
    check(CB.check(parts(hud_icon=[0, 0, 1, 1]))["hud_icon"] is None, "the placeholder's head is where it is drawn")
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
    check(HP.rename_cue("VX_ALC1_ATK1", "VX_ALC_", jon, 13, False) == "VX_C131_ATK1" and
          HP.rename_cue("VXJ_ALC6_DAM2", "VX_ALC_", jon, 14, True) == "VXJ_C146_DAM2" and
          HP.rename_cue("VX_ALC3_DAM1", "VX_ALC_", sim, 13, False) == "VX_CH133_DAM" and
          HP.rename_cue("VX_CIM4_DAM", "VX_CIM_", jon, 15, False) == "VX_C154_DAM" and
          HP.rename_cue("VX_ALC7_ATK1", "VX_ALC_", jon, 13, False) is None,
          "the cues a stage plays keep the player's number 1-6 (B-charmods-host-voice-numbered)")
    check(CB._stand_in(187, {9: 1, 180: 4, 200: 5}) == 180 and CB._stand_in(60, {200: 1}) == 0,
          "stand-ins: the closest id in the group, else the stand")


def tone_wav(seconds=0.5, rate=22050, ch=2):
    """A stereo test recording (a 440 Hz tone) as a WAV file's bytes."""
    import io
    import math
    import wave
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(ch), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(i * 2764.6 / rate))) * ch
                               for i in range(int(seconds * rate))))
    return b.getvalue()


SHOUT = {"shout.wav": "files/x/voice/shout.wav"}


def test_voice_kinds_offline():
    print("-- voice lines: the recipe kinds' params (T-charmods-voice)")
    vp = {"from": "alucard", "host": "jonathan", "seat": 13}
    P = resrecipes.parse
    check(P("host-voice-bank", vp) == vp and resrecipes.carried("host-voice-bank", vp) == {},
          "a donor's bank alone: the params as before")
    lp = dict(vp, lines={"DAM1": {"own": "shout"}, "ATK1": {"from": "soma", "line": "ATK3"}, "ATK2": None}, files=SHOUT)
    got = P("host-voice-bank", lp)
    check(got == lp and list(got["lines"]) == ["ATK1", "ATK2", "DAM1"] and
          resrecipes.carried("host-voice-bank", got) == SHOUT, "lines of another donor, silent, own; the recording carried")
    raises(lambda: P("host-voice-bank", dict(vp, lines={})), "no lines", "leave it out")
    raises(lambda: P("host-voice-bank", dict(vp, lines={"atk1": None})), "a lower-case line", "capital letters")
    raises(lambda: P("host-voice-bank", dict(vp, lines={"ATK1": {"from": "fuma", "line": "ATK1"}})), "a mute donor",
           "a voiced character")
    raises(lambda: P("host-voice-bank", dict(vp, lines={"ATK1": {"own": "shout"}})), "a recording not carried", "files is")
    raises(lambda: P("host-voice-bank", dict(vp, files=SHOUT)), "a recording no line uses", "files is")
    raises(lambda: P("host-voice-bank", dict(lp, files={"shout.wav": "files/../x.wav"})), "a path that climbs", "files is")
    kp = {"name": "K0123ABCD", "cues": {"ROAR": {"own": "shout"}, "SELECT": {"from": "alucard", "line": "SELECT"}},
          "files": SHOUT}
    check(P("host-voice-lines", kp) == kp and resrecipes.output("host-voice-lines", kp, "VXJ_K0123ABCD.xwb") ==
          ("package", "data/sound/VXJ_K0123ABCD.xwb") and resrecipes.is_game("host-voice-lines"),
          "a bank of the character's own: params and outputs")
    raises(lambda: resrecipes.output("host-voice-lines", kp, "VX_K0123ABCE.xsb"), "another bank's name", "does not make")
    raises(lambda: P("host-voice-lines", dict(kp, cues={"ROAR": None}, files={})), "a silent own cue", "a source")
    raises(lambda: P("host-voice-lines", dict(kp, name="VLAD")), "a free bank name", "params are")
    e = HP.own_wave(tone_wav(), "shout")
    check(e.duration == 16000 and len(e.data) == 32000 and repr(e.fmt) == "PCM 1ch 32000Hz align 2 16-bit" and
          e.seek is None and max(e.pcm_samples()[:, 0]) > 8000, "a recording: mono 16-bit 32 kHz, big-endian (%r)" % e.fmt)
    raises(lambda: HP.own_wave(tone_wav(8.2, 8000, 1), "shout"), "8.2 seconds", "longer than 8", (HP.HostPartsError,))
    raises(lambda: HP.own_wave(b"OggS" + bytes(50), "shout"), "not a WAV", "RIFF", (HP.HostPartsError,))


def ab_move(cue):
    """A custom move (one node, RB) whose event at 0.1 s plays the cue."""
    return {"custom": {"id": "yell", "name": "Yell", "model": {"nodes": [{"name": "yell", "length": 0.4, "tracks": {
        "anim": [{"at": 0, "len": 0.4, "motion": "yell"}], "events": [{"at": 0.1, "do": "voice", "cue": cue}]}}],
        "edges": [{"from": "*", "to": "yell", "on": {"button": "rb"}}]}}, "anims": {"yell": 0}}


def wav64(**kw):
    import base64
    return base64.b64encode(tone_wav(**kw)).decode()


def full_voice(**kw):
    v = {"from": "alucard", "lines": {"ATK1": {"from": "soma", "line": "ATK3"}, "DAM1": {"own": "shout"}, "ATK2": None},
         "own": [{"name": "shout", "wav": wav64()}, {"name": "spare", "wav": wav64(seconds=0.1)}],
         "select": {"from": "alucard", "line": "SELECT"}, "extra": {"ROAR": {"own": "shout"}}}
    v.update(kw)
    return v


def test_voice_parts_offline():
    print("-- the Voice part: checks, the script (T-charmods-voice)")
    from hodlib import charmoves
    V = lambda v, **kw: CB.check(parts(voice=v, **kw))["voice"]   # noqa: E731
    v = full_voice()
    check(V(v) == v, "lines, recordings, select voice and extra lines kept")
    check(V({"from": "alucard", "lines": {}, "own": [], "select": None, "extra": {}}) == {"from": "alucard"},
          "empty parts are left out")
    check(V({"from": "soma"}, frame="fuma") == {"from": "soma"} and V(None, frame="axearmor") == {"from": None},
          "a frame without voices takes a donor for its script, or none")
    raises(lambda: V({"from": "alucard", "pitch": 2}), "an unknown key", "voice:")
    raises(lambda: V({"from": "alucard", "lines": {"DAM1": {"own": "nope"}}}), "a recording not in the list", "lacks")
    raises(lambda: V({"from": "alucard", "lines": {"DAM1": {"from": "fuma", "line": "DAM1"}}}), "a mute source", "voiced")
    raises(lambda: V({"lines": {"WAZA01": None}}, frame="fuma"), "a skill line on a frame without voices", "its script")
    raises(lambda: V({"extra": {"SELECT": {"from": "soma", "line": "ATK1"}}}), "an extra line named SELECT", "line's own")
    raises(lambda: V({"extra": {"DAM2": {"from": "soma", "line": "ATK1"}}}), "an extra line named DAM2", "line's own")
    raises(lambda: V({"extra": {"ROAR": None}}), "a silent extra line", "a source")
    raises(lambda: V({"own": [{"name": "a", "wav": "AAAA"}]}), "not a WAV", "a WAV file")
    raises(lambda: V({"own": [{"name": "a", "wav": "???"}]}), "not base64", "base64")
    raises(lambda: V({"own": [{"name": "a"}]}), "a recording without its bytes", "a WAV file")
    raises(lambda: V({"own": [{"name": "A b", "wav": wav64()}]}), "a bad recording name", "voice.own[0]")
    raises(lambda: V({"own": [{"name": "a", "wav": wav64()}] * 2}), "two of one name", "two recordings")
    raises(lambda: V({"own": {"name": "a"}}), "own not a list", "a list")
    raises(lambda: V([1]), "voice as a list", "voice:")
    check(CB.check(parts(voice=v, moves=[ab_move("own:ROAR")]))["moves"][0]["custom"]["model"]["nodes"][0]["tracks"][
        "events"][0]["cue"] == "own:ROAR", "a custom move's event names an extra line")
    raises(lambda: CB.check(parts(moves=[ab_move("own:ROAR")])), "an extra line the Voice part lacks", "ROAR")
    raises(lambda: CB.check(parts(moves=[ab_move("own:roar")])), "a lower-case extra line", "a cue name")
    raises(lambda: CB.check(parts(moves=[ab_move("a:ROAR")])), "another prefix", "a cue name")
    c = charmoves.compile_move("yell", ab_move("own:ROAR")["custom"]["model"])["lua"]
    check('hod.sound("VX_OWN_ROAR"' in c and "own:" not in c, "compiled alone: a silent cue, no \":\" (it would raise)")
    both = {"name": "K0123ABCD", "script": ["ATK1", "DAM1", "OUT1"], "select": False}
    lua = CV.lua(both, "vlad", None)
    check('order = 100' in lua and lua.count("hod.on(") == lua.count('{filter = {character = "vlad"}') == 3 and '"VX_K0123ABCD_OUT1"' in lua, "the script's voices")
    at = {e: lua.split('hod.on("%s"' % e, 1)[1].split("hod.on(", 1)[0] for e in ("attack", "hurt", "after_update")}
    check("say(" not in at["attack"] + at["hurt"] and all("say(p, %s)" % k in at["after_update"] for k in ("ATK", "DAM", "OUT")),
          "attack and hurt only note the line, after_update says it (hod.sound plays nothing inside those two)")
    check("hod.on(" not in CV.lua(dict(both, script=[]), "vlad", {"ROAR": 1}) and
          CV.lua(dict(both, script=[], select=True), "vlad", None) == "", "extra lines: the bank alone; select only: no script")


def read_bank(files, m, read, name):
    """The bytes of data/sound/<name> as the mod's recipe gives them on the player's PC."""
    e = recipe(m, "lines")
    mine = {k: files[f] for k, f in e["params"].get("files", {}).items()}
    return resrecipes.run(e["kind"], resrecipes.parse(e["kind"], e["params"]), None, CB._under(read), mine)[name]


def test_voice_build(read):
    """Built characters with every Voice setting: the manifest, the banks, and the script in the behaviour engine."""
    print("-- the Voice part built")
    import hashlib
    v, name = full_voice(), "K" + hashlib.sha256(UU[1].encode()).hexdigest()[:8].upper()
    pic = CB.portrait("Own")
    heads = [CB.build(parts(voice=None, **kw), read)[0]["characters"][0]["hud_icon"] for kw in ({}, {"portrait": pic, "hud_icon": [0.1, 0.2, 0.3, 0.4]})]
    check(heads == [{"portrait": list(CB.PORTRAIT_HEAD)}, {"portrait": [0.1, 0.2, 0.3, 0.4]}], "the mod says where the head is: %s" % heads)
    m, files, notes = CB.build(parts(voice=v, moves=[ab_move("own:ROAR")]), read)
    c = m["characters"][0]
    check(recipe(m, "voice")["params"] == {"from": "alucard", "host": "jonathan", "lines": v["lines"],
          "files": {"shout.wav": "files/vlad/voice/shout.wav"}} and files["files/vlad/voice/shout.wav"] == tone_wav() and
          not any("spare" in f for f in files) and any("spare" in n for n in notes),
          "the lines and the used recording; the unused one is left out with a note")
    check(recipe(m, "lines")["params"]["name"] == name and c["voice"] == {"art": "voice"} and
          c["select_voice"] == {"art": "lines"} and m["sounds"] == [{"id": "voice", "art": "lines"}],
          "the own bank, for its script and for the select voice")
    n, out = packaged(m, files, read)
    check({n["bank_en"] + ".xsb", n["bank_ja"] + ".xwb", "data/sound/VX_%s.xsb" % name, "data/sound/VXJ_%s.xwb" % name} <=
          set(out), "both banks are in the package")
    m1, _f, _n = CB.build(parts(voice={"from": "alucard", "select": v["select"]}), read)
    check("sounds" not in m1 and m1["characters"][0]["select_voice"] == {"art": "lines"},
          "a select voice alone needs no bank for the script")
    m1, f1, _n = CB.build(parts(voice=v, name="12345", moves=[ab_move("own:ROAR")]), read)
    check(mod_of(m1, f1).characters[0].name.get("en") == "12345", "a name of digits only builds (%s)" % m1["characters"][0]["id"])
    for odd in ("0x10", "1e5", "Any", "con", "LPT9", "9" * 24, "Jos\u00e9", "\u30a2\u30eb\u30ab\u30fc\u30c9", "-", "x" * 24):
        m1, f1, _n = CB.build(parts(voice=None, name=odd, moves=[{"id": "slide", "trigger": "down-jump"}]), read)
        check(mod_of(m1, f1).characters[0].name.get("en") == odd, "... and %r (%s)" % (odd, m1["id"]))
    check('hod.sound("VX_%s_ROAR"' % name in files["files/behaviour/vlad/moves.lua"].decode() and
          "own:" not in files["files/behaviour/vlad/moves.lua"].decode(), "the move plays the bank's own cue")
    for j in ("VX", "VXJ"):
        a, w = (read_bank(files, m, read, "%s_%s.%s" % (j, name, x)) for x in ("xsb", "xwb"))
        check({c.name for c in xact.read_soundbank(a).cues} == {"%s_%s_%s" % (j, name, n) for n in ("ROAR", "SELECT")} and
              _wave_of(a, w, "%s_%s_ROAR" % (j, name))[0].fmt.tag == xact.TAG_PCM, "%s: the own bank's two cues" % j)
    check(not any("wav" in o for o in m["charparts"]["voice"]["own"]) and m["charparts"]["voice"]["lines"] == v["lines"],
          "the manifest's parts name the recordings without their bytes")
    raises(lambda: CB.build(parts(voice={"from": "alucard", "lines": {"ATK6": None}}), read),
           "a line Jonathan's frame doesn't ask for", "asks for no")
    raises(lambda: CB.build(parts(voice={"from": "alucard", "lines": {"ATK1": {"from": "soma", "line": "WAZA99"}}}), read),
           "a line the donor lacks", "no English voice line")
    raises(lambda: CB.build(parts(voice={"from": "alucard", "lines": {"ATK1": {"own": "long"}}, "own": [
        {"name": "long", "wav": wav64(seconds=8.5, rate=8000, ch=1)}]}), read), "a long recording", "longer than 8")
    w = CV.view("jonathan", read, CB._under(read), CB.CHARACTERS)
    check({"ATK1", "WAZA18", "REVIV_TO"} <= set(w["lines"]) and not {"SELECT", "TITLE", "TEMP_01", "ATK5"} & set(w["lines"])
          and len(w["donors"]) == 10 and w["donors"]["simon"] == ["ATK", "DAM"] and w["donors"]["maria"][-1] == "SELECT" and
          {"REVIV_TO", "REVIV_FROM"} <= set(w["donors"]["charlotte"]) and not w["missing"], "the lines the page offers")
    check({"CHAT_01", "START_WAZA", "SELECT"} <= set(w["everybody"]) and all(not HP.near_line(n) for n in w["everybody"]) and
          not {n for n in w["lines"] if not HP.near_line(n)} - set(w["everybody"]) and "ATK1" not in w["everybody"],
          "the lines the page says everybody hears")
    check(CV.view("simon", read, CB._under(read), CB.CHARACTERS)["lines"] == ["DAM"] and
          "REVIVE_TO" in CV.view("charlotte", read, CB._under(read), CB.CHARACTERS)["lines"] and
          CV.view("fuma", read, CB._under(read), CB.CHARACTERS)["lines"] == list(CV.SCRIPT_LINES), "... of the odd frames")
    cha = resrecipes.run("host-voice-bank", {"from": "charlotte", "host": "jonathan", "seat": 13}, None, CB._under(read))
    check(all("%s_C131_REVIV_%s" % (j, n) in {c.name for c in xact.read_soundbank(cha[j + "_CH.xsb"]).cues}
              for j in ("VX", "VXJ") for n in ("TO", "FROM")), "Charlotte's Japanese revive lines on another frame")
    m, files, notes = CB.build(parts(voice={"from": "simon"}, frame="fuma", move={}), read)
    cues = recipe(m, "lines")["params"]["cues"]
    check(cues == {"ATK1": {"from": "simon", "line": "ATK"}, "DAM1": {"from": "simon", "line": "DAM"}} and
          recipe(m, "voice") is None, "Getsu's frame: Simon's two voices, for the script")


def test_voice_engine(read):
    """A frame without voices: its script in the real behaviour engine (hodlib/modtest): hurt, a deadly hit."""
    import io
    import tempfile
    from hodlib import modtest
    for fr in ("fuma", "axearmor"):
        data, m, _notes = CB.make(parts(frame=fr, voice={"from": "soma", "lines": {"DAM2": None, "DAM3": None, "DAM4": None}},
                                        move={}, name="Vo %s" % fr, body={"from": fr}), read)
        cue = "sound VX_%s_" % CV.bank(UU[1])
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "vo.hodmod")
            with open(f, "wb") as fh:
                fh.write(data)
            os.mkdir(os.path.join(tmp, "tests"))
            with open(os.path.join(tmp, "tests", "hurt.json"), "w") as fh:
                json.dump({"name": "hurt", "fields": {"hp": 100, "x": 10, "y": 20}, "steps": [
                    {"event": "spawn"}, {"event": "update", "repeat": 3},
                    # (the line comes at the next update: in the game hod.sound plays nothing inside hurt)
                    {"event": "hurt", "amount": 10, "expect": {"no_calls": [cue]}},
                    {"event": "update", "expect": {"calls": [cue + "DAM1"]}},
                    {"event": "update", "expect": {"no_calls": [cue]}},
                    {"event": "hurt", "amount": 0}, {"event": "update", "expect": {"no_calls": [cue]}},
                    {"event": "hurt", "amount": 100}, {"event": "update", "expect": {"no_calls": [cue]}}]}, fh)
            log = io.StringIO()
            passed, failed = modtest.run(f, verbose=True, out=log)
        check(passed == 1 and failed == 0, "%s: hurt speaks, a blocked or deadly hit doesn't%s" % (
            fr, "" if passed else "\n" + log.getvalue()))


def _wave_of(xsb, xwb, cue):
    sb, wb = xact.read_soundbank(xsb), xact.read_wavebank(xwb)
    c = next((c for c in sb.cues if c.name == cue), None)
    return None if c is None else (wb.entries[sb.sounds[c.sound].track], sb.sounds[c.sound])


def test_voice_banks(read):
    """The banks with mixed lines, read back: each cue on the wave its source names, in both languages."""
    print("-- voice lines: mixed banks from the game's files")
    under = CB._under(read)

    def src(donor, lang, line):
        stem = HP.bank_name(HP._template(donor), lang)
        pre = HP.cue_prefix(HP._template(donor))[0]
        base = HP.package_prefix(HP._template(donor)) + "data/sound/" + stem
        return _wave_of_stock(HP._read(under, base + ".xsb"), HP._read(under, base + ".xwb"),
                              ("VXJ_" if lang == "ja" else "VX_") + pre[3:] + line)

    def _wave_of_stock(xsb, xwb, cue):
        sb, wb = xact.read_soundbank(xsb, check_crc=False), xact.read_wavebank(xwb)
        return wb.entries[sb.sounds[next(c for c in sb.cues if c.name == cue).sound].track]
    p = resrecipes.parse("host-voice-bank", {"from": "alucard", "host": "jonathan", "seat": 13, "files": SHOUT, "lines": {
        "ATK1": {"from": "soma", "line": "ATK3"}, "ATK2": None, "DAM1": {"own": "shout"}, "OUT1": {"from": "yoko",
        "line": "SELECT"}, "DAM2": {"from": "alucard", "line": "WAZA01"}}})
    out = resrecipes.run("host-voice-bank", p, None, under, {"shout.wav": tone_wav()})
    plain = resrecipes.run("host-voice-bank", {k: p[k] for k in ("from", "host", "seat")}, None, under)
    for j, lang in (("VX", "en"), ("VXJ", "ja")):
        a, b = out[j + "_CH.xsb"], out[j + "_CH.xwb"]
        sb, wb = xact.read_soundbank(a), xact.read_wavebank(b)
        check(all(_wave_of(a, b, "%s_C13%s_ATK1" % (j, n))[0].data == src("soma", lang, "ATK3").data
                  for n in ("", 1, 6)), "%s: ATK1 and its players' cues are Soma's ATK3" % lang)
        check([_wave_of(a, b, "%s_C13%s_ATK1" % (j, n))[1].category for n in ("", 1, 2, 3, 4, 5, 6)] ==
              [30, 24, 25, 26, 27, 28, 29], "%s: the categories of a stock line" % lang)
        check(_wave_of(a, b, j + "_C13_ATK2") is None and _wave_of(a, b, j + "_C134_ATK2") is None, "%s: ATK2 silent" % lang)
        e, s = _wave_of(a, b, j + "_C131_DAM1")
        check(e.fmt.tag == xact.TAG_PCM and e.duration == 16000 and s.volume == 90, "%s: DAM1 is the recording" % lang)
        check(_wave_of(a, b, j + "_C132_ATK3")[0].data == src("alucard", lang, "ATK3").data and
              _wave_of(a, b, j + "_C132_ATK3")[0].seek == src("alucard", lang, "ATK3").seek, "%s: ATK3 stays Alucard's" % lang)
        check(_wave_of(a, b, j + "_C131_DAM2")[0].data == src("alucard", lang, "WAZA01").data and
              len(wb.entries) == len(xact.read_wavebank(plain[j + "_CH.xwb"]).entries) + 3,
              "%s: the donor's own wave is not copied; three new waves" % lang)
        check(len(_wave_of(a, b, j + "_C131_OUT1")[0].data) > 2000, "%s: a Character Select voice as a line" % lang)
        check(all_found(sb) and len({c.name for c in sb.cues}) == len(sb.cues) and wb.name == sb.name == j + "_CH13",
              "%s: every cue once, found from every bucket" % lang)
    sim = resrecipes.run("host-voice-bank", {"from": "simon", "host": "jonathan", "seat": 13}, None, under)
    check(_wave_of(sim["VX_CH.xsb"], sim["VX_CH.xwb"], "VX_C134_ATK2")[0].data == src("simon", "en", "ATK").data and
          _wave_of(sim["VX_CH.xsb"], sim["VX_CH.xwb"], "VX_C131_DAM4")[0].data == src("simon", "en", "DAM").data,
          "Simon's two voices stand for another frame's attacks and hurts")
    cha = resrecipes.run("host-voice-bank", {"from": "maria", "host": "charlotte", "seat": 13}, None, under)
    check(_wave_of(cha["VX_CH.xsb"], cha["VX_CH.xwb"], "VX_C131_REVIVE_TO")[0].data == src("maria", "en", "REVIV_TO").data,
          "Charlotte's frame finds the revive lines under her spelling")
    one = resrecipes.run("host-voice-bank", {"from": "simon", "host": "simon", "seat": 13, "lines": {
        "DAM": {"from": "maria", "line": "DAM2"}}}, None, under)
    check(_wave_of(one["VXJ_CH.xsb"], one["VXJ_CH.xwb"], "VXJ_CH132_DAM")[0].data == src("maria", "ja", "DAM2").data,
          "Simon's frame: its one line from another character")
    raises(lambda: resrecipes.run("host-voice-bank", {"from": "simon", "host": "simon", "seat": 13, "lines": {
        "ATK1": None}}, None, under), "a line Simon's frame never asks for", "asks for no")
    raises(lambda: resrecipes.run("host-voice-bank", dict({k: p[k] for k in ("from", "host", "seat")}, lines={
        "ATK1": {"from": "soma", "line": "WAZA99"}}), None, under), "a line the donor lacks", "no English voice line")
    kp = {"name": "K0123ABCD", "files": SHOUT, "cues": {"ROAR": {"own": "shout"}, "SELECT": {"from": "alucard", "line":
          "SELECT"}, "YELL": {"from": "maria", "line": "SONG1"}}}
    k = resrecipes.run("host-voice-lines", kp, None, under, {"shout.wav": tone_wav()})
    check(sorted(k) == sorted(HP.voice_lines_outputs(kp)), "the own bank: its four files")
    for j, lang in (("VX", "en"), ("VXJ", "ja")):
        a, b = k[j + "_K0123ABCD.xsb"], k[j + "_K0123ABCD.xwb"]
        sb = xact.read_soundbank(a)
        check([c.name for c in sb.cues].count(j + "_K0123ABCD_SELECT") == 1 and len(sb.cues) == 3 and all_found(sb) and
              sb.name == sb.wavebank_names[0] == xact.read_wavebank(b).name == j + "_K0123ABCD", "%s: its three cues" % lang)
        check(_wave_of(a, b, j + "_K0123ABCD_YELL")[0].data == src("maria", lang, "SONG1").data and
              _wave_of(a, b, j + "_K0123ABCD_ROAR")[0].fmt.tag == xact.TAG_PCM, "%s: each on its own wave" % lang)
        check([_wave_of(a, b, j + "_K0123ABCD_" + n)[1].rpc for n in ("ROAR", "YELL", "SELECT")] ==
              [HP.DISTANCE_RPC, HP.DISTANCE_RPC, b""], "%s: a stage line fades with the distance, the select voice doesn't" % lang)
    # who hears a line (B-tools-mod-sounds-no-distance)
    loud = resrecipes.run("host-voice-lines", dict(kp, cues={"ROAR": {"own": "shout", "heard": "everywhere"}}), None, under,
                          {"shout.wav": tone_wav()})
    s = _wave_of(loud["VX_K0123ABCD.xsb"], loud["VX_K0123ABCD.xwb"], "VX_K0123ABCD_ROAR")[1]
    check((s.flags, s.rpc, s.volume) == (0, b"", 71), "a line said to everybody: no distance block, as loud as close by")
    own = resrecipes.run("host-voice-lines", dict(kp, cues={"SELECT": {"own": "shout"}}), None, under, {"shout.wav": tone_wav()})
    s = _wave_of(own["VX_K0123ABCD.xsb"], own["VX_K0123ABCD.xwb"], "VX_K0123ABCD_SELECT")[1]
    check((s.flags, s.rpc, s.volume) == (0, b"", 90), "a recording on Character Select: as loud as before")
    raises(lambda: resrecipes.parse("host-voice-lines", dict(kp, cues={"ROAR": {"own": "shout", "heard": "far"}})),
           "another word", "heard is")
    for who in ("yoko", "jonathan", "richter", "charlotte", "julius", "soma", "simon"):
        if not HP.voiced(who):
            continue
        got = resrecipes.run("host-voice-bank", {"from": who, "host": "jonathan", "seat": 13}, None, under)
        for j in ("VX", "VXJ"):
            sb, names = xact.read_soundbank(got[j + "_CH.xsb"]), {True: [], False: []}
            for c in sb.cues:
                line = HP.re.sub(r"^VXJ?_[^_]*_", "", c.name)
                if c.sound is not None and not c.name.endswith("TEST"):
                    names[HP.near_line(line)].append((line, bool(sb.sounds[c.sound].flags & 2)))
            check(names[True] and all(x for _, x in names[True]) and (who == "julius" or not any(x for n, x in names[False] if n != "START_WAZA")),   # (his own bank has the block on some)
                  "%s %s: %d stage cues with the distance block, %d said to everybody without" % (
                      who, j, len(names[True]), len(names[False])))
    p2 = {"from": "alucard", "host": "jonathan", "seat": 13, "files": SHOUT, "lines": {
        "CHAT_01": {"own": "shout"}, "ATK1": {"own": "shout"}, "ATK2": {"own": "shout", "heard": "everywhere"}}}
    got = resrecipes.run("host-voice-bank", p2, None, under, {"shout.wav": tone_wav()})
    check([_wave_of(got["VX_CH.xsb"], got["VX_CH.xwb"], "VX_C131_" + n)[1].rpc for n in ("CHAT_01", "ATK1", "ATK2")] ==
          [b"", HP.DISTANCE_RPC, b""], "own recordings: chat for everybody, an attack near, one as its source says")


EQ_U = "3f2a1c6e-6a1b-4c1d-9e2f-0a1b2c3d4e5f"


def test_equips_offline():
    print("-- equips: the frame's, kinds, items (T-charmods-builder-equips)")
    from hodlib import gamenames
    check(CB.check(parts())["equips"] is None, "no equips part: like the frame's official character")
    c = CB.check(parts(equips={"like": False, "kinds": ["soul", "glyph", "soul"], "items": [0x60F, 0x33, 0x60F]}))
    check(c["equips"] == {"like": False, "kinds": ["glyph", "soul"], "items": [0x33, 0x60F]},
          "kinds and items sorted and unique: %r" % c["equips"])
    check([CB.item_name(x) for x in (0x60F, EQ_U)] == ["game:subweapon/knife", EQ_U] and
          identity.official("item", 0x60F) == gamenames.find("subweapon", "knife").uuid,
          "an official item by its name in the game, another mod's by its UUID")
    check(CB.check(parts(equips={"items": [EQ_U.upper()]}))["equips"] == {"like": True, "kinds": [], "items": [EQ_U]},
          "another mod's item by its UUID, like kept by default")
    raises(lambda: CB.check(parts(equips={"kinds": ["special"]})), "a kind everyone may use", "equips.kinds")
    raises(lambda: CB.check(parts(equips={"items": [12]})), "money is no equipment", "equips.items")
    raises(lambda: CB.check(parts(equips={"items": [0x33 + 145]})), "past the official weapons", "equips.items")
    raises(lambda: CB.check(parts(equips={"items": ["not-a-uuid"]})), "a bad UUID", "equips.items")
    raises(lambda: CB.check(parts(equips={"like": 1})), "like as a number", "equips.like")
    raises(lambda: CB.check(parts(equips={"frame": True})), "an unknown key", "equips")


def test_equips_build(read):
    print("-- equips in the mod and in the character's entry")
    weapon = identity.host_item(UU[1], 0)

    def both(frame="jonathan", **kw):
        m, files, _n = CB.build(parts(frame=frame, voice=None, move={}, body={"from": frame}, **kw), read)
        return m["characters"][0].get("equips"), sharedchars.entry(mod_of(m, files).characters[0], UU[0], {
            weapon: ("weapon", 300, itemslots.KINDS["weapon"].base + 300)})
    for frame in ("jonathan", "alucard", "shanoa", "axearmor"):
        like = identity.official("character", CB._num(CB._T().load(frame)["module"]["character_id"]))
        got, e = both(frame)
        check(got is None and e["equips"] == {"like": like, "items": [] if frame == "axearmor" else [weapon], "kinds": []} and
              e["weapon_sprites"] == {"like": like}, "%s's frame, no choice: equips and draws like its official one (%r %r)" % (
                  frame, got, e))
    got, e = both(equips={"like": False, "kinds": ["glyph", "soul"], "items": [0x33, 0x60F]})
    check(got == {"kinds": ["glyph", "soul"], "items": [CB.item_name(0x33), "game:subweapon/knife"]} and e["equips"] == {
        "kinds": ["glyph", "soul"], "items": sorted([identity.official("item", 0x33), identity.official("item", 0x60F), weapon])},
          "like false: no like; kinds, the official items and its own weapon (%r)" % e["equips"])
    got, e = both(equips={"items": [EQ_U]})
    check(got == {"like": "game:character/jonathan", "items": [EQ_U]} and EQ_U in e["equips"]["items"] and "like" in e["equips"],
          "another mod's item beside what the frame equips")
    got, e = both("axearmor", equips={"kinds": ["weapon"]})
    check(e["equips"]["kinds"] == ["weapon"], "a frame with no equipment: its kinds are still said (%r)" % e["equips"])


def test_record_offline():
    print("-- record fields: equipment defaults, fixed slots, growth (T-charmods-record-fields)")
    T = CB._T()
    jon = T.load("jonathan")
    st = CB.record_stock(jon)
    check(st["fixed"] == [0, 1, 12, 13] and st["start"][3] == 0x2C8 and st["start"][12] == 0x8B7 and
          st["growth"] == {"by": "mastery", "items": list(range(0x60F, 0x61B))} and st["room"] == 12,
          "Jonathan's own record: mask 0x4FFC, armour 0x2C8, martial art 0x8B7, 12 sub-weapons by mastery")
    check(CB.record_stock(T.load("axearmor"))["room"] == 0 and CB.record_stock(T.load("soma"))["room"] == 50,
          "room: Axe Armor 0, Soma 50")
    c = CB.check(parts(record={"start": {"3": 0x227 + 5, 8: 0x60F, "12": 0x8B7, "14": 0x915, "9": 0},
                               "fixed": [12, 0, 1, 12], "growth": {"by": "owned", "items": [0x871, 0x60F]}}))
    check(c["record"] == {"start": {"3": 0x22C, "8": 0x60F, "12": 0x8B7, "14": 0x915, "9": 0}, "fixed": [0, 1, 12],
                          "growth": {"by": "owned", "items": [0x871, 0x60F]}}, "normalised: %r" % c["record"])
    start, keys, notes = CB.record_keys(c["record"], jon)
    check(start == {"body": CB.item_name(0x22C), "skill": "game:subweapon/knife", "skill_2": None, "special": CB.item_name(0x8B7),
                    "item": CB.item_name(0x915)} and keys == {"fixed_slots": ["main_hand", "off_hand", "special"], "growth": {
                        "by": "owned", "items": [CB.item_name(0x871), "game:subweapon/knife"]}} and not notes,
          "the mod's start, fixed_slots and growth: %r %r" % (start, keys))
    check(CB.check(parts())["record"] is None and CB.record_keys(None, jon) == ({}, {}, []), "no record part: nothing")
    _s, keys, notes = CB.record_keys({"growth": {"by": "owned", "items": [0x60F, SUB, 0x60F, SUB]}}, jon)
    check(len(keys["growth"]["items"]) == 2 and len(notes) == 1 and "2 items more than once" in notes[0],
          "an older project's growth list with an item twice: once each, and a note (%s)" % notes)
    check(CB.check(parts(record={"fixed": []}))["record"] == {"fixed": []}, "every slot changeable")
    g = CB.check(parts(record={"start": {"12": 0x811 - 0x811 + CB._kind_base("glyph") + 4,
                                         "8": CB._kind_base("glyph")}}))["record"]
    check(g["start"]["12"] == CB._kind_base("glyph") + 4, "glyph 4 (Magnes) in the special slot, glyph 0 in a skill slot")
    raises(lambda: CB.check(parts(record={"start": {"0": 0xAE}})), "a hand slot (the Weapon part's)", "slots 2-14")
    raises(lambda: CB.check(parts(record={"start": {"14": 0x60F}})), "a sub-weapon as the item slot", "takes consumable")
    raises(lambda: CB.check(parts(record={"start": {"8": CB._kind_base("glyph") + 4}})), "Magnes in a skill slot",
           "special slot")
    raises(lambda: CB.check(parts(record={"start": {"12": 0x60F}})), "a sub-weapon in the special slot", "takes soul")
    raises(lambda: CB.check(parts(record={"start": {"3": 12}})), "money", "takes armor")
    raises(lambda: CB.check(parts(record={"start": {"3": True}})), "a bool", "official item")
    raises(lambda: CB.check(parts(record={"fixed": [15]})), "slot 15", "record.fixed")
    raises(lambda: CB.check(parts(record={"growth": {"by": "owned", "items": [0x60F] * 13}})), "13 on Jonathan's 12",
           "at most 12")
    raises(lambda: CB.check(parts(frame="axearmor", voice=None, record={"growth": {"items": [0x60F]}})),
           "Axe Armor's record has no room", "at most 0")
    raises(lambda: CB.check(parts(record={"growth": {"by": "mastery", "items": [CB._kind_base("soul")]}})),
           "a soul has no mastery", "by mastery")
    raises(lambda: CB.check(parts(record={"growth": {"by": "all"}})), "an unknown mode", "record.growth")
    raises(lambda: CB.check(parts(record={"slots": {}})), "an unknown key", "record:")


def test_abilities_offline():
    print("-- move settings: kick, backdash, air backdash, slide, run (T-charmods-builder-moves)")
    c = CB.check(parts(abilities={"kick": True, "kick_speed": 150, "backdash": 100, "air_backdash": 2, "slide": 40.0,
                                  "run": 0}))
    check(c["abilities"] == {"kick": True, "kick_speed": 150, "air_backdash": 2, "slide": 40},
          "what changes nothing is left out: %r" % c["abilities"])
    lua = CB._lua("m", "vlad", c).decode()
    want = ['stat = "can_kick", at_least = 1', 'stat = "kick", scale = 1.5', 'stat = "air_backdash", add = 2',
            'stat = "ability.slick_boots", add = 40']
    check(all("hod.modifier{player = p, %s}" % w in lua for w in want) and lua.count("hod.modifier") == 4 and
          lua.count('hod.on("character_spawn"') == 1, "one modifier each, when the character spawns")
    check('at_most = 0' in CB._lua("m", "vlad", CB.check(parts(abilities={"kick": False}))).decode(), "no kick: at_most 0")
    check(CB.check(parts(abilities={}))["abilities"] is None and "character_spawn" not in CB._lua(
        "m", "vlad", CB.check(parts())).decode(), "none set: no script lines")
    raises(lambda: CB.check(parts(abilities={"fly": 1})), "an unknown setting", "abilities:")
    raises(lambda: CB.check(parts(abilities={"kick": 1})), "kick as a number", "abilities.kick")
    raises(lambda: CB.check(parts(abilities={"air_backdash": 4})), "4 air backdashes", "0 to 3")
    raises(lambda: CB.check(parts(abilities={"run": True})), "run as a bool", "abilities.run")
    raises(lambda: CB.check(parts(abilities={"backdash": 24.5})), "a fraction", "abilities.backdash")


def test_costumes_offline():
    print("-- costumes: the parts' own palette rows 0-7")
    check(CB.check(parts())["costumes"] is None and CB.check(parts(costumes={"3": {}}))["costumes"] is None,
          "no costumes, or only empty ones: none")
    c = CB.check(parts(costumes={"7": {"15": "FF0080", "2": "102030"}, "0": {"1": "00ff00"}}))["costumes"]
    check(c == {"0": {"1": "00ff00"}, "7": {"2": "102030", "15": "ff0080"}}, "normalised: lower case, in order")
    check(resrecipes.parse("host-body-art", {"from": "simon", "host": "simon", "sha256": "a" * 64, "costumes": c})[
        "costumes"] == c, "the recipe takes them")
    for bad, part in (([], "costumes"), ({"8": {"1": "000000"}}, "costumes"), ({0: {"1": "000000"}}, "costumes"),
                      ({"0": []}, "costumes"), ({"0": {"0": "000000"}}, "transparent"), ({"0": {"16": "000000"}}, "\"15\""),
                      ({"0": {"1": "#00000"}}, "rrggbb"), ({"0": {"1": 5}}, "rrggbb"), ({"0\n": {"1": "000000"}}, "costumes"),
                      ({"0": {"1": "000000\n"}}, "rrggbb")):
        raises(lambda: CB.check(parts(costumes=bad)), "costumes %r" % (bad,), part)
    raises(lambda: resrecipes.parse("host-body-art", {"from": "simon", "host": "simon", "sha256": "a" * 64,
                                                      "costumes": {}}), "a recipe with empty costumes", "no colour")


def test_costumes_build(read):
    print("-- costumes: every body's palette copy, from the player's game")
    from hodlib import hostparts as hp
    from hodlib.scratch import csrcol, opdfile
    r = CB._under(read)
    want = {"0": {"1": "ff0000"}, "6": {str(i): "%02x40c0" % (i * 16) for i in range(1, 16)}}
    for who in CB.CHARACTERS:
        base, opd = hp.body_files(who, r), hp.body_path(who).rpartition("/")[2]
        _o, pal, col = hp._body_palette(base, opd)
        out, new = hp.with_costumes(base, opd, want)
        a, b = csrcol.rows_rgb(col, range(256)), csrcol.rows_rgb(out[new], range(256))
        rows = hp.costume_rows(out, opd)
        v0, v1 = opdfile.loader_view(base[opd]), opdfile.loader_view(out[opd])
        ok = (set(out) == set(base) - {pal} | {new} and all(a[k] == b[k] for k in range(256) if k not in (0, 6)) and
              a[0][2:] == b[0][2:] and a[0][0] == b[0][0] and rows[0][1] == "ff0000" and
              rows[6][15] == "ef42bd" and [c[3] for c in a[6]] == [c[3] for c in b[6]] and
              sum(x != y for x, y in zip(v0, v1)) == 1 and opdfile.read(out[opd]).col == new and
              hp.with_costumes(base, opd, want)[0] == out and
              hp.with_costumes(base, opd, {"0": {"1": "00ff00"}})[1] != new)
        v = CB.costume_view(who, read)
        import base64
        px = base64.b64decode(v["px"])
        check(ok and len(px) == v["w"] * v["h"] and any(0 < x < 16 for x in px) and max(px) < 16 + len(v["fixed"]) + 1
              and v["rows"] == hp.costume_rows(base, opd) and not v["fixed"], "%s: its figure is all in the costume's colours; rows 0 and 6 in %s, the rest and the .opd as they were" % (
                  who, new))
    raises(lambda: CB.costume_view("nobody", read), "a body that is none", "one of")
    print("-- a move on RB beside the frame's own RB action: a note")
    for frame, off, more, note in (("soma", [], {"moves": [{"id": "uppercut", "trigger": "rb"}]}, "own guardian is off"),
                                        ("shanoa", [], {"moves": [{"id": "uppercut", "trigger": "rb"}]}, "turn that off"),
                                        ("soma", ["guardian"], {"moves": [{"id": "uppercut", "trigger": "rb"}]}, ""),
                                        ("soma", [], {}, ""), ("simon", [], {"moves": [{"id": "uppercut", "trigger": "rb"}]}, "")):
        m, _f, notes = CB.build(parts(frame=frame, body={"from": frame}, voice=None, move={}, native_off=off, **more), read)
        got = [n for n in notes if "starts on RB" in n]
        want_off = ["guardian"] if frame == "soma" and more else off
        block = mod2check._behaviour(hodmod2.parse(dict(m, characters=[dict(m["characters"][0], native_off=off)]), _f))
        at_start = [x.get("native_off", []) for x in block["characters"].values()]
        check(len(got) == bool(note) and note in "".join(got) and m["characters"][0].get("native_off", []) == want_off and at_start == [want_off], "%s, off %r, %s: %s" % (frame, off, list(more), got or "none"))
    print("-- a body that can't be changed: the error names the part it is about")
    from hodlib import moveart, test_moveart as TM
    both = parts(body={"from": "simon", "art": [TM.art_entry("slash")]}, costumes=want)

    def broken(exc):
        def f(*_a, **_k):
            raise exc
        return f
    for mod, name, exc, head in ((hp, "with_costumes", hp.HostPartsError("no palette"), "costumes: no palette"),
                                 (moveart, "merge", moveart.ArtError("no room"), "own animations: no room"),
                                 (hp, "body_files", hp.HostPartsError("no file"), "the body: no file")):
        real = getattr(mod, name)
        setattr(mod, name, broken(exc))
        try:
            CB.build(both, read)
            check(False, "%s: refused" % head)
        except CB.BuildError as e:
            check(str(e) == head or name == "body_files", "%s (%s)" % (head, e))
        finally:
            setattr(mod, name, real)
    p = parts(body={"from": "simon"}, costumes=want)
    m, _files, _notes = CB.build(p, read)
    mk = recipe(m, "body")
    check(mk["kind"] == "host-body-art" and mk["params"]["costumes"] == want and m["charparts"]["costumes"] == want,
          "the body's recipe and the kept parts carry the costumes")
    out = resrecipes.run("host-body-art", resrecipes.parse("host-body-art", mk["params"]), None, r, {})
    cs = [n for n in out if n.startswith("c_cs")]
    check(len(cs) == 1 and all(resrecipes.output("host-body-art", mk["params"], n)[1] == hp.BODY_FOLDER + n
                               for n in out), "the recipe makes the body with its own palette (%s)" % cs)
    check(CB.make(p, read)[0][:2] == b"PK", "the .hodmod builds")


LOOK_UU = ["11111111-2222-4333-8444-66666666660%d" % i for i in range(1, 5)]


def _png64(a):
    import base64
    from hodlib import test_looks as TL
    return base64.b64encode(TL.png(a)).decode()


def test_looks_offline():
    """T-charmods-builder-looks: the Costumes section's extra colours and alternate sprites, checked."""
    print("-- looks: the parts' extra colours and alternate sprites")
    import numpy as np
    check("looks" not in CB.check(parts()) and "looks" not in CB.check(parts(looks=[])), "no looks: no key")
    got = CB.check(parts(looks=[{"uuid": LOOK_UU[0], "name": " Forest ", "base": 3, "colors": {"2": "00FF00"}},
                                {"name": "Retro", "mosaic": 2}]))["looks"]
    check(got[0] == {"uuid": LOOK_UU[0], "name": "Forest", "base": 3, "colors": {"2": "00ff00"}} and
          got[1]["base"] == 0 and got[1]["mosaic"] == 2 and len(got[1]["uuid"]) == 36, "a colour and a mosaic, a uuid made")
    pic = _png64(np.full((4, 4, 4), 255, np.uint8))
    got = CB.check(parts(looks=[{"uuid": LOOK_UU[1], "name": "Alt", "frames": {"0012.png": pic, "0003_-2_1.png": pic}}]))
    check(list(got["looks"][0]["frames"]) == ["0003_-2_1.png", "0012.png"], "pictures by frame number")
    for bad, part in (("x", "looks:"), ([5], "looks[0]"), ([{"name": "A", "colors": {"1": "000000"}, "tint": 1}], "looks[0]"),
                      ([{"name": "", "colors": {"1": "000000"}}], "name"), ([{"name": "A", "base": 8, "mosaic": 2}], "base"),
                      ([{"name": "A", "base": True, "mosaic": 2}], "base"), ([{"name": "A"}], "colours, pictures"),
                      ([{"name": "A", "colors": {}}], "colours, pictures"), ([{"name": "A", "colors": {"0": "000000"}}], "transparent"),
                      ([{"name": "A", "colors": {"1": "red"}}], "rrggbb"), ([{"name": "A", "mosaic": 9}], "mosaic"),
                      ([{"name": "A", "frames": {"stand.png": pic}}], "frame"), ([{"name": "A", "frames": {"1.png": pic, "0001.png": pic}}], "same frame"),
                      ([{"name": "A", "frames": {"0001.png": "notbase64!"}}], "PNG"), ([{"name": "A", "frames": []}], "frames"),
                      ([{"uuid": "x", "name": "A", "mosaic": 2}], "uuid"), ([{"uuid": UU[1], "name": "A", "mosaic": 2}], "twice"),
                      ([{"uuid": LOOK_UU[0], "name": "A", "mosaic": 2}, {"uuid": LOOK_UU[0], "name": "B", "mosaic": 2}], "twice")):
        raises(lambda: CB.check(parts(looks=bad)), ("looks %r" % (bad,))[:70], part)


def test_looks_build(read):
    """A built character's looks: in the manifest as looks of the character itself, its pictures carried, each made from the
    body the player's start makes (own costumes and a ROM-less body), and the .hodmod read back."""
    print("-- looks: built into the mod and made as the player's start makes them")
    import numpy as np
    from hodlib import hostparts as hp, looks, test_looks as TL
    from hodlib.scratch import opdfile
    r = CB._under(read)
    base, opd = hp.body_files("simon", r), hp.body_path("simon").rpartition("/")[2]
    o = opdfile.read(base[opd])
    f = o.anims[0].keys[0].frame
    pic = TL.picture(base, opd, f, 0)
    odd = pic.copy()
    odd[pic[..., 3] > 0, :3] = (8, 248, 8)
    lk = [{"uuid": LOOK_UU[0], "name": "Forest", "base": 2, "colors": {"2": "00ff00", "3": "008000"}},
          {"uuid": LOOK_UU[1], "name": "Alt", "frames": {"%04d.png" % f: _png64(odd)}},
          {"uuid": LOOK_UU[2], "name": "Retro", "base": 5, "mosaic": 3}]
    for cs in (None, {"0": {"1": "ff0000"}}):
        p = parts(body={"from": "simon"}, looks=lk, **({"costumes": cs} if cs else {}))
        m, files, notes = CB.build(p, read)
        e = m["looks"]
        mod = mod_of(m, files)
        check([k.uuid for k in mod.looks] == LOOK_UU[:3] and all(k.character.uuid == UU[1] for k in mod.looks) and
              e[1]["frames"] == "files/vlad/looks/%s/" % LOOK_UU[1] and "files/vlad/looks/%s/%04d.png" % (LOOK_UU[1], f) in files
              and e[2]["filter"] == {"mosaic": 3} and "frames" not in e[0] and mod.looks[0].colors == {2: "00ff00", 3: "008000"}
              and m["charparts"]["looks"][1]["frames"] == ["%04d.png" % f] and any("3 looks" in n for n in notes),
              "costumes %s: three looks of the character itself, the picture carried" % (cs,))
        body = resrecipes.run("host-body-art", resrecipes.parse("host-body-art", recipe(m, "body")["params"]), None, r, {})
        b = looks.Body(opd, {n: v for n, v in body.items()})
        made = [looks.make(k, b, files) for k in mod.looks]
        check([x.kind for x in made] == ["color", "sprite", "sprite"] and len({x.opd for x in made}) == 3,
              "costumes %s: each made from the body the start makes" % (cs,))
    data, m, _n = CB.make(parts(body={"from": "simon"}, looks=lk), read)
    back = hodmod.Patch(data)
    check(len(mod_of(m, back.files).looks) == 3, "the .hodmod read back has its looks and their pictures")
    big = pic[:, :-1] if pic.shape[1] > 1 else pic
    raises(lambda: CB.build(parts(body={"from": "simon"}, looks=[
        {"uuid": LOOK_UU[3], "name": "Wrong", "frames": {"%04d.png" % f: _png64(big)}}]), read),
        "a picture of the wrong size is refused on the author's PC", "look Wrong")
    raises(lambda: CB.build(parts(body={"from": "simon"}, looks=[
        {"uuid": LOOK_UU[3], "name": "Far", "frames": {"%04d.png" % len(o.frames): _png64(pic)}}]), read),
        "a frame the body lacks", "no frame")


def test_costumes_art(read):
    """Own animations on a body with own costumes: both in one palette, named from both; Axe Armor's empty costume
    rows 2-7 are never taken for an own animation's colours."""
    print("-- costumes with own animations")
    from hodlib import hostparts as hp, moveart, test_moveart as TM
    from hodlib.scratch import opdfile
    r = CB._under(read)
    art = moveart.spec_files(moveart.check([TM.art_entry("slash")]))
    for who in ("simon", "axearmor"):
        base, opd = hp.body_files(who, r), hp.body_path(who).rpartition("/")[2]
        plain, _n = hp.changed_body(base, opd, "ab" * 32, None, art)
        both, _n = hp.changed_body(base, opd, "ab" * 32, {"1": {"4": "0000ff"}}, art)
        o = opdfile.read(both[opd])
        n0 = len(opdfile.read(base[opd]).frames)
        check(o.col.startswith("c_mv") and o.col != opdfile.read(plain[opd]).col and not any(
            n.startswith("c_cs") for n in both) and hp.costume_rows(both, opd)[1][4] == "0000ff" and
            all(p.pal >= 8 for f in o.frames[n0:] for p in f.parts), "%s: %s holds both" % (who, o.col))
    print("-- own animations on every body (B-charmods-own-art-bodies)")
    for who in CB.CHARACTERS:
        base, opd = hp.body_files(who, r), hp.body_path(who).rpartition("/")[2]
        try:
            got, _n = hp.changed_body(base, opd, "ab" * 32, None, art)
        except hp.HostPartsError as e:
            check(False, "%s: %s" % (who, e))
            continue
        o, o0 = opdfile.read(got[opd]), opdfile.read(base[opd])
        check(len(o.anims) == len(o0.anims) + 1 and o.anims[-1].name == "slash" and
              [f.pack() for f in o.frames[:len(o0.frames)]] == [f.pack() for f in o0.frames] and
              [a.pack() for a in o.anims[:len(o0.anims)]] == [a.pack() for a in o0.anims],
              "%s: the own animation added, the body's own frames and animations as they were" % who)


def test_abilities_engine(read):
    """The built script in the real behaviour engine against its mock game (hodlib/modtest, the offline runner)."""
    print("-- move settings in the behaviour engine")
    import tempfile
    from hodlib import modtest
    for fr in ("jonathan", "charlotte", "axearmor"):
        data, m, notes = CB.make(parts(frame=fr, voice=None, move={}, name="Ab %s" % fr, body={"from": fr}, abilities={
            "kick": fr != "axearmor", "kick_speed": 150, "backdash": 150, "air_backdash": 1, "slide": 40, "run": 50}),
            read)
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "ab.hodmod")
            with open(f, "wb") as fh:
                fh.write(data)
            os.mkdir(os.path.join(tmp, "tests"))
            with open(os.path.join(tmp, "tests", "spawn.json"), "w") as fh:
                json.dump({"name": "spawn", "steps": [{"event": "spawn"}, {"event": "update", "repeat": 3}]}, fh)
            import io
            log = io.StringIO()
            passed, failed = modtest.run(f, verbose=True, out=log)
        check(passed == 1 and failed == 0 and "character_spawn (lua): 1 calls" in log.getvalue(),
              "%s: the spawn script runs in the engine" % fr)
        check(any("45 and 46" in n for n in notes) == (fr == "charlotte"), "%s: the kick-art note" % fr)



MOD_U, MOD_N = "1c9a1c52-6f0b-4a8e-9d57-2b6f0e4a7c31", "Night Gear"   # (the other mod of the mod item tests)
ARMOR_U, SUB_U, GLYPH_U = ("5e0c7d1a-0b1f-4f4e-8f3b-7a1d2c3b4e5%d" % i for i in range(3))


def mod_item(u, kind, name, **kw):
    return dict({"item": u, "kind": kind, "name": name, "mod": {"uuid": MOD_U, "name": MOD_N}}, **kw)


ARMOR, SUB = mod_item(ARMOR_U, "armor", "Night Coat"), mod_item(SUB_U, "subweapon", "Night Star")


def test_mod_items_offline():
    print("-- record fields: another mod's item, by its UUID (T-charmods-record-mod-items)")
    jon = CB._T().load("jonathan")

    def rec(start=None, growth=None):
        return CB.check(parts(record=dict({"start": start} if start else {}, **({"growth": growth} if growth else {}))))["record"]
    c = rec({"3": dict(ARMOR, item=ARMOR_U.upper()), "8": SUB, "14": 0}, {"by": "mastery", "items": [0x60F, SUB]})
    check(c == {"start": {"3": ARMOR, "8": SUB, "14": 0}, "growth": {"by": "mastery", "items": [0x60F, SUB]}},
          "kept by UUID beside official ids: %r" % c)
    check(rec({"3": dict(ARMOR, tested=260)}) == {"start": {"3": ARMOR}}, "an older project's \"tested\" is ignored")
    check([x["item"] for x in CB.mod_items(c)] == [ARMOR_U, SUB_U] and CB.mod_items(None) == [], "each mod item once")
    start, keys, _n = CB.record_keys(c, jon)
    ref = {"uuid": SUB_U, "name": "Night Star"}
    check(start["skill"] == ref and start["item"] is None and keys["growth"]["items"][1] == ref,
          "written by UUID and name: %r %r" % (start, keys))
    spec = mod_item(GLYPH_U, "glyph", "Night Glyph", slot="special")
    check(rec({"12": spec})["start"]["12"] == spec, "a glyph that declares the special slot goes there")
    raises(lambda: rec({"8": spec}), "... and not in a skill slot", "special slot")
    raises(lambda: rec({"12": dict(spec, slot="skill")}), "a declared skill in the special slot", "skill slot")
    raises(lambda: rec({"12": mod_item(GLYPH_U, "glyph", "G")}), "a glyph that declares none in the special slot",
           "no slot of its own")
    raises(lambda: rec({"3": SUB}), "a sub-weapon as armour", "takes armor")
    raises(lambda: rec({"3": dict(ARMOR, kind="money")}), "no item kind", "is one of")
    raises(lambda: rec({"3": dict(ARMOR, item="night-coat")}), "an item named without a UUID", "not a UUID")
    raises(lambda: rec({"3": {k: v for k, v in ARMOR.items() if k != "mod"}}), "no mod named", "another mod's item is")
    raises(lambda: rec({"3": dict(ARMOR, index=260)}), "an unknown key", "another mod's item is")
    raises(lambda: rec(growth={"by": "mastery", "items": [ARMOR]}), "armour has no mastery", "by mastery")

    class P:   # (a readable mod as the Mod Loader lists it)
        def __init__(self, u, title, items):
            self.uuid, self.id, self.m = u, "x", {"title": title, "item_slots": items}
    it = [{"uuid": SUB_U, "id": "star", "kind": "subweapon", "tested_index": 60, "text": {"en": ["Night Star", "x"]}},
          {"uuid": GLYPH_U, "id": "g", "kind": "glyph", "tested_index": 20, "slot": "special", "text": {"en": ["", ""]}}]
    got = CB.mod_item_list([P(MOD_U, MOD_N, it), P("2c9a1c52-6f0b-4a8e-9d57-2b6f0e4a7c31", "None", None),
                            P(MOD_U, MOD_N, it)])
    check(got == [{"uuid": SUB_U, "kind": "subweapon", "name": "Night Star", "mod": {"uuid": MOD_U, "name": MOD_N}},
                  {"uuid": GLYPH_U, "kind": "glyph", "name": "g", "mod": {"uuid": MOD_U, "name": MOD_N},
                   "slot": "special"}], "the pickers' list: each mod's items once (%r)" % got)
    from hodlib import testmods2
    new = hodmod.Patch(testmods2.pack(*testmods2.nathan(1)))
    got = CB.mod_item_list([new])
    check([(e["uuid"], e["kind"], e["name"]) for e in got] == sorted(
        [(i.uuid, i.kind, i.name.get("en")) for i in new.m["mod2"].items], key=lambda x: (x[2], x[0])) and got and
        got[0]["mod"]["uuid"] == new.uuid, "a format 2 mod's items too (%r)" % [e["name"] for e in got])


def test_mod_items_start(read):
    """A Builder character with another mod's items, at two starts: the def it gets holds the numbers those items have at
    that start, stock or extension ids."""
    print("-- another mod's items in the record of a start")
    data, m, notes = CB.make(parts(frame="jonathan", voice=None, name="Modded", record={
        "start": {"3": ARMOR, "8": SUB}, "growth": {"by": "mastery", "items": [0x60F, SUB]}}), read)
    check(m["depends"] == [{"uuid": MOD_U, "name": MOD_N}] and any(
        MOD_N in n and "Night Coat" in n and "Night Star" in n for n in notes), "the mod depends on the items' mod, and a note says so")
    check("depends" not in CB.make(parts(voice=None, record={"start": {"3": 0x22C}}), read)[1], "official items only: no depends")
    p = hodmod.Patch(data)
    check(any("needs the mod " + MOD_N in t for _i, t in hodmod.conflicts([p])), "alone it is refused: needs that mod on")

    def own(u, kind, tested):
        return {"uuid": u, "id": "i" + u[-1], "kind": kind, "tested_index": tested, "blank": True, "text": {"en": ["N", "n"]}}
    items, mod = [own(ARMOR_U, "armor", 260), own(SUB_U, "subweapon", 60)], p.m["mod2"]
    out = {}
    for name, taken in (("stock ids", {}), ("moved", {"armor": {260}, "subweapon": set(range(20, 100))})):
        slots = itemslots.assign({}, [(MOD_U, "night", items)], taken, ext=True)
        got = {u: slots.info(u) for u in (ARMOR_U, SUB_U)}
        n, files = packaged(m, p.files, read, numbers={u: (i["kind"], i["index"], i["id"]) for u, i in got.items()})
        d, a, s = files[n["def"]], got[ARMOR_U]["id"], got[SUB_U]["id"]
        have = (struct.unpack_from(">I", d, 0x3C)[0], struct.unpack_from(">I", d, 0x50)[0], d[0x8C], d[0x8D],
                struct.unpack_from(">II", d, 0x90))
        check(have == (a, s, 2, 2, (0x60F, s)) and mod2check._other_mods(mod, slots) is None,
              "%s: coat %d, star %d in the def (%r)" % (name, a, s, have))
        out[name] = (a, s)
    check(out["moved"] != out["stock ids"] and out["moved"][1] >= itemslots.EXT_BASE,
          "two starts, two sets of numbers, the second star an extension id (%r)" % out)
    why = mod2check._other_mods(mod, itemslots.assign({}, [], {}, ext=True)) or ""
    check("of a mod that is not on" in why, "without the items' mod the character stays off (%s)" % why)


def test_record_soma_full(read):
    """Soma's whole growth list changed, every slot set, every stat set: the recipe takes it (def-clone sets > 64)."""
    stats = {s: 9 for s in CB.STAT_FIELDS if s in CB._T().load("soma")["def"]["fields"]}
    rows = [CB._kind_base("soul") + i for i in range(50)]
    n, out = made(parts(frame="soma", voice=None, name="Rec Full", stats=stats, record={
        "start": {str(n): 0 for n in range(2, 15)}, "fixed": [0], "growth": {"by": "owned", "items": rows[::-1]}}), read)
    d = out[n["def"]]
    check(struct.unpack_from(">50I", d, 0x90) == tuple(rows[::-1]) and d[0x8D] == 50 and
          struct.unpack_from(">13I", d, 0x38) == (0,) * 13 and struct.unpack_from(">HH", d, 0x20) == (9, 9),
          "Soma with 50 new growth items, all slots and stats: built and packaged")


def test_record_build(read):
    test_record_soma_full(read)
    test_mod_items_start(read)
    print("-- record fields in the built def (T-charmods-record-fields)")
    for fr, slot, item in (("jonathan", 3, 0x22C), ("soma", 6, 0x227 + 90)):
        data, m, notes = CB.make(parts(frame=fr, voice=None, name="Rec %s" % fr, record={
            "start": {str(slot): item, "14": 0x915}, "fixed": [0, 1, 14],
            "growth": {"by": "owned", "items": [0x871, 0x872]}}), read)
        n, out = packaged(m, hodmod.Patch(data).files, read)
        d = out[n["def"]]
        got = (struct.unpack_from(">I", d, 0x30 + 4 * slot)[0], struct.unpack_from(">I", d, 0x68)[0],
               struct.unpack_from(">H", d, 0x2C)[0], d[0x8C], d[0x8D], struct.unpack_from(">II", d, 0x90))
        check(got == (item, 0x915, 0x7FFF & ~0x4003, 1, 2, (0x871, 0x872)),
              "%s frame: slot %d, the item slot, the mask, growth by copies owned in the def (%r)" % (fr, slot, got))
        check(any("once per save" in n for n in notes), "%s: the notes say when starting equipment is put on" % fr)


def all_found(sb):
    """Whether a look-up finds each cue from any bucket (the game's hash function is unknown: xact.forget_hash)."""
    for head in set(sb.hash_heads):
        seen, i = set(), head
        while i != 0xFFFF and i not in seen:
            seen.add(i)
            i = sb.hash_next[i]
        if len(seen) != len(sb.cues):
            return False
    return len(sb.hash_heads) >= 16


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
    check(len(ps["remaps"]) == 134 and not ps["dropped"], "Soma's frame: every one of his 134 motions")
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
    check(patch.m["id"] == "charparts-vlad" and m["format_version"] == 2 and patch.m["mod2"].characters[0].id == "vlad" and
          "seat" not in json.dumps(m) and "index" not in json.dumps(m) and not [
              k for k in ("packages", "needs", "behaviour", "item_slots") if k in m], "the .hodmod reads back, with no seat and no index")
    test_equips_build(read)
    check(any("stand-in" in n for n in notes), "the stand-ins are noted")
    from hodlib import shareditems
    c = patch.m["mod2"].characters[0]
    long = mod_of(dict(m, characters=[dict(m["characters"][0], bio="A long biography that has to be cut. " * 4)]), patch.files)
    check(c.name.get("en") == "Vlad" and c.bio.get("en").startswith("Built from parts:"), "its name and biography")
    full, bio, short = shareditems._char_text(long.characters[0], "en")
    check(full == short == "Vlad" and len(bio.split("\n")) > 3 and max(map(len, bio.split("\n"))) <= 32 and
          " ".join(bio.split()) == " ".join(long.characters[0].bio.get("en").split()), "a long biography is cut into lines: %r" % bio)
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
    host = host_entry(data, "vlad")
    check(host["host"] == "jonathan" and host["motions"] == "motions-1" and host["move"]["walk_speed"] == 1.2,
          "the host entry: frame, motions, move")
    test_package(patch, m, read)
    test_record_build(read)
    test_abilities_engine(read)
    print("-- other frames")
    from hodlib.scratch import opdfile
    for fr, body, voice in (("simon", "maria", "julius"), ("soma", "shanoa", "yoko"), ("axearmor", "richter", None),
                            ("fuma", "charlotte", None), ("alucard", "alucard", "alucard")):
        try:
            data, m, _n = CB.make(parts(frame=fr, body={"from": body}, voice={"from": voice} if voice else None,
                                        move={}, name="Mix %s" % fr), read)
            n, out = packaged(m, hodmod.Patch(data).files, read)
            o, o0 = opdfile.read(out[n["body"]]), opdfile.read(read(HP.body_path(body)))
            check(len(o.anims) == len(o0.anims) and len(o.frames) == len(o0.frames) and
                  (voice is None) == (n["bank_en"] + ".xsb" not in out),
                  "frame %s with %s's body%s: packaged" % (fr, body, " and %s's voice" % voice if voice else ""))
        except (CB.BuildError, sharedpack.PackError, sharedchars.SharedCharError, resrecipes.RecipeError) as e:
            check(False, "frame %s: %s" % (fr, e))
    test_native(read)


SEAT_NAME_RE = re.compile(r"(?i)(player_test|chost|p_ch|VXJ?_CH|VX_C)1[2-5](?![0-9A-Fa-f])|/(chost|hostbody)/|"
                          r"^data/menu/[a-z_]+1[1-4]\.dds$")


def test_package(patch, m, read):
    """Its part of the shared package: every file at the character's tag names, no seat name left in a path or a voice
    cue, the def's id the placeholder 32 and its module name H<frame>."""
    print("-- its part of the shared package")
    from hodlib import modpackage
    n, out = packaged(m, patch.files, read)
    seat_named = sorted(k for k in out if SEAT_NAME_RE.search(k))
    check(not seat_named, "no seat name in any file's path (%s)" % seat_named[:8])
    check(len(out.get(n["body"], b"")) > 0, "Alucard's body at %s (its page names inside renamed: seatless_body)" % n["body"])
    pages = [k for k in out if k.startswith(n["body_folder"]) and k != n["body"]]
    check(len(pages) == 62 and all(k.rpartition("/")[2].startswith(n["tag"]) for k in pages),
          "62 pages and palette beside it, each named <TAG><nnn> (%d)" % len(pages))
    d = out.get(n["def"])
    check(d is not None and struct.unpack_from(">I", d, 0x04)[0] == modpackage.SEATLESS_DEF_ID and
          d[0x6C:0x7C].rstrip(b"\0") == b"Hjonathan" and d[0x7C:0x8C].rstrip(b"\0") == n["model"].encode() and
          struct.unpack_from(">HH", d, 0x20) == (320, 120),
          "the def %s: id 32, module Hjonathan, model %s, HP 320 and MP 120" % (n["def"], n["model"]))
    sb = xact.read_soundbank(out[n["bank_en"] + ".xsb"])
    cues = sorted(c.name for c in sb.cues)
    check(sb.name == sb.wavebank_names[0] == n["bank_en"].rpartition("/")[2] and
          any(c.startswith("VX_C%s_" % n["tag"]) for c in cues) and not any(re.match(r"VXJ?_CH?1[2-5][1-6]?_", c) for c in cues) and
          all("VX_C%s%d_ATK1" % (n["tag"], i) in cues for i in range(1, 7)) and all_found(sb),
          "the voice bank %s: its cues VX_C%s_ and none named for a seat" % (sb.name, n["tag"]))
    check(all("VX_C%s%d_%s" % (n["tag"], i, x) in cues for i in range(1, 7) for x in ("ATK1", "DAM1", "WAZA01")) and
          not any(c.startswith("VX_ALC") for c in cues), "the cues a stage plays, for players 1 to 6, none of Alucard's names")
    wb = out[n["bank_ja"] + ".xwb"]
    off = struct.unpack_from(">I", wb, 0x0C)[0]
    check(wb[off + 8:off + 72].rstrip(b"\0") == n["bank_ja"].rpartition("/")[2].encode(),
          "the Japanese wave bank named %s" % n["bank_ja"].rpartition("/")[2])
    from types import SimpleNamespace
    mod = patch.m["mod2"]
    doc = sharedpack.items_doc([mod], {mod.uuid: SimpleNamespace(icons={}, art={})})[1]
    check(not any(k.startswith("data/opd/weapon/") for k in out) and [i["weapon_art"] for i in doc["items"]] == [
        {"like": mod.items[0].copy_of.uuid}] and m["items"][0]["copy_of"] == "game:weapon/vampire-killer" and
        mod.items[0].uuid == identity.host_item(UU[1], 0), "its weapon copies the frame's, art and all, by the UUID saves know")


def test_native(read):
    print("-- native moves (spec v0.31 borrow): Simon's whip on a Soma frame")
    whip = {"native": {"from": "simon", "state": 23}, "trigger": "up-x"}
    for body in ("simon", "soma", "alucard"):
        data, m, notes = CB.make(parts(frame="soma", body={"from": body}, voice=None, move={}, name="Borrow Test",
                                       moves=[whip]), read)
        host = host_entry(data, "borrow-test")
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


def test_anim_strikes(read):
    print("-- custom moves: a picked animation with its own attack boxes (T-charmods-custom-move-anim-hitboxes)")
    st = CB.plan("simon", "simon", read)["strikes"]
    check(all(k in st for k in ("7", "8", "9")) and not any(k in st for k in ("0", "1", "4", "10")),
          "Simon's 7 sly, 8 kick, 9 kick naname strike by their own frames; stand, walk, jump, damage don't (%s)" %
          sorted(st, key=int)[:12])
    poke = {"custom": {"id": "poke", "name": "Poke", "model": {
        "nodes": [{"name": "kick", "length": 0.3, "tracks": {"anim": [{"at": 0, "len": 0.3, "motion": "kick"}],
                                                              "hit": [{"at": 0.1, "len": 0.1}]}}],
        "edges": [{"from": "*", "to": "kick", "on": {"button": "b"}}]}}}
    _d, _m, notes = CB.make(parts(frame="simon", body={"from": "simon"}, voice=None, move={}, name="Kick Test",
                                  moves=[dict(poke, anims={"kick": 9})]), read)
    check(any("Poke: kick plays animation 9" in n and "strikes in the game" in n for n in notes),
          "a custom move on Simon's 9: the build notes say it strikes by itself")
    _d, _m, notes = CB.make(parts(frame="simon", body={"from": "simon"}, voice=None, move={}, name="Kick Test",
                                  moves=[dict(poke, anims={"kick": 0})]), read)
    check(not any("strikes in the game" in n for n in notes), "on animation 0: no such note")


SWING = {"custom": {"id": "swing", "name": "Swing", "model": {
    "nodes": [{"name": "cut", "length": 0.4, "tracks": {"anim": [{"at": 0, "len": 0.4, "motion": "cut"}],
                                                         "hit": [{"at": 0.1, "len": 0.1}]}}],
    "edges": [{"from": "*", "to": "cut", "on": {"button": "b"}}]}}}


def test_art_offline():
    print("-- own animations (T-charmods-move-art): checks without the game")
    from hodlib import test_moveart as TM
    art = [TM.art_entry("slash")]
    c = CB.check(parts(frame="simon", body={"from": "simon", "art": art}, voice=None,
                       moves=[dict(SWING, anims={"cut": "art:slash"})]))
    check(c["body"]["art"][0]["name"] == "slash" and c["body"]["art"][0]["ticks"] == [4, 5, 6] and
          c["moves"][0]["anims"] == {"cut": "art:slash"}, "a parts file with an own animation is kept")
    raises(lambda: CB.check(parts(frame="simon", body={"from": "simon", "art": art}, voice=None,
                                  moves=[dict(SWING, anims={"cut": "art:other"})])), "an own animation not in the list",
           "lacks")
    raises(lambda: CB.check(parts(body={"from": "alucard", "art": [TM.art_entry("x", fw=31)]})),
           "a strip not a multiple of the frame width", "multiple")
    raises(lambda: CB.check(parts(body={"from": "alucard", "art": [dict(TM.art_entry("x"), png="QUJD")]})),
           "a PNG that is not one", "picture")
    raises(lambda: CB.check(parts(body={"from": "alucard", "art": art + art})), "a name twice", "twice")
    check("art_feet" not in c["body"] and CB.check(parts(body={"from": "alucard", "art": art, "art_feet": True}))["body"]["art_feet"] is True
          and "art_feet" not in CB.check(parts(body={"from": "alucard", "art_feet": True}))["body"],
          "the mark for pivots at the feet: kept with own animations, never added to a file without it")
    raises(lambda: CB.check(parts(body={"from": "alucard", "art": art, "art_feet": 1})), "a mark that is no true or false", "art_feet")
    sha = "0" * 64
    fl = {"move_art.json": "files/v/move_art/move_art.json", "slash.png": "files/v/move_art/slash.png"}
    check(resrecipes.parse("host-body-art", {"from": "simon", "host": "simon", "sha256": sha, "files": fl})["files"]
          == fl, "host-body-art params take the own animations' files")
    raises(lambda: resrecipes.parse("host-body-art", {"from": "simon", "host": "simon", "sha256": sha,
                                                      "files": {"slash.png": "files/v/slash.png"}}),
           "files without the spec", "files is")


def test_art_game(read):
    print("-- own animations: a Simon with an imported strip, built and assembled")
    from hodlib import test_moveart as TM
    from hodlib.scratch import opdfile
    art = [TM.art_entry("slash"), TM.art_entry("spin", png=TM.strip(frames=2, seed=4)[0], ticks=6)]
    p = parts(frame="simon", body={"from": "simon", "art": art}, voice=None, move={}, name="Art Test",
              moves=[dict(SWING, anims={"cut": "art:spin"})])
    data, m, notes = CB.make(p, read)
    n0 = len(CB.body_info("simon", read)[1])
    import io
    import zipfile
    zf = zipfile.ZipFile(io.BytesIO(data))
    z = {n: zf.read(n) for n in zf.namelist()}
    mo = json.loads(z["files/behaviour/art-test/motions.json"])
    cut = [v for k, v in mo.items() if k.startswith("mv_") and "swing" in k and k.endswith("cut")]
    check(cut == [{"anim": n0 + 1}], "the move's motion plays own animation 2 at the body's %d + 1 (%s)" % (n0, cut))
    want = {"move_art.json": "files/art-test/move_art/move_art.json", "slash.png": "files/art-test/move_art/slash.png",
            "spin.png": "files/art-test/move_art/spin.png"}
    check(recipe(m, "body")["params"].get("files") == want and all(v in z for v in want.values()),
          "the body's recipe carries the spec and PNGs, and the mod has them")
    check(not any("png" in a for a in m["charparts"]["body"]["art"]), "the manifest's charparts keeps no PNG bytes")
    n, out = packaged(m, {k: v for k, v in z.items() if k != "hodmod.json"}, read)
    o = opdfile.read(out[n["body"]])
    o0 = opdfile.read(read(HP.body_path("simon")))
    check(len(o.anims) == n0 + 2 and o.anims[n0 + 1].name == "spin" and len(o.anims[n0 + 1].keys) == 2 and
          o.col.startswith(n["tag"]), "Simon's body with the two own animations, its palette named by the character's tag")
    plain = opdfile.read(made(dict(p, body={"from": "simon"}, moves=[]), read)[1][n["body"]])
    check([f.pack() for f in o.frames[:len(o0.frames)]] == [f.pack() for f in plain.frames] and len(plain.frames) == len(o0.frames),
          "Simon's own frames are those of the body without own animations")
    here = {k.rpartition("/")[2] for k in out if k.startswith(n["body_folder"])}
    check(o.col in here and all(pg[0] in here for pg in o.pages) and len(o.pages) > len(plain.pages),
          "the palette and every page beside it, the new ones too (%d pages, %d without)" % (len(o.pages), len(plain.pages)))
    raises(lambda: CB.make(dict(p, moves=[dict(SWING, anims={"cut": "art:nope"})]), read), "an unknown own animation",
           "lacks")
    print("   notes: %s" % [n for n in notes if "own animations" in n])


def test_rom_body_offline():
    print("-- a body from the player's own DS ROM: the parts")
    c = CB.check(parts(body={"rom": "soma-dos"}))
    check(c["body"] == {"from": "soma", "pick": {}, "rom": "soma-dos"}, "it goes on the same character's body")
    check("rom" not in CB.check(parts())["body"], "no rom key without one")
    raises(lambda: CB.check(parts(body={"from": "alucard", "rom": "soma-dos"})), "another character's body", "body.rom")
    raises(lambda: CB.check(parts(body={"rom": "richter"})), "a character no ROM gives", "body.rom")
    raises(lambda: CB.check(parts(body={"rom": ["soma-dos"]})), "a rom that is no name", "body.rom")
    raises(lambda: CB.check(parts(body=["soma"])), "a body that is no object", "body:")
    from hodlib import test_moveart as TM
    art = [TM.art_entry("slash")]
    c = CB.check(parts(body={"rom": "soma-dos", "art": art}))["body"]
    check(c["rom"] == "soma-dos" and c["from"] == "soma" and [a["name"] for a in c["art"]] == ["slash"],
          "own animations on it are taken")
    b = {x["id"]: x for x in CB.rom_bodies()}
    check(len(b) == 8 and b["shanoa-ooe"] == {"id": "shanoa-ooe", "name": "Shanoa", "game": "Order of Ecclesia",
                                              "twin": "shanoa"}, "the eight bodies the page offers")
    check("own copy" in CB.handle_post("/api/charbuild/rom", {"path": "nothing.nds"}, {}, None).get("error", ""),
          "no file: refused")


def test_rom_body(read):
    print("-- a body from the player's own DS ROM: built, its files taken from the ROM, packaged")
    import shutil
    import tempfile
    from charhost import test_romchar as TR
    from hodlib import resources
    rom = TR._rom("ACV")
    if not rom:
        print("skip: %s is not in the checkout's root (or HOD_ROM_DIR)" % TR.ROMS["ACV"])
        return
    want = {"2": {"1": "ff0000"}}
    p = parts(body={"rom": "soma-dos"}, costumes=want)
    raises(lambda: CB.make(p, read), "no ROM chosen", "Dawn of Sorrow ROM")
    if TR._rom("ACB"):
        raises(lambda: CB.make(p, read, TR._rom("ACB")), "another game's ROM", "Dawn of Sorrow")
    lm, _lf, ln = CB.build(parts(body={"rom": "soma-dos"}, costumes=want, looks=[
        {"uuid": LOOK_UU[0], "name": "Dusk", "colors": {"1": "202060"}}, {"uuid": LOOK_UU[2], "name": "Retro", "mosaic": 2}]), read, rom)
    check(len(lm["looks"]) == 2 and any("2 looks" in x for x in ln), "looks on a body from the ROM: made from the ROM's body")
    data, m, notes = CB.make(p, read, rom)
    patch = hodmod.Patch(data)
    check([a["kind"] for a in m["art"]] == ["rom-sprite", "host-voice-bank"] and m.get("resources") and
          m["charparts"]["body"]["rom"] == "soma-dos" and
          any("needs that ROM" in n for n in notes), "a ROM recipe in place of the game's body, and it says so")
    plain = CB.build(parts(body={"from": "soma"}), read)[1]
    check(json.loads(zipfile_read(data, "files/behaviour/vlad/motions.json")) ==
          json.loads(plain["files/behaviour/vlad/motions.json"]), "the motions are the game body's")
    check(not any(n.lower().endswith((".opd", ".csr", ".col", ".dat", ".nds")) for n in patch.files) and
          os.path.basename(rom) not in json.dumps(m) and len(data) < 200000, "nothing of the ROM in the mod, nor its path")
    tmp = tempfile.mkdtemp(prefix="hod-romres-")
    try:
        res = resources.Resources(tmp, m["id"], patch.m["resources"])
        res.extract("rom", rom)
        files = dict(patch.files)
        raises(lambda: packaged(m, files, read, resources.Resources(os.path.join(tmp, "no"), m["id"], patch.m["resources"])),
               "without the ROM's files the package is refused", "", (Exception,))
        n, out = packaged(m, files, read, res)
        pages = [k for k in out if k.startswith(n["body_folder"]) and k != n["body"]]
        bad = sorted(k for k in out if SEAT_NAME_RE.search(k))
        check(len(out.get(n["body"], b"")) > 10000 and len(pages) == 57 and not bad and
              all(k.rpartition("/")[2].startswith(n["tag"]) for k in pages),
              "the body at %s, 57 pages and palette by its tag (%s)" % (n["body"], bad[:4]))
        col = {k.rpartition("/")[2]: b for k, b in out.items() if k.startswith(n["body_folder"])}
        rows = HP.costume_rows(col, n["body"].rpartition("/")[2])
        check(rows[2][1] == "ff0000" and len({tuple(r) for r in rows}) == 8, "its eight costumes, one colour its own")
        rom_body_art(read, rom, tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    v = CB.rom_view(rom, "soma-dos", read)
    check(len(v["d"]["anims"]) == 104 and len(v["d"]["frames"]) > 300 and len(v["sheet"]) > 10000, "the page's preview of it")
    a, b = CB.costume_view("soma", read), CB.costume_view("soma", read, (rom, "soma-dos"))
    check(a["px"] == b["px"] and a["rows"][1:] == b["rows"][1:] and a["rows"][0] != b["rows"][0],
          "the Costumes section shows the ROM's first colours, the game's other seven")
    got = []
    ans = CB.handle_post("/api/charbuild/make", {"parts": p, "portrait": None, "rom": rom}, {"exe": EXE},
                         lambda d, name, r: got.append((len(d), name, r)) or {"id": "x"})
    check(ans.get("ok") and got and got[0][1:] == ("charparts-vlad.hodmod", rom), "the page's Build hands the ROM on (%s)" %
          ans.get("error"))
    del got[:]
    CB.handle_post("/api/charbuild/make", {"parts": parts(), "portrait": None, "rom": rom}, {"exe": EXE},
                   lambda d, name, r: got.append(r) or {"id": "x"})
    check(got == [None], "a body of the game takes nothing from a ROM chosen before")
    ans = CB.handle_post("/api/charbuild/rom", {"path": rom}, {}, None)
    check(ans.get("characters") == ["soma-dos", "julius-dos", "yoko-dos", "alucard-dos"], "the bodies that ROM holds")


def ids_and_portrait(read):
    """The mod's id beside the mods the loader has, and portraits the menus' pictures can't be made from."""
    import io
    from PIL import Image

    def picture(w, h, c=(200, 40, 40, 255)):
        b = io.BytesIO()
        Image.new("RGBA", (w, h), c).save(b, "PNG")
        return b.getvalue()

    there = {}

    def built(name, uuids=None, **req):
        p = {"name": name, "frame": "soma"}
        if uuids:
            p["uuids"] = uuids
        got = CB.handle_post("/api/charbuild/make", dict({"parts": p}, **req), {"exe": EXE}, lambda d, n, r: {"id": n}, lambda: dict(there))
        if got.get("ok"):
            there[got["id"]] = (got["parts"]["uuids"][0], got["title"])
        return got
    a, b = built("\u30a2\u30eb"), built("\u0414\u0440\u0430\u043a")
    check(a.get("ok") and b.get("ok") and a["id"] != b["id"], "two names without a letter a-z: two ids (%s, %s)" % (a.get("id"), b.get("id")))
    v, w = built("Vlad"), built("Vlad!")
    check(v.get("id") == "charparts-vlad" and w.get("ok") and w["id"] not in (None, v["id"]), "a name whose id another mod has: an id of its own (%s)" % w.get("id"))
    x, y = built("ABCDEFGHIJKLMNOPQRSTUVWX"), built("ABCDEFGHIJKLMNOPQRSTUVWX")
    check(x.get("ok") and y.get("ok") and x["id"] != y["id"], "the longest name, taken: an id that fits (%s)" % (y.get("id") or y.get("error")))
    uu = v["parts"]["uuids"]
    check(built("Vlad", uu).get("id") == "charparts-vlad" and built("Vlad!", w["parts"]["uuids"]).get("id") == w["id"], "a rebuild keeps its id")
    check(built("Drac", uu) == {"renamed": "Vlad"}, "another name: nothing is built, the page asks")
    r = built("Drac", uu, renamed=True)
    check(r.get("id") == "charparts-vlad" and r["title"].startswith("Drac ") and r["parts"]["uuids"] == uu, "renamed: the old id and uuids")
    box = [0.1, 0.1, 0.5, 0.5]
    for what, png in (("cut off", picture(400, 600)[:-30]), ("one pixel", picture(1, 1)), ("clear", picture(400, 600, (0, 0, 0, 0)))):
        raises(lambda: CB.make({"name": "Vlad", "frame": "soma", "portrait": png, "hud_icon": box}, read), "a portrait that is %s" % what, "portrait")
    check(CB.make({"name": "Vlad", "frame": "soma", "portrait": picture(400, 600), "hud_icon": box}, read)[0], "a good portrait is taken")


def rom_body_art(read, rom, tmp):
    """A body from the ROM with own animations (T-charmods-rom-body-art): the mod holds the recipe and the PNGs, and the
    package the Mod Loader makes on the player's PC holds both."""
    from hodlib import resources, test_moveart as TM
    from hodlib.scratch import opdfile
    art = [TM.art_entry("slash"), TM.art_entry("spin", png=TM.strip(frames=2, seed=4)[0], ticks=6)]
    p = parts(frame="simon", body={"rom": "soma-dos", "art": art}, voice=None, move={}, name="Rom Art",
              moves=[dict(SWING, anims={"cut": "art:spin"})])
    data, m, _notes = CB.make(p, read, rom)
    patch = hodmod.Patch(data)
    mo = json.loads(zipfile_read(data, "files/behaviour/rom-art/motions.json"))
    n0 = len(CB.body_info("soma", read)[1])
    check([v for k, v in mo.items() if k.startswith("mv_") and k.endswith("cut")] == [{"anim": n0 + 1}],
          "own animations on a ROM body: the move plays animation %d + 1" % n0)
    files = dict(patch.files)
    one = recipe(m, "body")["params"]["sprites"][0]
    check(all(f in files for f in one["own"].values()) and
          not any(n.lower().endswith((".opd", ".csr", ".col", ".dat", ".nds")) for n in files) and
          not any("png" in a for a in m["charparts"]["body"]["art"]), "the mod carries the PNGs, nothing of the ROM")
    res = resources.Resources(os.path.join(tmp, "art"), m["id"], patch.m["resources"])
    res.extract("rom", rom)
    n, out = packaged(m, files, read, res)
    o = opdfile.read(out[n["body"]])
    here = {k.rpartition("/")[2] for k in out if k.startswith(n["body_folder"])}
    check(len(o.anims) == n0 + 2 and [a.name for a in o.anims[n0:]] == ["slash", "spin"] and
          o.col in here and all(pg[0] in here for pg in o.pages) and o.col.startswith(n["tag"]) and
          not [k for k in out if SEAT_NAME_RE.search(k)],
          "the ROM's body and both own animations, every page and the palette beside it (%d pages)" %
          len(o.pages))
    p["body"]["art"] = [TM.art_entry("slash", png=TM.strip(seed=9)[0]), art[1]]
    m2 = CB.make(dict(p, uuids=m["charparts"]["uuids"]), read, rom)[1]
    other = recipe(m2, "body")["params"]["sprites"][0]
    check(other["own"] == one["own"] and other["opd"] != one["opd"], "another picture of one name: other file names")


def test_on_floor(read):
    """Every body on every frame stands on the floor (B-tools-character-body-in-floor): the frame's module has its position at
    its own body's feet, or in the body, and the body's art is moved by the difference alone."""
    print("-- every body on every frame stands on the floor")
    from hodlib import charviewer, hostparts as hp, moveart
    from hodlib.scratch import opdfile
    r = CB._under(read)
    files = {c: hp.body_files(c, r) for c in CB.CHARACTERS}
    name = {c: hp.body_path(c).rpartition("/")[2] for c in CB.CHARACTERS}
    feet = {c: moveart.feet(files[c], name[c]) for c in CB.CHARACTERS}
    # (the box the module itself gives the game: PLAYER_DEFAULT_HURTBOX.md 3, its bottom 1 px over the feet)
    module = {c: charviewer.default_box(c)["stand"] for c in CB.CHARACTERS}
    module = {c: b["y"] + b["h"] + 1 for c, b in module.items()}
    check(feet == module, "the art's feet are where each module's own box ends: %s" % {c: (feet[c], module[c]) for c in feet if feet[c] or module[c]})
    bad, moved = [], 0
    for host in CB.CHARACTERS:
        for body in CB.CHARACTERS:
            sha = hashlib.sha256(files[body][name[body]]).hexdigest()
            out = resrecipes.run("host-body-art", resrecipes.parse("host-body-art", {"from": body, "host": host, "sha256": sha}), None, r, {})
            up = feet[body] - feet[host]
            if not up:
                if out != files[body]:
                    bad.append("%s on %s: changed" % (body, host))
                continue
            moved += 1
            a, b = opdfile.read(files[body][name[body]]), opdfile.read(out[name[body]])
            same = {n: x for n, x in out.items() if n != name[body]} == {n: x for n, x in files[body].items() if n != name[body]}
            boxes = all([fb.box(i) for i in range(len(fb.hitboxes))] ==
                        [(x0, y0 - up, x1, y1 - up) for x0, y0, x1, y1 in (fa.box(i) for i in range(len(fa.hitboxes)))] and
                        [(p.x - fb.ox, p.y - fb.oy) for p in fb.parts] == [(p.x - fa.ox, p.y - fa.oy - up) for p in fa.parts]
                        for fa, fb in zip(a.frames, b.frames))
            for f in b.frames:
                f.oy -= up
            if not same or not boxes or moveart.feet(out, name[body]) != feet[host] or \
                    b.write(check=False) != files[body][name[body]]:   # (nothing but the frames' origins)
                bad.append("%s on %s: %d px" % (body, host, up))
    check(not bad and moved, "144 pairs, %d moved, pictures and boxes together, the others byte for byte as they were: %s" % (moved, bad or "all"))
    # what the author's PC checks is what the player's makes, with everything else a body can carry
    from hodlib import test_moveart as TM
    art = moveart.spec_files(moveart.check([TM.art_entry("slash")]))
    for host, body in (("jonathan", "alucard"), ("maria", "soma")):
        up, n0 = hp.rise(host, body, r), len(opdfile.read(files[body][name[body]]).frames)
        got, _n = hp.changed_body(files[body], name[body], "ab" * 32, {"1": {"4": "0000ff"}}, art, None, up)
        o = opdfile.read(got[name[body]])
        hurt = o.frames[o.anims[0].keys[0].frame].hitboxes and o.frames[o.anims[0].keys[0].frame].box(0)
        check(up == feet[body] - feet[host] and moveart.feet(got, name[body]) == feet[host] and
              [f.oy for f in o.frames[n0:]] == [f.oy for f in opdfile.read(hp.changed_body(
                  files[body], name[body], "ab" * 32, None, art)[0][name[body]]).frames[n0:]] and
              all((f.hitboxes and f.box(0)) == hurt for f in o.frames[n0:]),
              "%s on %s with costumes and an own animation: that one stays at its pivot, with the body's hurt box" % (body, host))
    got = CB.handle_post("/api/charbuild/plan", {"frame": "jonathan", "donor": "alucard", "pick": {}}, {"exe": EXE}, None)
    other = CB.handle_post("/api/charbuild/plan", {"frame": "alucard", "donor": "jonathan", "pick": {}}, {"exe": EXE}, None)
    check((got.get("up"), got.get("floor"), other.get("up"), other.get("floor")) == (25, 0, -25, 25), "the page's plan says how much higher the body is drawn")
    lk = [{"uuid": LOOK_UU[0], "name": "Dusk", "colors": {"1": "202060"}}]
    check(len(CB.build(parts(frame="jonathan", body={"from": "alucard"}, looks=lk), read)[0]["looks"]) == 1, "a look on a moved body")


def own_low(files, opd, anim):
    """How far below the position the lowest drawn row of an animation's first frame is."""
    from hodlib import moveart
    from hodlib.scratch import opdfile
    o = opdfile.read(files[opd])
    o.anims = [o.anims[anim]]
    keep, moveart.ORIGIN_AT_FEET = moveart.ORIGIN_AT_FEET, -1
    try:
        return moveart.feet(dict(files, **{opd: o.write(check=False)}), opd)
    finally:
        moveart.ORIGIN_AT_FEET = keep


def test_own_on_floor(read):
    """An own animation with its pivot at the feet stands on the floor on every frame (B-tools-own-animation-height), and a
    parts file without the mark builds as before."""
    print("-- own animations on the floor, on every frame")
    import base64
    from hodlib import hostparts as hp, moveart, test_moveart as TM
    from hodlib.scratch import opdfile
    r, bad, seen = CB._under(read), [], {}
    art = [TM.art_entry("slash")]
    a = moveart.check(art)[0]   # (the first frame's lowest drawn row from its pivot, as the picture has it)
    ink = moveart._png(base64.b64decode(a["png"]), "slash")[:, :a["fw"], 3] >= 128
    low = int(ink.any(axis=1).nonzero()[0][-1]) + 1 - a["pivot"][1]
    for host in CB.CHARACTERS:
        for body in sorted({host, "alucard", "jonathan"}):
            got = {}
            for mark in (None, False, True):
                p = parts(frame=host, body=dict({"from": body, "art": art}, **({} if mark is None else {"art_feet": mark})), voice=None, move={},
                          stats={}, native_off=[], moves=[dict(SWING, anims={"cut": "art:slash"})])
                m, files, _n = CB.build(p, read)
                rec = recipe(m, "body")["params"]
                mine = {n: files[f] for n, f in rec["files"].items()}
                out = resrecipes.run("host-body-art", resrecipes.parse("host-body-art", rec), None, r, mine)
                opd = hp.body_path(body).rpartition("/")[2]
                n0 = len(CB.body_info(body, read)[1])
                got[mark] = (own_low(out, opd, n0), mine, opdfile.read(out[opd]), m["charparts"]["body"].get("art_feet"))
            floor = hp.feet(host, r)
            seen[host] = floor
            hurt = [[f.hitboxes for f in got[k][2].frames[-3:]] for k in (None, True)]
            if got[None][1] != got[False][1] or b"down" in got[None][1]["move_art.json"] or got[None][3] or not got[True][3] or \
                    got[None][0] != low or got[True][0] != floor + low or hurt[0] != hurt[1] or (not floor and got[True][1] != got[None][1]):
                bad.append("%s on %s: %s" % (body, host, {k: v[0] for k, v in got.items()}))
    check(not bad and sorted(x for x in seen.values() if x) == [22, 24, 25, 25], "with the mark at the feet, without it as before, on 12 frames %s: %s" % (
        seen, bad or "all"))


def test_rom_on_floor(read):
    """The bodies drawn from a DS ROM, on the frames of the other kind."""
    from hodlib import hostparts as hp, moveart, romart
    from hodlib.scratch import opdfile
    from charhost import romchar, test_romchar as TR
    from hodlib import test_moveart as TM
    print("-- bodies from a ROM stand on the floor")
    r = CB._under(read)
    for char, c in romchar.CHARACTERS.items():
        path = TR._rom(c["game"])
        if not path:
            print("skip: %s" % TR.ROMS[c["game"]])
            continue
        rom, twin = romchar.open_rom(path, char), c["twin"]
        for host in ("jonathan", "maria", "richter", "alucard"):
            own = {}
            for mark in (False, True):   # (its own animations go down with the mark, by the frame's own feet)
                m, files, _n = CB.build(parts(frame=host, body={"rom": char, "art": [TM.art_entry("slash")], "art_feet": mark}, voice=None, move={}, stats={},
                                              native_off=[], moves=[dict(SWING, anims={"cut": "art:slash"})]), read, path)
                q = romart.parse(recipe(m, "body")["params"])
                got = romart.run(q, rom.files, r, {f: files[f] for f in q["sprites"][0]["own"].values()})
                own[mark] = own_low(got, q["sprites"][0]["opd"], len(CB.body_info(twin, read)[1]))
            check(own[True] - own[False] == hp.feet(host, r), "%s on %s: its own animation %d px lower with the mark" % (char, host, own[True] - own[False]))
            up = hp.rise(host, twin, r)
            params, _f, opd = romchar.builder_body(rom, char, read, "data/opd/player/chost/", "k", up=up)
            plain, _f, popd = romchar.builder_body(rom, char, read, "data/opd/player/chost/", "k")
            out = romart.run(romart.parse(params), rom.files, r)
            base = romart.run(romart.parse(plain), rom.files, r)
            a, b = opdfile.read(base[popd]), opdfile.read(out[opd])
            floor = moveart.feet(hp.body_files(host, r), hp.body_path(host).rpartition("/")[2])
            check(moveart.feet(out, opd) == floor and (up != 0 or params == plain) and all(
                fa.oy + up == fb.oy and fa.ox == fb.ox and fa.hitboxes == fb.hitboxes and
                [(p.x, p.y) for p in fa.parts] == [(p.x, p.y) for p in fb.parts] for fa, fb in zip(a.frames, b.frames)),
                "%s on %s: %d px (%d, floor %d)" % (char, host, up, moveart.feet(out, opd), floor))


def zipfile_read(data, name):
    import zipfile
    import io
    return zipfile.ZipFile(io.BytesIO(data)).read(name)


def main():
    test_offline()
    test_voice_kinds_offline()
    test_voice_parts_offline()
    test_equips_offline()
    test_record_offline()
    test_mod_items_offline()
    test_abilities_offline()
    test_costumes_offline()
    test_looks_offline()
    test_art_offline()
    test_rom_body_offline()
    read = None
    if os.path.exists(EXE):
        try:
            read = CB.game_reader(EXE)
        except CB.BuildError:
            read = None
    if read is None:
        print("-- no game here: the game half skipped")
    else:
        test_voice_banks(read)
        test_voice_build(read)
        test_voice_engine(read)
        test_game(read)
        test_anim_strikes(read)
        test_art_game(read)
        test_costumes_build(read)
        test_costumes_art(read)
        test_on_floor(read)
        test_own_on_floor(read)
        test_rom_on_floor(read)
        test_looks_build(read)
        ids_and_portrait(read)
        test_rom_body(read)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
