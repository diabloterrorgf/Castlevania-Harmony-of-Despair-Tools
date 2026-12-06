"""Tests of the Character Viewer's data side (hodlib/charviewer.py; docs/research/CHARACTER_VIEWER_DESIGN.md).

Offline. The script scanners, the module-table readers (on made-up images), the shared sprite sheet, the state table
file, and, when the game's files are installed, the base characters' data and a custom host character built into a
temporary mod folder (nothing is written to the tools or the game).

  .venv/Scripts/python.exe -I tools/hodlib/test_charviewer.py
"""
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import charviewer as C  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)
        print("FAIL", msg)


LUA = r'''
-- hod.state{id = "commented"}  (a comment: not a state)
local s = "hod.state{id = 'in a string'}"
local function dash_enter(p)
  hod.play_motion(p, "dash")
  hod.sound("voice", "VX_NIN_DASH")
end

local function dash_update(p)
  if hod.frame(p) == 3 then hod.sound("voice", 7) end
  hod.strike{owner = p, box = {-8, -40, 30, 20}, power = 10}
  hod.strike{owner = p, box = make_box(p), power = 5}
end

hod.state{id = "dash", motion = "dash_start", enter = dash_enter, update = dash_update,
          exit = function(p) hod.sound("se", "SE_PL_LAND") end}
hod.state({id = [[slide]], update = function(p)
  hod.strike{owner = p, box = {x = 0, y = -10, w = 24, h = 10}}
  if x then hod.play_motion(p, "slide") end
end})
hod.state{id = name_from_somewhere}
'''


def test_lua():
    got = C.lua_states(LUA)
    ids = [s["id"] for s in got]
    check(ids == ["dash", "slide"], "lua state ids %r" % ids)
    d = got[0]
    check(d["motions"] == ["dash_start", "dash"], "dash motions %r" % d["motions"])
    check({"bank": "voice", "cue": "VX_NIN_DASH", "when": "enter"} in d["sounds"], "enter sound %r" % d["sounds"])
    check({"bank": "voice", "cue": 7, "when": 3} in d["sounds"], "frame-guarded sound %r" % d["sounds"])
    check({"bank": "se", "cue": "SE_PL_LAND", "when": "during"} in d["sounds"], "exit sound (inline function) %r" % d["sounds"])
    check(d["boxes"] == [{"x": -8, "y": -40, "w": 30, "h": 20, "role": "script", "when": "during"}], "dash box %r" % d["boxes"])
    check(d["computed_boxes"] == 1, "computed strike box counted")
    s = got[1]
    check(s["motions"] == ["slide"] and s["boxes"][0]["w"] == 24 and s["boxes"][0]["x"] == 0, "slide %r" % s)
    for cut in ('hod.state{ id="a", x =', 'hod.state{id="a", update=function(p) hod.strike{box={1e999, 0, 1, 1}} end}',
                'hod.state{id="b", enter=function(p) if hod.frame(p) == 1e999 then hod.sound("v", 1e999) end end}',
                'hod.state{id="c", enter=f}; function f(p) hod.strike{box={x=-', 'hod.state'):
        C.lua_states(cut)   # (never raises: a cut or odd script leaves that state unread)
    toks = C.lua_tokens("a = [==[x]]y]==] -- c\nb = 'q\\'r'")
    check(("str", "x]]y", 1) in toks and ("str", "q'r", 2) in toks, "long strings and escapes %r" % toks)


def test_wasm():
    blob = b"\0asm" + b"\0" * 20 + b'{"id":"dash","motion":"dash","cancel":true}' + b"\0" + b'{"id":"Bad Id"}' + \
        b'{"id":"dash","motion":"x"}' + b'{"id":"slam"}'
    got = C.wasm_states(blob)
    check([(s["id"], s["motions"]) for s in got] == [("dash", ["dash"]), ("slam", [])], "wasm states %r" % got)


def ppc_li(rd, v):
    return (14 << 26) | (rd << 21) | (v & 0xFFFF)


def ppc_stw(rs, ra, d):
    return (36 << 26) | (rs << 21) | (ra << 16) | (d & 0xFFFF)


def test_enter_scan():
    words = [ppc_li(9, 42), ppc_stw(9, 31, 0x248),          # li r9,42; stw r9,0x248(r31): motion 42
             ppc_li(4, 7), ppc_stw(4, 3, 0x240),            # another field: not a motion
             0x48000001,                                    # bl: registers forgotten
             ppc_stw(9, 31, 0x248),                         # r9 unknown after the call
             ppc_li(10, 43), (31 << 26) | (10 << 21), ppc_stw(10, 31, 0x248)]   # r10 overwritten before the store
    img = b"\0" * 16 + b"".join(struct.pack(">I", w) for w in words)
    check(C.enter_motions(img, 16, len(words)) == [42], "enter scan %r" % C.enter_motions(img, 16, len(words)))


def test_tables():
    base = 0x83000000
    img = bytearray(0x400)
    t = {"hooks": [{"name": "motions", "rva": "0x100", "count": 4}], "module": {"image_base": hex(base)}}
    for i, (a, fl) in enumerate([(0, 0), (0xFF, 2), (5, 0), (0xFF, 0)]):
        struct.pack_into(">II", img, 0x100 + 8 * i, a, fl)
    check(C.motion_table(t, bytes(img)) == [(0, 0, 0), (1, None, 2), (2, 5, 0), (3, None, 0)], "motion table")
    img[0x300:0x30C] = b"VX_SOM_ATK1\0"
    struct.pack_into(">III", img, 0x200, 0, base + 0x300, base + 0x3F0)   # id 1 named; id 2 points at nothing printable
    img[0x3F0:0x3F2] = b"\x01\0"
    check(C.voice_table(t, bytes(img), {"voice_table": {"rva": "0x200", "count": 3}}) == {1: "VX_SOM_ATK1"}, "voice table")
    img[0x380:0x396] = b"\\data\\sound\\VX_SOMA\0\0\0"
    check(C.voice_bank_name(bytes(img)) == "VX_SOMA", "voice bank name")


def test_states_file():
    d = C.states_table()
    check(d.get("schema") == "hod-charview-states/1", "states file schema")
    check(sorted(d["characters"]) == sorted(b[0] for b in C.BASE), "states file covers the 12 characters")
    allowed = {"id", "name", "motions", "voices", "tag", "note", "name_tag", "scan"}
    for k, ch in d["characters"].items():
        check(set(ch) <= {"voice_table", "states", "name_tag", "note", "default_box", "scan"}, "%s keys %r" % (k, set(ch)))
        check("default_box" in ch and (ch["default_box"] is None or C.default_box(k)), "%s default box" % k)
        ids = [s["id"] for s in ch["states"]]
        check(len(ids) == len(set(ids)) and all(1 <= i <= 53 for i in ids), "%s state ids" % k)
        for s in ch["states"]:
            check(set(s) <= allowed and all(isinstance(m, int) and 0 <= m < 268 for m in s["motions"]),
                  "%s state %s fields" % (k, s.get("id")))
    for name in (b[0] for b in C.BASE):
        check(C.template(name)["module"]["path"], "template %s" % name)
    sb = C.default_box("soma")
    check(sb["stand"] == {"x": -4, "y": -40, "w": 8, "h": 39} and sb["crouch"] == {"x": -4, "y": -16, "w": 8, "h": 15}
          and sb["crouch_states"] == [7, 8, 24], "soma default box %r" % sb)
    check(C.default_box("richter")["crouch"] == {"x": -4, "y": 9, "w": 8, "h": 14} and C.default_box("nobody") is None
          and C.default_box("simon")["crouch_states"] is None, "richter / simon / unknown default box")
    check(C.default_box("alucard")["stand"] == {"x": -4, "y": -19, "w": 8, "h": 43}, "alucard default box")


def test_scan():
    """The module scan's facts (tools/charhost/scan_charview.py, design section 9) in the states file."""
    d = C.states_table()
    check(d.get("scan_note"), "scan note")
    for k, ch in d["characters"].items():
        sc = ch.get("scan") or {}
        check(sc.get("voice_field") == 0x320 and sc.get("se_queue") == 0x32C, "%s voice field / SE queue" % k)
        check(sorted(sc.get("helpers", {}).values()) == ["se", "voice", "voice%30"], "%s helpers %r" % (k, sc.get("helpers")))
        check(isinstance(sc.get("swing_se"), dict) and sc["swing_se"].get("plays") in ("all", "none", "except"),
              "%s swing SE rule" % k)
        n = sum(1 for s in ch["states"] if (s.get("scan") or {}).get("sounds"))
        check(n >= 5, "%s states with scanned sounds: %d" % (k, n))
        for s in ch["states"]:
            for x in (s.get("scan") or {}).get("sounds", []):
                check(x.get("kind") in ("se", "voice") and x.get("in") in ("enter", "update", "swing")
                      and sum(f in x for f in ("id", "ids", "by", "cases", "computed")) == 1, "%s state %s sound %r" % (k, s["id"], x))
                check("computed" not in x, "%s state %s: a sound left computed %r" % (k, s["id"], x))
    st = {s["id"]: s for s in d["characters"]["soma"]["states"]}
    pk = lambda m, r=None: [dict({"motion": m}, **({"recovery": r} if r else {}))]   # noqa: E731
    cm = st[23]["scan"]["weapon_motions"]["class"]
    check(cm["2"] == pk(97, 101) and cm["9"] == pk(145) and cm["17"] == pk(187, 191) and cm["18"] == pk(139)
          and cm["10"] == pk(163, 167), "Soma's ground attack by weapon class (the RE doc's table) %r" % cm)
    check(st[23]["scan"]["weapon_motions"]["index"]["67"] == [[[12], [{"motion": 2, "then": "0x119C0"}]]],
          "Soma's Throwing Sickle (67): the thrown weapon's set-up %r" % st[23]["scan"]["weapon_motions"]["index"].get("67"))
    al = {s["id"]: s for s in d["characters"]["alucard"]["states"]}
    aw = al[23]["scan"]["weapon_motions"]
    check(aw["class"]["4"] == pk(121, 125) and aw["class"]["17"] == pk(163, 167)
          and aw["index"]["75"][0][1] == pk(73, 77) and aw["index"]["115"] == [[[3, 4, 5, 6, 7, 8, 11, 15],
                                                                                 [{"motion": 223, "recovery": 125, "then": "0x1C9E8"}]]],
          "Alucard's ground swing: sword 121/125, else 163/167, index cases %r" % aw)
    check(C.swing_picks(aw, 75, 20) == pk(73, 77) and C.swing_picks(aw, 16, 4) == pk(121, 125)
          and C.swing_picks(aw, 57, 10) == [{"motion": 215, "then": "0x12098"}] and C.swing_picks(aw, 52, 10) == pk(163, 167)
          and C.swing_picks(None, 1, 1) == [], "swing_picks: the index's case, else the class's")
    check([g["motion"] for g in al[25]["scan"]["weapon_motions"]["class"]["4"]] == [123, 124, 130],
          "Alucard's air sword swing: 123, or 124/130 (helper 0x12AC8)")
    sk = st[22]["scan"]["sounds"]
    check({"kind": "voice", "in": "enter", "id": 3} in [{k: x[k] for k in ("kind", "in", "id") if k in x} for x in sk],
          "Soma's jump kick voice 3 (entry 287 answers 3) %r" % sk)
    # the code's sound picks (design 9.2): the Dual Crush voices, constant params of entry 279, far constants
    snd = lambda k, sid: [x for x in d["characters"][k]["states"] if x["id"] == sid][0]["scan"]["sounds"]   # noqa: E731
    for k in ("soma", "alucard", "simon", "axearmor"):
        c34 = [x for x in snd(k, 34) if "cases" in x]
        own = {"soma": 82, "alucard": 83}.get(k)
        ids = [i for i, w in c34[0]["cases"]] if c34 else []
        check(28 in ids and 29 in ids and 82 + (k == "soma") in ids and (own is None or own not in ids),
              "%s Dual Crush start voice: partner names 82+, else 28/29 %r" % (k, ids))
        c36 = [x for x in snd(k, 36) if "cases" in x]
        check(c36 and [i for i, w in c36[0]["cases"]] == [18, 19, 20, 21, 22, 23, 24, 25, 27]
              and "0x29C" in c36[0]["cases_by"], "%s Dual Crush voices by ctrl+0x29C %r" % (k, c36))
    check({"kind": "voice", "in": "enter", "id": 36, "entry": 279, "attack_kind": 10, "param": 4} in snd("jonathan", 37),
          "Jonathan's command special 1: entry 279 (10, 4) = voice 36 %r" % snd("jonathan", 37))
    check({"kind": "se", "in": "update", "id": 1} in snd("julius", 41), "Julius 41: SE 1 (li r4 27 back) %r" % snd("julius", 41))
    check(any(x.get("attack_kind") == 6 and x.get("by") == {"32": [0], "33": [1], "34": [2], "35": [3]}
              for x in snd("shanoa", 23)), "Shanoa's ground attack voice by glyph (entry 279 kind 6) %r" % snd("shanoa", 23))
    check(d["characters"]["soma"]["scan"]["swing_se"] == {"plays": "except", "except": [17, 67, 69, 71, 72, 76]}
          and d["characters"]["maria"]["scan"]["swing_se"] == {"plays": "none"}, "swing SE rules (entry 263)")
    # the page's form
    voices = {1: "VX_A", 2: "VX_B", 3: "VX_C"}
    out = C.code_sounds({"sounds": [{"kind": "voice", "in": "enter", "ids": [1, 2], "pick": "rand%2", "chance": 30},
                                    {"kind": "voice", "in": "update", "by": {"3": [5, 6]}},
                                    {"kind": "se", "in": "enter", "computed": "the module's code"},
                                    {"kind": "voice", "in": "enter", "cases": [[1, "partner Soma"], [3, "else"]],
                                     "cases_by": "the partner"}]}, voices)
    check(out[0]["choices"] == [{"id": 1, "cue": "VX_A"}, {"id": 2, "cue": "VX_B"}] and out[0]["chance"] == 30
          and out[0]["when"] == "enter" and out[0]["bank"] == "@voice", "code_sounds random list %r" % out[0])
    check(out[1]["when"] == "during" and out[1]["choices"] == [{"id": 3, "cue": "VX_C", "params": [5, 6]}],
          "code_sounds by param %r" % out[1])
    check(out[2]["bank"] == "@se" and out[2]["choices"] == [] and out[2]["computed"], "code_sounds computed %r" % out[2])
    check(out[3]["choices"] == [{"id": 1, "cue": "VX_A", "note": "partner Soma"}, {"id": 3, "cue": "VX_C", "note": "else"}]
          and out[3]["by"] == "the partner", "code_sounds cases %r" % out[3])


def test_weapons():
    check(C.weapon_art_path(2, 14, 3) == "data/opd/weapon/ar/P_ARSH03.OPD"
          and C.weapon_art_path(2, 8, 0x1A) == "data/opd/weapon/ar/P_ARSW1A.OPD"
          and C.weapon_art_path(6, 19, 11) == "data/opd/weapon/wp/p_rap0b.opd"
          and C.weapon_art_path(1, 9, 103) == "data/opd/weapon/wp/p_wp67.opd", "weapon art paths (exe 8246CA28)")
    check(C.weapons("nobody") == [], "no weapons for an unknown key")
    check(C._sprite_ids(0xFFADADAD) == [0xAD] and C._sprite_ids(0xFFA07679) == [0x79, 0x76, 0xA0],
          "sprite ids: low byte first, each once")
    ws = C.weapons("soma")
    if not ws:
        print("skip: weapons (the game's files are not set up)")
        return
    check(len(ws) > 40 and all(w["art"] for w in ws if w["class"] not in (0,)), "Soma's weapons %d" % len(ws))
    by = {w["index"]: w for w in ws}
    check(by[0]["class"] == 9 and by[0]["se"]["cue"] == "SE_PL_ATK_AXE" and by[0]["se"]["plays"], "Death Scythe %r" % by[0])
    check(by.get(17) is None or not by[17]["se"]["plays"], "weapon 17's swing SE is muted for Soma")
    check(all(not w["se"]["plays"] for w in C.weapons("maria")), "Maria's code plays no weapon swing SE")
    check(all(a["path"].startswith("data/opd/weapon/ar/") for w in C.weapons("alucard") for a in w["art"]), "Alucard's ar/ art")
    w = next(w for w in ws if any(a["ok"] for a in w["art"]))
    data, png = C.weapon_data("soma", w["index"], 0)
    json.dumps(data)
    check(png[:8] == b"\x89PNG\r\n\x1a\n" and data["frames"] and data["anims"][0]["keys"], "weapon sheet and swing")
    check(all(b["role"] == ("weapon" if j == 0 else "other") for f in data["frames"] for j, b in enumerate(f["boxes"])),
          "weapon box roles")
    try:
        C.weapon_data("soma", 99999, 0)
        check(False, "an unknown weapon is an error")
    except C.ViewError:
        pass
    d, _ = C.base_data("soma")
    st = {s["id"]: s for s in d["states"]}
    check(any(c["cue"] == "SE_PL_JUMP_KICK" for x in st[22]["code_sounds"] for c in x["choices"]),
          "Soma's jump kick SE resolved %r" % st[22]["code_sounds"])
    check(st[23].get("weapon_motions", {}).get("class", {}).get("9") == [{"motion": 145}], "Soma's weapon motions in the page data")
    check(by[0]["swing"]["23"] == [{"motion": 145}], "Death Scythe's ground swing %r" % by[0].get("swing"))
    aw = {w["index"]: w for w in C.weapons("alucard")}
    if 75 in aw and aw[75]["class"] == 20:
        check(aw[75]["swing"]["23"] == [{"motion": 73, "recovery": 77}], "Alucard's Tonfa (75) %r" % aw[75]["swing"])


def test_sheet(sp):
    from hodlib import sprites
    anims = [(i, a) for i, a in enumerate(sp.opd.anims)][:6]
    img, frames, out, order = sprites.sheet(sp, anims)
    check(img.ndim == 3 and img.shape[2] == 4 and img.shape[1] <= 1024, "sheet shape")
    check(len(frames) == len(order) == len(set(order)), "sheet frames unique")
    for k, a in out.items():
        opd_anim = sp.opd.anims[int(k)]
        check([order[f] for f, _ in a["keys"]] == [f for f, _ in opd_anim.keys if f < len(sp.opd.frames)], "anim %s frames" % k)
        check(a["len"] == sum(max(1, d) for _, d in opd_anim.keys), "anim %s ticks" % k)
    img2, frames2, _, order2 = sprites.sheet(sp, anims, limit=3)
    check(len(order2) == 3 and order2 == order[:3], "sheet frame limit")


def test_base():
    try:
        data, png = C.base_data("soma")
    except C.ViewError as e:
        print("skip: base characters (%s)" % e)
        return None
    check(png[:8] == b"\x89PNG\r\n\x1a\n", "sheet is a PNG")
    json.dumps(data)
    check(data["schema"] == C.SCHEMA and data["fps"] == C.FPS, "schema and frame rates")
    st = {s["id"]: s for s in data["states"]}
    check(st[1]["name"] == "stand" and st[1]["motions"] == [2], "Soma's stand plays motion 2")
    m2 = data["motions"][2]
    check(m2["id"] == 2 and m2["anim"] == 0, "motion 2 is animation 0 (aiscenarios' idle) %r" % m2)
    check(data["motions"][1]["anim"] is None, "motion 1 has no art")
    check(st[6]["motions"] == [42] and data["motions"][42]["anim"] is not None, "backdash")
    roles = {b["role"] for f in data["frames"] for b in f["boxes"]}
    check("hurt" in roles, "hurt boxes found %r" % roles)
    for f in data["frames"]:
        for i, b in enumerate(f["boxes"]):
            check(b["role"] == ("hurt", "attack", "other")[min(i, 2)], "box role by index")
    check(data["voice_bank"]["name"] == "VX_SOMA" and data["voices"].get("1") == "VX_SOM_ATK1", "Soma's voices")
    check(any(n.startswith("SE_PL_") for n in data["se"]), "player sound effects listed")
    ak = [a for a in data["anims"] if a["keys"]]
    check(all(all(0 <= k[0] < len(data["frames"]) and k[1] >= 1 for k in a["keys"]) for a in ak), "anim keys index frames")
    for key in ("alucard", "julius", "simon"):
        try:
            d, _ = C.base_data(key)
            check(d["frames"] and d["states"], "%s data" % key)
        except C.ViewError as e:
            print("skip:", key, e)
    try:
        wav = C.sound_wav("soma", "@se", "SE_PL_JUMP1")
        check(wav[:4] == b"RIFF", "SE as WAV")
    except C.ViewError as e:
        print("skip: sound (%s)" % e)
    for bad in ("../x", "a/b", ""):
        try:
            C.sound_wav("soma", "@se", bad)
            check(False, "bad cue %r accepted" % bad)
        except C.ViewError:
            pass
    from hodlib.sprites import Sprite
    _, name, pack, folder, opd = C.BASE_KEYS["soma"]
    d = C._root(pack)
    for part in ("data", "opd", "player", folder):
        d = C._find(d, part)
    return Sprite(C._find(d, opd))


def test_custom():
    """A host character (on Simon) from a mod in a temporary 'added in the Mod Loader' folder."""
    from hodlib import modview
    try:
        t, image, why = C.module_image("simon")
    except Exception as e:   # noqa: BLE001
        image, why = None, str(e)
    if image is None:
        print("skip: custom character (%s)" % why)
        return
    free = C._hook(t, "motions")["free"]
    tmp = tempfile.mkdtemp(prefix="cvtest_")
    old = (modview.MODS_DIR, modview.USER_DIR)
    try:
        lua = LUA.encode()
        motions = {"dash_start": {"anim": 3, "speed": 1.5, "loop": False}, "dash": {"anim": 4},
                   "hurt_look": {"action": 2, "anim": 5}, "bad_remap": {"action": 9999, "anim": 1},
                   "slide": {"action": 3, "anim": 6}}
        m = {"uuid": "0" * 32, "id": "ninja-test", "title": "Ninja test",
             "characters": [{"uuid": "1" * 32, "name": "Ninja", "seat": 13}],
             "packages": [{"id": "ninja", "make": [{"path": "data/sound/vx_nin.xsb", "from": "files/sound/vx_nin.xsb"}]}],
             "behaviour": {"api": 1, "scripts": [{"id": "ninja", "lua": "files/behaviour/ninja.lua"}],
                           "data": {"motions": "files/behaviour/motions.json"},
                           "assets": {"sounds": [{"id": "voice", "bank": "data/sound/vx_nin.xsb"}]},
                           "characters": {"ninja": {"character": "1" * 32, "host": "simon", "scripts": ["ninja"],
                                                    "motions": "motions", "states": ["dash", "slide", "ghost"]}}}}
        # its weapon (design 9.1): a package row from Simon's template with the mod's own sprite (carried), a utility
        # row, the mod's names; an overlay opening Simon's DLC row for the seat with his sprites copied
        wp = C._game_path(15, "data/opd/weapon/wp/p_wpaa.opd")
        m["packages"].append({"id": "ninja2", "make": {
            "data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
                "from": {"host": "simon"}, "seat": 13, "first": 147, "utility": 1, "sprites": 0xFFFFFFF0}},
            "data/text/textres17_en.txrc": {"kind": "text-bank", "params": {"lang": "en", "groups": 17, "strings": [
                [0, {"text": "Ninja Blade"}], [1, {"text": "A blade."}], [0, {"text": "Smoke"}]]}}}})
        m["overlays"] = [{"id": "equip-bits-weaponset-dlc15", "target": "dlc:15/data/item/weaponset_dlc15.dat",
                          "build": {"kind": "table-bits", "params": {
                              "magic": "WEPN", "version": 3, "size": 150, "offset": 56, "type": "u32", "test": 0x200,
                              "set": {"character": "1" * 32, "as": "bit"},
                              "copy": {"from": 120, "base": 84, "index": {"character": "1" * 32, "as": "index"}}}}}]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("hodmod.json", json.dumps(m))
            z.writestr("files/behaviour/ninja.lua", lua)
            z.writestr("files/behaviour/motions.json", json.dumps(motions))
            body = C._game_path(15, "data/opd/player/simon/p_simon.opd")
            if body:   # (a package's own body art, dict-form make: files/packages/<id>/data/opd/player/...)
                z.write(body, "files/packages/ninja2/data/opd/player/ch/p_body.opd")
            if wp:   # (the carried sprite: Simon's whip under the name the seat asks for, its page and palette beside)
                d = os.path.dirname(wp)
                z.write(wp, "files/packages/ninja2/data/opd/weapon/wp/p_wpf0.opd")
                for n in ("f_wpaa.csr", "c_wpaa.col"):
                    z.write(os.path.join(d, n), "files/packages/ninja2/data/opd/weapon/wp/" + n)
        os.makedirs(os.path.join(tmp, "u"))
        os.makedirs(os.path.join(tmp, "b"))
        with open(os.path.join(tmp, "u", "ninja.hodmod"), "wb") as f:
            f.write(buf.getvalue())
        modview.MODS_DIR, modview.USER_DIR = os.path.join(tmp, "b"), os.path.join(tmp, "u")
        rows = [c for c in C.characters() if c["kind"] == "custom"]
        check(len(rows) == 1 and rows[0]["name"] == "Ninja" and rows[0]["host"] == "simon", "custom listed %r" % rows)
        data, png = C.data_for(rows[0]["key"])
        json.dumps(data)
        check(png[:4] == b"\x89PNG", "custom sheet")
        if body:
            check(data["character"]["art"].startswith("files/packages/ninja2/data/opd/player/ch/p_body.opd"),
                  "the package's carried body art %r" % data["character"]["art"])
        else:
            check("host's own art" in data["character"]["art"], "no carried art: the host's %r" % data["character"]["art"])
        tg = C._mod_targets(m, ["files/packages/ninja2/data/opd/player/ch/p_body.opd", "files/packages/ninja2/",
                                "files/other.txt"])
        check(tg == {"data/sound/vx_nin.xsb": "files/sound/vx_nin.xsb",
                     "data/opd/player/ch/p_body.opd": "files/packages/ninja2/data/opd/player/ch/p_body.opd"},
              "mod targets: a package's own files and the list-form make %r" % tg)
        mot = {x["id"]: x for x in data["motions"]}
        check(mot[free[0]]["name"] == "dash_start" and mot[free[0]]["anim"] == 3 and mot[free[0]]["source"] == "named",
              "named motion on the first free id")
        check(mot[free[1]]["name"] == "dash" and mot[free[1]]["anim"] == 4, "second named motion")
        check(mot[2]["anim"] == 5 and mot[2]["source"] == "remap" and mot[2]["speed"] == 1, "remap over the host's motion 2")
        check(not any(x.get("name") == "bad_remap" for x in data["motions"]) and any("bad_remap" in n for n in data["notes"]),
              "an out-of-range remap takes no free id")
        sc = [s for s in data["states"] if s["kind"] == "script"]
        check([s["id"] for s in sc] == ["dash", "slide", "ghost"], "script states in the entry's order")
        slots = C.template("simon")["states"]["slots"]
        check([s["slot"] for s in sc] == slots[:3], "script states take the slots in order")
        check(sc[0]["motions"] == [free[0], free[1]], "dash's motions resolved to ids %r" % sc[0]["motions"])
        check(sc[1]["motions"] == [3] and not sc[1]["note"], "a state naming a remap plays that motion %r" % sc[1])
        check(sc[2]["note"].startswith("not found"), "a declared state the script lacks")
        check(sc[0]["boxes"] and sc[0]["sounds"], "script boxes and sounds")
        check(any(s["kind"] == "native" and s.get("host") for s in data["states"]), "host states listed")
        check(data["mod_banks"] == ["voice"], "mod sound banks")
        if wp:
            ws = {w["index"]: w for w in C.weapons(rows[0]["key"])}
            sim = {w["index"]: w for w in C.weapons("simon")}
            w = ws.get(147)
            check(w and w["name"] == "Ninja Blade" and w["class"] == sim[143]["class"] and w["package"] == 17
                  and w["art"] == [{"sprite": 0xF0, "path": "data/opd/weapon/wp/p_wpf0.opd", "ok": True,
                                    "src": {"mod": "files/packages/ninja2/data/opd/weapon/wp/p_wpf0.opd"},
                                    "from": "the mod's own file"}]
                  and w["swing"] == sim[143]["swing"] and "code_index" not in w, "the package's weapon row %r" % w)
            check(ws.get(148, {}).get("name") == "Smoke" and ws[148]["class"] is None and not ws[148]["art"],
                  "the utility row %r" % ws.get(148))
            o = ws.get(143)
            check(o and [a["sprite"] for a in o["art"]] == [a["sprite"] for a in sim[143]["art"]]
                  and all(a["ok"] for a in o["art"]) and "overlay" in o["note"], "the overlay's opened row %r" % o)
            wd, wpng = C.weapon_data(rows[0]["key"], 147, 0)
            check(wpng[:4] == b"\x89PNG" and wd["frames"] and wd["anims"], "the carried weapon sprite's sheet")
            # host-weapon-art (no carried file): the template's art under the published name; own_weapon patches
            sh = C.template("shanoa")
            mod = {"src": "u:none", "local": "x", "host": "shanoa", "entry": {"character": "2" * 32},
                   "manifest": {"characters": [{"uuid": "2" * 32, "seat": 13}], "packages": [{"id": "p", "make": {
                       "data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {
                           "from": {"host": "shanoa"}, "seat": 13, "first": 151}},
                       "data/opd/weapon/wp/": {"kind": "host-weapon-art", "params": {"host": "shanoa"}}}}]}}
            sw = {w["index"]: w for w in C.custom_weapons(mod)}
            s15 = {w["index"]: w for w in C.weapons("shanoa")}.get(15)
            x = sw.get(151)
            if s15 and x:
                check(x["code_index"] == C._num_of(sh["equipment"]["weapon"]["index"]) == 15
                      and x["swing"] == s15["swing"] and x["swing_left"] == s15["swing_left"]
                      and x["art"][0]["path"] == "data/opd/weapon/wp/p_wp0b.opd" and x["art"][0]["ok"]
                      and x["art"][0]["src"] == {"game": [None, "data/opd/weapon/wp/p_rap0b.opd"]},
                      "Shanoa's seat weapon: her Confodere's swing, p_rap0b published as p_wp0b %r" % x)
                # the base weaponset overlay with skip [15] (design §12l): the seat's opened rows lack base 15
                ov = {"target": "data/player/weaponset.dat", "build": {"kind": "table-bits", "params": {
                    "magic": "WEPN", "version": 3, "size": 150, "offset": 0x38, "type": "u32", "test": 0x20,
                    "set": {"character": "2" * 32, "as": "bit"}, "skip": [15],
                    "copy": {"from": 0x68, "base": 0x54, "index": {"character": "2" * 32, "as": "index"}}}}}
                mod2 = dict(mod, manifest=dict(mod["manifest"], overlays=[ov]))
                opened = sorted(w["index"] for w in C.custom_weapons(mod2) if "overlay" in (w.get("note") or ""))
                ov["build"]["params"].pop("skip")
                before = sorted(w["index"] for w in C.custom_weapons(mod2) if "overlay" in (w.get("note") or ""))
                check(opened == [121, 133, 134] and before == [15, 121, 133, 134],
                      "Shanoa's base weaponset overlay: skip [15] leaves her base Confodere closed %r / %r" % (
                          opened, before))
            else:
                print("skip: a Shanoa host's weapon (her files are not installed)")
        else:
            print("skip: a custom character's weapons (DLC 15's whip art is not installed)")
        try:
            C.sound_wav(rows[0]["key"], "voice", "VX_NIN_DASH")
            check(False, "a bank the mod doesn't carry plays")
        except C.ViewError as e:
            check("no such file" in str(e), "missing bank error %s" % e)
        host_cue = next(iter(data["voices"].values()), None)   # (a host state's voice: the host's own bank)
        if host_cue:
            try:
                check(C.sound_wav(rows[0]["key"], "@voice", host_cue)[:4] == b"RIFF", "host voice on a custom character")
            except C.ViewError as e:
                check("ffmpeg" in str(e), "host voice on a custom character: %s" % e)
    finally:
        modview.MODS_DIR, modview.USER_DIR = old
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_lua()
    test_wasm()
    test_enter_scan()
    test_tables()
    test_states_file()
    test_scan()
    sp = test_base()
    if sp is not None:
        test_weapons()
    if sp is not None:
        test_sheet(sp)
        test_custom()
    print("FAILS: %d" % len(FAILS) if FAILS else "all charviewer tests passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
