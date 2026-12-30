"""How much of the game's sound memory (the sound heap, docs/research/SOUND_HEAP.md) a set of content can need at once.

All game sound shares one heap: 16 MiB, or what the Bigger sound and object memory game mod (sound-heap) sets. Every bank is read
into it whole and costs round_up(size + 0x18, 0x800) (a 0x18-byte block header, 0x800 alignment; the addresses in a
guest dump of a running game match this exactly). What is in it during a stage:

  boot     the sound engine (0x36F80) and DHD_Sound.xgs, SE_Presets.xsb and the SE_*_Preset / VX_Enemy_Preset wave
           banks: loaded at boot and kept (0x4B5000, about 4.94 MB, with the game's own files)
  players  each player's character voices, VX_<NAME>.xsb/.xwb (or VXJ_ with Japanese voices): up to 6 players online. DLC
           character packs carry theirs (VX_YOKO, VX_JULIUS, ...)
  stage    the stage's boss voices: the game's own VX_DRA / VX_DEATH / ... (one boss a stage), a DLC level pack's
           VX_ENEMY_* (all of them, as its stage may use each)
  music    one track (BGM_*.xsb/.xwb), from the top of the heap; a player may pick any installed track for any stage

Nothing here knows how many players' voices a stage really holds (each player's character object loads its own
bank, sub_824537B8; up to 6 play online) or whether every track can play during a stage: counted naively, the game's
own files would already need more than 16 MiB with 4 players. So the estimate is relative to what is known to work:
the game and Konami's DLC on the stock heap. For each part (the heaviest track; 6 players on the heaviest character,
as each player loads its own bank; the heaviest boss bank plus the heaviest level pack's boss voices) it counts how far the content in use goes beyond the game's and the official
DLC's own, and compares that extra with the room the Bigger sound and object memory mod adds (heap - 16 MiB). A single-player
figure (boot + 1 voice + stage + track) is given as well, as an absolute number.
"""
import os
import re
import zipfile

from . import pkgnum, ziputil

HEAP_STOCK = 0x1000000
ENGINE = 0x36F80                # the XACT engine's block, the first thing the heap's setup allocates (sub_82590ED0;
                                # 0x20-aligned, the next block's 0x800 alignment rounds it the same way)
BOOT_BANKS = ("DHD_Sound.xgs", "SE_Presets.xsb", "SE_Player_Preset.xwb", "SE_Enemy_Preset.xwb",
              "SE_System_Preset.xwb", "SE_Gimmik_Preset.xwb", "VX_Enemy_Preset.xwb")
BASE_PLAYERS = {"ALUCARD", "SOMA", "JONATHAN", "CHARLOTTE", "SHANOA"}
BASE_STAGE = {"DRA", "DEATH", "ASH", "BRONEL", "PAPPET", "TRIAL_VOICE"}   # (the game's own bosses and trial voices)
MAX_PLAYERS = 6                 # (online; a stage holds a voice bank per player)
# The music known to fit the stock heap with everything else a stage holds: the largest shipped stage track (Konami's
# Music Pack 1 BGM_DLC01_05, playable on any stage: 5,138,432 + 304 bytes). The game's own files hold a larger one,
# BGM_007 (6.6 MB), which may play only where no stage is loaded, so it is not taken as proof. The music tools use the
# same reference (tools/import_music.py SHIPPED_BGM_MAX; music.music_room(mib) = 5,138,432 + (mib - 16) MiB), so the
# two agree on what fits, up to the rounding of a bank to whole 0x800 pages (2 KB at most).
SHIPPED_BGM_MAX = 5138432
MUSIC_KNOWN = 0x4E7800      # = block(5138432) + block(304)
# Konami's DLC is known to work on the stock heap whether or not this player has it: its heaviest pieces, measured
# from all 13 of its packages (block-rounded pairs): a character's voices (Maria Renard, VX_MARIA) and a level's
# boss voices together (package 3, Lord of Flies: VX(J)_ENEMY_ANFAUGLIR and _BEELZEBUB). The game's own
# pieces are measured from its files (its Charlotte voice bank, 1,521,664, is heavier than Maria's, so for voices the
# game decides in practice). (A pack's VX_ENEMY_* banks are added together although a stage may load
# fewer: that can only warn too early, never let too much through.)
OFFICIAL_VOICE = 997376
OFFICIAL_ENEMY = 43008
# Voices and boss voices this much over the references count as none: well inside the estimate's own margin (a
# chapter with clones of all three DLC bosses carries exact copies of Konami's banks, 18 KB over OFFICIAL_ENEMY).
# Music has no margin, so that it agrees with the music tools' music_room().
VOICE_MARGIN = 0x10000
DEF_RE = re.compile(r"^bgm%s_def\.dat$" % pkgnum.NUM, re.I)
# (any name: a bank a hand-made pack names oddly still takes memory, so it is counted, not skipped)
BANK_RE = re.compile(r"(?:^|/)data/sound/([^/]{1,120})\.(xsb|xwb)$", re.I)
VOICE_RE = re.compile(r"^(VXJ?)_(.+)$", re.I)


def block(size):
    """Bytes a bank of `size` bytes takes in the heap."""
    return (size + 0x18 + 0x7FF) & ~0x7FF


def _classify(files, music_pack=False, music_listed=False):
    """{name: size} of one folder's or package's banks (names without extension, with .xsb/.xwb sizes summed per
    name) -> {"music": largest track, "tracks": n, "players": {CHAR: bytes}, "stage": its VX_ENEMY_* banks together
    (the larger language), "boss": its largest single boss bank of the game's own kind (VX_DRA, ...)}."""
    pairs = {}
    for (name, _ext), size in files.items():
        pairs[name.upper()] = pairs.get(name.upper(), 0) + block(size)
    # (a music pack's banks are all music, whatever their names: its tracks are listed by name in its bgmNN_def.dat;
    # in any other package that lists music (a bgmNN_def.dat), every bank that is not a voice or effects bank)
    music = [v for k, v in pairs.items() if k.startswith("BGM_") or music_pack
             or (music_listed and not VOICE_RE.match(k) and not k.startswith("SE_"))]
    if music_pack:
        pairs = {}   # (a music pack carries music only)
    players, stage_lang = {}, {"VX": 0, "VXJ": 0}
    base_stage = 0
    for k, v in pairs.items():
        m = VOICE_RE.match(k)
        if not m or k in ("VX_ENEMY_PRESET", "VXJ_ENEMY_PRESET"):
            continue
        lang, who = m.group(1), m.group(2)
        if who.startswith("ENEMY_"):
            stage_lang[lang] += v           # (a level pack's bosses: all of its stage's)
        elif who in BASE_STAGE:
            base_stage = max(base_stage, v)  # (the game's own: one boss a stage)
        else:
            players[who] = max(players.get(who, 0), v)
    return {"music": max(music, default=0), "tracks": len(music), "players": players,
            "stage": max(stage_lang["VX"], stage_lang["VXJ"]), "boss": base_stage}


def _folder_files(folder):
    d = os.path.join(folder, "data", "sound")
    out = {}
    for f in os.listdir(d) if os.path.isdir(d) else []:
        if DEF_RE.match(f):
            out[("", "def")] = 0   # (it lists music: see _classify)
        m = re.match(r"^(.{1,120})\.(xsb|xwb)$", f, re.I)
        if m:
            try:
                out[(m.group(1), m.group(2).lower())] = os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return out


def _zip_files(path):
    out = {}
    with ziputil.SafeZip(path) as z:
        for i in z.infolist():
            name = i.filename.replace("\\", "/")
            m = BANK_RE.search(name)
            if m and not i.is_dir():
                out[(m.group(1), m.group(2).lower())] = i.file_size
            elif re.search(r"(?:^|/)data/sound/bgm%s_def\.dat$" % pkgnum.NUM, name, re.I):
                out[("", "def")] = 0   # (it lists music: see _classify)
    return out


_CACHE = {}


def measure(path, music_pack=False):
    """What one content folder (an installed package, or the game's own files) or one .hodchapter / .hodmusic file
    brings: {"music", "tracks", "players", "stage", "boss"} (see _classify; music_pack: every bank that is not a voice
    is a track). None when it can't be read. Cached by path and the banks' sizes and times."""
    try:
        st = os.stat(path)
        stamp = (st.st_size, st.st_mtime_ns)
        if os.path.isdir(path):   # (a folder: every bank's size and time, as a bank can be replaced in place)
            snd = os.path.join(path, "data", "sound")
            stamp = tuple(sorted((e.name, e.stat().st_size, e.stat().st_mtime_ns) for e in os.scandir(snd)
                                 if e.is_file())) if os.path.isdir(snd) else ()
    except OSError:
        return None
    key = (os.path.normcase(os.path.abspath(path)), stamp, music_pack)
    if key not in _CACHE:
        try:
            files = _folder_files(path) if os.path.isdir(path) else _zip_files(path)
        except (OSError, zipfile.BadZipFile, ValueError):
            return None
        if len(_CACHE) > 512:
            _CACHE.clear()
        listed = files.pop(("", "def"), None) is not None
        _CACHE[key] = _classify(files, music_pack, listed)
    return dict(_CACHE[key])


def base_tracks(game_data):
    """{CUE: bytes} of the game's own music (BGM_* banks, a pair each; the cue is named like its bank). A chapter may
    play any of them, and one larger than MUSIC_KNOWN is not known to fit with a stage: the caller counts it as that
    chapter's own music."""
    d = os.path.join(game_data, "data", "sound") if game_data else ""
    out = {}
    try:
        files = _folder_files(game_data) if os.path.isdir(d) else {}
    except OSError:
        files = {}
    for (name, _ext), size in files.items():
        if name.upper().startswith("BGM_"):
            out[name.upper()] = out.get(name.upper(), 0) + block(size)
    return out


def base(game_data):
    """The game's own files: measure() of its data/sound plus "boot" (what is loaded at boot and kept)."""
    out = measure(game_data) or {"music": 0, "tracks": 0, "players": {}, "stage": 0, "boss": 0}
    d = os.path.join(game_data, "data", "sound")
    boot = block(ENGINE)
    for f in BOOT_BANKS:
        try:
            boot += block(os.path.getsize(os.path.join(d, f)))
        except OSError:
            pass
    out["boot"] = boot
    out["players"] = {k: v for k, v in out["players"].items() if k in BASE_PLAYERS} or out["players"]
    return out


def _worst(game, parts, players):
    """{"boot", "players", "stage", "music", "total", "from": {...}} for the game plus parts, `players` voices."""
    # (players: each player's character object loads its own bank and nothing was found that skips one already
    # loaded, so `players` players on the heaviest character is the worst case. Stage: the stage's own boss bank (the
    # game's kind) and a level pack's VX_ENEMY_* banks can both be in, so the heaviest of each, added.)
    voice, boss = (0, "the game"), (game.get("boss", 0), "the game")
    enemy, music = (game["stage"], "the game"), (game["music"], "the game")
    for k, v in game["players"].items():
        voice = max(voice, (v, "the game"), key=lambda t: t[0])
    for p in parts:
        if not p:
            continue
        label = p.get("label", "")
        for v in p["players"].values():
            if v > voice[0]:
                voice = (v, label)
        if p.get("boss", 0) > boss[0]:
            boss = (p["boss"], label)
        if p["stage"] > enemy[0]:
            enemy = (p["stage"], label)
        if p["music"] > music[0]:
            music = (p["music"], label)
    pv, stage = players * voice[0], boss[0] + enemy[0]
    return {"boot": game["boot"], "players": pv, "stage": stage, "music": music[0],
            "total": game["boot"] + pv + stage + music[0],
            "from": {"music": music[1], "stage": [boss[1], enemy[1]], "players": voice[1]}}


OFFICIAL_PARTS = {"music": 0, "players": {"(Konami DLC)": OFFICIAL_VOICE}, "stage": OFFICIAL_ENEMY, "boss": 0}


def estimate(game, official, others, heap=HEAP_STOCK, players=MAX_PLAYERS):
    """game: base(); official, others: measure() of the packages, chapters and music packs in use (each may carry a
    "label"). Konami's DLC needs no special place: every package is held against the references (OFFICIAL_PARTS,
    MUSIC_KNOWN: the heaviest pieces of all of Konami's DLC), so Konami's own come out as nothing extra and a modified
    one is caught; the two lists are kept apart only for the callers' sake.
    -> {"heap", "room": heap - 16 MiB, "extra": bytes beyond the game's and the official DLC's own worst case,
        "fits": extra <= room, "single": the single-player total, "parts": {"music", "players", "stage"} extra each,
        "from": where the heaviest pieces come from}"""
    known = _worst(game, [OFFICIAL_PARTS], players)
    now = _worst(game, list(official) + list(others), players)
    # (the margin is per bank: the heaviest voice bank over its reference, before it counts for every player)
    dv, ds = now["players"] - known["players"], now["stage"] - known["stage"]
    parts = {"players": dv if dv > VOICE_MARGIN * players else 0, "stage": ds if ds > VOICE_MARGIN else 0}
    # (music: the game's and the official DLC's own tracks are known to work wherever they play; any other track is
    # held against MUSIC_KNOWN, the largest that is known to fit with a stage, as the music tools do)
    tracks = [p for p in list(official) + list(others) if p]
    top = max(tracks, key=lambda p: p["music"], default=None)
    parts["music"] = max(0, top["music"] - MUSIC_KNOWN) if top else 0
    extra = sum(parts.values())
    one = _worst(game, list(official) + list(others), 1)
    single = one["total"] - one["music"] + max(MUSIC_KNOWN, top["music"] if top else 0)   # (the track: see MUSIC_KNOWN)
    frm = dict(now["from"], music=top.get("label", "") if top and parts["music"] else "the game")
    return {"heap": heap, "room": heap - HEAP_STOCK, "extra": extra, "fits": extra <= heap - HEAP_STOCK,
            "single": single, "single_fits": single <= heap, "parts": parts, "from": frm}
