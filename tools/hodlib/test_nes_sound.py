"""Tests: rom-sound's nes-sound (hodlib/nes_sound.py, nes_cpu.py) and the Castlevania Double Pack's m4a songs
(ROM_ART_RECIPES.md 13.6, and section 14's rom-sound).

    python tools/hodlib/test_nes_sound.py

Synthetic checks always run; the real dumps (the three USA NES games, the Double Packs and the single GBA releases
they are compared with) are read from the repository's root, or from HOD_DUMPS, and skipped when absent. Nothing of
them is written anywhere."""
import hashlib
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
DUMPS = os.environ.get("HOD_DUMPS", REPO)
sys.path.insert(0, TOOLS)
from hodlib import dumps, hodmod, nes_cpu, nes_gfx, nes_sound, resources, resrecipes, romsound  # noqa: E402

FAILS = []
NES = {"NES-CV1-USA": "Castlevania (USA) (Rev A)/Castlevania (USA) (Rev A).nes",
       "NES-CV2-USA": "Castlevania II - Simon's Quest (USA)/Castlevania II - Simon's Quest (USA).nes",
       "NES-CV3-USA": "Castlevania III - Dracula's Curse (USA)/Castlevania III - Dracula's Curse (USA).nes"}
GBA = {"ACHE": "Castlevania - Harmony of Dissonance (USA).zip", "A2CE": "Castlevania - Aria of Sorrow (USA).zip",
       "A2CP": "Castlevania - Aria of Sorrow (Europe) (En,Fr,De).zip", "BXKE": "Castlevania Double Pack (USA).zip",
       "BXKP": "Castlevania Double Pack (Europe) (En,Fr,De).zip"}
# (sound 3 of each game, 1.5 s, 44.1 kHz mono as nes_sound.render gives it: sha256 of the samples, pinned)
GOLDEN = {"NES-CV1-USA": "338ebd789a8efe06", "NES-CV2-USA": "023cd701b8827a77", "NES-CV3-USA": "152c5e1b43ed1591"}
# (sounds that are silent in their first second: CV1's $31 and $3A, song parts that start later (they play by 8 s:
# tools/nes_sound_info.py --list); CV3's $06)
QUIET = {"NES-CV1-USA": [0x31, 0x3A], "NES-CV2-USA": [], "NES-CV3-USA": [0x06]}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(f, words, what, exc=(romsound.RomSoundError, nes_sound.NesSoundError, nes_cpu.NesCpuError)):
    try:
        f()
    except exc as e:
        check(all(w in str(e) for w in words), "refused: %s (%s)" % (what, e))
        return
    check(False, "refused: %s (it ran)" % what)


# ------------------------------------------------------------------------------------------------ synthetic
class Ram:
    def __init__(self, prog, at=0x8000):
        self.m = bytearray(0x10000)
        self.m[at:at + len(prog)] = prog
        self.writes = []

    def read(self, a):
        return self.m[a]

    def write(self, a, v):
        self.m[a] = v
        self.writes.append((a, v))


def cpu_tests():
    # LDA #$7F; CLC; ADC #$01 (-> $80, V set, N set); STA $10; LDX #$03; loop: DEX; BNE loop; JSR sub; RTS
    # sub: LDA $10; ASL A (C set, A=0); STA $11; RTS
    prog = bytes([0xA9, 0x7F, 0x18, 0x69, 0x01, 0x85, 0x10, 0xA2, 0x03, 0xCA, 0xD0, 0xFD, 0x20, 0x11, 0x80, 0x60,
                  0xEA, 0xA5, 0x10, 0x0A, 0x85, 0x11, 0x60])
    r = Ram(prog)
    c = nes_cpu.Cpu(r)
    c.call(0x8000)
    check(r.m[0x10] == 0x80 and r.m[0x11] == 0x00 and c.p & nes_cpu.C and c.x == 0,
          "6502: ADC overflow, a loop, JSR/RTS, ASL's carry")
    check(c.s == 0xFD, "6502: the stack is back where the call began")
    # SBC with borrow; CMP; indirect indexed; JMP ($xxFF) bug
    prog = bytes([0x38, 0xA9, 0x05, 0xE9, 0x07, 0x85, 0x20,             # 5 - 7 = $FE, C clear
                  0xA9, 0x00, 0x85, 0x30, 0xA9, 0x02, 0x85, 0x31,       # ($30) = $0200
                  0xA0, 0x04, 0xA9, 0x55, 0x91, 0x30,                   # STA ($30),Y -> $0204
                  0x6C, 0xFF, 0x02])                                    # JMP ($02FF): high byte from $0200
    r = Ram(prog)
    r.m[0x02FF], r.m[0x0200] = 0x40, 0x90          # -> $9040
    r.m[0x9040:0x9045] = bytes([0xA9, 0x77, 0x85, 0x21, 0x60])   # LDA #$77; STA $21; RTS
    c = nes_cpu.Cpu(r)
    c.call(0x8000)
    check(r.m[0x20] == 0xFE and not c.p & nes_cpu.C and r.m[0x204] == 0x55, "6502: SBC borrow, STA (zp),Y")
    check(r.m[0x21] == 0x77, "6502: JMP ($02FF) reads its high byte from $0200 (the 6502's page bug)")
    r = Ram(bytes([0x02]))
    refused(lambda: nes_cpu.Cpu(r).call(0x8000), ["not an official"], "an unofficial opcode")
    r = Ram(bytes([0x4C, 0x00, 0x80]))
    refused(lambda: nes_cpu.Cpu(r).call(0x8000, max_cycles=1000), ["more than 1000 cycles"], "a routine that never "
            "returns")
    check(len(nes_cpu.OPS) == 151, "6502: the 151 official opcodes")
    game = {"mapper": 2, "bank": 0}
    bus = nes_sound.Bus(bytes(0x8000), game, differs=((0x10, 0x20),))
    check(bus.read(0x800F) == 0 and bus.read(0x8020) == 0, "bus: reads outside a differs range")
    refused(lambda: bus.read(0x8010), ["Anniversary"], "bus: a read inside a differs range")


def apu_tests():
    class Bus:
        def read(self, a):
            return 0x55
    apu = nes_sound.Apu(Bus())
    apu.write(0x4015, 0x0F)
    apu.write(0x4000, 0xBF)          # (duty 2 (50 %), length halted, constant volume 15)
    apu.write(0x4002, 0xFD)          # (timer 253: 1789773 / (16 * 254) = 440.4 Hz)
    apu.write(0x4003, 0x08)
    step = nes_sound.CPU_HZ / float(nes_sound.OUT_RATE)
    s = [apu.sample(step) for _ in range(44100)]
    mean = sum(s) / len(s)
    crossings = sum(1 for a, b in zip(s, s[1:]) if a < mean <= b)
    check(abs(crossings - 440) <= 2, "APU: a pulse at timer 253 is 440 Hz (%d cycles in a second)" % crossings)
    apu.write(0x4015, 0x00)
    check(apu.sample(step) == 0.0, "APU: $4015 off silences it (its length counter cleared)")
    apu = nes_sound.Apu(Bus())
    apu.write(0x4015, 0x01)
    apu.write(0x4000, 0x9F)          # (constant volume 15, length counts down: not halted)
    apu.write(0x4002, 0xFD)
    apu.write(0x4003, 0x18)          # (length index 3: 2 half frames)
    s = [apu.sample(step) for _ in range(44100)]
    n = max(i for i, v in enumerate(s) if v > 0) + 1
    check(720 < n < 750, "APU: a 2-count length ends after 2 half frames, one frame (%d samples)" % n)


def parse_tests():
    base = {"rate": 22050, "banks": [{"name": "VX_T", "to": "package:data/sound/", "category": 7, "volume": 110,
                                      "cues": [{"name": "VX_T_A", "sound": "a"}]}]}

    def p(code, s, **kw):
        return romsound.parse(dict(base, rom=code, sounds={"a": s}, **kw))
    for code, last in (("NES-CV1-USA", 0x54), ("NES-CV2-USA", 0x5B), ("NES-CV3-USA", 0x6C)):
        q = p(code, {"format": "nes-sound", "sound": last, "seconds": 2})
        spec = romsound.rom_spec(q)
        check(spec["kind"] == "nes-rom" and spec["game_code"] == code and spec["inputs"] == (
            romsound.range_key(0, dumps.NES_GAMES and next(g["size"] for g in dumps.NES_GAMES.values()
                                                            if g["code"] == code)),) and
              spec["capability"] == "cv%s-convert" % code[6], "%s: rom_spec (the body whole, %s)" % (
                  code, spec["capability"]))
        refused(lambda: p(code, {"format": "nes-sound", "sound": last + 1}), ["1 to %d" % last], "%s: sound %d" % (
            code, last + 1))
        refused(lambda: p(code, {"format": "nes-sound", "sound": 0}), ["1 to"], "%s: sound 0 (stop)" % code)
        refused(lambda: p(code, {"format": "m4a-song", "song": 1}), ["nes-sound"], "%s: an m4a song" % code)
        refused(lambda: romsound.parse(dict(base, rom=code, rate=32000, sounds={"a": {"format": "nes-sound",
                                                                                       "sound": 1}})),
                ["44100"], "%s: rate 32000" % code)
    for code, games in (("BXKE-ACH", ("BXKE",)), ("BXKP-A2C", ("BXKP",))):
        q = p(code, {"format": "m4a-song", "song": 1})
        spec = romsound.rom_spec(q)
        check(spec["kind"] == "gba-rom" and spec["inputs"] == (romsound.range_key(0, 16 << 20),) and
              spec.get("game_codes") == games, "%s: rom_spec (the 16 MB cart, game code %s)" % (code, games[0]))
    for cap in ("cv1-convert", "cv2-convert", "cv3-convert", "hodis-convert", "aos-convert"):
        check(cap in hodmod.CAPABILITIES, "capability %s" % cap)
    check({"nes_sound.py", "nes_cpu.py", "gba_m4a.py"} <= set(resrecipes.CODE_FILES),
          "nes_sound.py, nes_cpu.py (and gba_m4a.py) are in the converters' cache key")


# ------------------------------------------------------------------------------------------------ real dumps
class Body:
    def __init__(self, b):
        self.b = b

    def read_file(self, key):
        off, size = key[1:].split(":")
        return self.b[int(off, 16):int(off, 16) + int(size)]


def gba(code):
    path = os.path.join(DUMPS, GBA[code])
    if not os.path.isfile(path):
        return None
    with zipfile.ZipFile(path) as z:
        return z.read(next(n for n in z.namelist() if n.lower().endswith(".gba")))


def recipe(code, sounds, rate=22050):
    return {"rom": code, "rate": rate, "sounds": sounds,
            "banks": [{"name": "VX_T", "to": "package:data/sound/", "category": 7, "volume": 110, "peak": 29000,
                       "cues": [{"name": "VX_T_%d" % i, "sound": k} for i, k in enumerate(sounds)]}]}


def nes_dumps():
    for code, rel in NES.items():
        path = os.path.join(DUMPS, rel)
        if not os.path.isfile(path):
            print("skip: %s is not here (%s)" % (code, rel))
            continue
        d = dumps.open_dump(path, "nes-rom")
        try:
            check(d.game_code == code, "%s: told by its body's SHA-1" % code)
            body = d.read_range(0, d.body_size) if hasattr(d, "body_size") else None
            body_sha = dumps.dump_sha256(d, path)
            last = nes_sound.GAMES[code]["last"]
            silent = []
            for n in range(1, last + 1):
                pcm = nes_sound.render(body, code, n, 1.0)
                if max(pcm) - min(pcm) < 300:
                    silent.append(n)
            check(silent == QUIET[code], "%s: every sound 1-$%02X plays but %s (silent: %s)" % (
                code, last, QUIET[code], silent))
            pcm = nes_sound.render(body, code, 3, 1.5)
            h = hashlib.sha256(pcm.tobytes()).hexdigest()[:16]
            check(GOLDEN.get(code, h) == h, "%s: sound 3's samples (sha256 %s)" % (code, h))
            q = romsound.parse(recipe(code, {"a": {"format": "nes-sound", "sound": 3, "seconds": 1.5},
                                             "m": {"format": "nes-sound", "sound": last, "seconds": 3}}))
            m = {"format": "hodmod", "format_version": 1, "id": "test-nes-sound", "version": 1, "title": "Test",
                 "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e51", "summary": "Test.", "author": "test",
                 "online": "safe", "needs": ["resources", "packages", romsound.ROMS[code]["capability"]],
                 "resources": {"sources": [{"id": "rom", "kind": "nes-rom", "label": code,
                                            "accept": [{"id": "usa", "label": "USA", "game_code": code,
                                                        "sha256": body_sha}]}],
                               "files": [{"name": "raw/rom/body.bin", "from": "rom",
                                          "get": {"offset": 0, "size": len(body)},
                                          "sha256": hashlib.sha256(body).hexdigest()}], "make": []},
                 "packages": [{"id": "ex-nes-sound", "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e52",
                               "title": "Test sound", "built_package": 17,
                               "make": {"data/sound/VX_T.xsb": {"kind": "rom-sound", "params": recipe(
                                   code, {"a": {"format": "nes-sound", "sound": 3, "seconds": 1.5}})}}}]}
            try:
                hodmod.parse_manifest(m)
                spec = resources.parse(m["resources"])
                rp = resrecipes.parse("rom-sound", m["packages"][0]["make"]["data/sound/VX_T.xsb"]["params"])
                check(resrecipes.source_of(spec, "rom-sound", rp) == "rom",
                      "%s: a hodmod's nes-rom source takes the sound recipe" % code)
            except Exception as e:   # noqa: BLE001 (a test: say what was refused)
                check(False, "%s: the sound recipe in a hodmod parses (%s)" % (code, e))
            out = resrecipes.run("rom-sound", resrecipes.parse("rom-sound", recipe(
                code, {"a": {"format": "nes-sound", "sound": 3, "seconds": 1.5}})), resrecipes.RomFiles(d), None)
            check(sorted(out) == ["VX_T.xsb", "VX_T.xwb"], "%s: resrecipes.run makes the bank from the dump" % code)
            out = romsound.run(q, Body(body))
            check(len(out["VX_T.xwb"]) > 40000, "%s: two cues, a sound and a song (%d bytes)" % (
                code, len(out["VX_T.xwb"])))
        finally:
            d.close()


def collection_dumps():
    """The Anniversary Collection's patched copies (read in memory from the Steam install, never written)."""
    steam = os.environ.get("M2_STEAM", "X:/STEAM/steamapps/common")
    exe = os.path.join(steam, "Castlevania Anniversary Collection", "game.exe")
    if not os.path.isfile(exe):
        print("skip: the Anniversary Collection is not installed (%s)" % exe)
        return
    carts = {}
    for code, rel in NES.items():
        if os.path.isfile(os.path.join(DUMPS, rel)):
            d = dumps.open_dump(os.path.join(DUMPS, rel), "nes-rom")
            carts[code] = d.read_range(0, d.body_size)
            d.close()
    d = dumps.open_dump(exe, "nes-rom")
    try:
        for g in d.candidates():
            code = getattr(g, "game_code", None)
            if code in nes_sound.GAMES:
                body = g.read_range(0, g.body_size)
                check(bool(nes_gfx.differs(body)),
                      "%s: the collection's copy is a patched one (differs listed)" % code)
                if code in carts:
                    same = all(nes_sound.render(body, code, n, 1.0) == nes_sound.render(carts[code], code, n, 1.0)
                               for n in (3, nes_sound.GAMES[code]["last"]))
                    check(same, "%s: the collection's copy plays sound 3 and the last as the cartridge" % code)
            g.close()
    finally:
        d.close()


def double_pack_dumps():
    singles = {k: gba(k) for k in ("ACHE", "A2CE", "A2CP")}
    for code, single in (("BXKE-ACH", "ACHE"), ("BXKE-A2C", "A2CE"), ("BXKP-ACH", "ACHE"), ("BXKP-A2C", "A2CP")):
        cart = gba(code[:4])
        if cart is None or singles[single] is None:
            print("skip: %s or %s is not here" % (code[:4], single))
            continue
        same = True
        for song in (1, 120, 300, romsound.ROMS[code]["songs"] - 1):
            a = romsound.sounds(romsound.parse(recipe(code, {"s": {"format": "m4a-song", "song": song,
                                                                    "seconds": 1.0}})), Body(cart))["s"]
            b = romsound.sounds(romsound.parse(recipe(single, {"s": {"format": "m4a-song", "song": song,
                                                                      "seconds": 1.0}})), Body(singles[single]))["s"]
            same = same and a == b
        check(same, "%s: songs 1, 120, 300 and the last play as %s's, sample for sample" % (code, single))
        out = romsound.run(romsound.parse(recipe(code, {"s": {"format": "m4a-song", "song": 120}})), Body(cart))
        check(sorted(out) == ["VX_T.xsb", "VX_T.xwb"], "%s: a bank" % code)
    a2ce = singles["A2CE"]
    if a2ce is not None:
        p = romsound.parse(recipe("BXKE-ACH", {"s": {"format": "m4a-song", "song": 1}}))
        refused(lambda: romsound.sounds(p, Body(a2ce + bytes(8 << 20))), ["495", "413"],
                "the Double Pack's Harmony recipe on an Aria ROM padded to 16 MB (the engine found isn't Harmony's)")


def main():
    cpu_tests()
    apu_tests()
    parse_tests()
    nes_dumps()
    collection_dumps()
    double_pack_dumps()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
