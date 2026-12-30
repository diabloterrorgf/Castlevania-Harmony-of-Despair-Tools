"""Generic ROM sound: HoD XACT voice/effect banks made from sounds of the player's own Castlevania ROMs (the GBA, NDS
and NES games, SotN's disc, Rusty's PC-98 disk) or DxLib games, as a mod's data says (resource recipe kind "rom-sound",
docs/research/ROM_ART_RECIPES.md 7).
No mod's sounds are listed here: a .hodmod names the ROM, the sounds, the conversion and the banks with their cue
names; the built-in mods' banks are data too (hodlib/rom_art/nathan_bank.json, cotm_voices.json).

  parse(p)           the params checked and normalised (RomSoundError)
  rom_spec(p)        {"kind", "game_code", "inputs", "fallback", "capability"} of parsed params
  outputs(p)         {output name: ("file", game path, True) | ("package", package path)}
  package_folders(p), carried(p)   (carried: always {}: a sound recipe reads no file of the mod's)
  run(p, rom, read=None, carried_files=None)   {output name: bytes}

Every source takes "gain_db" (-48 to 24): how much louder or softer than the ROM has it.
  mix        (every ROM)  {"of": [{"at": [ticks], and one of the sources below}]}: up to MIX_OF of the ROM's sounds as one, each begun so
                     many 60ths of a second after its start (a list: it comes again and again). On a DS only so many sound at once as its
                     sound archive allows: one too many ends the oldest. A sum that is too loud for 16 bits is turned down as a whole
Sources (one table per ROM; each sound is decoded to PCM16, converted to the bank's rate and channels, trimmed and
faded as cotm_nathan_audio does, then cut, gained and written):
  m4a-song   (AAME, and the GBA Harmony of Dissonance and Aria of Sorrow releases, the Double Packs' too)  {"song":
                     m4a song number, "seconds": render length}: gba_m4a's renderer (44.1 kHz stereo), then
                     cotm_nathan_audio.convert (rate 44100 / 22050 / 11025: a box average). A Double Pack release
                     (BXKE-ACH ...) plays its own game's engine on the 16 MB cart (ROMS' "m4a_from", "songs")
  nes-sound  (NES-CV1-USA, NES-CV2-USA, NES-CV3-USA)  {"sound": the driver's sound number, "seconds"}: the game's own
                     sound driver run on a 6502 and an APU model (hodlib/nes_sound.py), 44.1 kHz mono, then the same
                     box average to the rate
  sdat-strm  (YR9E)  {"sdat": ROM path, "strm": its name in the SDAT's symbol table, "seconds"}: a stream (OoE's voices
                     and many effects), PCM8 / PCM16 / IMA-ADPCM, mono or stereo
  sdat-wave  (YR9E)  {"sdat", "swar": wave archive name, "wave": index, "seconds"}: one wave of a wave archive
  sdat-seq   (YR9E)  {"sdat", "ssar": sequence archive name, "index": its number there, "seconds"}: a sound effect the
                     game plays as notes on its instruments (hodlib/nds_sseq.py render_effect), mono; one that never ends
                     is cut after 2 seconds
             (sdat-strm, sdat-wave and sdat-seq read Dawn of Sorrow's (ACVE) and Portrait of Ruin's (ACBE) SDAT the same way:
             the Nitro sound archive all three DS games use)
  pc98-voice (PC98-RUSTY: Rusty's PC-98 hard disk)  {"ppl": "VOICES.PPL", "ppt": "VOICES.PPT", "index": voice}:
                     a voice, 4-bit linear PCM at 16 kHz (hodlib/pc98.py)
  pc98-pps   (PC98-RUSTY)  {"pps": a .PPS file, "index": 0-13}: an effect of a PPS table (the same 4-bit PCM)
  dxlib-wav  (RKS-STEAM, RKSF-STEAM: an installed Rosenkreuzstilette or Freudenstachel)  {"file": a .wav's path, into
                     the game's archives (hodlib/dxlib.py: "data/sound.dat/1up.wav"), "seconds"}: a RIFF WAVE of 8- or
                     16-bit PCM, mono or stereo, at any rate up to 48 kHz
  png-game-wav (CSPLUS-STEAM, LAMULANA-STEAM: an installed Cave Story+ or La-Mulana)  {"file": a .wav's path in the
                     game's folder (hodlib/cavestory_lamulana.py: "data/Sound/1.wav", "data/sound/se00.wav"),
                     "seconds"}: the same RIFF WAVE reader (their effects are 8- or 16-bit mono PCM)
  j2me-midi  (OOS-J2ME: Castlevania: Order of Shadows's .jar, or a .zip holding it)  {"file": a MIDI resource's
                     number in the .jar ("186" to "227", hodlib/j2me.py), "seconds"}: the phone played its music and
                     effects as Standard MIDI files; they are rendered by the tools' built-in synthesizer
                     (import_music.synth_midi: the same on every PC, no SoundFont; 44.1 kHz stereo), at most `seconds`
  png-game-ogg (CSPLUS-STEAM, LAMULANA-STEAM)  {"file": an .ogg's path in the game's folder ("data/music/00/00.ogg"),
                     "seconds"}: its music, Ogg Vorbis, the first `seconds` decoded by ffmpeg
                     (cavestory_lamulana.ogg_wav: the player's ffmpeg, none ships) and then read as a .wav
  pc-wav     (LUNANIGHTS-STEAM, GESTALT-STEAM, LAMULANA2-STEAM: an installed Touhou Luna Nights, Gestalt: Steam &
                     Cinder or La-Mulana 2)
                     {"file": a sound's path into the game's data (hodlib/pcgames.py: "data.win/sounds/s02_shot",
                     "Gestalt_Data/sharedassets2.assets/sounds/Aletheia_Jump") or an .ogg's ("data/bgm00.ogg":
                     ffmpeg decodes it), "seconds"}: the WAVE that path gives (an Ogg file, Luna's music or a
                     Gestalt Vorbis clip, decoded by ffmpeg: pcgames.to_wav)
  inti-sound (COTM-STEAM, COTM2-STEAM: an installed Bloodstained: Curse of the Moon or Curse of the Moon 2)  {"file":
                     a sound bank, its data file's name and ".snd" ("8a7537d72f7d7bb4daf959ee3ea154c4.snd"), "entry":
                     its number in the bank (from 0), "seconds"}: the game's own waveform (hodlib/inti.decode_sound:
                     48 kHz mono, its intro then its main part); the banks' music (MIDI and instruments) is not read.
             (GGDP-STEAM, GGSD-STEAM: an installed Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark)
                     {"file": a .bigrp by the game's name ("SoundAssets/GGAC2/stream/GGAC2_AMB_..._LP.bigrp") or its
                     index record's hash ("28ef518e.bigrp"), "seconds"}: the engine's DCT codec (inti.decode_sound with
                     the tables kept with the program's keys, inti.sound_tables; ROM_ART_RECIPES.md 17.6a)
  sotn-sound (SLUS_00067, the SotN USA disc's volume id)  {"id": DRA.BIN sound id, "bank": "common" | "SD_<name>",
                     "seconds"}: sotn_audio.build_clip (the sound table row or its script on ps1audio's SPU, 44.1 kHz
                     stereo, trimmed); reads SLUS_000.67, DRA.BIN and SERVANT/<bank>.VH/.VB
Konami's Steam Castlevania collections (hodlib/m2collection.py, ROM_ART_RECIPES.md 19.5): the Advance Collection's GBA
copies play m4a-song through gba_m4a.KNOWN_TABLES (their m4aSongNumStart is replaced); the Dominus Collection serves
its own sound_data.sdat at the cartridge's path (the streams and wave archives the cartridge's but for the opening
movie's stream, and OoE's 336 re-encoded voices), which a mod accepts by that file's sha256.
SDAT and SotN sources are resampled to the bank's rate (linear, integer arithmetic) and mixed (L + R) / 2 for a mono
bank.

Banks: one wave per cue, one simple sound per cue (the layout the CotM banks and the Enemy Maker's own sounds use: the
shared writer cotm_nathan_audio.wavebank + cotm_enemy_audio.soundbank / verify, which enemysounds.build_bank uses too),
written to data/sound/ of the game (file:) or of the mod's package (package:), with an optional twin (the VXJ_ bank
the game loads when Japanese voices are on) holding the same waves, its cues named the same or VX_ -> VXJ_. A bank
with "layout": "cvhd" is written by sotn_audio.pack_banks instead (CVHDmods' layout, as the Shield Rod's and the
Familiars' banks: hodlib/rom_art/shield_rod_bank.json, familiar_bank.json). Every cue fades with the distance as the
game's own stage sounds do ("heard": "near", the default); "heard": "everywhere" (a bank or a cue) and, unless said
otherwise, music and menu categories leave the distance block out. Standard library only.
"""
import math
import re
import struct
from array import array

from . import cotm_enemy_audio as cea
from . import cotm_nathan_audio as cna
from . import dumps
from . import pc98


class RomSoundError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise RomSoundError(what)


def range_key(offset, size):
    return "@0x%X:%d" % (offset, size)


COTM_SIZE = 8 << 20
ROMS = {
    "AAME": {"source": "gba-rom", "name": "Castlevania: Circle of the Moon (USA)", "capability": "cotm-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    # (Harmony of Dissonance and Aria of Sorrow play their music and sounds with the same m4a engine, found by its
    # signature; the European CotM and HoD ROMs run their USA code's recipes: gba_art.codes)
    "ACHE": {"source": "gba-rom", "name": "Castlevania: Harmony of Dissonance (USA)", "capability": "hodis-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    "ACHJ": {"source": "gba-rom", "name": "Castlevania: Byakuya no Concerto (Japan)", "capability": "hodis-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    "A2CE": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (USA)", "capability": "aos-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    "A2CP": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (Europe)", "capability": "aos-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    "A2CJ": {"source": "gba-rom", "name": "Castlevania: Akatsuki no Minuet (Japan)", "capability": "aos-convert",
             "formats": ("m4a-song",), "whole": COTM_SIZE},
    # (the Double Packs: one 16 MB cart, game code BXKE / BXKP, a release per game (gba_art.RELEASES); each game has
    # its own m4a engine on the cart, found by its signature from m4a_from on and checked by its song count)
    "BXKE-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Harmony of Dissonance",
                 "capability": "hodis-convert", "formats": ("m4a-song",), "whole": 2 * COTM_SIZE,
                 "m4a_from": 0, "songs": 413},
    "BXKE-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Aria of Sorrow",
                 "capability": "aos-convert", "formats": ("m4a-song",), "whole": 2 * COTM_SIZE,
                 "m4a_from": COTM_SIZE, "songs": 495},
    "BXKP-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Harmony of Dissonance",
                 "capability": "hodis-convert", "formats": ("m4a-song",), "whole": 2 * COTM_SIZE,
                 "m4a_from": 0, "songs": 413},
    "BXKP-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Aria of Sorrow",
                 "capability": "aos-convert", "formats": ("m4a-song",), "whole": 2 * COTM_SIZE,
                 "m4a_from": COTM_SIZE, "songs": 495},
    "YR9E": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (USA)", "capability": "ooe-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    "ACVE": {"source": "nds-rom", "name": "Castlevania: Dawn of Sorrow (USA)", "capability": "dos-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    "ACBE": {"source": "nds-rom", "name": "Castlevania: Portrait of Ruin (USA)", "capability": "por-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    # (the Japanese and Korean DS releases: each .sdat is the USA one's, byte for byte, at the same path; romart.ROMS)
    "ACVJ": {"source": "nds-rom", "name": "Akumajou Dracula: Sougetsu no Juujika (Japan)", "capability": "dos-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    "ACBJ": {"source": "nds-rom", "name": "Akumajou Dracula: Gallery of Labyrinth (Japan)",
             "capability": "por-convert", "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    "YR9J": {"source": "nds-rom", "name": "Akumajou Dracula: Ubawareta Kokuin (Japan)", "capability": "ooe-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    "YR9K": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (Korea)", "capability": "ooe-convert",
             "formats": ("sdat-strm", "sdat-wave", "sdat-seq"), "whole": None},
    # (a PS1 disc: its "game code" is the disc's volume id, as a resources block's ps1-disc accept names it)
    "SLUS_00067": {"source": "ps1-disc", "name": "Castlevania: Symphony of the Night (USA)",
                   "capability": "sotn-convert", "formats": ("sotn-sound",), "whole": None},
    # (a PC-98 hard disk: no game code, the resources block's pc98-hdi accepts name the game this way; romart's too)
    "PC98-RUSTY": {"source": "pc98-hdi", "name": "Rusty (PC-98, C-Lab)", "capability": "pc98-convert",
                   "formats": ("pc98-voice", "pc98-pps"), "whole": None},
    # (a DxLib game's folder: no game code either; romart's names. Their sounds are plain .wav files in sound.dat and
    # voice.dat)
    "RKS-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette (Steam)", "capability": "rks-convert",
                  "formats": ("dxlib-wav",), "whole": None},
    "RKSF-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette Freudenstachel (Steam)",
                   "capability": "rks-convert", "formats": ("dxlib-wav",), "whole": None},
    # (Cave Story+ and La-Mulana: a png-game folder, their .wav effects; ROM_ART_RECIPES.md section 18)
    "CSPLUS-STEAM": {"source": "png-game", "name": "Cave Story+ (Steam)", "capability": "csplus-convert",
                     "formats": ("png-game-wav", "png-game-ogg"), "whole": None},
    "LAMULANA-STEAM": {"source": "png-game", "name": "La-Mulana (Steam)", "capability": "lamulana-convert",
                       "formats": ("png-game-wav", "png-game-ogg"), "whole": None},
    # (Order of Shadows: a J2ME .jar, its MIDI music and effects rendered by the built-in synth; ROM_ART_RECIPES 22)
    "OOS-J2ME": {"source": "j2me-jar", "name": "Castlevania: Order of Shadows (J2ME)", "capability": "oos-convert",
                 "formats": ("j2me-midi",), "whole": None},
    # (Curse of the Moon 1 and 2: an inti-game folder, its sound banks' waveforms; ROM_ART_RECIPES.md section 17)
    "COTM-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon (Steam)",
                   "capability": "inti-convert", "formats": ("inti-sound",), "whole": None},
    "COTM2-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon 2 (Steam)",
                    "capability": "inti-convert", "formats": ("inti-sound",), "whole": None},
    "GGDP-STEAM": {"source": "inti-game", "name": "Grim Guardians: Demon Purge (Steam)",
                   "capability": "inti-convert", "formats": ("inti-sound",), "whole": None},
    "GGSD-STEAM": {"source": "inti-game", "name": "Gal Guardians: Servants of the Dark (Steam)",
                   "capability": "inti-convert", "formats": ("inti-sound",), "whole": None},
    # (GameMaker and Unity games' folders: romart's names. Luna Nights' sounds are WAVEs in data.win, Gestalt's
    # FSB5 banks in its .resource files: hodlib/pcgames.py gives 16-bit PCM as WAVEs, Vorbis as Ogg files that
    # pcgames.to_wav has ffmpeg decode)
    "LUNANIGHTS-STEAM": {"source": "pc-game", "name": "Touhou Luna Nights (Steam)",
                         "capability": "pcgame-convert", "formats": ("pc-wav",), "whole": None},
    "GESTALT-STEAM": {"source": "pc-game", "name": "Gestalt: Steam & Cinder (Steam)",
                      "capability": "pcgame-convert", "formats": ("pc-wav",), "whole": None},
    "LAMULANA2-STEAM": {"source": "pc-game", "name": "La-Mulana 2 (Steam)",
                        "capability": "pcgame-convert", "formats": ("pc-wav",), "whole": None},
}
# (the three USA Castlevania games on the NES: romart's codes (dumps.NES_GAMES, by the body's SHA-1); the body read
# whole, the PRG at its start; the sounds come from each game's own driver, hodlib/nes_sound.py)
for _g in sorted(dumps.NES_GAMES.values(), key=lambda g: g["code"]):
    ROMS[_g["code"]] = {"source": "nes-rom", "name": _g["name"], "capability": _g["capability"],
                        "formats": ("nes-sound",), "whole": _g["size"]}
del _g
PC98_PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")   # (a DOS file at the root)
SOTN_FILES = ("SLUS_000.67", "DRA.BIN")   # (every sotn-sound reads both: the sound table, scripts, VAB 0, pitch code)
SOTN_BANK_RE = re.compile(r"common\Z|SD_[A-Z0-9]{1,5}\Z")   # (DRA.BIN's VAB, or SERVANT/<bank>.VH/.VB: 8.3 names)
SOTN_SERVANT_SLOT = 2     # (a servant VAB is loaded as VAB slot 2, DRA.BIN's as 0: sotn_audio.SERVANT_SLOT)
LAYOUTS = ("simple", "cvhd")
HEARD = ("near", "everywhere")   # (a cue fades with the distance, or is as loud all over the map)
NAME_RE = re.compile(r"[A-Za-z0-9_]{1,63}\Z")          # (a bank or cue name: cotm_enemy_audio._NAME_RE)
SRC_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}\Z")
ROM_PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")   # (DoS: sound_data.sdat at the
#                                                                                       root; "." and ".." refused)
INTI_BANK_RE = re.compile(r"[0-9a-f]{32}\.snd\Z")
INTI_GG = ("GGDP-STEAM", "GGSD-STEAM")   # (their sounds: a .bigrp by the game's name or its record's hash)
SYMBOL_RE = re.compile(r"[A-Za-z0-9_]{1,64}\Z")
TO = ("file:data/sound/", "package:data/sound/")
M4A_RATES = tuple(sorted(cna.RATES))                   # (44100, 22050, 11025: decimations of the renderer's rate)
MAX_RATE = 48000
MAX_SECONDS = 20.0         # one sound, as rendered or decoded (gba_m4a renders up to 300 s; a bank sound is short)
MAX_TOTAL_SECONDS = 600.0  # all sounds of one run: the loader's run stays bounded
MAX_SOUNDS, MAX_BANKS, MAX_CUES = 64, 8, 256
MAX_BANK_BYTES = 4 << 20   # one language's .xwb: the game's whole sound heap is 16 MiB (docs/research/SOUND_HEAP.md;
#                            the loader's sound memory estimate, hodlib/soundbudget.py, counts what a mod installs)
MIX_OF, MIX_TIMES, MIX_LAST = 8, 100, 600     # a mix: its sounds, how often they begin in all, the last tick one begins at
MIX_ALL = 200              # how often the sounds of all mixes of a run begin
MIX_STOP = 0.006           # seconds: how fast one that is ended by a newer one goes quiet
DEFAULTS = {"rate": 22050, "channels": 1, "trim": True, "fade": True}


# ------------------------------------------------------------------------------------------------ parse
def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and (isinstance(v, int) or math.isfinite(v)) and lo <= v <= hi


def _keys(d, what, need, allow=()):
    _need(isinstance(d, dict), "%s: an object" % what)
    miss = [k for k in need if k not in d]
    _need(not miss, "%s: needs %s" % (what, ", ".join(miss)))
    extra = sorted(k for k in d if k not in need and k not in allow)
    _need(not extra, "%s: unknown key(s) %s" % (what, ", ".join(map(str, extra))))


def _sound(sid, s, code):
    """One sound's source, checked. "gain_db" goes with every format: how much louder or softer it is written than the ROM has it."""
    if not isinstance(s, dict) or "gain_db" not in s:
        return _source(sid, s, code)
    _need(_num(s["gain_db"], -48, 24), "sound %r: gain_db -48 to 24" % sid)
    return dict(_source(sid, {k: v for k, v in s.items() if k != "gain_db"}, code), gain_db=s["gain_db"])


def _mix(sid, s, code):
    """A mix's source, checked; "seconds": the longest it can be."""
    what = "sound %r" % sid
    _keys(s, what, ("format", "of"))
    _need(isinstance(s["of"], list) and 1 <= len(s["of"]) <= MIX_OF, "%s: a mix is made of 1 to %d sounds" % (what, MIX_OF))
    of, times = [], 0
    for x in s["of"]:
        _need(isinstance(x, dict) and isinstance(x.get("at"), list) and x["at"] and all(_whole(t, 0, MIX_LAST) for t in x["at"]),
              "%s: at is a list of ticks 0 to %d" % (what, MIX_LAST))
        _need(x.get("format") != "mix", "%s: a mix in a mix" % what)
        times += len(x["at"])
        of.append(dict(_sound(sid, {k: v for k, v in x.items() if k != "at"}, code), at=sorted(x["at"])))
    _need(times <= MIX_TIMES, "%s: its sounds begin %d times in all at most" % (what, MIX_TIMES))
    return {"format": "mix", "of": of, "seconds": min(MAX_SECONDS, max(x["at"][-1] / 60 + x["seconds"] for x in of))}


def _each(p):
    """The sources that are read from the ROM: a mix's are its sounds'."""
    return [x for s in p["sounds"].values() for x in (s["of"] if s["format"] == "mix" else [s])]


def _source(sid, s, code):
    what = "sound %r" % sid
    if isinstance(s, dict) and s.get("format") == "mix" and code in ROMS:
        return _mix(sid, s, code)
    _need(isinstance(s, dict) and s.get("format") in ROMS[code]["formats"],
          "%s: format is one of %s (rom %s)" % (what, ", ".join(ROMS[code]["formats"]), code))
    f = s["format"]
    secs = s.get("seconds", 10.0)
    _need(_num(secs, 0.05, MAX_SECONDS), "%s: seconds 0.05 to %g" % (what, MAX_SECONDS))
    if f == "sotn-sound":
        _keys(s, what, ("format", "id"), ("bank", "seconds"))
        sid = s["id"]
        if isinstance(sid, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,4}", sid):
            sid = int(sid, 16)
        _need(_whole(sid, 0x600, 0xFFF), "%s: id is a SotN sound id 0x600 to 0xFFF (a number or \"0x...\")" % what)
        bank = s.get("bank", "common")
        _need(isinstance(bank, str) and SOTN_BANK_RE.match(bank),
              "%s: bank is common (DRA.BIN's) or a SERVANT VAB name (SD_FAIRY ...)" % what)
        return {"format": f, "id": sid, "bank": bank, "seconds": float(secs)}
    if f in ("pc98-voice", "pc98-pps"):
        files = ("ppl", "ppt") if f == "pc98-voice" else ("pps",)
        _keys(s, what, ("format",) + files + ("index",), ("seconds",))
        out = {"format": f, "index": s["index"], "seconds": float(secs)}
        _need(_whole(s["index"], 0, 4095 if f == "pc98-voice" else pc98.PPS_ENTRIES - 1),
              "%s: index is the sound's number in its table (from 0)" % what)
        for k in files:
            v = s[k]
            _need(isinstance(v, str) and PC98_PATH_RE.match(v) and not any(x in ("", ".", "..") for x in v.split("/"))
                  and v.upper().endswith("." + k.upper()), "%s: %s is the disk path of a .%s file" % (what, k, k.upper()))
            out[k] = v
        return out
    if f == "dxlib-wav":
        from . import dxlib
        _keys(s, what, ("format", "file"), ("seconds",))
        v = s["file"]
        _need(isinstance(v, str) and dxlib.PATH_RE.match(v) and not any(x in (".", "..") for x in v.split("/"))
              and v.lower().endswith(".wav"), "%s: file is the path of a .wav in the game's folder or archives" % what)
        return {"format": f, "file": v, "seconds": float(secs)}
    if f == "inti-sound" and code in INTI_GG:
        _keys(s, what, ("format", "file"), ("seconds", "entry"))
        v = s["file"]
        _need(isinstance(v, str) and ROM_PATH_RE.match(v) and not any(x in (".", "..") for x in v.split("/")) and
              v.endswith(".bigrp"), "%s: file is a sound's .bigrp, by the game's name for it (\"SoundAssets/GGAC/"
              "....bigrp\") or its index record's hash (\"0a1b2c3d.bigrp\")" % what)
        _need(_whole(s.get("entry", 0), 0, 0), "%s: entry is 0 (a .bigrp holds one sound)" % what)
        return {"format": f, "file": v, "entry": 0, "seconds": float(secs)}
    if f == "inti-sound":
        _keys(s, what, ("format", "file", "entry"), ("seconds",))
        v = s["file"]
        _need(isinstance(v, str) and INTI_BANK_RE.match(v), "%s: file is a sound bank's data file name and .snd (32 "
              "hex digits)" % what)
        _need(_whole(s["entry"], 0, 4095), "%s: entry is the sound's number in its bank (from 0)" % what)
        return {"format": f, "file": v, "entry": s["entry"], "seconds": float(secs)}
    if f == "j2me-midi":
        from . import j2me
        _keys(s, what, ("format", "file"), ("seconds",))
        v = s["file"]
        _need(isinstance(v, str) and j2me.MIDI_RE.match(v), "%s: file is a MIDI resource's number in the .jar (\"186\")"
              % what)
        return {"format": f, "file": v, "seconds": float(secs)}
    if f in ("png-game-wav", "png-game-ogg"):
        from . import cavestory_lamulana as cslm
        _keys(s, what, ("format", "file"), ("seconds",))
        v, ext = s["file"], "." + f[-3:]
        _need(cslm.good_path(v) and v.lower().endswith(ext), "%s: file is the path of a %s in the game's folder"
              % (what, ext))
        return {"format": f, "file": v, "seconds": float(secs)}
    if f == "nes-sound":
        from . import nes_sound
        _keys(s, what, ("format", "sound"), ("seconds",))
        last = nes_sound.GAMES[code]["last"]
        _need(_whole(s["sound"], 1, last), "%s: sound is the game's sound number, 1 to %d (0x%02X)" % (what, last, last))
        return {"format": f, "sound": s["sound"], "seconds": float(secs)}
    if f == "pc-wav":
        from . import pcgames
        _keys(s, what, ("format", "file"), ("seconds",))
        v = s["file"]
        _need(pcgames.sound_path(v) and not any(x in (".", "..") for x in v.split("/")),
              "%s: file is data.win/sounds/<name>, <file>.assets/sounds/<name> or an .ogg's path" % what)
        return {"format": f, "file": v, "seconds": float(secs)}
    if f == "m4a-song":
        _keys(s, what, ("format", "song"), ("seconds",))
        _need(_whole(s["song"], 0, 4095), "%s: song is an m4a song number 0 to 4095" % what)
        return {"format": f, "song": s["song"], "seconds": float(secs)}
    if f == "sdat-strm":
        _keys(s, what, ("format", "sdat", "strm"), ("seconds",))
        _need(isinstance(s["strm"], str) and SYMBOL_RE.match(s["strm"]), "%s: strm is a stream's symbol name" % what)
        out = {"format": f, "strm": s["strm"]}
    elif f == "sdat-seq":
        _keys(s, what, ("format", "sdat", "ssar", "index"), ("seconds",))
        _need(isinstance(s["ssar"], str) and SYMBOL_RE.match(s["ssar"]),
              "%s: ssar is a sequence archive's symbol name" % what)
        _need(_whole(s["index"], 0, 4095), "%s: index is a sequence's number 0 to 4095" % what)
        out = {"format": f, "ssar": s["ssar"], "index": s["index"]}
    else:
        _keys(s, what, ("format", "sdat", "swar", "wave"), ("seconds",))
        _need(isinstance(s["swar"], str) and SYMBOL_RE.match(s["swar"]),
              "%s: swar is a wave archive's symbol name" % what)
        _need(_whole(s["wave"], 0, 4095), "%s: wave is an index 0 to 4095" % what)
        out = {"format": f, "swar": s["swar"], "wave": s["wave"]}
    _need(isinstance(s["sdat"], str) and ROM_PATH_RE.match(s["sdat"]) and
          not any(x in (".", "..") for x in s["sdat"].split("/")) and s["sdat"].lower().endswith(".sdat"),
          "%s: sdat is the ROM path of an .sdat file" % what)
    out.update(sdat=s["sdat"], seconds=float(secs))
    return out


def _cue(c, i, sounds, bank, layout):
    what = "bank %s cue %d" % (bank, i)
    _keys(c, what, ("name", "sound"), ("category", "cut", "gain_db", "heard") + (("volume",) if layout == "cvhd" else ("loop",)))
    _need(isinstance(c["name"], str) and NAME_RE.match(c["name"]), "%s: name is 1 to 63 letters, digits or _" % what)
    _need(c["sound"] in sounds, "%s: sound %r is not one of the recipe's sounds" % (what, c["sound"]))
    out = {"name": c["name"], "sound": c["sound"]}
    if "category" in c:
        _need(_whole(c["category"], 0, 0xFFFF), "%s: category 0 to 65535" % what)
        out["category"] = c["category"]
    if "cut" in c:
        _need(_num(c["cut"], 0.01, MAX_SECONDS), "%s: cut (seconds) 0.01 to %g" % (what, MAX_SECONDS))
        out["cut"] = c["cut"]
    if "gain_db" in c:
        _need(_num(c["gain_db"], -48, 24), "%s: gain_db -48 to 24" % what)
        out["gain_db"] = c["gain_db"]
    if "heard" in c:
        out["heard"] = _heard(c["heard"], what)
    if "loop" in c:   # (a simple bank's cue: the wave loops, all of it or a region in frames after cut)
        lp = c["loop"]
        if isinstance(lp, dict):
            _keys(lp, what + " loop", ("start", "end"))
            _need(_whole(lp["start"], 0, 1 << 27) and _whole(lp["end"], 1, 1 << 27) and lp["start"] < lp["end"],
                  "%s: loop start and end are whole sample frames, start < end" % what)
            out["loop"] = {"start": lp["start"], "end": lp["end"]}
        else:
            _need(lp is True or lp is False, "%s: loop is true (the whole wave) or {start, end} in frames" % what)
            if lp:
                out["loop"] = True
    if "volume" in c:   # (a cvhd bank's cue: its own XACT volume byte)
        _need(_whole(c["volume"], 0, 255), "%s: volume is the XACT volume byte 0 to 255" % what)
        out["volume"] = c["volume"]
    return out


def _heard(v, what):
    _need(v in HEARD, "%s: heard is %s" % (what, " or ".join(HEARD)))
    return v


def near_cues(bank):
    """[bool] a cue of a parsed bank: it fades with the distance (the game's distance block). A cue's "heard", else the
    bank's, else by its category: all but music and menu sounds (cotm_enemy_audio.PLACELESS)."""
    out = []
    for c in bank["cues"]:
        h = c.get("heard", bank.get("heard"))
        out.append(h == "near" if h else c.get("category", bank["category"]) not in cea.PLACELESS)
    return out


def _bank(b, i, sounds):
    what = "bank %d" % i
    _keys(b, what, ("name", "to", "cues"), ("twin", "category", "volume", "peak", "layout", "heard"))
    _need(isinstance(b["name"], str) and NAME_RE.match(b["name"]), "%s: name is 1 to 63 letters, digits or _" % what)
    what = "bank %s" % b["name"]
    _need(b["to"] in TO, "%s: to is %s" % (what, " or ".join(TO)))
    _need(isinstance(b["cues"], list) and 1 <= len(b["cues"]) <= MAX_CUES, "%s: 1 to %d cues" % (what, MAX_CUES))
    layout = b.get("layout", "simple")
    _need(layout in LAYOUTS, "%s: layout is %s" % (what, " or ".join(LAYOUTS)))
    out = {"name": b["name"], "to": b["to"], "category": b.get("category", cea.CATEGORY),
           "volume": b.get("volume", cea.VOLUME),
           "cues": [_cue(c, k, sounds, b["name"], layout) for k, c in enumerate(b["cues"])]}
    if layout != "simple":   # (absent for the default: params written before layouts parse as they did)
        out["layout"] = layout
    if "heard" in b:
        out["heard"] = _heard(b["heard"], what)
    _need(_whole(out["category"], 0, 0xFFFF), "%s: category 0 to 65535" % what)
    _need(_whole(out["volume"], 0, 255), "%s: volume is the XACT volume byte 0 to 255" % what)
    names = [c["name"] for c in out["cues"]]
    _need(len(set(names)) == len(names), "%s: a cue name is listed twice" % what)
    if "peak" in b:
        _need(_whole(b["peak"], 1, 32767), "%s: peak (the loudest sample after the bank's gain) 1 to 32767" % what)
        out["peak"] = b["peak"]
    if "twin" in b:
        t = b["twin"]
        _keys(t, what + " twin", ("name",), ("cues",))
        _need(isinstance(t["name"], str) and NAME_RE.match(t["name"]) and t["name"] != b["name"],
              "%s: twin name is another bank name" % what)
        mode = t.get("cues", "same")
        _need(mode in ("same", "vxj"), "%s: twin cues are \"same\" or \"vxj\" (VX_ -> VXJ_)" % what)
        if mode == "vxj":
            _need(all(n.startswith("VX_") and len(n) < 63 for n in names),
                  "%s: twin cues \"vxj\": every cue name starts with VX_" % what)
        out["twin"] = {"name": t["name"], "cues": mode}
    return out


def twin_cues(bank):
    names = [c["name"] for c in bank["cues"]]
    return names if bank["twin"]["cues"] == "same" else ["VXJ_" + n[3:] for n in names]


def parse(p):
    """The params checked and normalised (RomSoundError)."""
    _keys(p, "rom-sound params", ("rom", "sounds", "banks"), ("rate", "channels", "trim", "fade"))
    code = p["rom"]
    _need(code in ROMS, "rom is a game code the loader reads: %s" % ", ".join(
        "%s (%s)" % (k, v["name"]) for k, v in ROMS.items()))
    out = {"rom": code}
    for k, dv in DEFAULTS.items():
        out[k] = p.get(k, dv)
    _need(_whole(out["channels"], 1, 2), "channels: 1 or 2")
    _need(isinstance(out["trim"], bool) and isinstance(out["fade"], bool), "trim and fade: true or false")
    _need(_whole(out["rate"], 8000, MAX_RATE), "rate: 8000 to %d Hz" % MAX_RATE)
    sd = p["sounds"]
    _need(isinstance(sd, dict) and 1 <= len(sd) <= MAX_SOUNDS, "sounds: 1 to %d named sounds" % MAX_SOUNDS)
    _need(all(isinstance(k, str) and SRC_RE.match(k) for k in sd), "sounds: names are a-z, 0-9, _ or - (32 at most)")
    out["sounds"] = {k: _sound(k, v, code) for k, v in sd.items()}
    if any(s["format"] in ("m4a-song", "nes-sound") for s in _each(out)):
        _need(out["rate"] in M4A_RATES, "rate: an m4a recipe's rate (an NES one's too) is one of %s" % ", ".join(
            map(str, M4A_RATES)))
    mixes = [s for s in out["sounds"].values() if s["format"] == "mix"]
    _need(sum(len(x["at"]) for s in mixes for x in s["of"]) <= MIX_ALL, "sounds: those of all mixes begin %d times at most" % MIX_ALL)
    _need(sum(s["seconds"] for s in _each(out) + mixes) <= MAX_TOTAL_SECONDS,
          "sounds: %g seconds at most in all" % MAX_TOTAL_SECONDS)
    bl = p["banks"]
    _need(isinstance(bl, list) and 1 <= len(bl) <= MAX_BANKS, "banks: 1 to %d" % MAX_BANKS)
    out["banks"] = [_bank(b, i, out["sounds"]) for i, b in enumerate(bl)]
    names = [n for b in out["banks"] for n in [b["name"]] + ([b["twin"]["name"]] if "twin" in b else [])]
    _need(len({n.lower() for n in names}) == len(names), "banks: a bank name is used twice")
    # (a twin may repeat its bank's cue names: the game loads one of the two, VXJ_ only with Japanese voices on)
    cues = [n for b in out["banks"] for n in set([c["name"] for c in b["cues"]] + (twin_cues(b) if "twin" in b else []))]
    _need(len(set(cues)) == len(cues), "banks: a cue name is used in two banks (the game plays the first match)")
    # (each cue is its own wave: a sound listed by many cues is written many times, so the cues' seconds are bounded)
    cue_secs = sum(min(c.get("cut", MAX_SECONDS), out["sounds"][c["sound"]]["seconds"])
                   for b in out["banks"] for c in b["cues"])
    _need(cue_secs <= MAX_TOTAL_SECONDS, "banks: the cues' sounds are %g seconds at most in all (%g here)"
          % (MAX_TOTAL_SECONDS, cue_secs))
    return out


def rom_spec(p):
    """{kind, game_code, inputs, fallback, capability} of parsed params: the ROM files and ranges the run reads."""
    r = ROMS[p["rom"]]
    if r["whole"] is not None:
        inputs = (range_key(0, r["whole"]),)
    elif r["source"] == "pc98-hdi":
        inputs = tuple(dict.fromkeys(s[k] for s in _each(p) for k in ("ppl", "ppt", "pps") if k in s))
    elif r["source"] in ("dxlib-game", "png-game", "inti-game", "pc-game", "j2me-jar"):
        inputs = tuple(dict.fromkeys(s["file"] for s in _each(p)))
    elif r["source"] == "ps1-disc":
        inputs = SOTN_FILES + tuple(dict.fromkeys("SERVANT/%s.%s" % (s["bank"], x) for s in _each(p)
                                                  if s["bank"] != "common" for x in ("VH", "VB")))
    else:
        inputs = tuple(dict.fromkeys(s["sdat"] for s in _each(p)))
    from . import gba_art as ga
    return dict({"kind": r["source"], "game_code": p["rom"], "inputs": inputs, "fallback": False,
                 "capability": r["capability"]}, **ga.spec_codes(p["rom"]))


def outputs(p):
    """{name: ("file", game path, True) | ("package", path in the mod's package)}: each bank's (and twin's) pair."""
    out = {}
    for b in p["banks"]:
        kind, _, folder = b["to"].partition(":")
        for n in [b["name"]] + ([b["twin"]["name"]] if "twin" in b else []):
            for ext in (".xsb", ".xwb"):
                out[n + ext] = ("file", folder + n + ext, True) if kind == "file" else ("package", folder + n + ext)
    return out


def package_folders(p):
    return ("data/sound/",) if any(b["to"].startswith("package:") for b in p["banks"]) else ()


def carried(p):
    return {}


# ------------------------------------------------------------------------------------------------ SDAT
IMA_STEPS = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88,
             97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
             724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660,
             4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818,
             18500, 20350, 22385, 24623, 27086, 29794, 32767)
IMA_INDEX = (-1, -1, -1, -1, 2, 4, 6, 8)
SDAT_TYPES = {"strm": 7, "swar": 3}


def adpcm(data, at, end, count):
    """NDS IMA-ADPCM (a 4-byte header: first sample, step index; then low nibble first) -> up to count samples."""
    _need(at + 4 <= end <= len(data), "ADPCM block outside its data")
    smp, idx = struct.unpack_from("<hB", data, at)
    _need(idx <= 88, "ADPCM step index %d" % idx)
    out = array("h")
    for b in data[at + 4:end]:
        for n in (b & 15, b >> 4):
            if len(out) >= count:
                return out
            step = IMA_STEPS[idx]
            d = step >> 3
            if n & 1:
                d += step >> 2
            if n & 2:
                d += step >> 1
            if n & 4:
                d += step
            smp = max(-0x7FFF, smp - d) if n & 8 else min(0x7FFF, smp + d)
            idx = min(88, max(0, idx + IMA_INDEX[n & 7]))
            out.append(smp)
    return out


def pcm(data, at, end, kind, count):
    """PCM8 (signed) or PCM16 (little-endian) -> up to count samples; kind 2: ADPCM."""
    _need(0 <= at <= end <= len(data), "samples outside their data")
    if kind == 2:
        return adpcm(data, at, end, count)
    if kind == 0:
        return array("h", [((v ^ 0x80) - 0x80) << 8 for v in data[at:min(end, at + count)]])
    _need(kind == 1, "wave type %d (0 PCM8, 1 PCM16, 2 ADPCM)" % kind)
    stop = min(end, at + 2 * count)
    stop -= (stop - at) % 2
    a = array("h")
    a.frombytes(bytes(data[at:stop]))
    if array("h", [1]).tobytes()[0] != 1:
        a.byteswap()
    return a


class Sdat:
    """An SDAT's symbol names and files (only what the readers here need)."""

    def __init__(self, data):
        self.d = data
        _need(data[:4] == b"SDAT" and len(data) >= 0x40, "not an SDAT file")
        symb, _ss, info, _is, fat, _fs = struct.unpack_from("<6I", data, 0x10)
        _need(symb and info and fat and max(symb, info, fat) + 0x28 <= len(data), "SDAT without symbols or tables")
        self.symb, self.info, self.fat = symb, info, fat
        self.fat_count = struct.unpack_from("<I", data, fat + 8)[0]
        _need(fat + 12 + 16 * self.fat_count <= len(data), "damaged SDAT file table")

    def _record(self, base, t):
        off = struct.unpack_from("<I", self.d, base + 8 + 4 * t)[0]
        _need(base + off + 4 <= len(self.d), "damaged SDAT record")
        n = struct.unpack_from("<I", self.d, base + off)[0]
        _need(n <= 65535 and base + off + 4 + 4 * n <= len(self.d), "damaged SDAT record")
        return base + off, n

    def index(self, kind, name):
        """The entry number of the stream or wave archive named name."""
        at, n = self._record(self.symb, SDAT_TYPES[kind])
        for i in range(n):
            p = struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0]
            if p and self.d[self.symb + p:self.symb + p + len(name) + 1] == name.encode("ascii") + b"\0":
                return i
        raise RomSoundError("the SDAT has no %s named %s" % (kind, name))

    def file(self, kind, name):
        i = self.index(kind, name)
        at, n = self._record(self.info, SDAT_TYPES[kind])
        _need(i < n, "%s %s has no INFO entry" % (kind, name))
        e = struct.unpack_from("<I", self.d, at + 4 + 4 * i)[0]
        _need(e and self.info + e + 2 <= len(self.d), "%s %s has no INFO entry" % (kind, name))
        fid = struct.unpack_from("<H", self.d, self.info + e)[0]
        _need(fid < self.fat_count, "%s %s: file %d is not in the SDAT" % (kind, name, fid))
        off, size = struct.unpack_from("<II", self.d, self.fat + 12 + 16 * fid)
        _need(off + size <= len(self.d), "%s %s: its file is outside the SDAT" % (kind, name))
        return self.d[off:off + size]


def strm(data, max_frames):
    """An STRM -> (rate, channels, interleaved samples), at most max_frames frames."""
    _need(data[:4] == b"STRM" and data[0x10:0x14] == b"HEAD" and len(data) >= 0x68, "not an STRM stream")
    kind, _loop, ch, rate, _timer, _loopoff, total, doff, nblocks, blen, bsmp, lastlen, lastsmp = \
        struct.unpack_from("<BBBxHHIIIIIIII", data, 0x18)
    _need(ch in (1, 2) and 1000 <= rate <= 65535 and kind in (0, 1, 2), "STRM format (type %d, %d channels, %d Hz)"
          % (kind, ch, rate))
    _need(nblocks and doff < len(data) and blen and bsmp and lastlen, "STRM without data")
    _need(doff + (nblocks - 1) * blen * ch + lastlen * ch <= len(data), "STRM blocks outside the file")
    frames = min(total, max_frames)
    chans = [array("h") for _ in range(ch)]
    at = doff
    for blk in range(nblocks):
        last = blk == nblocks - 1
        size, smp = (lastlen, lastsmp) if last else (blen, bsmp)
        _need(at + size * ch <= len(data), "STRM blocks outside the file")
        for c in range(ch):
            chans[c].extend(pcm(data, at + c * size, at + (c + 1) * size, kind, smp))
        at += (lastlen if last else blen) * ch
        if len(chans[0]) >= frames:
            break
    frames = min(frames, min(len(x) for x in chans))
    _need(frames > 0, "STRM without samples")
    out = array("h", bytes(2 * frames * ch))
    for c in range(ch):
        out[c::ch] = chans[c][:frames]
    return rate, ch, out


def swar_wave(data, index, max_frames):
    """Wave index of an SWAR -> (rate, 1, samples), at most max_frames frames (the loop region played once)."""
    _need(data[:4] == b"SWAR" and data[0x10:0x14] == b"DATA" and len(data) >= 0x3C, "not an SWAR wave archive")
    n = struct.unpack_from("<I", data, 0x38)[0]
    _need(index < n and 0x3C + 4 * n <= len(data), "the wave archive has %d waves (no wave %d)" % (n, index))
    off = struct.unpack_from("<I", data, 0x3C + 4 * index)[0]
    _need(off + 12 <= len(data), "wave %d outside the archive" % index)
    kind, _loop, rate, _timer, loopw, restw = struct.unpack_from("<BBHHHI", data, off)
    _need(kind in (0, 1, 2) and 1000 <= rate, "wave %d format (type %d, %d Hz)" % (index, kind, rate))
    end = off + 12 + 4 * (loopw + restw)
    _need(end <= len(data), "wave %d outside the archive" % index)
    s = pcm(data, off + 12, end, kind, max_frames)
    _need(len(s), "wave %d is empty" % index)
    return rate, 1, s


def resample(samples, src_ch, src_rate, rate, channels):
    """Interleaved samples -> rate and channels: linear interpolation in integers (floor), (L + R) // 2 to mono, a mono
    source copied to both sides."""
    n = len(samples) // src_ch
    if src_rate == rate and src_ch == channels:   # (what the loop below gives then: frac is always 0)
        _need(n > 0, "the sound is shorter than one frame at %d Hz" % rate)
        return array("h", samples[:n * src_ch])
    if src_ch == 2 and channels == 1:
        mono = array("h", [(samples[2 * i] + samples[2 * i + 1]) // 2 for i in range(n)])
        samples, src_ch = mono, 1
    out_n = n * rate // src_rate
    _need(out_n > 0, "the sound is shorter than one frame at %d Hz" % rate)
    out = array("h")
    for i in range(out_n):
        pos = i * src_rate
        k, frac = divmod(pos, rate)
        k2 = min(k + 1, n - 1)
        for c in range(src_ch):
            a, b = samples[k * src_ch + c], samples[k2 * src_ch + c]
            v = (a * (rate - frac) + b * frac) // rate
            out.append(v)
            if src_ch == 1 and channels == 2:
                out.append(v)
    return out


# ------------------------------------------------------------------------------------------------ run
def _m4a_clip(rom, s, p, engine):
    from . import gba_m4a
    try:
        render, _rep = gba_m4a.render_song(rom, s["song"], max_seconds=s["seconds"], engine=engine)
    except gba_m4a.M4AError as e:
        raise RomSoundError("song %d: %s" % (s["song"], e)) from None
    return cna.convert(render, p["rate"], p["channels"])


def _nes_clip(body, s, p, code):
    """An NES sound: the game's driver rendered (nes_sound.render, 44.1 kHz mono), then cotm_nathan_audio.convert's box
    average to the recipe's rate (its input: little-endian stereo, the mono copied to both sides)."""
    from . import nes_sound
    try:
        mono = nes_sound.render(body, code, s["sound"], s["seconds"])
    except nes_sound.NesSoundError as e:
        raise RomSoundError("sound %d: %s" % (s["sound"], e)) from None
    st = array("h", bytes(4 * len(mono)))
    st[0::2] = mono
    st[1::2] = mono
    if array("h", [1]).tobytes()[0] != 1:   # (convert reads little-endian bytes)
        st.byteswap()
    return cna.convert(st.tobytes(), p["rate"], p["channels"])


def _gain(s):
    return 10 ** (s.get("gain_db", 0) / 20)


def _seq_clip(rom, s, p, cache):
    from . import nds_sseq
    try:
        if ("seq", s["sdat"]) not in cache:
            cache["seq", s["sdat"]] = nds_sseq.Sdat(rom.read_file(s["sdat"]))
        x, _ = nds_sseq.render_effect(cache["seq", s["sdat"]], s["ssar"], s["index"], p["rate"])
    except (nds_sseq.SseqError, struct.error) as e:
        raise RomSoundError("%s %d: %s" % (s["ssar"], s["index"], e)) from None
    x = x[:max(1, int(s["seconds"] * p["rate"]))] * _gain(s)                       # (before it is cut to 16 bits: a few are louder than that)
    return resample(array("h", [max(-32768, min(32767, round(v))) for v in x.tolist()]), 1, p["rate"], p["rate"], p["channels"])


def _sdat_clip(rom, s, p, cache):
    if s["format"] == "sdat-seq":
        return _seq_clip(rom, s, p, cache)
    if s["sdat"] not in cache:
        cache[s["sdat"]] = Sdat(rom.read_file(s["sdat"]))
    sd = cache[s["sdat"]]
    if s["format"] == "sdat-strm":
        f = sd.file("strm", s["strm"])
        hint = struct.unpack_from("<H", f, 0x1C)[0] if f[:4] == b"STRM" and len(f) >= 0x1E else 32768
    else:
        f = sd.file("swar", s["swar"])
        hint = 65535
    max_frames = int(s["seconds"] * max(hint, 1)) + 1
    rate, ch, smp = strm(f, max_frames) if s["format"] == "sdat-strm" else swar_wave(f, s["wave"], max_frames)
    smp = smp[:int(s["seconds"] * rate) * ch]
    return resample(smp, ch, rate, p["rate"], p["channels"])


def _sotn_clip(src, s, p):
    """A SotN sound as the disc plays it (sotn_audio.build_clip: its events on the SPU, 44.1 kHz stereo, cut 20 ms
    after its last audible frame), at most its seconds, converted to the recipe's rate and channels."""
    from . import sotn_audio as sa
    pcm, _entry = sa.build_clip(src, s["id"], s["bank"], 0 if s["bank"] == "common" else SOTN_SERVANT_SLOT)
    smp = array("h")
    smp.frombytes(pcm[:len(pcm) - len(pcm) % 4])
    if array("h", [1]).tobytes()[0] != 1:
        smp.byteswap()
    return resample(smp[:int(s["seconds"] * sa.RATE) * 2], 2, sa.RATE, p["rate"], p["channels"])


def _pc98_clip(rom, s, p, cache):
    """A Rusty sound: 4-bit linear PCM at 16 kHz (pc98.pcm4), at most its seconds, converted to the recipe's rate and
    channels. pc98-voice: VOICES.PPL (unpacked) at the PPT row's offset and length; pc98-pps: a .PPS slot (its tone
    byte, PMD's pitch for drums, is not applied: the sample at its own rate)."""
    try:
        if s["format"] == "pc98-voice":
            key = (s["ppl"], s["ppt"])
            if key not in cache:
                ppl = pc98.unpack(rom.read_file(s["ppl"]), s["ppl"])
                cache[key] = (ppl, pc98.voice_table(rom.read_file(s["ppt"]), len(ppl), s["ppt"]))
            data, table = cache[key]
            _need(s["index"] < len(table), "%s has %d voices, no %d" % (s["ppt"], len(table), s["index"]))
        else:
            if s["pps"] not in cache:
                cache[s["pps"]] = pc98.pps_table(rom.read_file(s["pps"]), s["pps"])
            data, table = cache[s["pps"]]
        off, n, *_rest = table[s["index"]]
    except pc98.Pc98Error as e:
        raise RomSoundError(str(e)) from None
    _need(n > 0, "%s sound %d is empty" % (s.get("ppt") or s["pps"], s["index"]))
    n = min(n, int(s["seconds"] * pc98.RATE) // 2 + 1)
    smp = pc98.pcm4(data[off:off + n])[:int(s["seconds"] * pc98.RATE)]
    return resample(smp, 1, pc98.RATE, p["rate"], p["channels"])


def wav_pcm(data, what, seconds=None):
    """(interleaved PCM16 samples, channels, rate) of a RIFF WAVE of 8- or 16-bit PCM (8-bit: unsigned, made signed),
    at most `seconds` of it."""
    _need(len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE", "%s is not a RIFF WAVE" % what)
    at, fmt, body = 12, None, None
    while at + 8 <= len(data) and (fmt is None or body is None):
        cid, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        _need(at + 8 + size <= len(data) or cid == b"data", "%s: a chunk runs past the file's end" % what)
        if cid == b"fmt ":
            _need(size >= 16, "%s: its fmt chunk is short" % what)
            fmt = struct.unpack_from("<HHIIHH", data, at + 8)
        elif cid == b"data":
            body = data[at + 8:at + 8 + size]
        at += 8 + size + (size & 1)
    _need(fmt is not None and body is not None, "%s has no fmt or data chunk" % what)
    tag, ch, rate, _bps, _align, bits = fmt
    _need(tag == 1 and ch in (1, 2) and bits in (8, 16) and 1000 <= rate <= MAX_RATE,
          "%s: 8- or 16-bit PCM, mono or stereo, 1 to %d kHz, is read (format %d, %d channels, %d bits, %d Hz)" % (
              what, MAX_RATE // 1000, tag, ch, bits, rate))
    if seconds is not None:
        body = body[:int(seconds * rate) * ch * bits // 8]
    if bits == 8:
        smp = array("h", [(v - 128) << 8 for v in body])
    else:
        smp = array("h")
        smp.frombytes(body[:len(body) & ~1])
        if struct.pack("=H", 1) != b"\x01\x00":
            smp.byteswap()
    return smp[:len(smp) - len(smp) % ch], ch, rate


def _dxlib_clip(rom, s, p):
    """A DxLib game's (or a png-game's) .wav, at most its seconds, converted to the recipe's rate and channels."""
    smp, ch, rate = wav_pcm(rom.read_file(s["file"]), s["file"], s["seconds"])
    return resample(smp, ch, rate, p["rate"], p["channels"])


def _ogg_clip(rom, s, p):
    """A png-game's .ogg music: its first seconds decoded by ffmpeg, converted to the recipe's rate and channels."""
    from . import cavestory_lamulana as cslm
    try:
        wav = cslm.ogg_wav(rom.read_file(s["file"]), s["file"], s["seconds"])
    except cslm.PngGameError as e:
        raise RomSoundError(str(e)) from None
    smp, ch, rate = wav_pcm(wav, s["file"], s["seconds"])
    return resample(smp, ch, rate, p["rate"], p["channels"])


def _inti_clip(rom, s, p, cache):
    """A Curse of the Moon or Gal Guardians game's waveform, at most its seconds, converted to the recipe's rate and
    channels (Gal Guardians': the codec's tables kept with the keys of the program the source was taken from)."""
    from . import inti
    if s["file"] not in cache:
        cache[s["file"]] = rom.read_file(s["file"])
    shas = getattr(rom, "program_shas", None)
    try:
        smp, ch, rate = inti.decode_sound(cache[s["file"]], s["entry"], s["seconds"], s["file"],
                                          inti.sound_tables(shas() if callable(shas) else []))
    except inti.IntiError as e:
        raise RomSoundError(str(e)) from None
    return resample(smp, ch, rate, p["rate"], p["channels"])


def _j2me_clip(rom, s, p):
    """An Order of Shadows MIDI resource rendered (hodlib/j2me.midi_pcm), converted to the recipe's rate and channels."""
    from . import j2me
    try:
        smp, rate = j2me.midi_pcm(rom.read_file(s["file"]), "resource " + s["file"], s["seconds"])
    except j2me.J2meError as e:
        raise RomSoundError(str(e)) from None
    return resample(smp, 2, rate, p["rate"], p["channels"])


def _clip(samples, p):
    """cotm_nathan_audio.render_clips's steps after the conversion: Dana's trim (scaled to the rate), the fade."""
    ch, rate = p["channels"], p["rate"]
    if p["trim"]:
        try:
            a, b = cna.trim_bounds(samples, ch, rate)
        except cna.CotmAudioError as e:
            raise RomSoundError(str(e)) from None
        samples = samples[a * ch:b * ch]
    _need(len(samples) >= ch, "a sound is empty")
    if p["fade"]:
        cna.fade_out(samples, ch, rate)
    return samples


def _louder(samples, s):
    return samples if s["format"] == "sdat-seq" or not s.get("gain_db") else cea.apply_gain(samples, _gain(s))     # (a sequence has had its gain)


def _players(rom, of):
    """[(which player of the DS's sound archive plays it, how many that one plays at once)] of a mix's sounds; (None, None): nothing ends it."""
    from . import nds_sseq
    out, read = [], {}
    for x in of:
        if x["format"] not in ("sdat-seq", "sdat-strm"):
            out.append((None, None))
            continue
        try:
            sd = read.get(x["sdat"]) or read.setdefault(x["sdat"], nds_sseq.Sdat(rom.read_file(x["sdat"])))
            who, most = sd.effect_player(x["ssar"], x["index"]) if x["format"] == "sdat-seq" else sd.stream_player(x["strm"])
        except (nds_sseq.SseqError, struct.error) as e:
            raise RomSoundError(str(e)) from None
        out.append(((x["sdat"], x["format"], who), most))
    return out


def _mixed(of, clips, players, p):
    """The clips of a mix's sounds put together, each at its ticks."""
    ch, rate = p["channels"], p["rate"]
    begins = sorted((t, i) for i, x in enumerate(of) for t in x["at"])
    takes, busy = [], {}                                      # [where it begins, where it ends, which]; {player: those it plays}
    for t, i in begins:
        at, (who, most) = t * rate // 60, players[i]
        take = [at, at + len(clips[i]) // ch, i]
        if who is not None:
            on = busy[who] = [k for k in busy.get(who, ()) if k[1] > at]
            for k in on[:max(0, len(on) + 1 - most)]:
                k[1] = at
            on.append(take)
        takes.append(take)
    size, stop = min(int(MAX_SECONDS * rate), max(k[1] for k in takes) + int(MIX_STOP * rate)), max(1, int(MIX_STOP * rate))
    total = [0] * (size * ch)
    for at, end, i in takes:
        if end <= at:                                         # (ended by another of its own tick: never heard)
            continue
        clip = clips[i]
        for n in range(min(len(clip) // ch, end - at + stop, size - at)):
            v = 1 if n < end - at else 1 - (n - (end - at)) / stop
            for c in range(ch):
                total[(at + n) * ch + c] += clip[n * ch + c] * v
    loud = max(map(abs, total))
    down = min(1, 32767 / loud) if loud else 1
    out = array("h", [round(v * down) for v in total])
    try:
        out = out[:cna.trim_bounds(out, ch, rate)[1] * ch]    # (what is quiet before the first one stays)
    except cna.CotmAudioError as e:
        raise RomSoundError(str(e)) from None
    if p["fade"]:
        cna.fade_out(out, ch, rate)
    return out


def _with_mixes(p, rom, used):
    """sounds() where some are mixes."""
    alone = {n: s for n, s in p["sounds"].items() if s["format"] != "mix" and n in used}
    parts = {(n, i): x for n, s in p["sounds"].items() if s["format"] == "mix" and n in used for i, x in enumerate(s["of"])}
    out = sounds(dict(p, sounds=alone, banks=[{"cues": [{"sound": n} for n in alone]}]), rom) if alone else {}
    clips = sounds(dict(p, sounds=parts, trim=False, banks=[{"cues": [{"sound": n} for n in parts]}]), rom)
    for n, s in p["sounds"].items():
        if n in used and s["format"] == "mix":
            out[n] = _louder(_mixed(s["of"], [clips[n, i] for i in range(len(s["of"]))], _players(rom, s["of"]), p), s)
    return out


def sounds(p, rom):
    """{sound name: array('h') interleaved at the recipe's rate and channels, trimmed and faded}."""
    out, cache, engine = {}, {}, None
    used = {c["sound"] for b in p["banks"] for c in b["cues"]}
    if any(p["sounds"][n]["format"] == "mix" for n in used):
        return _with_mixes(p, rom, used)
    if any(p["sounds"][n]["format"] == "sotn-sound" for n in used):   # (a disc recipe: every sound is sotn-sound)
        from . import sotn_audio as sa
        try:
            src = sa.SotnSource(rom)
            try:
                return {n: _clip(_louder(_sotn_clip(src, s, p), s), p) for n, s in p["sounds"].items() if n in used}
            finally:
                src.close()
        except sa.SotnAudioError as e:
            raise RomSoundError(str(e)) from None
    rom_bytes = None
    r = ROMS[p["rom"]]
    for name, s in p["sounds"].items():
        if name not in used:
            continue
        if s["format"] == "m4a-song":
            if rom_bytes is None:
                from . import gba_m4a
                rom_bytes = rom.read_file(range_key(0, r["whole"]))
                try:
                    engine = gba_m4a.find_engine(rom_bytes, r.get("m4a_from", 0))
                except gba_m4a.M4AError as e:
                    raise RomSoundError("the ROM's m4a engine: %s" % e) from None
                _need("songs" not in r or engine.songs == r["songs"], "the ROM's m4a engine for %s has %d songs, "
                      "not %d: not that release" % (r["name"], engine.songs, r.get("songs", 0)))
            raw = _m4a_clip(rom_bytes, s, p, engine)
        elif s["format"] == "nes-sound":
            if rom_bytes is None:
                rom_bytes = rom.read_file(range_key(0, r["whole"]))
            raw = _nes_clip(rom_bytes, s, p, p["rom"])
        elif s["format"] in ("pc98-voice", "pc98-pps"):
            raw = _pc98_clip(rom, s, p, cache)
        elif s["format"] in ("dxlib-wav", "png-game-wav"):
            raw = _dxlib_clip(rom, s, p)
        elif s["format"] == "png-game-ogg":
            raw = _ogg_clip(rom, s, p)
        elif s["format"] == "j2me-midi":
            raw = _j2me_clip(rom, s, p)
        elif s["format"] == "pc-wav":   # (a WAVE, or an .ogg ffmpeg decodes: hodlib/pcgames.to_wav)
            from . import pcgames
            try:
                wav = pcgames.to_wav(rom.read_file(s["file"]), s["file"], s["seconds"])
            except pcgames.PcGameError as e:
                raise RomSoundError(str(e)) from None
            smp, ch, rate = wav_pcm(wav, s["file"], s["seconds"])
            raw = resample(smp, ch, rate, p["rate"], p["channels"])
        elif s["format"] == "inti-sound":
            raw = _inti_clip(rom, s, p, cache)
        else:
            raw = _sdat_clip(rom, s, p, cache)
        out[name] = _clip(_louder(raw, s), p)
    return out


def bank_waves(bank, clips, p):
    """[(big-endian PCM16, frames)] of one bank: each cue's sound cut (then faded again), then one gain (the bank's
    peak) times each cue's gain_db, rounded as cotm_enemy_audio.apply_gain."""
    ch, rate = p["channels"], p["rate"]
    size = sum(2 * ch * min(len(clips[c["sound"]]) // ch, int(c["cut"] * rate) if "cut" in c else 1 << 40) + 2048
               for c in bank["cues"])   # (the .xwb's payload, each wave 2048-aligned: refused before any copy)
    _need(size <= MAX_BANK_BYTES, "bank %s: about %d bytes, %d at most (the sound heap)" % (
        bank["name"], size, MAX_BANK_BYTES))
    raw = []
    for c in bank["cues"]:
        s = array("h", clips[c["sound"]])
        if "cut" in c and len(s) // ch > int(c["cut"] * rate):
            s = s[:int(c["cut"] * rate) * ch]
            cna.fade_out(s, ch, rate)
        raw.append(s)
    gain = None
    if "peak" in bank:
        loudest = max(max(abs(v) for v in s) for s in raw)
        _need(loudest > 0, "bank %s: every clip is silent" % bank["name"])
        gain = bank["peak"] / loudest
    out = []
    for c, s in zip(bank["cues"], raw):
        g = gain
        if "gain_db" in c:
            g = (1.0 if g is None else g) * 10 ** (c["gain_db"] / 20.0)
        if g is not None:
            s = cea.apply_gain(s, g)
        out.append((cna._big_endian(s), len(s) // ch))
    return out


def bank_loops(bank, waves):
    """[(loop start, loop length) in frames, or None] per cue of a simple bank: "loop": true is the whole wave, a
    {start, end} region must end inside the wave as cut (RomSoundError)."""
    out = []
    for c, (_data, frames) in zip(bank["cues"], waves):
        lp = c.get("loop")
        if lp is None:
            out.append(None)
        elif lp is True:
            out.append((0, frames))
        else:
            _need(lp["end"] <= frames, "bank %s cue %s: loop end %d is past the wave's %d frames" % (
                bank["name"], c["name"], lp["end"], frames))
            out.append((lp["start"], lp["end"] - lp["start"]))
    return out


def write_loop_bank(name, waves, cue_names, rate, channels, categories, volume, loops, near=False):
    """{name.xsb, name.xwb} for a simple bank with looping cues: the wave bank as cotm_nathan_audio.wavebank with each
    looping wave's loop region; the sound bank written by xact as sotn_audio.pack_banks writes CVHDmods' (the names
    chained, 16 empty hash buckets): a looping cue is a complex sound whose one PlayWave event loops for ever (loop
    count 255: the wave's loop region), every other cue the simple sound of the shared layout. near: as
    cotm_enemy_audio.soundbank's. Checked by reading both back."""
    from . import xact
    nears = cea._per_near(near, len(cue_names))
    vols = [cea.near_volume(volume) if n else volume for n in nears]
    rpcs = [cea.DISTANCE_RPC if n else b"" for n in nears]
    xwb = cna.wavebank(name, [w + (lp or (0, 0)) for w, lp in zip(waves, loops)], rate, channels)
    sounds, cues = [], []
    for i, (n, lp) in enumerate(zip(cue_names, loops)):
        if lp:
            sounds.append(xact.Sound(0x03 if nears[i] else 0x01, categories[i], vols[i], 0, 255, clips=[
                xact.Clip(0xB4, 0x5DC0, 0x03E8, [xact.Event.new_play_wave(i, 0, 255)])], rpc=rpcs[i]))
        else:
            sounds.append(xact.Sound(0x02 if nears[i] else 0x00, categories[i], vols[i], 0, 255, track=i,
                                     wavebank=0, rpc=rpcs[i]))
        cues.append(xact.Cue(n, i, flags=0x04))
    k = len(cue_names)
    xsb = xact.write_soundbank(xact.SoundBank(name, [name], sounds, cues, hash_heads=[0] * 16,
                                              hash_next=list(range(1, k)) + [0xFFFF]))
    sb, wb = xact.read_soundbank(xsb), xact.read_wavebank(xwb)
    _need([c.name for c in sb.cues] == list(cue_names) and len(wb.entries) == k, "bank %s: read back" % name)
    for i, (s, e, lp) in enumerate(zip(sb.sounds, wb.entries, loops)):
        _need(s.category == categories[i] and s.volume == vols[i] and s.rpc == rpcs[i], "bank %s: cue %d read back" % (name, i))
        if lp:
            pw = s.clips[0].events[0].play_wave()
            _need(s.complex and pw["track"] == i and pw["loop_count"] == 255 and
                  (e.loop_start, e.loop_length) == lp and lp[0] + lp[1] <= e.duration,
                  "bank %s: looping cue %d read back" % (name, i))
        else:
            _need(not s.complex and s.track == i and e.loop_length == 0, "bank %s: cue %d read back" % (name, i))
    return {name + ".xsb": xsb, name + ".xwb": xwb}


def write_bank(name, waves, cue_names, rate, channels, category, volume, loops=None, near=False):
    """{name.xsb, name.xwb} in the shared layout (cotm_nathan_audio.wavebank, cotm_enemy_audio.soundbank), checked.
    loops: bank_loops's list; any loop writes the bank with write_loop_bank instead."""
    if loops and any(loops):
        cats = category if isinstance(category, list) else [category] * len(cue_names)
        return write_loop_bank(name, waves, cue_names, rate, channels, cats, volume, loops, near)
    xwb = cna.wavebank(name, waves, rate, channels)
    xsb = cea.soundbank(name, cue_names, category, volume, near)
    cea.verify(xsb, xwb, cue_names, category, volume, channels, near)
    return {name + ".xsb": xsb, name + ".xwb": xwb}


def without_distance(xsb):
    """[the .xsb as write_bank made it before 2026-12-27, without the distance block], [] for another bank: what the
    sha256s in older mods name."""
    from . import xact
    try:
        sb = xact.read_soundbank(xsb, check_crc=False)
        names, cats = [c.name for c in sb.cues], [s.category for s in sb.sounds]
        if not any(s.rpc for s in sb.sounds) or len(names) != len(cats):
            return []
        vols = {cea.far_volume(s.volume) if s.rpc else s.volume for s in sb.sounds}
        if len(vols) != 1:
            return []
        volume = vols.pop()
        if not any(s.complex for s in sb.sounds):
            return [cea.soundbank(sb.name, names, cats, volume)]
        for s in sb.sounds:
            s.volume, s.rpc, s.flags = volume, b"", s.flags & 1
        return [xact.write_soundbank(sb)]
    except (ValueError, struct.error, LookupError, TypeError):
        return []


def write_cvhd_bank(name, waves, cue_names, rate, channels, categories, volumes, near=True):
    """{name.xsb, name.xwb} in CVHDmods' layout (sotn_audio.pack_banks: one complex cue a wave, the game's distance
    RPC on each sound, 16 hash buckets, the wave bank unpadded after its last wave), as the Shield Rod's and the
    Familiars' banks are made. near: one or one a cue; a cue without the distance RPC is heard everywhere, at the volume
    it has close by."""
    from . import sotn_audio as sa
    clips = [{"cue": n, "data": data, "category": c, "volume": v, "near": far}
             for n, (data, _frames), c, v, far in zip(cue_names, waves, categories, volumes,
                                                      cea._per_near(near, len(cue_names)))]
    try:
        xsb, xwb = sa.pack_banks(name, clips, rate, channels)
    except (sa.SotnAudioError, ValueError) as e:
        raise RomSoundError("bank %s: %s" % (name, e)) from None
    return {name + ".xsb": xsb, name + ".xwb": xwb}


def run(p, rom, read=None, carried_files=None):
    """{output name: bytes} of parsed params (rom: read_file over the ROM's files and ranges)."""
    _need(rom is not None, "the recipe needs its ROM")
    _need(not carried_files, "a sound recipe reads no file of the mod's")
    try:
        clips = sounds(p, rom)
        out = {}
        for b in p["banks"]:
            waves = bank_waves(b, clips, p)
            cats = [c.get("category", b["category"]) for c in b["cues"]]
            names = [c["name"] for c in b["cues"]]
            near = near_cues(b)
            if b.get("layout") == "cvhd":
                vols = [c.get("volume", b["volume"]) for c in b["cues"]]
                files = write_cvhd_bank(b["name"], waves, names, p["rate"], p["channels"], cats, vols, near)
                _need(len(files[b["name"] + ".xwb"]) <= MAX_BANK_BYTES, "bank %s: %d bytes, %d at most (the sound "
                      "heap)" % (b["name"], len(files[b["name"] + ".xwb"]), MAX_BANK_BYTES))
                if "twin" in b:
                    files.update(write_cvhd_bank(b["twin"]["name"], waves, twin_cues(b), p["rate"], p["channels"],
                                                 cats, vols, near))
                out.update(files)
                continue
            loops = bank_loops(b, waves)
            files = write_bank(b["name"], waves, names, p["rate"], p["channels"], cats, b["volume"], loops, near)
            _need(len(files[b["name"] + ".xwb"]) <= MAX_BANK_BYTES, "bank %s: %d bytes, %d at most (the sound heap)"
                  % (b["name"], len(files[b["name"] + ".xwb"]), MAX_BANK_BYTES))
            if "twin" in b:
                files.update(write_bank(b["twin"]["name"], waves, twin_cues(b), p["rate"], p["channels"], cats,
                                        b["volume"], loops, near))
            out.update(files)
    except (cna.CotmAudioError, struct.error) as e:
        raise RomSoundError(str(e)) from None
    return out
