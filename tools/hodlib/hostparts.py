"""A host character's body art and voices taken from another base character (docs/research/charhost/
CHARACTER_PARTS_DESIGN.md §3-§4): the two resource recipe kinds' runs (resrecipes "host-body-art", "host-voice-bank").
Both read only the player's own game files and make the package's copies on their PC; nothing of the game ships.

host-body-art   {"from": <character>, "host": <frame template>, "sha256": <the donor body .opd's sha256>}
    the donor's body .opd (its template's body_sprite stock path, in its module's package) and every page and palette
    it names, byte for byte, under their own names in BODY_FOLDER. The host package takes the .opd at the frame's
    placeholder (chost/p_body.opd or ch/p_body.opd) and the folder beside it; seat_names moves both to the seat's.
    sha256 pins the body version the builder's motion remaps were made for. "costumes" (optional): the character's own
    colours for the game's 8 costumes, the rows 0-7 of the body's palette ({"0"-"7": {"1"-"15": "rrggbb"}}, only the
    colours that differ from the donor's): the palette then gets a name of its own, which the .opd names. "mist": true
    (optional): Alucard's fog as the body's last animation, for his mist on this body (moveart.add_fog).
    The frame's module puts its position where its own body needs it: at the feet, or in the body (Alucard, Axe Armor, Maria,
    Richter). A donor drawn from another height is moved by the difference (rise), so it stands on the floor.
host-voice-bank {"from": <voiced character>, "host": <frame template>, "seat": 12-15}
    the donor's VX_ / VXJ_ banks, each cue "VX_<ABC>_<suffix>" renamed to the frame's patched cue name for the seat
    (template patch voice_cues "VX_C{seat}_"; Simon's one cue damage_cue "VX_CH{seat}_DAM" takes the donor's DAM1), and
    each numbered cue "VX_<ABC><n>_<suffix>" with its number: in a stage the game's voice play (82453960) always puts
    the player's number 1-6 before the second "_" of the name the module gives, so it asks for "VX_C131_ATK1". The
    sound bank's own name and wave bank name and the wave bank's name set to the seat's bank name (VX_CH13). Outputs
    VX_CH.xsb, VX_CH.xwb, VXJ_CH.xsb, VXJ_CH.xwb in data/sound/ (the frame's placeholders). The Japanese cue names are
    the English ones with VXJ_ (the stock banks' form, [data]); the game's VX_ -> VXJ_ switch is [inferred].
    "lines" (optional): {"<LINE>": source or null}, the lines of the frame's that are not the donor's own: a source is
    {"from": <voiced character>, "line": "<LINE>"} (another character's line; SELECT: their Character Select voice) or
    {"own": "<name>"} (a recording the mod carries, "files" {"<name>.wav": "files/..."}), null is silence. A source may
    say "heard": "near" or "everywhere".
    Who hears a line (near_line): the lines the game's characters say to everybody (names, chat, the call-outs: LOUD_RE)
    are heard all over the map, every other one fades with the distance (the distance block), also when the donor's own
    bank lacks the block (Yoko's, and the Japanese banks of Jonathan, Richter and, in part, Charlotte).
host-voice-lines {"name": "K" + 8 hex digits, "cues": {"<NAME>": source}, "files" as above}
    a bank of the character's own, for what its script plays (hod.sound) and its select voice: cues VX_<name>_<NAME> in
    VX_<name>.xsb / .xwb and the same with VXJ_ from the Japanese banks, in data/sound/. The names hold no seat.
"""
import hashlib
import os
import re
import struct
import tempfile

BODY_FOLDER = "data/opd/player/hostbody/"   # (the run's own folder; host packages take from it, never ship it there)
SOUND = "data/sound/"
VOICE_OUTPUTS = ("VX_CH.xsb", "VX_CH.xwb", "VXJ_CH.xsb", "VXJ_CH.xwb")
PAGE_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}\.(csr|col|CSR|COL|Csr|Col)\Z")
BODY_RE = re.compile(r"^[A-Za-z0-9_\-]{1,40}\.(opd|OPD)\Z")


class HostPartsError(Exception):
    pass


def _template(name):
    from . import behaviourmod
    try:
        return behaviourmod.host_template(name)
    except behaviourmod.BehaviourError as e:
        raise HostPartsError(str(e)) from None


def _patch(t, name):
    return next((x for x in t["patches"] if x.get("name") == name), None)


def package_prefix(t):
    """"dlc:NN/" for a character whose module comes from an official DLC package, "" for the base game."""
    m = re.match(r"^(dlc:\d+/)", t["module"]["path"])
    return m.group(1) if m else ""


def body_path(name):
    """The game path of a base character's body .opd ("data/..." or "dlc:NN/data/...")."""
    t = _template(name)
    p = _patch(t, "body_sprite")
    if not p:
        raise HostPartsError("%s has no body sprite in its template" % name)
    return package_prefix(t) + p["stock"]


def _read(read, path):
    """read takes paths under data/ ("opd/...") or a DLC's "dlc:NN/data/..." (resrecipes.made's hod_read)."""
    return read(path[5:] if path.startswith("data/") else path)


def opd_names(blob):
    """(pages, palettes) an .opd names (hodlib/sprites.Opd): the palette the game loads first."""
    from . import sprites
    fd, tmp = tempfile.mkstemp(suffix=".opd")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        o = sprites.Opd(tmp)
        # (the palette the game loads is the name at section 1 + 5, sprites.Opd._name_fields; the section's other
        # ".col" strings are left-over bytes of the authoring tool, "PLAY.COL" beside "C_2PLAY.COL")
        # (a name of 16 letters, as an own animation's page has, is whole only in name_fields; one it can't hold stays cut,
        # so nothing is found under it)
        pages = [n for _o, k, n in o.name_fields if k == "page"]
        return pages if len(pages) == len(o.pages) else list(o.pages), \
            [n for _o, k, n in o.name_fields if k == "palette"][:1] or list(o.palettes[:1])
    except (ValueError, IndexError, struct.error) as e:
        raise HostPartsError("the body art can't be read: %s" % e) from None
    finally:
        os.unlink(tmp)


def body_files(donor, read):
    """{file name: bytes} of the donor's body: its .opd (stock name) and the pages and palettes it names that exist
    beside it (the first palette must)."""
    path = body_path(donor)
    folder, _, opd = path.rpartition("/")
    b = _read(read, path)
    if b is None:
        raise HostPartsError("the game's %s is missing" % path)
    out = {opd: b}
    pages, pals = opd_names(b)
    for i, n in enumerate(pals):
        x = _read(read, folder + "/" + n.lower())
        if x is not None:
            out.setdefault(n, x)
        elif i == 0:
            raise HostPartsError("the game's %s/%s is missing (%s's palette)" % (folder, n, donor))
    for n in pages:
        name = n if n.lower().endswith(".csr") else n + ".csr"
        x = _read(read, folder + "/" + name.lower())
        if x is None:
            raise HostPartsError("the game's %s/%s is missing (a page of %s's body)" % (folder, name, donor))
        out.setdefault(name, x)
    bad = [n for n in out if n != opd and not PAGE_RE.match(n)]
    if bad:
        raise HostPartsError("%s's body names a file the package can't hold: %s" % (donor, bad[0]))
    return out


COSTUMES = 8   # (the costume colours of Character Select: palette rows 0-7; the sprite's byte +0x55 is the row)


def check_costumes(v):
    """A character's own costume colours, normalised: {"0"-"7": {"1"-"15": "rrggbb"}} without empty costumes (colour 0
    is transparent in every row), or None for none."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise HostPartsError("costumes: {costume 0-7: {colour 1-15: \"rrggbb\"}}")
    out = {}
    for c, cols in v.items():
        if not isinstance(c, str) or not re.fullmatch(r"[0-7]", c) or not isinstance(cols, dict):
            raise HostPartsError("costumes: costumes \"0\" to \"7\", each {colour 1-15: \"rrggbb\"}: %r" % (c,))
        for i, rgb in cols.items():
            if not isinstance(i, str) or not re.fullmatch(r"[1-9]|1[0-5]", i):
                raise HostPartsError("costumes.%s: colours \"1\" to \"15\" (0 is transparent), not %r" % (c, i))
            if not isinstance(rgb, str) or not re.fullmatch(r"[0-9a-fA-F]{6}", rgb):
                raise HostPartsError("costumes.%s.%s: a colour as \"rrggbb\", not %r" % (c, i, rgb))
        if cols:
            out[c] = {i: cols[i].lower() for i in sorted(cols, key=int)}
    return {c: out[c] for c in sorted(out)} or None


def _body_palette(files, opd):
    """(the body's OpdFile, the file name of the palette it loads, its bytes)."""
    from .scratch import csrcol, opdfile
    try:
        o = opdfile.read(files[opd])
    except opdfile.OpdError as e:
        raise HostPartsError("the body's %s can't be read: %s" % (opd, e)) from None
    name = next((n for n in files if n.lower() == o.col.lower()), None)
    if name is None or len(files[name]) != csrcol.COL_SIZE:
        raise HostPartsError("the body's palette %s is missing" % o.col)
    return o, name, files[name]


def costume_rows(files, opd):
    """The body's 8 costume rows as the game shows them: [["rrggbb" x 16] x 8]."""
    from .scratch import csrcol
    rows = csrcol.rows_rgb(_body_palette(files, opd)[2], range(COSTUMES))
    return [["%02x%02x%02x" % c[:3] for c in rows[r]] for r in range(COSTUMES)]


def with_costumes(files, opd, costumes):
    """(body_files' files with the character's own costume colours written into rows 0-7 of a copy of the palette, the
    copy's name). The game keeps palettes by file stem, so the copy is named from its own bytes and the .opd names it;
    nothing else in the .opd changes. The donor's palette leaves the folder (nothing names it any more)."""
    from .scratch import csrcol
    o, name, col = _body_palette(files, opd)
    top = csrcol.DEPTH_TOP.get(col[0x1F], 31)
    c = bytearray(col)
    for r, cols in costumes.items():
        for i, rgb in cols.items():
            at = 0x20 + (int(r) * 16 + int(i)) * 4   # (B, G, R; the fourth byte, its transparency, stays the donor's)
            c[at:at + 3] = bytes(csrcol._down(int(rgb[k:k + 2], 16), top) for k in (4, 2, 0))
    new = "c_cs%s.col" % hashlib.sha256(c).hexdigest()[:6]
    o.col = new
    out = {n: b for n, b in files.items() if n != name}
    out[opd] = o.write(check=False)   # (unchecked: some stock bodies hold frames our own writer would refuse)
    out[new] = bytes(c)
    return out, new


def body_art(p, read, mine=None):
    """host-body-art's run: {name: bytes} (BODY_FOLDER outputs). With "files" (the character's own animations, the
    mod's files in mine): those merged in by hodlib/moveart.py (a changed copy of the body, new pages and palette).
    With "costumes": the character's own costume colours (with_costumes)."""
    files = body_files(p["from"], read)
    opd = body_path(p["from"]).rpartition("/")[2]
    if hashlib.sha256(files[opd]).hexdigest() != p["sha256"]:
        raise HostPartsError("the game's %s is another version than the one this character was made with" % opd)
    return changed_body(files, opd, p["sha256"], p.get("costumes"), (mine or {}) if p.get("files") else None,
                        fog_files(p["host"], read) if p.get("mist") else None, rise(p["host"], p["from"], read))[0]


def rise(host, donor, read):
    """How many px higher the donor's body must be drawn to stand on the floor on the frame `host`: the difference of the two
    bodies' moveart.feet (B-tools-character-body-in-floor); 0 for a body from the same height."""
    return 0 if host == donor else feet(donor, read) - feet(host, read)


def feet(name, read):
    """moveart.feet of a base character's own body: how far over the floor its module has the character's position."""
    from . import moveart
    try:
        return moveart.feet(body_files(name, read), body_path(name).rpartition("/")[2])
    except moveart.ArtError as e:
        raise HostPartsError("%s: %s" % (name, e)) from None


def fog_files(host, read):
    """changed_body's fog for a character on the frame `host`: (Alucard's body files, moveart.feet of the frame's own body)."""
    from . import moveart
    try:
        return body_files("alucard", read), moveart.feet(body_files(host, read), body_path(host).rpartition("/")[2])
    except moveart.ArtError as e:
        raise _of("Mist form", "the %s frame: %s" % (host, e)) from None


def _of(part, e):
    """The error of one part of a changed body; the Character Builder names it by its .part."""
    x = HostPartsError(str(e))
    x.part = part
    return x


def changed_body(files, opd, sha, costumes=None, art=None, fog=None, up=0):
    """(files, notes): the donor's body files with the character's own costume colours and own animations (art: the
    mod's carried files, moveart.spec_files) in. Both change the palette: the merged one's name follows from both. fog:
    fog_files' pair, for Alucard's mist's fog after them (moveart.add_fog). up: rise() of the frame and the donor; first, as the
    own animations and the fog are placed from the frame's position already."""
    from . import moveart
    notes = []
    try:
        files = moveart.raised(files, opd, up)
    except moveart.ArtError as e:
        raise HostPartsError(str(e)) from None
    if costumes:
        try:
            files, new = with_costumes(files, opd, costumes)
        except HostPartsError as e:
            raise _of("costumes", e) from None
        sha += ":" + new
    if art is not None:
        try:
            files, notes = moveart.merge(files, opd, art, sha)
        except moveart.ArtError as e:
            raise _of("own animations", e) from None
        if costumes and _body_palette(files, opd)[1] != new:   # (the merged palette took its place)
            del files[new]
    if fog is not None:
        try:
            files = moveart.add_fog(files, opd, fog[0], body_path("alucard").rpartition("/")[2], fog[1])
        except moveart.ArtError as e:
            raise _of("Mist form", e) from None
    return files, notes


# ------------------------------------------------------------------------------------------------------- voices

def voiced(name):
    """Whether a base character's module names a voice bank (Getsu and Axe Armor: none)."""
    return _patch(_template(name), "voice_bank_en") is not None


def cue_prefix(t):
    """(stock prefix "VX_ALC_", the frame's pattern "VX_C{seat}_" or None, Simon's one cue (stock, value) or None)."""
    c = _patch(t, "voice_cues")
    if c:
        return c["stock"], c["value"], None
    d = _patch(t, "damage_cue")
    if d:   # (Simon: one cue, VX_CIM_DAM -> VX_CH{seat}_DAM)
        return d["stock"].rsplit("_", 1)[0] + "_", None, (d["stock"], d["value"])
    return None, None, None


def bank_name(t, lang):
    """The stock bank name of a template ("VX_ALUCARD"; lang "ja": "VXJ_ALUCARD")."""
    p = _patch(t, "voice_bank_ja" if lang == "ja" else "voice_bank_en")
    return p["stock"].replace("\\", "/").rpartition("/")[2] if p else None


def rename_cue(name, donor_prefix, frame, seat, ja):
    """The donor cue name `name` renamed for the frame at the seat, or None to keep it as it is. A name with a
    player's number ("VX_ALC3_ATK1", the one a stage plays for the third player) keeps the number."""
    j = "VXJ_" if ja else "VX_"
    m = re.match(re.escape(j + donor_prefix[3:-1]) + r"([1-6]?)_(.+)\Z", name)
    if not m:
        return None
    number, suffix = m.groups()
    _s, pattern, one = cue_prefix(frame)
    if pattern:
        new = pattern + suffix
    elif one and suffix in ("DAM1", "DAM"):   # (Simon frame: only its damage cue is asked for; Simon's own is DAM)
        new = one[1]
    else:
        return None
    tag, _, rest = new.replace("{seat}", str(seat))[3:].partition("_")
    return "%s%s%s_%s" % (j, tag, number, rest)


LINE_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,15}\Z")     # (a voice line: the cue name after "VX_<ABC>_")
OWN_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}\Z")      # (an own recording's name)
BANK_RE = re.compile(r"^K[0-9A-F]{8}\Z")             # (host-voice-lines' bank name)
OWN_RATE, OWN_SECONDS, OWN_MAX, OWN_TOTAL = 32000, 8, 32, 60   # (recordings: mono 16-bit; seconds each, count, seconds
#                                                               in all: the bank is held in memory, about 1 MB for 16 s)
OWN_BYTES = 4 << 20                                  # (one WAV file, before it is converted)
MAX_LINES = 128
SELECT_BANK = SOUND + "se_presets"                   # (the Character Select voices: VX_ALC_SELECT, VXJ_ALC_SELECT)
DISTANCE_RPC = bytes.fromhex("0017050000021f0000023f0000025f0000027f0000029f")   # (the stock voices' distance block)
# (the lines without it in EVERY stock character's bank, read from the banks 2026-12-27: said to everybody)
LOUD_RE = re.compile(r"((ALCD|CHAR|CIMO|HAMR|MAHR|JONA|JULI|MARI|RICH|SHAN|SOMA|YOKO)\d?|CHAT_\d\d|ANSWER_WAZA|START_WAZA|"
                     r"SUBTITLE\d?|TITLE|SELECT)\Z")
FRAME_LINES = {"charlotte": {"REVIV_FROM": "REVIVE_FROM", "REVIV_TO": "REVIVE_TO"}}   # (her module asks for REVIVE_)
# (a bank's odd spelling -> every other bank's: Julius's English bank, Charlotte's Japanese one)
MISSPELT = {"MAHR": "HAMR", "REVIVE_FROM": "REVIV_FROM", "REVIVE_TO": "REVIV_TO"}


def near_line(line):
    """A character's voice line fades with the distance (False: the game's characters say it to everybody)."""
    return not LOUD_RE.match(line)


def placed(volume, rpc, near):
    """(volume, distance block) of a sound that is to be near (or not), as loud close by as it was."""
    from . import cotm_enemy_audio as cea
    if near == bool(rpc):
        return volume, rpc
    if near:
        return cea.near_volume(volume), DISTANCE_RPC
    return cea.far_volume(volume), b""


def check_source(v, what):
    """A voice source, normalised: {"from", "line"}, {"own"}, each with an optional "heard", or None (silence)."""
    if v is None:
        return None
    if isinstance(v, dict) and "heard" in v:
        if v["heard"] not in ("near", "everywhere"):
            raise HostPartsError("%s: heard is \"near\" or \"everywhere\"" % what)
        return dict(check_source({k: x for k, x in v.items() if k != "heard"}, what), heard=v["heard"])
    if isinstance(v, dict) and set(v) == {"own"} and isinstance(v["own"], str) and OWN_RE.match(v["own"]):
        return {"own": v["own"]}
    if isinstance(v, dict) and set(v) == {"from", "line"} and isinstance(v["from"], str) and \
            isinstance(v["line"], str) and LINE_RE.match(v["line"]):
        try:
            ok = voiced(v["from"])
        except HostPartsError:
            ok = False
        if ok:
            return {"from": v["from"], "line": v["line"]}
    raise HostPartsError("%s: {\"from\": a voiced character, \"line\": a line of theirs}, {\"own\": a recording's name} "
                         "or null (silent)" % what)


def check_lines(v, what="lines", silence=True):
    """{line: source} checked and normalised, in name order. silence False: null is refused."""
    if not isinstance(v, dict) or len(v) > MAX_LINES:
        raise HostPartsError("%s: {line: source}, at most %d" % (what, MAX_LINES))
    out = {}
    for k, s in v.items():
        if not isinstance(k, str) or not LINE_RE.match(k):
            raise HostPartsError("%s: a line's name is capital letters, digits and _ (up to 16), not %r" % (what, k))
        out[k] = check_source(s, "%s.%s" % (what, k))
        if out[k] is None and not silence:
            raise HostPartsError("%s.%s: a source (null only silences a line of the frame's)" % (what, k))
    return {k: out[k] for k in sorted(out)}


def own_names(lines):
    """The own recordings {line: source} uses, sorted."""
    return sorted({s["own"] for s in lines.values() if s and "own" in s})


def own_wave(data, name):
    """An own recording (a WAV file's bytes) as a wave bank entry: mono 16-bit PCM at 32 kHz, big-endian."""
    from . import romsound, xact
    if not isinstance(data, (bytes, bytearray)) or len(data) > OWN_BYTES:
        raise HostPartsError("the recording %s: a WAV file of up to %d MB" % (name, OWN_BYTES >> 20))
    try:
        smp, ch, rate = romsound.wav_pcm(bytes(data), "the recording %s" % name)
        if len(smp) > OWN_SECONDS * rate * ch:
            raise HostPartsError("the recording %s is longer than %d seconds" % (name, OWN_SECONDS))
        smp = romsound.resample(smp, ch, rate, OWN_RATE, 1)
    except (ValueError, struct.error) as e:
        raise HostPartsError(str(e)) from None
    return xact.WaveEntry(xact.MiniFormat.pcm(1, OWN_RATE), struct.pack(">%dh" % len(smp), *smp), len(smp))


def _check_total(own):
    """own: {name: wave entry}: the recordings' length in all."""
    if len(own) > OWN_MAX or sum(e.duration for e in own.values()) > OWN_TOTAL * OWN_RATE:
        raise HostPartsError("own recordings: at most %d, %d seconds in all" % (OWN_MAX, OWN_TOTAL))


class _Voices:
    """The sources of one language's lines: the donors' banks read once each, the mod's recordings (mine: {name.wav:
    bytes}) converted once each. own: shared between the two languages' readers."""

    def __init__(self, read, ja, mine=None, own=None):
        self.read, self.ja, self.mine, self.banks = read, ja, mine or {}, {}
        self.own = {} if own is None else own

    def _bank(self, base):
        from . import xact
        if base not in self.banks:
            xsb, xwb = _read(self.read, base + ".xsb"), None
            if xsb is None:
                raise HostPartsError("the game's %s.xsb is missing" % base)
            try:
                sb = xact.read_soundbank(xsb, check_crc=False)
                folder = base.rpartition("/")[0] + "/"
                xwb = _read(self.read, (folder + sb.wavebank_names[0]).lower() + ".xwb") if base == SELECT_BANK else \
                    _read(self.read, base + ".xwb")
                if xwb is None:
                    raise HostPartsError("the wave bank of the game's %s is missing" % base)
                self.banks[base] = (sb, {c.name: c for c in sb.cues}, xact.read_wavebank(xwb))
            except (ValueError, struct.error, LookupError) as e:
                raise HostPartsError("the game's %s can't be read: %s" % (base, e)) from None
        return self.banks[base]

    def cue(self, donor, line):
        """(sound bank, Sound, wave bank) of a donor's line (its cue without a player's number), or None."""
        t = _template(donor)
        prefix = cue_prefix(t)[0]
        if not prefix:
            return None
        base = SELECT_BANK if line == "SELECT" else package_prefix(t) + SOUND + bank_name(t, "ja" if self.ja else "en")
        sb, cues, wb = self._bank(base)
        for n in [line] + [k for k, v in MISSPELT.items() if v == line]:
            c = cues.get(("VXJ_" if self.ja else "VX_") + prefix[3:] + n)
            s = sb.sounds[c.sound] if c is not None and c.sound is not None else None
            if s is not None and not s.complex and s.wavebank == 0 and s.track < len(wb.entries):
                return sb, s, wb
        return None

    def lines(self, donor):
        """The names of the donor's lines, in the bank's order (SELECT last)."""
        t = _template(donor)
        prefix = cue_prefix(t)[0]
        if not prefix:
            return []
        head = ("VXJ_" if self.ja else "VX_") + prefix[3:]
        _sb, cues, _wb = self._bank(package_prefix(t) + SOUND + bank_name(t, "ja" if self.ja else "en"))
        got = [MISSPELT.get(n[len(head):], n[len(head):]) for n in cues if n.startswith(head)]
        return got + (["SELECT"] if self.cue(donor, "SELECT") else [])

    def banks_name(self, donor):
        """The name wave() keys a donor's own waves by (its sound bank's, before a rename)."""
        t = _template(donor)
        return self._bank(package_prefix(t) + SOUND + bank_name(t, "ja" if self.ja else "en"))[0].name

    def wave(self, src):
        """(key, wave entry, volume, pitch, priority, distance block) of a source."""
        if "own" in src:
            n = src["own"]
            if n not in self.own:
                if n + ".wav" not in self.mine:
                    raise HostPartsError("the recording %s is missing" % n)
                self.own[n] = own_wave(self.mine[n + ".wav"], n)
                _check_total(self.own)
            return ("own", n), self.own[n], 90, 0, 0, DISTANCE_RPC
        got = self.cue(src["from"], src["line"])
        if got is None:
            raise HostPartsError("%s has no %s voice line %s" % (src["from"], "Japanese" if self.ja else "English",
                                                                 src["line"]))
        sb, s, wb = got
        return (sb.name, s.track), wb.entries[s.track], s.volume, s.pitch, s.priority, DISTANCE_RPC if s.flags & 2 else b""


def _put_line(sb, wb, at, wave, cues, near):
    """Adds cues [(name, category)] playing one wave to the bank (simple cues, before the others as the file keeps
    them). at: {wave key: track} of the waves the bank already holds. near: they fade with the distance."""
    from . import xact
    key, entry, volume, pitch, priority, rpc = wave
    volume, rpc = placed(volume, rpc, near)
    if key not in at:
        at[key] = len(wb.entries)
        wb.entries.append(entry)
    new = []
    for name, category in cues:
        sb.sounds.append(xact.Sound(2 if rpc else 0, category, volume, pitch, priority, track=at[key], rpc=rpc))
        new.append(xact.Cue(name, len(sb.sounds) - 1, flags=0x04, simple=True))
    sb.cues[:0] = new


def frame_cues(frame, seat, ja, line):
    """[(cue name, category)]: the 7 cues a frame's line has in its bank (no number: category 30, menus; the player's
    number 1-6: 24-29, stages), or [] when the frame asks for no such line (Simon's: only DAM)."""
    _s, pattern, one = cue_prefix(frame)
    if not pattern and not (one and line == "DAM"):
        return []
    tag, _, rest = (pattern + line if pattern else one[1]).replace("{seat}", str(seat))[3:].partition("_")
    return [("%s%s%s_%s" % ("VXJ_" if ja else "VX_", tag, n or "", rest), 23 + n if n else 30) for n in range(7)]


def _auto_lines(donor, host):
    """The lines a donor's own names don't give the frame: Simon's bank has one attack and one hurt voice, so on
    another frame they stand for ATK1-6 and DAM1-4."""
    if cue_prefix(_template(donor))[2] and not cue_prefix(_template(host))[2]:
        out = {"ATK%d" % i: {"from": donor, "line": "ATK"} for i in range(1, 7)}
        out.update({"DAM%d" % i: {"from": donor, "line": "DAM"} for i in range(1, 5)})
        return out
    return {}


def _near(src, line):
    return src["heard"] == "near" if "heard" in src else near_line(line)


def _place_lines(sb):
    """A copied bank's stage lines that lack the distance block get it, but for those said to everybody and the sounds
    of the music and menu categories. -> the names of the cues that got it."""
    import copy
    from .cotm_enemy_audio import PLACELESS
    users, got = {}, []
    for c in sb.cues:
        users.setdefault(c.sound, []).append(c)
    for i, cues in users.items():
        s = sb.sounds[i] if i is not None else None
        if s is None or s.flags & 0x0E or s.category in PLACELESS:
            continue
        near = [c for c in cues if near_line(re.sub(r"^VXJ?_[^_]*_", "", c.name))]
        if not near:
            continue
        if len(near) < len(cues):   # (a sound both kinds of line play: the near ones get a copy)
            s = copy.copy(s)
            sb.sounds.append(s)
            for c in near:
                c.sound = len(sb.sounds) - 1
        s.volume, s.rpc = placed(s.volume, b"", True)
        s.flags |= 2
        got += [c.name for c in near]
    return got


def near_bank(xsb):
    """(a finished sound bank's .xsb as a mod carries it, with the distance block on every stage sound that lacks it; the
    names of those cues). One with nothing to add, or that can't be read, comes back as it is."""
    from . import xact
    try:
        sb = xact.read_soundbank(xsb, check_crc=False)
        got = _place_lines(sb)
        return (xact.write_soundbank(sb), got) if got else (xsb, [])
    except (ValueError, struct.error, LookupError, TypeError):
        return xsb, []


def _voice_lines(sb, xwb, p, lines, voices, seat, ja, new):
    """The wave bank's bytes once the bank's lines (named for the frame already) are the parts' ones: each line's 7
    cues dropped and, for a source, made again on its wave."""
    from . import xact
    frame = _template(p["host"])
    wb = xact.read_wavebank(xwb)
    wb.name = new
    at = {(voices.banks_name(p["from"]), i): i for i in range(len(wb.entries))}
    for line, src in lines.items():
        cues = frame_cues(frame, seat, ja, line)
        if not cues:
            raise HostPartsError("the %s frame asks for no voice line %s" % (p["host"], line))
        drop = {n for n, _c in cues}
        sb.cues = [c for c in sb.cues if c.name not in drop]
        if src is not None:
            _put_line(sb, wb, at, voices.wave(src), cues, _near(src, line))
    return xact.write_wavebank(wb)


def voice_lines_bank(p, read, mine=None):
    """host-voice-lines' run: {VX_<name>.xsb, .xwb, VXJ_<name>.xsb, .xwb: bytes}."""
    from . import xact
    out, own = {}, {}
    for ja in (False, True):
        stem = ("VXJ_" if ja else "VX_") + p["name"]
        v = _Voices(read, ja, mine, own)
        sb = xact.SoundBank(stem, [stem], [], [])
        wb = xact.WaveBank(stem, [], flags=0x80000)
        at = {}
        for name, src in p["cues"].items():   # (SELECT plays on Character Select, the others in stages)
            w, select = v.wave(src), name == "SELECT"
            if select:   # (a menu's sound: the block dropped and the volume kept, as it always was)
                w = w[:5] + (b"",)
            _put_line(sb, wb, at, w, [("%s_%s" % (stem, name), 23 if select else 30)],
                      src.get("heard", "near") == "near" and not select)
        out[stem + ".xsb"], out[stem + ".xwb"] = xact.write_soundbank(sb), xact.write_wavebank(wb)
    return out


def voice_lines_outputs(p):
    return tuple(a + p["name"] + e for a in ("VX_", "VXJ_") for e in (".xsb", ".xwb"))


def _rename_wavebank(blob, name):
    """The .xwb with its bank name (bank data + 8, 64 bytes) set to name."""
    if blob[:4] != b"DNBW":
        raise HostPartsError("not an Xbox 360 wave bank")
    off = struct.unpack_from(">I", blob, 0x0C)[0]
    b = bytearray(blob)
    b[off + 8:off + 72] = name.encode("ascii").ljust(64, b"\0")
    return bytes(b)


def voice_banks(p, read, mine=None):
    """host-voice-bank's run: {VX_CH.xsb, VX_CH.xwb, VXJ_CH.xsb, VXJ_CH.xwb: bytes}. mine: the mod's recordings."""
    from . import xact
    donor, frame, seat = _template(p["from"]), _template(p["host"]), p["seat"]
    dprefix, _p, _one = cue_prefix(donor)
    if not dprefix or not bank_name(donor, "en"):
        raise HostPartsError("%s has no voice banks" % p["from"])
    if cue_prefix(frame) == (None, None, None):
        raise HostPartsError("the %s frame plays no voices" % p["host"])
    lines = dict(_auto_lines(p["from"], p["host"]), **(p.get("lines") or {}))
    asks = FRAME_LINES.get(p["host"], {})
    out, own = {}, {}
    for lang, stem in (("en", "VX_CH"), ("ja", "VXJ_CH")):
        src = bank_name(donor, lang)
        new = "%s%d" % (stem, seat)
        base = package_prefix(donor) + SOUND + src
        xsb, xwb = _read(read, base + ".xsb"), _read(read, base + ".xwb")
        if xsb is None or xwb is None:
            raise HostPartsError("the game's %s.xsb/.xwb is missing" % base)
        try:
            sb = xact.read_soundbank(xsb, check_crc=False)
        except (ValueError, struct.error, LookupError) as e:
            raise HostPartsError("%s.xsb can't be read: %s" % (src, e)) from None
        taken = {c.name for c in sb.cues}
        for c in sb.cues:
            n = rename_cue(c.name, dprefix, frame, seat, lang == "ja")
            if n and cue_prefix(frame)[1]:
                head, _, line = n.partition("_")[2].partition("_")
                line = MISSPELT.get(line, line)
                n = "%s_%s_%s" % (n.partition("_")[0], head, asks.get(line, line))
            if n and n != c.name:
                if n in taken:
                    raise HostPartsError("%s: two cues would be named %s" % (src, n))
                taken.discard(c.name)
                taken.add(n)
                c.name = n
        if len(sb.wavebank_names) != 1:
            raise HostPartsError("%s.xsb plays from %d wave banks (one expected)" % (src, len(sb.wavebank_names)))
        sb.wavebank_names = [new]
        sb.name = new
        _place_lines(sb)
        out[stem + ".xwb"] = _voice_lines(sb, xwb, p, lines, _Voices(read, lang == "ja", mine, own), seat,
                                          lang == "ja", new) if lines else _rename_wavebank(xwb, new)
        xact.forget_hash(sb)
        out[stem + ".xsb"] = xact.write_soundbank(sb)
    return out
