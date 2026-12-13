"""A host character's body art and voices taken from another base character (docs/research/charhost/
CHARACTER_PARTS_DESIGN.md §3-§4): the two resource recipe kinds' runs (resrecipes "host-body-art", "host-voice-bank").
Both read only the player's own game files and make the package's copies on their PC; nothing of the game ships.

host-body-art   {"from": <character>, "host": <frame template>, "sha256": <the donor body .opd's sha256>}
    the donor's body .opd (its template's body_sprite stock path, in its module's package) and every page and palette
    it names, byte for byte, under their own names in BODY_FOLDER. The host package takes the .opd at the frame's
    placeholder (chost/p_body.opd or ch/p_body.opd) and the folder beside it; seat_names moves both to the seat's.
    sha256 pins the body version the builder's motion remaps were made for.
host-voice-bank {"from": <voiced character>, "host": <frame template>, "seat": 12-15}
    the donor's VX_ / VXJ_ banks, each cue "VX_<ABC>_<suffix>" renamed to the frame's patched cue name for the seat
    (template patch voice_cues "VX_C{seat}_"; Simon's one cue damage_cue "VX_CH{seat}_DAM" takes the donor's DAM1), the
    sound bank's own name and wave bank name and the wave bank's name set to the seat's bank name (VX_CH13). Outputs
    VX_CH.xsb, VX_CH.xwb, VXJ_CH.xsb, VXJ_CH.xwb in data/sound/ (the frame's placeholders). The Japanese cue names are
    the English ones with VXJ_ (the stock banks' form, [data]); the game's VX_ -> VXJ_ switch is [inferred].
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
        return list(o.pages), [n for _o, k, n in o.name_fields if k == "palette"][:1] or list(o.palettes[:1])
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


def body_art(p, read, mine=None):
    """host-body-art's run: {name: bytes} (BODY_FOLDER outputs). With "files" (the character's own animations, the
    mod's files in mine): those merged in by hodlib/moveart.py (a changed copy of the body, new pages and palette)."""
    files = body_files(p["from"], read)
    opd = body_path(p["from"]).rpartition("/")[2]
    if hashlib.sha256(files[opd]).hexdigest() != p["sha256"]:
        raise HostPartsError("the game's %s is another version than the one this character was made with" % opd)
    if p.get("files"):
        from . import moveart
        try:
            files, _notes = moveart.merge(files, opd, mine or {}, p["sha256"])
        except moveart.ArtError as e:
            raise HostPartsError(str(e)) from None
    return files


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
    """The donor cue name `name` renamed for the frame at the seat, or None to keep it as it is."""
    j = "VXJ_" if ja else "VX_"
    dp = j + donor_prefix[3:]
    if not name.startswith(dp):
        return None
    suffix = name[len(dp):]
    _s, pattern, one = cue_prefix(frame)
    if pattern:
        return j + pattern.replace("{seat}", str(seat))[3:] + suffix
    if one and suffix in ("DAM1", "DAM"):   # (Simon frame: only its damage cue is asked for; Simon's own is DAM)
        return j + one[1].replace("{seat}", str(seat))[3:]
    return None


def _rename_wavebank(blob, name):
    """The .xwb with its bank name (bank data + 8, 64 bytes) set to name."""
    if blob[:4] != b"DNBW":
        raise HostPartsError("not an Xbox 360 wave bank")
    off = struct.unpack_from(">I", blob, 0x0C)[0]
    b = bytearray(blob)
    b[off + 8:off + 72] = name.encode("ascii").ljust(64, b"\0")
    return bytes(b)


def voice_banks(p, read):
    """host-voice-bank's run: {VX_CH.xsb, VX_CH.xwb, VXJ_CH.xsb, VXJ_CH.xwb: bytes}."""
    from . import xact
    donor, frame, seat = _template(p["from"]), _template(p["host"]), p["seat"]
    dprefix, _p, _one = cue_prefix(donor)
    if not dprefix or not bank_name(donor, "en"):
        raise HostPartsError("%s has no voice banks" % p["from"])
    if cue_prefix(frame) == (None, None, None):
        raise HostPartsError("the %s frame plays no voices" % p["host"])
    out = {}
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
        out[stem + ".xsb"] = xact.write_soundbank(sb)
        out[stem + ".xwb"] = _rename_wavebank(xwb, new)
    return out
