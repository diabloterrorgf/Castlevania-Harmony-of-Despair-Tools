"""The Character Builder's Voice part (T-charmods-voice; docs/research/charhost/CHARACTER_PARTS_DESIGN.md §4):

  "voice": {"from": <voiced character>,              whose whole voice the frame's own lines play (None: the frame's own)
            "lines": {"ATK1": source or null, ...},    single lines from elsewhere (null: silent)
            "own": [{"name": "shout", "wav": <base64 of a WAV file>}],      the author's recordings
            "select": source,                          the voice on Character Select
            "extra": {"ROAR": source, ...}}            lines of its own for its custom moves' events ("own:ROAR")
  source: {"from": <voiced character>, "line": "ATK3"} or {"own": "shout"} (hodlib/hostparts.check_source), each with an
  optional "heard": "near" or "everywhere" (none: as usual for that line, hostparts.near_line; an extra line: near)

A frame with voices plays "from" and "lines" itself (host-voice-bank). Getsu's and Axe Armor's frames play none: there
the script speaks (SCRIPT_LINES; "from" fills them all), from the character's own bank (host-voice-lines), which also
holds the select voice and the extra lines."""
import base64
import binascii
import hashlib
import re

SCRIPT_LINES = tuple("%s%d" % (a, i) for a, n in (("ATK", 4), ("DAM", 4), ("OUT", 2)) for i in range(1, n + 1))
HIDDEN = re.compile(r"(?:SUBTITLE\d*|TITLE|TEMP_\d+|TEST|CHAT_TEST|SELECT)\Z")   # (never heard in play, or not a line)
EXTRA_NO = re.compile(r"(?:SELECT|(?:ATK|DAM|OUT)\d+)\Z")                # (the names the same bank uses for the others)
OWN_CUE = "own:"                       # (a custom move's event cue naming an extra line)
ORDER = ("ATK", "DAM", "OUT", "RECOVER", "PROVOC", "CONDITION", "FINISH", "WAZA", "START_WAZA", "ANSWER_WAZA", "ETC",
         "WARP", "REVIV", "CHAT", "SONG")
KEYS = ("from", "lines", "own", "select", "extra")


class VoiceError(Exception):
    pass


def _mute(frame):
    from hodlib import hostparts as hp
    return hp.cue_prefix(hp._template(frame)) == (None, None, None)


def line_order(n):
    """The lines as the page lists them: attacks, hurts, deaths, the skills, then the rest (partners' names last)."""
    g = next((i for i, o in enumerate(ORDER) if n.startswith(o)), len(ORDER))
    return g, n


def _sources(v):
    """Every source of a checked voice part: {what: source}."""
    out = dict(v.get("lines") or {})
    out.update({"extra " + k: s for k, s in (v.get("extra") or {}).items()})
    if v.get("select"):
        out["the select voice"] = v["select"]
    return out


def _check_own(v):
    from hodlib import hostparts as hp
    if not isinstance(v, list) or len(v) > hp.OWN_MAX:
        raise VoiceError("voice.own: a list of up to %d recordings" % hp.OWN_MAX)
    out = []
    for i, a in enumerate(v):
        if not isinstance(a, dict) or set(a) - {"name", "wav"} or not isinstance(a.get("name"), str) or \
                not hp.OWN_RE.match(a["name"]):
            raise VoiceError("voice.own[%d]: {\"name\": a-z, 0-9 and _ (up to 24, a letter first), \"wav\"}" % i)
        if any(o["name"] == a["name"] for o in out):
            raise VoiceError("voice.own: two recordings are named %s" % a["name"])
        try:
            raw = base64.b64decode(a.get("wav") or "", validate=True)
        except (ValueError, TypeError, binascii.Error):
            raise VoiceError("the recording %s: wav is not base64 text" % a["name"]) from None
        if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE" or len(raw) > hp.OWN_BYTES:
            raise VoiceError("the recording %s: a WAV file of up to %d MB" % (a["name"], hp.OWN_BYTES >> 20))
        out.append({"name": a["name"], "wav": a["wav"]})
    return out


def check(v, frame, characters):
    """The parts' "voice", normalised: {"from"} and the other keys only when they hold something. Raises VoiceError."""
    from hodlib import hostparts as hp
    v = v or {}
    if not isinstance(v, dict) or set(v) - set(KEYS):
        raise VoiceError("voice: {\"from\": a voiced character, \"lines\", \"own\", \"select\", \"extra\"} or none")
    mute, vf = _mute(frame), v.get("from")
    if vf is not None and (vf not in characters or not hp.voiced(vf)):
        raise VoiceError("voice.from: one of %s" % ", ".join(c for c in characters if hp.voiced(c)))
    out = {"from": vf if vf is not None or mute else frame}
    try:
        lines = hp.check_lines(v.get("lines") or {}, "voice.lines")
        extra = hp.check_lines(v.get("extra") or {}, "voice.extra", silence=False)
        select = hp.check_source(v.get("select"), "voice.select")
    except hp.HostPartsError as e:
        raise VoiceError(str(e)) from None
    for n in lines:
        if mute and n not in SCRIPT_LINES:
            raise VoiceError("voice.lines: this frame has no voices of its own; its script speaks %s, not %s" % (
                ", ".join(SCRIPT_LINES), n))
    for n in extra:
        if EXTRA_NO.match(n):
            raise VoiceError("voice.extra: %s is a line's own name: pick another" % n)
    own = _check_own(v.get("own") or [])
    for k, x in (("lines", lines), ("own", own), ("select", select), ("extra", extra)):
        if x:
            out[k] = x
    have = {a["name"] for a in own}
    for what, s in _sources(out).items():
        if s and "own" in s and s["own"] not in have:
            raise VoiceError("voice: %s plays the recording %s, which the recordings' list lacks" % (what, s["own"]))
    return out


# ------------------------------------------------------------------------------------------------- custom moves' cues

def _cues(moves):
    """(move, event) of every custom move event that names an extra line."""
    for m in moves:
        for n in m["custom"]["model"]["nodes"] if "custom" in m else ():
            for e in n["tracks"]["events"]:
                if str(e.get("cue", "")).startswith(OWN_CUE):
                    yield m, e


def check_moves(voice, moves):
    for m, e in _cues(moves):
        if e["cue"][len(OWN_CUE):] not in (voice.get("extra") or {}):
            raise VoiceError("%s: its event plays the extra voice line %s, which the Voice part lacks" % (
                m["custom"]["name"], e["cue"][len(OWN_CUE):]))


def with_cues(moves, name):
    """The moves with their extra lines' cues as the character's own bank names them."""
    import copy
    out = copy.deepcopy(moves)
    for _m, e in _cues(out):
        e["cue"] = "VX_%s_%s" % (name, e["cue"][len(OWN_CUE):])
    return out


# ------------------------------------------------------------------------------------------------------- the build

def bank(char_uuid):
    """The character's own bank's name (hostparts.BANK_RE): the same at every build of the character."""
    return "K" + hashlib.sha256(char_uuid.encode()).hexdigest()[:8].upper()


def frame_lines(frame, read):
    """The voice lines the frame asks for, as the parts name them (read: charbuild.game_reader's)."""
    from hodlib import hostparts as hp, xexclone
    t = hp._template(frame)
    if _mute(frame):
        return list(SCRIPT_LINES)
    c = hp._patch(t, "voice_cues")
    if not c:
        return ["DAM"]   # (Simon: his damage cue alone)
    raw = read(t["module"]["path"])
    if raw is None or hashlib.sha256(raw).hexdigest() != t["module"]["sha256"]:
        raise VoiceError("the game's %s is missing or another version" % t["module"]["path"])
    img = xexclone.unpack_bytes(raw, t["module"]["file"])
    out = set()
    for r in c["rvas"]:
        r = int(r, 0) if isinstance(r, str) else r
        s = img[r:img.index(b"\0", r)].decode("ascii", "replace")
        if s.startswith(c["stock"]):
            out.add(s[len(c["stock"]):])
    return sorted((n for n in out if not HIDDEN.match(n)), key=line_order)


def view(frame, read, under, characters):
    """What the page's Voice section offers: {"lines": the frame's, "donors": {character: its lines (SELECT last)},
    "missing": [characters whose voice files the game lacks], "everybody": [the lines that are heard all over the map
    unless their source says otherwise]}."""
    from hodlib import hostparts as hp
    if frame not in characters:
        raise VoiceError("frame: one of %s" % ", ".join(characters))
    out = {"lines": frame_lines(frame, read), "donors": {}, "missing": [], "script": _mute(frame)}
    en, ja = hp._Voices(under, False), hp._Voices(under, True)
    for c in characters:
        if not hp.voiced(c):
            continue
        try:
            both = set(en.lines(c)) & set(ja.lines(c))
        except hp.HostPartsError:
            out["missing"].append(c)
            continue
        out["donors"][c] = sorted((n for n in both if not HIDDEN.match(n)), key=line_order) + \
            (["SELECT"] if "SELECT" in both else [])
    out["everybody"] = sorted(n for n in set(out["lines"]).union(*out["donors"].values()) if not hp.near_line(n))
    return out


def script_sources(voice):
    """{line: source} a frame without voices speaks by script: the donor's lines, the single lines over them."""
    vf, out = voice["from"], {}
    if vf == "simon":   # (his bank: one attack and one hurt voice)
        out = {"ATK1": {"from": vf, "line": "ATK"}, "DAM1": {"from": vf, "line": "DAM"}}
    elif vf:
        out = {n: {"from": vf, "line": n} for n in SCRIPT_LINES}
    out.update(voice.get("lines") or {})
    return {n: s for n, s in out.items() if s is not None}


def build(p, slug, read, under):
    """The voice's pieces for the format 2 mod of the checked parts: {"art": [its recipes], "keys": the character's
    "voice" and "select_voice", "sounds": the mod's, "files": {zip name: bytes}, "name": its own bank's name or None,
    "script": [the lines its script speaks], "notes"}."""
    from hodlib import hostparts as hp, sharedchars
    v, frame, notes = p["voice"], p["frame"], []
    mute, lines, extra, select = _mute(frame), v.get("lines") or {}, v.get("extra") or {}, v.get("select")
    wav = {a["name"]: base64.b64decode(a["wav"]) for a in v.get("own") or []}
    out = {"art": [], "keys": {}, "sounds": [], "files": {}, "name": None, "script": [], "notes": notes}

    def carried(srcs):   # (the recordings a recipe uses: its "files", and their bytes)
        own = hp.own_names(srcs)
        files = {n + ".wav": "files/%s/voice/%s.wav" % (slug, n) for n in own}
        out["files"].update({files[n + ".wav"]: wav[n] for n in own})
        return ({"files": files} if files else {}), {n + ".wav": wav[n] for n in own}
    try:
        if v["from"] and not mute:
            vb = {"from": v["from"], "host": frame}
            if lines:
                asked = frame_lines(frame, read)
                for n in lines:
                    if n not in asked:
                        raise VoiceError("the %s frame asks for no voice line %s (it has %s)" % (
                            frame, n, ", ".join(asked)))
                fl, mine = carried(lines)
                vb.update({"lines": lines}, **fl)
                hp.voice_banks(dict(vb, seat=sharedchars.SEAT), under, mine)   # (here too, on the author's PC: it refuses what the player's would)
            out["art"].append({"id": "voice", "kind": "host-voice-bank", "params": vb})
            out["keys"]["voice"] = {"art": "voice"}
        cues = dict(extra)
        if mute:
            cues.update(script_sources(v))
            out["script"] = sorted(n for n in cues if n in SCRIPT_LINES)
        if select:
            cues["SELECT"] = select
        if cues:
            out["name"] = bank(p["uuids"][1])
            fl, mine = carried(cues)
            vl = dict({"name": out["name"], "cues": {k: cues[k] for k in sorted(cues)}}, **fl)
            hp.voice_lines_bank(vl, under, mine)
            out["art"].append({"id": "lines", "kind": "host-voice-lines", "params": vl})
            if select:   # (the menus play it from the package: no script loads its bank)
                out["keys"]["select_voice"] = {"art": "lines"}
            if extra or out["script"]:
                out["sounds"] = [{"id": "voice", "art": "lines"}]
                notes.append("its own sound bank (%s): OpenHoD builds from before 2026-12-20 take 16 of all game mods together" % (
                    ", ".join(x for x, on in (("extra lines", extra), ("the voices its script speaks", out["script"])) if on)))
    except hp.HostPartsError as e:
        raise VoiceError("voice: %s" % e) from None
    left = sorted(n for n in wav if "files/%s/voice/%s.wav" % (slug, n) not in out["files"])
    if left:
        notes.append("recordings no voice line uses are left out: %s" % ", ".join(left))
    if out["script"]:
        notes.append("the frame has no voices of its own: its script speaks when it attacks, is hurt or dies")
    return out


def lua(vo, slug, extra):
    """The script lines of build()'s result: its bank loaded for the extra lines and the script's voices, and what a
    frame without voices says. "" when its script needs none."""
    if not vo["name"] or not (extra or vo["script"]):
        return ""
    out = ("-- its own sound bank (Build a character, Voice); the game takes the VXJ_ twin for Japanese voices\n"
           "local bank = (hod.data(\"assets\") or {}).sounds\n"
           "bank = bank and bank.voice\n"
           "if bank then hod.sound_bank(bank.xsb, bank.xwb) end\n")
    by = {k: ["VX_%s_%s" % (vo["name"], n) for n in vo["script"] if n.startswith(k)] for k in ("ATK", "DAM", "OUT")}
    if not vo["script"]:
        return out
    out += ("-- this frame plays no voices of its own: the script says them\n"
            "local function say(p, cues) hod.sound(cues[hod.rand_int(1, #cues)], p.x, p.y) end\n")
    # (every handler has the character filter, so the script means the same in api 1 and api 2: hodlib/apiboth.py.
    #  hod.sound plays nothing inside attack and hurt, where the engine can make no game call: they only note the line, and
    #  after_update, which comes in the same frame or the next one, says it)
    by = {k: x for k, x in by.items() if x}
    out += "".join("local %s = {%s}\n" % (k, _list(x)) for k, x in by.items())
    if "ATK" in by:   # (the event comes once per hit box built, many times a swing: one voice for hits close together)
        out += ("hod.on(\"attack\", function(p)\n"
                "  local v = hod.vars(p)\n"
                "  local now = v.voice_t or 0\n"
                "  local new = not v.voice_hit or now - v.voice_hit > 0.25\n"
                "  v.voice_hit = now\n"
                "  if new and not v.voice_say then v.voice_say = \"ATK\" end\n"
                "end, {filter = {character = \"%s\"}})\n") % slug
    if "DAM" in by:   # (last in the chain: a hit another mod cancels says nothing; a deadly one is the death line's)
        out += ("hod.on(\"hurt\", function(p, _, amount)\n"
                "  local hp = p.hp\n"
                "  if amount > 0 and not (hp and amount >= hp) then hod.vars(p).voice_say = \"DAM\" end\n"
                "end, {filter = {character = \"%s\"}, order = 100})\n") % slug
    # (the death event has no character filter: this is the engine's own rule for it, HP from above 0 to 0 or below)
    out += ("hod.on(\"after_update\", function(p, dt)\n"
            "  local v, hp = hod.vars(p), p.hp\n"
            "  v.voice_t = (v.voice_t or 0) + dt\n"
            "  local what = v.voice_say\n"
            "  v.voice_say = nil\n"
            "  if hp then\n"
            "    if v.voice_hp and v.voice_hp > 0 and hp <= 0 then what = \"OUT\" end\n"
            "    v.voice_hp = hp\n"
            "  end\n")
    out += "".join("  if what == \"%s\" then say(p, %s) end\n" % (k, k) for k in by)
    out += "end, {filter = {character = \"%s\"}})\n" % slug
    return out


def _list(cues):
    return ", ".join("\"%s\"" % c for c in cues)
