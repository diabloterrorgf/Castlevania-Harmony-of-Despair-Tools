"""The "own" custom-enemy kind: an enemy made from scratch, packaged like official DLC.

A level's custom enemy {"id", "base": "own", "name", "desc", "bestiary", stats..., "own": {"name": "DLL_Xxxxx",
"image_base": "0x87F00000"}} has no base enemy and needs no DLC: every file is the author's own.

  build   the enemy's files go to the module store, projects/enemymods/<name>/ (as clones' builds do):
          own/own.json (what was built), own/<name>.xex (our XEX: real PowerPC, hodlib/scratch/guestlib.py),
          own/sprites/ (p_/f_/c_ files with game-wide unique stems), own/portrait.dds; and the host libraries for
          each recomp in <name>/<profile>/ (hodlib/enemymodule.build: the recomp's codegen + compile, as for clones).
  stage   a built level carries it in data/enemy/own/<name lower-case>/ (not where the game looks, so a .hodchapter
          keeps it: customenemies.generated() leaves those official paths out of a share) and the host libraries in
          hodmods/<profile>/ (the HoD proxy registers them: enemyproxy, unchanged).
  finalize on install (customenemies.finalize), like a clone: its name gets the package's case flip, the XEX goes to
          dll/enemy/<game name>.dll, its sprites to data/enemy/<name>/ (the path its s92 names; the exe puts the
          package drive in front), its record (records.py defaults + its stats) into EnemyParamNN.dat, its portrait to
          data/enemy/dictionary/enemy_<index>.dds, its name and text into the package's text groups 9 and 10.
"""
import hashlib
import json
import os
import re
import shutil
import struct
import time

from .. import customenemies as ce
from .. import identity, modulelib, safejson
from ..relocmodule import runs_anywhere
from . import records

OWN_BASE = ce.OWN_BASE   # "own"
FORMAT = 1
STAGE_DIR = "data/enemy/own"


def store(name, root=None):
    return os.path.join(ce.module_store(root), name, "own")


SHOTS = 64                     # (M5) its own projectiles at most; the game has no limit of its own
SHOT_TYPE = 11                 # (M5) the shot registry's category of an own enemy's shot module (CotM's too)
SHOT_ID0 = 0x6000              # its id where its modules have guest addresses: 0x6000 + a slot number (shot_address)
SHOT_ID_MIN, SHOT_ID_END = 0x10000, 0x80000000   # else from its uuid (shot_id): above every number of the game, its DLC
#                                and the mods; the game keeps and compares all 32 bits (sub_82486AB0, sub_82252A68)
SHOT_NAME_RE = re.compile(r"[a-z0-9][a-z0-9 ]{0,14}\Z")


def shot_key(image_base):
    """(M5) The registry key (type, id) of the shot module of the own enemy at image_base."""
    from ..enemyclone import slot_index   # (0-63: slots 0-31 keep the ids they always had, 32-63 follow them)
    return SHOT_TYPE, SHOT_ID0 + slot_index(image_base)


def shot_id(uid):
    """The id of the shot module of the own enemy whose uuid is uid: the same on every PC."""
    h = hashlib.sha256(b"openhod own shots\0" + identity.parse(uid).encode("ascii")).digest()
    return SHOT_ID_MIN + int.from_bytes(h[:8], "big") % (SHOT_ID_END - SHOT_ID_MIN)


def is_shot_id(v):
    return isinstance(v, int) and not isinstance(v, bool) and SHOT_ID_MIN <= v < SHOT_ID_END


def own_key(own):
    """The registry key (type, id) of an own enemy's shots: the id it was given from its uuid, else its address's."""
    return (SHOT_TYPE, own["shot_id"]) if own.get("shot_id") is not None else shot_key(shot_address(own))


def shot_file_base(own):
    """The image base the file of its shot module is stored at (int; customenemies.clone_base)."""
    return ce.clone_base({"image_base": own.get("shot_base")})


def shot_address(own):
    """The guest address an own enemy's shot id is made from (shot_key): its own when it names one, else its shot module's
    (given with its first projectile, enemylib.save; a level's entry doesn't say it, and needs no id)."""
    return ce.clone_base(own if own.get("image_base") is not None else {"image_base": own.get("shot_base")})


def shot_module_name(name):
    """(M5) dll/shot/<this>.dll: "dllshot" (the boot scan takes every package file whose name holds it) + its letters."""
    return "dllshot" + name[4:]


def staged_name(rel):
    """(M5) A store file's name in a package's data/enemy/own/<name>/: the shot module's XEX (dllshotXxxxx.xex) is
    carried as shotXxxxx.xex. The game's boot scan loads EVERY package file whose name contains "dllshot" (a
    case-sensitive find, ENEMY_AI.md §2.3) as a shot module; the store copy, a real XEX at the shot module's address
    but registered under no module name, crashed the game at boot ("Call to invalid or unregistered function", game
    test 2026-11-30). The host libraries' names (harmonyrecomp_dllshot..., .json) are tried too but refused by the
    loader as not XEX ("Unknown module magic"), harmlessly. Everything else keeps its name."""
    d, _, fn = rel.rpartition("/")
    if SHOT_XEX_RE.match(fn):
        fn = "shot" + fn[len("dllshot"):]
    return (d + "/" + fn) if d else fn


def stored_name(rel):
    """staged_name's other way: the name in the store of a file in a package's data/enemy/own/<name>/."""
    d, _, fn = rel.rpartition("/")
    if re.fullmatch(r"shot[A-Za-z0-9]{5}\.xex", fn):
        fn = "dll" + fn
    return (d + "/" + fn) if d else fn


def own_shots(names, own):
    """{name: (type, id)} of an own enemy's shots, in shot-index order (enemyai.compile_script's own_shots)."""
    key = own_key(own)
    return {n: key for n in names or ()}


def clean(label, own, sounds=()):
    """The "own" part of a level's custom enemy, checked -> {"name", "image_base"} (no image_base when it names none:
    customenemies.clone_base; + "shots": its own projectiles' names, M5, when it has any; + "boss": True when it is a
    boss; + "def": scriptenemies.clean, with sounds, its sounds' names). Raises CustomEnemyError."""
    from ..enemyclone import is_slot
    if not isinstance(own, dict):
        raise ce.CustomEnemyError("%s: damaged data of an enemy made from scratch" % label)
    name = str(own.get("name", ""))
    ib = own.get("image_base")
    ib = int(ib, 16) if isinstance(ib, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", ib) else ib
    if not ce.clone_letters_ok(name):
        raise ce.CustomEnemyError("%s: bad game name %r for an enemy made from scratch" % (label, name[:20]))
    if ib is not None and not is_slot(ib):
        raise ce.CustomEnemyError("%s: bad guest address for its module" % label)
    out = {"name": name} if ib is None else {"name": name, "image_base": ib}
    sh = own.get("shots")
    if sh:   # (names only here: the shots themselves are in the enemy's build)
        names = [s.get("name") if isinstance(s, dict) else s for s in sh] if isinstance(sh, list) else None
        if not names or len(names) > SHOTS or len(set(names)) != len(names) or \
                not all(isinstance(n, str) and SHOT_NAME_RE.match(n) for n in names):
            raise ce.CustomEnemyError("%s: damaged projectiles of its own" % label)
        out["shots"] = names
    if own.get("boss") is not None and not isinstance(own["boss"], bool):
        raise ce.CustomEnemyError("%s: damaged boss setting" % label)
    if own.get("boss"):
        out["boss"] = True
    if own.get("thing") is True:   # (a thing to pick up, throw and break: hodlib/things.py)
        out["thing"] = True
    if own.get("def") is not None:   # (the whole enemy as data and script: hodlib/scriptenemies.py)
        from .. import scriptenemies
        out["def"] = scriptenemies.clean(label, own["def"], out, sounds)
    return out


def check_ai(label, ai, shots=None, sounds=None):
    """(M3) An own enemy's AI checked (aicomp.check_ai: no projectiles but its own, M5: shots = own_shots(...); no
    "extend") -> the clean AI, or None for "original" (its built-in behaviour). Raises CustomEnemyError."""
    from .. import enemyai
    from . import aicomp
    try:
        clean, _, blob = aicomp.check_ai(ai, shots, sounds)
    except enemyai.ScriptError as ex:
        raise ce.CustomEnemyError("%s: its AI has a problem (%s): fix it in the Enemy Maker" % (label, ex))
    return clean if blob is not None else None


def ai_sha(ai):
    """The SHA-256 of a clean AI (None: no AI), which a build records and a level's entry must match."""
    if not ai:
        return None
    return hashlib.sha256(json.dumps(ai, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def build_xex(spec, image_base):
    """(M3) The enemy's XEX from its spec (guestlib + walker + ailib/aicomp), checked. -> (xex, info, how)."""
    from . import guestlib, xexcheck, xexwrite
    m, how = guestlib.build(spec)
    xex, info = xexwrite.write(m, image_base, spec.name + ".dll")
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    if probs:
        raise ce.CustomEnemyError("%s: its module failed the XEX check: %s" % (spec.name, probs[:3]))
    return xex, info, how


def images_elsewhere(spec, image_base, shot=None):
    """(its XEX, its shot module's or None) made at another base each (relocmodule.other_base): what a library that runs
    at any address is built from beside the stored ones (build_modules' reloc). shot: as build_enemy's."""
    from .. import relocmodule
    from . import shotlib
    return (build_xex(spec, relocmodule.other_base(image_base))[0],
            shotlib.build_xex(shot[0], relocmodule.other_base(shot[1]))[0] if shot else None)


def build_enemy(name, image_base, spec, sprites, portrait=None, ai=None, extra=None, modules=("dojutsu", "harmonyrecomp"),
                log=print, root=None, build_profile=None, shots=None, shot=None, sounds=None, fill=None):
    """(M3) Build an own enemy whole: its AI (an Enemy Maker AI description: compiled into the XEX, which must be the
    spec's program), the XEX, the store (own.json records the AI and its SHA-256), and its host libraries for each
    profile (each records the XEX it was built from). shot: (M5) None or (shotlib.ShotSpec, its guest address): its
    own shot module, stored and built beside it. fill: write_store's. -> (store folder, xex, info)."""
    from . import aicomp
    clean = check_ai(name, ai, shots, sounds) if ai else None
    if clean:
        prog = aicomp.compile(clean, own_shots=shots, sounds=sounds)
        if spec.ai is None or spec.ai.blob != prog.blob:
            raise ce.CustomEnemyError("%s: its spec does not carry this AI's compiled program" % name)
    elif spec.ai is not None:
        raise ce.CustomEnemyError("%s: its spec has an AI but none was given to record" % name)
    xex, info, _ = build_xex(spec, image_base)
    more = dict(extra or {}, ai=clean, ai_sha256=ai_sha(clean))
    shot_xex = None
    if shot:
        from . import shotlib
        sspec, sbase = shot
        if not spec.shots or (spec.shots["type"], spec.shots["id"]) != (sspec.type, sspec.id) or \
                sspec.name != shot_module_name(name) or \
                not _key_ok(sspec.type, sspec.id, image_base, sbase):
            raise ce.CustomEnemyError("%s: its shots and its shot module disagree" % name)
        try:
            shot_xex = shotlib.build_xex(sspec, sbase)[0]
        except shotlib.ShotError as ex:
            raise ce.CustomEnemyError("%s: %s" % (name, ex))
        more["shot"] = {"name": sspec.name, "image_base": "0x%08X" % sbase, "xex": sspec.name + ".xex",
                        "type": sspec.type, "id": sspec.id}
        if not is_shot_id(sspec.id):
            more["shot_base"] = "0x%08X" % sbase
    elif spec.shots:
        raise ce.CustomEnemyError("%s: its AI shoots but it has no shot module" % name)
    d = write_store(name, image_base, xex, sprites, portrait, root=root, extra=more, shot_xex=shot_xex, fill=fill)
    for prof in modules:
        t = time.time()
        if build_profile:
            build_profile(prof, log, name, image_base)
        else:
            build_modules(name, image_base, (prof,), root=root, log=log)
        log("%s: built in %.1f s" % (prof, time.time() - t))
    return d, xex, info


MAX_MOVES = 200000


def record_moves(folder, elsewhere):
    """Write into a store's own.json which places of its XEX (and its shot module's) hold its address ("moves": {file: the
    gaps between them}), read off images_elsewhere's pair: with it, another PC builds OpenHoD's library, which runs at any
    address, from the shared build alone."""
    from .. import relocmodule
    info, moves = read_store(folder), {}
    sh = shot_of(info)
    for fn, other in ((info["xex"], elsewhere[0]), (sh["xex"] if sh else None, elsewhere[1])):
        if fn and other:
            with open(os.path.join(folder, fn), "rb") as f:
                s = relocmodule.reloc(f.read(), bytes(other)).sites
            moves[fn] = [b - a for a, b in zip([0] + s, s)]
    info["moves"] = moves
    tmp = os.path.join(folder, "own.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(info, f, separators=(",", ":"))
    os.replace(tmp, os.path.join(folder, "own.json"))


def has_moves(info):
    """Whether a build record says how its modules move (record_moves; a build of older tools doesn't)."""
    m, sh = info.get("moves"), shot_of(info)
    return isinstance(m, dict) and str(info.get("xex")) in m and (not sh or sh["xex"] in m)


def moved(folder):
    """images_elsewhere's pair for a stored build, from its record of moves; None without one. Raises CustomEnemyError for
    one that doesn't fit its files."""
    import itertools

    from .. import relocmodule
    info = read_store(folder)
    if not has_moves(info):
        return None
    out, sh = [], shot_of(info)
    for fn in (info["xex"], sh["xex"] if sh else None):
        if fn is None:
            out.append(None)
            continue
        with open(os.path.join(folder, fn), "rb") as f:
            xex = f.read()
        try:
            r = relocmodule.from_sites(xex, list(itertools.accumulate(info["moves"][fn])))
            out.append(relocmodule.move(xex, r, relocmodule.other_base(r.base)))
        except (relocmodule.RelocError, struct.error, IndexError) as ex:
            raise ce.CustomEnemyError("its build record doesn't fit its build (%s)" % ex)
    return tuple(out)


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_store(name, image_base, xex, sprites, portrait=None, root=None, extra=None, shot_xex=None, fill=None):
    """Put a built enemy's files in the store. sprites: {file name: bytes}; portrait: DDS bytes or None; shot_xex:
    (M5) its shot module's XEX (extra["shot"] names it). fill(folder): writes what else belongs in it. The folder is
    written whole beside the store, then takes its place: a build that fails leaves the one that was there. -> the
    store folder."""
    d = store(name, root)
    tag = os.urandom(3).hex()
    tmp, old = "%s.%s.tmp" % (d, tag), "%s.%s.old" % (d, tag)
    try:
        _write_store(tmp, name, image_base, xex, sprites, portrait, extra, shot_xex)
        if fill:
            fill(tmp)
        if os.path.isdir(d):
            ce._swap(d, old)
        try:
            ce._swap(tmp, d)
        except OSError:
            if os.path.isdir(old):
                ce._swap(old, d)
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
    sweep_store(name, root)
    return d


STAGED_HOURS = 2   # (a store is written in seconds: an older .tmp is a dead build's)


def sweep_store(name, root=None):
    """Remove what earlier builds left beside an enemy's store: own.<hex>.old (a file in it was in use) once there is a store
    (without one it is the only good build), own.<hex>.tmp (the build died) after STAGED_HOURS."""
    d = store(name, root)
    folder = os.path.dirname(d)
    for n in os.listdir(folder) if os.path.isdir(folder) else []:
        m = re.fullmatch(r"own\.[0-9a-f]{6}\.(old|tmp)", n)
        p = os.path.join(folder, n)
        try:
            if m and (os.path.isdir(d) if m.group(1) == "old" else time.time() - os.path.getmtime(p) > STAGED_HOURS * 3600):
                shutil.rmtree(p, ignore_errors=True)
        except OSError:   # (gone meanwhile)
            pass


def _write_store(d, name, image_base, xex, sprites, portrait, extra, shot_xex):
    os.makedirs(os.path.join(d, "sprites"))
    with open(os.path.join(d, name + ".xex"), "wb") as f:
        f.write(xex)
    for fn, b in sorted(sprites.items()):
        if not re.fullmatch(r"[pfc]_[a-z0-9_]{1,12}\.(opd|csr|col)", fn):
            raise ce.CustomEnemyError("sprite file name %r: p_/f_/c_, lower case, .opd/.csr/.col" % fn)
        with open(os.path.join(d, "sprites", fn), "wb") as f:
            f.write(b)
    if portrait:
        with open(os.path.join(d, "portrait.dds"), "wb") as f:
            f.write(portrait)
    info = {"kind": "own", "format": FORMAT, "name": name, "image_base": "0x%08X" % image_base,
            "xex": name + ".xex", "sprites": sorted(sprites), "portrait": "portrait.dds" if portrait else None,
            "sha256": {fn: hashlib.sha256(b).hexdigest() for fn, b in sorted(sprites.items())}}
    info["sha256"][name + ".xex"] = hashlib.sha256(xex).hexdigest()
    # (the portrait's own record, apart from "sha256", whose entries are the XEX and sprites/: a build from before
    #  this record has none, and its portrait is then unchecked)
    info["portrait_sha256"] = hashlib.sha256(portrait).hexdigest() if portrait else None
    info.update(extra or {})
    if shot_xex is not None:
        sn = info["shot"]["xex"]
        with open(os.path.join(d, sn), "wb") as f:
            f.write(shot_xex)
        info["sha256"][sn] = hashlib.sha256(shot_xex).hexdigest()
    with open(os.path.join(d, "own.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)


def read_store(folder):
    with open(os.path.join(folder, "own.json"), encoding="utf-8") as f:
        info = safejson.load(f)
    if not isinstance(info, dict) or info.get("kind") != "own" or info.get("format") != FORMAT:
        raise ce.CustomEnemyError("%s is not a built enemy made from scratch" % folder)
    check_info(info, folder)
    return info


SHA_RE = re.compile(r"[0-9a-f]{64}\Z")
FILE_RE = re.compile(r"(DLL_[A-Za-z0-9]{5}\.xex|dllshot[A-Za-z0-9]{5}\.xex|[pfc]_[a-z0-9_]{1,12}\.(opd|csr|col))\Z")   # (own.json's "sha256" keys)
SHOT_XEX_RE = re.compile(r"dllshot[A-Za-z0-9]{5}\.xex\Z")


def sh_keys(info):
    return list(info.get("sha256") or {})


def shot_of(info):
    """(M5) The shot module a build record names: {"name", "image_base" (int), "xex", "type", "id"}, or None."""
    sh = info.get("shot")
    if not sh:
        return None
    return dict(sh, image_base=int(str(sh["image_base"]), 16))


def _key_ok(type_, id_, image_base, shot_base):
    """Whether (type_, id_) can be the key of a shot module stored at shot_base, its enemy's at image_base."""
    return type_ == SHOT_TYPE and (is_shot_id(id_) or (type_, id_) in (shot_key(image_base), shot_key(shot_base)))


def check_info(info, label):
    """own.json's records of its files well formed: "sha256" {file name: SHA-256}, "portrait_sha256" one or absent
    (a build from before that record: its portrait unchecked), "portrait" a name or none. Raises CustomEnemyError."""
    sh = info.get("sha256")
    if not isinstance(sh, dict) or not all(isinstance(k, str) and FILE_RE.match(k) and isinstance(v, str) and SHA_RE.match(v)
                                           for k, v in sh.items()):
        raise ce.CustomEnemyError("%s: its build record is damaged (file checksums)" % label)
    ps = info.get("portrait_sha256")
    if ps is not None and not (isinstance(ps, str) and SHA_RE.match(ps) and info.get("portrait") == "portrait.dds"):
        raise ce.CustomEnemyError("%s: its build record is damaged (portrait checksum)" % label)
    if info.get("portrait") not in (None, "portrait.dds"):
        raise ce.CustomEnemyError("%s: its build record is damaged (portrait)" % label)
    sh = info.get("shot")   # (M5: its shot module)
    if sh is not None:
        from ..enemyclone import is_slot
        try:
            ok = isinstance(sh, dict) and sh.get("name") == shot_module_name(str(info.get("name"))) and \
                sh.get("xex") == sh["name"] + ".xex" and sh["xex"] in info["sha256"] and \
                is_slot(int(str(sh.get("image_base")), 16)) and \
                _key_ok(sh.get("type"), sh.get("id"), *(int(str(x.get("image_base")), 16) for x in (info, sh))) and \
                (is_shot_id(sh["id"]) or int(str(sh.get("image_base")), 16) != int(str(info.get("image_base")), 16))
        except (ValueError, TypeError, KeyError):
            ok = False
        if not ok:
            raise ce.CustomEnemyError("%s: its build record is damaged (shot module)" % label)
    elif any(SHOT_XEX_RE.match(k) for k in sh_keys(info)):
        raise ce.CustomEnemyError("%s: its build record is damaged (a shot module it does not name)" % label)
    mv = info.get("moves")
    if mv is not None and not (isinstance(mv, dict) and all(k in info["sha256"] and isinstance(v, list) and len(v) <= MAX_MOVES and all(
            type(x) is int and x >= 0 for x in v) for k, v in mv.items())):
        raise ce.CustomEnemyError("%s: its build record is damaged (its moving places)" % label)


def portrait_ok(folder, info):
    """The stored portrait matches its record (True also when there is no record: a build from before it)."""
    ps = info.get("portrait_sha256")
    if ps is None:
        return True
    p = os.path.join(folder, "portrait.dds")
    return os.path.exists(p) and _sha(p) == ps


# ---------------------------------------------------------------------- game art (M4 step 5, user decision 2)
# An enemy whose frames come from a base's own sprite ("Start from..." Art) keeps a reference, never the pictures: its
# store's sprites/ (and a portrait drawn from a game frame) stay on the PC that built it. Packages, .hodchapter files
# and share packs carry own.json's "rebuild" record (its own section) and source/ (the author's pictures) instead; an
# install draws the sprites from that PC's game files (or, on the author's PC, takes the local build), and refuses
# with "needs <base game / DLC> installed" when the base's files are not there.
def game_art_of(info):
    g = info.get("game_art") if isinstance(info, dict) else None
    return g if isinstance(g, dict) and isinstance(g.get("base"), str) else None


def rom_of(info):
    """(2026-12-05) own.json's "rom" record {game, label, spec, art} of a build with a ROM block (ownrom.py), or None."""
    r = info.get("rom") if isinstance(info, dict) else None
    return r if isinstance(r, dict) and isinstance(r.get("label"), str) and isinstance(r.get("spec"), str) else None


def rom_art_of(info):
    """Its sprites are drawn from the player's ROM (never shared)."""
    r = rom_of(info)
    return bool(r and r.get("art"))


def drawn_of(info):
    """Its sprites (and an auto portrait) are drawn on each PC: from the game's files or a ROM's, never shared."""
    return bool(game_art_of(info)) or rom_art_of(info)


def rom_needs_message(label, rom_label):
    return "%s needs your %s: choose it in the Mod Loader" % (label, rom_label)


def need_rom_here(own, label):
    """Refuse (CustomEnemyError "<enemy> needs your <label>: choose it in the Mod Loader") when this PC's store of its
    ROM's files is not ready and no copy linked in Settings > Your games has them."""
    from . import ownrom
    if not ownrom.ready(own):
        ownrom.take_linked([own])
        if not ownrom.ready(own):
            why = ownrom.linked_state([own])[0][1]
            raise ce.CustomEnemyError(rom_needs_message(label, ownrom.label_of(own["rom"])) + (
                "" if ownrom.KEPT else "'s Settings, Your games") + (" (%s)" % why if why else ""))


def _auto_portrait(info):
    r = info.get("rebuild")
    return isinstance(r, dict) and r.get("portrait") == "auto"


def needs_message(label, base):
    from .ownstart import base_title, needs_text
    return ("%s needs %s installed: it uses %s's pictures from the game, which are never shared (each player's own game "
            "files draw them)" % (label, needs_text(base), base_title(base)))


def need_game_here(base, label, content_dir=None, game_data=None):
    """Refuse (CustomEnemyError, saying what to install) when base's sprite folder is not on this PC."""
    from . import ownedit
    try:
        ownedit.art_folder(base, content_dir, game_data)
    except ownedit.OwnEditError as ex:
        raise ce.CustomEnemyError("%s (%s)" % (needs_message(label, base), ex))


def check_rebuild(folder, info, label):
    """A game-art (or ROM) build's "rebuild" record and source/ pictures are there and well formed (CustomEnemyError).
    -> its own section."""
    from . import ownedit
    r = info.get("rebuild")
    if not isinstance(r, dict) or r.get("portrait") not in ("author", "auto") or not isinstance(r.get("own"), dict):
        raise ce.CustomEnemyError("%s draws pictures from the game but was built before such builds could travel: build "
                                  "it again in the Enemy Maker" % label)
    try:
        own = ownedit.validate(r["own"], label)
    except ownedit.OwnEditError as ex:
        raise ce.CustomEnemyError("%s: its rebuild record is damaged (%s)" % (label, ex))
    if not rebuild_matches(own, info):
        raise ce.CustomEnemyError("%s: its rebuild record is not this build's" % label)
    for n in ownedit.source_pictures(own) if drawn_of(info) else ():
        if not os.path.isfile(os.path.join(folder, "source", n)):
            raise ce.CustomEnemyError("%s: its picture %s is missing from its build" % (label, n))
    return own


def rebuild_matches(own, info):
    """A rebuild record's own section is this build's: name, game frames and base, ROM block and ROM frames."""
    from . import ownedit, ownrom
    game, rom = game_art_of(info), rom_of(info)
    if own["name"] != info.get("name") or ownedit.uses_game_art(own) != bool(game) or (
            game and own["from"]["base"] != game["base"]) or bool(own.get("rom")) != bool(rom):
        return False
    return not rom or (ownrom.spec_hash(own["rom"]) == rom["spec"] and ownedit.uses_rom_art(own) == bool(rom.get("art")))


def listed_files(info):
    """The store files ("/"-separated, relative) this build's own.json lists and that may leave this PC: own.json, the
    XEX, sprites/ and the portrait; for a game-art build not its sprites/ or a portrait drawn from a game frame, but
    its rebuild record's source/ pictures. (What a built level holds. Its XEX goes no further than this PC's own game: a file
    for others leaves it out, chapterpack._write_pack.)"""
    from . import ownedit
    name = info.get("name")
    game = drawn_of(info)   # (2026-12-05: a ROM-art build's sprites are drawn on each PC too)
    out = {"own.json", "%s.xex" % name}
    if shot_of(info):
        out.add(shot_of(info)["xex"])
    if not game:
        out |= {"sprites/" + fn for fn in (info.get("sha256") or {}) if not fn.endswith(".xex")}
    r = info.get("rebuild")
    if info.get("portrait") and (not game or (isinstance(r, dict) and r.get("portrait") == "author")):
        out.add("portrait.dds")   # (M4e: a game-art build's only when its rebuild record says it is the author's)
    if game and isinstance(r, dict) and isinstance(r.get("own"), dict):
        try:
            out |= {"source/" + os.path.basename(str(n)) for n in ownedit.source_pictures(r["own"])}
        except (TypeError, KeyError, AttributeError):
            pass
    return out


def shared_files(folder, info):
    """The store files ("/"-separated, relative) that may leave this PC: only those the build lists (listed_files:
    never a game-art build's sprites/ or drawn portrait, and nothing left over from an earlier build, M4d)."""
    want = listed_files(info)
    out = []
    for dp, _, fs in os.walk(folder):
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), folder).replace("\\", "/")
            if rel in want:
                out.append(rel)
    return sorted(out)


def unshared(package_dir):
    """Package files (relative, "/") a .hodchapter must leave out: game-art sprites and portraits of the package's own
    enemies (a package staged before M4 step 5 could still hold them)."""
    out = set()
    base = os.path.join(package_dir, *STAGE_DIR.split("/"))
    for n in os.listdir(base) if os.path.isdir(base) else []:
        d = os.path.join(base, n)
        try:
            info = read_store(d)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, ce.CustomEnemyError):
            # (M4e: unreadable, so it could be a game-art build: never let its sprites or portrait out)
            for dp, _, fs in os.walk(d):
                for f in fs:
                    rel = os.path.relpath(os.path.join(dp, f), d).replace("\\", "/")
                    if rel == "portrait.dds" or rel.startswith("sprites/"):
                        out.add("%s/%s/%s" % (STAGE_DIR, n, rel))
            continue
        if drawn_of(info):
            keep = {staged_name(r) for r in listed_files(info)} | set(listed_files(info))   # (as stage() names them,
            # M5; an older package's dllshot copy too: finalize_one renames it on install)
            for dp, _, fs in os.walk(d):
                for f in fs:
                    rel = os.path.relpath(os.path.join(dp, f), d).replace("\\", "/")
                    if rel not in keep:
                        out.add("%s/%s/%s" % (STAGE_DIR, n, rel))
    return out


def game_art_files(folder, info, label, content_dir=None, root=None, warnings=None, game_data=None):
    """A game-art enemy's sprites ({file: bytes}) and portrait (DDS bytes, or None when its portrait is the author's,
    which travels): this PC's own build of the same XEX when it is here and intact (the author's PC), else drawn again
    from the rebuild record and this PC's game files. Raises CustomEnemyError ("needs ... installed", or naming the
    enemy and its base when the drawing fails otherwise). warnings (a list): gets a note when the redrawn sprites differ
    from the author's recorded SHA-256 (M4d: installed anyway)."""
    from . import ownedit
    name = info.get("name")
    xs = (info.get("sha256") or {}).get("%s.xex" % name)
    try:
        st = store(name, root)
        mine = read_store(st)
        if xs and mine.get("sha256", {}).get(name + ".xex") == xs and drawn_of(mine):
            files = {}
            for fn, sha in mine["sha256"].items():
                if fn.endswith(".xex"):
                    continue
                with open(os.path.join(st, "sprites", fn), "rb") as f:
                    b = f.read()
                if hashlib.sha256(b).hexdigest() != sha:
                    raise ValueError("changed")
                files[fn] = b
            portrait = None
            if _auto_portrait(info):
                if not portrait_ok(st, mine) or not os.path.exists(os.path.join(st, "portrait.dds")):
                    raise ValueError("portrait")
                with open(os.path.join(st, "portrait.dds"), "rb") as f:
                    portrait = f.read()
            if files:
                return files, portrait
    except (OSError, ValueError, TypeError, AttributeError, KeyError, RecursionError, ce.CustomEnemyError):
        pass
    own = check_rebuild(folder, info, label)
    game = game_art_of(info)
    if game:
        need_game_here(game["base"], label, content_dir, game_data)
    if rom_art_of(info):   # (2026-12-05: drawn from this PC's store of the player's ROM, ownrom.py)
        need_rom_here(own, label)
    where = "your game's files" if game else "your %s" % rom_of(info)["label"]
    try:
        files, portrait = ownedit.rebuild_art(info["rebuild"], os.path.join(folder, "source"), content_dir, game_data)
    except ownedit.OwnEditError as ex:
        raise ce.CustomEnemyError("%s: its pictures could not be drawn from %s (%s)" % (label, where, ex))
    except ce.CustomEnemyError:
        raise
    except Exception as ex:   # (M4d: anything else from the drawing, e.g. a game file this PC reads differently)
        if game:
            from .ownstart import base_title
            where = "%s's files in your game" % base_title(game["base"])
        raise ce.CustomEnemyError("%s: its pictures could not be drawn from %s (%s: %s)"
                                  % (label, where, type(ex).__name__, str(ex)[:200]))
    rec = {fn: sha for fn, sha in (info.get("sha256") or {}).items() if not fn.endswith(".xex")}
    ps = info.get("portrait_sha256")
    if set(files) != set(rec) or any(hashlib.sha256(b).hexdigest() != rec.get(fn) for fn, b in files.items()) or \
            (portrait is not None and ps and hashlib.sha256(portrait).hexdigest() != ps):
        if warnings is not None:
            warnings.append("%s: its pictures were drawn from your game files, which differ from the author's: the "
                            "pictures may look different" % label)
    return files, portrait


def build_modules(name, image_base, profiles=("dojutsu", "harmonyrecomp"), root=None, log=print, reloc=None):
    """Build the host libraries from the stored XEX for each recomp (hodlib/enemymodule.build, base=None: nothing to
    carry over from a DLC module). reloc: images_elsewhere's pair, for libraries that run at any address.
    -> {profile: (module info, seconds)}."""
    import time
    from .. import enemymodule
    xex = os.path.join(store(name, root), name + ".xex")
    try:
        sh = shot_of(read_store(store(name, root)))
    except (OSError, ValueError, ce.CustomEnemyError):
        sh = None
    out = {}
    for prof in profiles:
        t = time.time()
        info = enemymodule.build(prof, xex, name, image_base, os.path.join(ce.module_store(root), name, prof), log=log,
                                 **({"reloc": reloc[0]} if reloc else {}))
        record_xex(name, prof, _sha(xex), root)
        if sh:   # (M5: its shot module, dll/shot/, in the same folder)
            sx = os.path.join(store(name, root), sh["xex"])
            enemymodule.build(prof, sx, sh["name"], sh["image_base"], os.path.join(ce.module_store(root), name, prof),
                              log=log, guest_dir="dll/shot", **({"reloc": reloc[1]} if reloc else {}))
            record_xex(name, prof, _sha(sx), root, module=sh["name"])
        out[prof] = (info, time.time() - t)
    return out


def module_json(folder, name, prof):
    return os.path.join(folder, "%s.%s.json" % (name, prof))


def record_xex(name, prof, sha, root=None, module=None):
    """The SHA-256 of the XEX a host library was built from, written into its module description (S1 review: two
    builds of the same enemy, same name and address, in two installed levels must never share one host library).
    module: (M5) its shot module's name (its description beside the enemy's)."""
    jp = module_json(os.path.join(ce.module_store(root), name, prof), module or name, prof)
    with open(jp, encoding="utf-8") as f:
        mi = safejson.load(f)
    mi["xex_sha256"] = sha
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(mi, f, indent=1)


def _module_xex_sha(jp):
    """(ok, sha) of a module description: its recorded XEX SHA-256 (None for a build from before the record); ok False
    when it can't be read."""
    try:
        with open(jp, encoding="utf-8") as f:
            v = safejson.load(f).get("xex_sha256")
    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
        return False, None
    return True, (v if isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v) else None)


def _stale_module(info, sh, want, d, prof):
    """Why the host libraries for `prof` in the folder d are not from the build `info` (sh: its shot module, shot_of; want:
    the enemy's image base), or None."""
    name = info["name"]
    with open(module_json(d, name, prof), encoding="utf-8") as f:
        mi = safejson.load(f)
    if int(str(mi.get("image_base", "")), 16) != want:
        return "enemy module for %s was built for another guest address" % prof
    xs = mi.get("xex_sha256")
    if xs is not None and xs != info["sha256"].get(name + ".xex"):
        return "enemy module for %s was built from another build of it (a different XEX): build it again" % prof
    if sh:   # (M5: its shot module's, built from this build's shot XEX)
        try:
            with open(module_json(d, sh["name"], prof), encoding="utf-8") as f:
                smi = safejson.load(f)
            ok = int(str(smi.get("image_base", "")), 16) == sh["image_base"] and \
                smi.get("xex_sha256") == info["sha256"].get(sh["xex"]) and \
                os.path.isfile(os.path.join(d, modulelib.module_file(sh["name"])))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            ok = False
        if not ok:
            return "shot module for %s is missing or from another build: build it again" % prof
    return None


def stage(dst, e, modules=None):
    """write_recipe's part for an own enemy: its stored files into the built package (data/enemy/own/<name>/) and
    its host libraries into hodmods/<profile>/. Returns the recipe entry's "own" with the profiles."""
    own = e["own"]
    name = own["name"]
    src = os.path.join(modules or ce.module_store(), name, "own")   # (modules: the module store write_recipe uses)
    if not os.path.isdir(src):
        raise ce.CustomEnemyError("%s has not been built yet (no %s)" % (e["name"], src))
    info = read_store(src)
    want = ce.clone_base(own)
    if info.get("name") != name or int(str(info.get("image_base")), 16) != want:
        raise ce.CustomEnemyError("%s: its build is for another name or guest address: build it again" % e["name"])
    if ai_sha(e.get("ai")) != info.get("ai_sha256"):   # (M3: its AI is compiled into its XEX)
        raise ce.CustomEnemyError("%s: its AI differs from the one its build was made with: build it again" % e["name"])
    if [s.get("name") for s in e.get("sounds") or ()] != list(info.get("sounds") or ()):   # (own sounds: its XEX's cues)
        raise ce.CustomEnemyError("%s: its sounds differ from the ones its build was made with: build it again" % e["name"])
    if bool(own.get("boss")) != bool(info.get("boss")):   # (the boss setting is in its XEX: guestlib EnemySpec.boss)
        raise ce.CustomEnemyError("%s: its boss setting differs from the one its build was made with: build it again" % e["name"])
    if own.get("shots") and not shot_of(info):   # (M5: the Mod Loader would refuse the package: pack_lacking_modules)
        raise ce.CustomEnemyError("%s: it has projectiles its last build was made without: build it again in the Enemy Maker, "
                                  "or update it from the library if it has none there now" % e["name"])
    game = game_art_of(info)
    rom = rom_of(info)
    drawn = drawn_of(info)
    if game or rom:   # (M4 step 5: game pictures never go into a package; the install draws them from that PC's game;
        # 2026-12-05: likewise a ROM's pictures and sounds, from that PC's store of the player's ROM)
        rown = check_rebuild(src, info, e["name"])
        if game:
            need_game_here(game["base"], e["name"])
        if rom:
            need_rom_here(rown, e["name"])
    for fn, sha in (info.get("sha256") or {}).items():
        p = os.path.join(src, fn) if fn.endswith(".xex") else os.path.join(src, "sprites", fn)
        if drawn and not fn.endswith(".xex") and not os.path.exists(p):   # (a build that came without them: drawn on install)
            continue
        if not os.path.exists(p) or _sha(p) != sha:
            raise ce.CustomEnemyError("%s: its built file %s is missing or changed: build it again" % (e["name"], fn))
    if not portrait_ok(src, info) and not (drawn and _auto_portrait(info) and not os.path.exists(os.path.join(src, "portrait.dds"))):
        raise ce.CustomEnemyError("%s: its built file portrait.dds is missing or changed: build it again" % e["name"])
    t = os.path.join(dst, *STAGE_DIR.split("/"), name.lower())
    if os.path.isdir(t):
        shutil.rmtree(t)
    os.makedirs(t)
    for rel in shared_files(src, info):
        os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
        shutil.copyfile(os.path.join(src, rel), os.path.join(t, staged_name(rel)))   # (M5: never "dllshot" here)
    built = ce.module_profiles(name, modules)
    if not built:
        raise ce.CustomEnemyError("%s has no built enemy module yet" % e["name"])
    sh = shot_of(info)
    stale = {prof: why for prof, d in built.items() for why in [_stale_module(info, sh, want, d, prof)] if why}
    if ce.target_is_openhod() and "hodfork" in built and "hodfork" not in stale:
        built = {prof: d for prof, d in built.items() if prof not in stale}   # (another game's old library, which may not
        stale = {}                            # be buildable any more, stays out; OpenHoD's own is from this build)
    for prof, why in stale.items():
        raise ce.CustomEnemyError("%s: its %s" % (e["name"], why))
    for prof, d in built.items():
        h = os.path.join(dst, ce.MODULES_DIR, prof)
        os.makedirs(h, exist_ok=True)
        for n in (name,) + ((sh["name"],) if sh else ()):   # (M5: its shot module's too)
            for f in (modulelib.module_file(n), "%s.%s.json" % (n, prof)):
                shutil.copyfile(os.path.join(d, f), os.path.join(h, f))
    out = dict(own, profiles=sorted(built))
    if own.get("image_base") is not None:
        out["image_base"] = "0x%08X" % want
    if game:   # (the dependency, for the Mod Loader's notes: the base whose game files draw its pictures on install)
        from .ownstart import needs_text
        out["game_art"] = {"base": game["base"], "needs": needs_text(game["base"])}
    if rom:   # (the player's ROM it needs, for the Mod Loader and the chapter's manifest: needs_rom)
        out["rom"] = {"game": rom["game"], "label": rom["label"], "spec": rom["spec"], "art": bool(rom.get("art"))}
    return out


def rom_sound_clips(folder, info, e):
    """{sound index: (PCM16 bytes, frames)} of a level entry's sounds that come from the player's ROM, decoded from this
    PC's store with the ROM block of the build's rebuild record. Raises CustomEnemyError ("needs your <label>")."""
    from . import ownedit, ownrom
    rs = ownedit.rom_sounds(e.get("sounds"))
    if not rs:
        return {}
    if not rom_of(info):
        raise ce.CustomEnemyError("%s: its sounds come from a ROM its build has no record of: its author must build it "
                                  "again" % e["name"])
    own = check_rebuild(folder, info, e["name"])
    need_rom_here(own, e["name"])
    try:
        for i, spec in rs:
            ownrom.check_sound(own["rom"], spec, e["name"], 'its sound "%s"' % e["sounds"][i].get("name"))
        got = ownrom.sound_clips(own["rom"], [spec for _, spec in rs], ownrom.reader(own))
    except ownrom.RomError as ex:
        raise ce.CustomEnemyError("%s: its sounds could not be drawn from your %s (%s)" % (
            e["name"], ownrom.label_of(own["rom"]), ex))
    return {i: c for (i, _), c in zip(rs, got)}


def _shot_id_clash(label, sh, name, dst, pkg, content_dir, build=None):
    """Raise CustomEnemyError when another own enemy, installed or in this package, has its shots under the same id: the
    game would fire one enemy's shots for the other. (Modules at fixed addresses never get here with one id.) build: the
    enemy gets a name of this PC's own, so an installed one of its name counts too, unless it is from this very build."""
    from .. import enemyproxy
    mine = {os.path.normcase(os.path.abspath(f)) for f in (dst, ce.package_folders(content_dir).get(pkg)) if f}
    folders = [dst] + [os.path.join(content_dir, d) for d in (sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else [])
                       if not d.endswith((".old", ".tmp"))]
    for folder in folders:
        if folder != dst and (os.path.normcase(os.path.abspath(folder)) in mine or enemyproxy.is_play_copy(folder)):
            continue
        root = os.path.join(folder, *STAGE_DIR.split("/"))
        for n in sorted(os.listdir(root)) if os.path.isdir(root) else []:
            try:
                if n.lower() != name.lower():
                    other = shot_of(read_store(os.path.join(root, n)))
                else:   # (its own name: itself, the same build, or with `build` another enemy's or another build's)
                    there = read_store(os.path.join(root, n)) if build and folder != dst else None
                    other = shot_of(there) if there and there["sha256"] != build["sha256"] else None
            except (OSError, ValueError, ce.CustomEnemyError):
                continue
            if other and (other["type"], other["id"]) == (sh["type"], sh["id"]):
                raise ce.CustomEnemyError("%s's projectiles have the same number as %s's in %s, so the game would mix them "
                                          "up: take one of the two out, or make this enemy again"
                                          % (label, n, "this level" if folder == dst else os.path.basename(folder)))


# A name that is this PC's own (B-tools-own-enemy-same-name-refused): where another installed enemy, or another build of
# this one, has its module's name, its install gives it another (customenemies.local_names), as a cloned enemy gets one.
# Its name is in its built files only as text of one length: the XEX's own name, its sprite folder, its shot module's name
# and its sound bank's tag. So the installed copies are changed in place, and are what a build under that name gives. The
# package's data/enemy/own/<name>/ and the recipe stay the author's; the installed entry says both names ("own_name" the
# author's, "module" this PC's), and what leaves this PC has the author's again (shared_modules).
def named_file(data, old, new):
    """The bytes of an own enemy's XEX (or its shot module's) built as `old`, as a build named `new` gives them: the same
    with its sprite set under `new`'s letters too (sprite_rename: the game keys sprites by their bare file names)."""
    a, b = old[4:].encode("ascii"), new[4:].encode("ascii")
    for m in main_opds(data, old):
        data = data.replace(b"/%s.opd\0" % m.encode("ascii"), b"/%s.opd\0" % sprite_rename(m, new)(m).encode("ascii"))
    for pre in (b"DLL_", b"dllshot", b"O_"):
        data = data.replace(pre + a, pre + b)
    return data


def main_opds(data, name):
    """The stems of the main .opd files the XEX of the own enemy `name` loads from its own sprite folder."""
    return sorted({m.decode("ascii") for m in re.findall(b"data/enemy/%s/([a-z0-9_]{1,24})\\.opd\0" % name.encode("ascii"), data)})


def sprite_rename(main, new):
    """rename(a file name or stem of the sprite set with the main .opd stem `main`) -> it with `new`'s letters in place of
    as many of the stem's own, after its p_ / f_ / c_."""
    code = new[4:].lower()[:len(main) - 2]
    return lambda n: n[:2] + code + n[2 + len(code):]


def local_name(e, pkg, dst, content_dir, names, taken, info):
    """The name the module of the own enemy `e` (its build: info, read_store) gets on this PC: its own, unless it runs at
    any address on OpenHoD and another installed package has a module of that name from another build, whoever's enemy it
    is: then the first of customenemies.local_names() that is free. The same build keeps one name in every package. names:
    the lower-case module names of this package's other enemies."""
    from .. import enemyproxy
    name = e["own"]["name"]
    if ("hodfork", True) not in ce.clash_profiles(dst, name):
        return name
    here = {os.path.normcase(os.path.abspath(f)) for f in (dst, ce.package_folders(content_dir).get(pkg)) if f}
    others = {}
    for folder, i, _ in enemyproxy.package_modules(content_dir, "hodfork"):
        if os.path.normcase(os.path.abspath(folder)) not in here and not enemyproxy.is_play_copy(folder):
            others.setdefault(i["name"].lower(), []).append((folder, i))
    src = os.path.join(dst, *STAGE_DIR.split("/"), name.lower())
    sh = shot_of(info)
    files = [(name, info["xex"])] + ([(sh["name"], sh["xex"])] if sh else [])
    blobs = {}
    for mod, fn in files:
        p = os.path.join(src, staged_name(fn))
        with open(p if os.path.isfile(p) else os.path.join(src, fn), "rb") as f:
            blobs[mod] = f.read()

    def free(n):
        for mod, _ in files:
            there = others.get((n if mod == name else shot_module_name(n)).lower())
            if not there:
                continue
            mine = hashlib.sha256(blobs[mod] if n == name else named_file(blobs[mod], name, n)).hexdigest()
            for folder, i in there:
                theirs = i.get("xex_sha256")
                if theirs is None:   # (a build from before the record, or a cloned enemy: its own installed XEX tells)
                    px = enemyproxy._own_xex_in(folder, n) if mod == name else None
                    theirs = _sha(px) if px else mine
                if theirs != mine or not (i.get("relocatable") or i["image_base"] == ce.clone_base(e["own"])):
                    return False
        return True
    need = 0 if ce.any_names() else ce.letters_needed(pkg)
    if name.lower() not in others:   # (this very build under a name of this PC's own, given while another had its name: that one)
        for n in sorted({i["name"] for v in others.values() for _, i in v if re.fullmatch(r"DLL_[A-Za-z0-9]{5}", i["name"])}):
            sha = hashlib.sha256(named_file(blobs[name], name, n)).hexdigest()
            if any(i.get("xex_sha256") == sha for _, i in others[n.lower()]) and n.lower() not in names and \
                    sum(c.isalpha() for c in n[4:]) >= need and free(n):
                return n
    if free(name) and name.lower() not in ce.mod_module_names():
        return name
    if need > len(name) - 4:
        raise ce.CustomEnemyError("%s has too few letters for package %d" % (name, pkg))
    uid = (e.get("library") or {}).get("uuid")
    for n in ce.local_names(uid or "%s/%s" % (name, info["sha256"].get(info["xex"]))):
        if sum(c.isalpha() for c in n[4:]) < need or n.lower() in names or n.lower() in ce.mod_module_names() or \
                n in ce.BASES or n.endswith("SEL") or not free(n):   # (SEL: its sound tag would be longer, own_tag)
            continue
        if not need or ce.fnv1(ce.clone_game_name(n, pkg)) not in taken:
            return n


def rename(dst, old, new, info, back=False):
    """The modules of the own enemy `old` in the package `dst` under the name `new`, and what their descriptions say they
    were built from: the XEX files under that name. back: `old` is a name of this PC's own and `new` the author's (whose
    build info is), as before an install over an installed package."""
    author, sh = (new if back else old), shot_of(info)
    for mod, fn in [(author, info["xex"])] + ([(sh["name"], sh["xex"])] if sh else []):
        a, b = [n if mod == author else shot_module_name(n) for n in (old, new)]
        ce.rename_module(dst, a, b)
        sha = info["sha256"].get(fn)
        if not back:
            src = os.path.join(dst, *STAGE_DIR.split("/"), old.lower())
            p = os.path.join(src, staged_name(fn))
            with open(p if os.path.isfile(p) else os.path.join(src, fn), "rb") as f:
                sha = hashlib.sha256(named_file(f.read(), old, new)).hexdigest()
        mods = os.path.join(dst, ce.MODULES_DIR)
        for prof in os.listdir(mods) if os.path.isdir(mods) else []:
            d = ce.module_description(dst, b, prof)
            if d and d.get("xex_sha256") is not None:
                with open(module_json(os.path.join(mods, prof), b, prof), "w", encoding="utf-8") as f:
                    json.dump(dict(d, xex_sha256=sha), f, indent=1)
        if mod != author:   # (a shared chapter brings it under the author's name: the game would load that one too)
            p = os.path.join(dst, "dll", "shot", a + ".dll")
            if os.path.isfile(p):
                os.remove(p)


def renamed(o):
    """(the author's name, this PC's) of an installed entry whose own enemy was given another name, or None."""
    a, b = (o.get("own_name"), o.get("module")) if isinstance(o, dict) and o.get("own") is True else (None, None)
    return (a, b) if all(isinstance(n, str) and re.fullmatch(r"DLL_[A-Za-z0-9]{5}", n) for n in (a, b)) else None


def restore_names(dst, installed):
    """Give the own enemies of an installed package their authors' names again (before it is installed once more)."""
    for a, b in filter(None, map(renamed, installed)):
        src = os.path.join(dst, *STAGE_DIR.split("/"), a.lower())
        if os.path.isdir(src) and any(ce.module_description(dst, b, p) for p in ("dojutsu", "harmonyrecomp", "hodfork")):
            rename(dst, b, a, read_store(src), back=True)


def shared_modules(package_dir, o):
    """customenemies.shared_files' part for an installed entry with a name of this PC's own (renamed): its modules, their
    descriptions and its shot module's file as they came. {path: (its path, its bytes)}."""
    from .. import enemyproxy
    author, mine = renamed(o)
    src = os.path.join(package_dir, *STAGE_DIR.split("/"), author.lower())
    info = read_store(src)
    sh, out = shot_of(info), {}
    mods = os.path.join(package_dir, ce.MODULES_DIR)
    for theirs, fn in [(author, info["xex"])] + ([(sh["name"], sh["xex"])] if sh else []):
        here = mine if theirs == author else shot_module_name(mine)
        for prof in sorted(os.listdir(mods)) if os.path.isdir(mods) else []:
            d = ce.module_description(package_dir, here, prof)
            if d is None:
                continue
            at, (gp, pe, lib) = "%s/%s/" % (ce.MODULES_DIR, prof), enemyproxy.module_paths(theirs)
            d = dict(d, name=theirs, guest_path=gp, pe_name=pe, library=lib)
            if d.get("xex_sha256") is not None:
                d["xex_sha256"] = info["sha256"].get(fn)
            out["%s%s.%s.json" % (at, here, prof)] = ("%s%s.%s.json" % (at, theirs, prof), json.dumps(
                d, indent=1).replace("\n", os.linesep).encode("utf-8"))
            p = os.path.join(mods, prof, modulelib.module_file(here))
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    out[at + modulelib.module_file(here)] = (at + lib, f.read())
        if theirs != author:
            with open(os.path.join(src, staged_name(fn)), "rb") as f:
                out["dll/shot/%s.dll" % here] = ("dll/shot/%s.dll" % theirs, f.read())
    return out


def finalize_one(dst, pkg, k, e, taken, content_dir, game_data=None, names=()):
    """customenemies._finalize's part for an own enemy (k-th record of package pkg). taken: {fnv1 hash: name} of the
    names already used (updated). names: the lower-case module names of the package's other enemies. -> (record,
    installed entry)."""
    from .. import enemyproxy
    own = e["own"]
    name, ib = own["name"], ce.clone_base(own)
    for prof in ("dojutsu", "harmonyrecomp", "hodfork"):   # (its own modules must be built for its address)
        jp = os.path.join(dst, ce.MODULES_DIR, prof, "%s.%s.json" % (name, prof))
        if os.path.exists(jp):
            try:
                with open(jp, encoding="utf-8") as f:
                    ok = int(str(safejson.load(f).get("image_base", "")), 16) == ib
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                ok = False
            if not ok:
                raise ce.CustomEnemyError("%s: its enemy module for %s was built for another guest address: its "
                                          "author must build it again" % (e["name"], prof))
    src = os.path.join(dst, *STAGE_DIR.split("/"), name.lower())
    mine = read_store(src)["sha256"].get(name + ".xex")   # (the XEX this package brings; its modules must be from it)
    for prof in ("dojutsu", "harmonyrecomp", "hodfork"):
        ok, xs = _module_xex_sha(module_json(os.path.join(dst, ce.MODULES_DIR, prof), name, prof))
        if xs is not None and xs != mine:
            raise ce.CustomEnemyError("%s: its enemy module for %s was built from another build of it (a different XEX): "
                                      "its author must build it again" % (e["name"], prof))
    build = read_store(src)
    run = local_name(e, pkg, dst, content_dir, names, taken, build)   # (its module's name on this PC)
    if run != name:
        if shot_of(build):
            _shot_id_clash(e["name"], shot_of(build), name, dst, pkg, content_dir, build)
        rename(dst, name, run, build)
        mine = _module_xex_sha(module_json(os.path.join(dst, ce.MODULES_DIR, "hodfork"), run, "hodfork"))[1] or mine
    for prof, anywhere in ce.clash_profiles(dst, run):   # (another installed level's module at the same address or name)
        for folder, info, _ in enemyproxy.package_modules(content_dir, prof):
            if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(dst)) or enemyproxy.is_play_copy(folder):
                continue
            if info["name"].lower() == run.lower() and info["image_base"] == ib:   # (the same enemy: the same build?)
                theirs = info.get("xex_sha256")
                if theirs is None:   # (a build from before the record: its own installed XEX tells)
                    px = enemyproxy._own_xex_in(folder, run)
                    theirs = _sha(px) if px else None
                if theirs is not None and theirs != mine:
                    raise ce.CustomEnemyError(
                        "%s is also in %s, from a different build (same name and guest address, different code): only "
                        "one module can run for that name, so one level would run the other's code: take that level out "
                        "first, or give this enemy another name" % (e["name"], os.path.basename(folder)))
            if info["image_base"] == ib and info["name"].lower() != run.lower() and \
                    not (anywhere or info.get("relocatable")):
                raise ce.CustomEnemyError("%s needs the guest address 0x%08X, which %s in %s uses: take that level out "
                                          "first" % (e["name"], ib, info["name"], os.path.basename(folder)))
            if info["name"].lower() == run.lower() and info["image_base"] != ib and not (
                    run != name and info.get("relocatable")):
                raise ce.CustomEnemyError("%s is also in %s, built for another guest address: take that level out "
                                          "first" % (e["name"], os.path.basename(folder)))
    sh = shot_of(read_store(os.path.join(dst, *STAGE_DIR.split("/"), name.lower())))
    if sh:   # (M5: its shot module's address and name against every other module, this package's too)
        sn, sb = sh["name"] if run == name else shot_module_name(run), sh["image_base"]
        _shot_id_clash(e["name"], sh, name, dst, pkg, content_dir)
        for prof, anywhere in ce.clash_profiles(dst, sn):
            others = [(os.path.basename(f), i["name"], i["image_base"], i.get("xex_sha256"), i.get("relocatable"))
                      for f, i, _ in enemyproxy.package_modules(content_dir, prof)
                      if os.path.normcase(os.path.abspath(f)) != os.path.normcase(os.path.abspath(dst))
                      and not enemyproxy.is_play_copy(f)]
            hd = os.path.join(dst, ce.MODULES_DIR, prof)
            for fn in os.listdir(hd) if os.path.isdir(hd) else []:
                m = re.fullmatch(r"(DLL_[A-Za-z0-9]{5}|dllshot[A-Za-z0-9]{1,13})\.%s\.json" % prof, fn)
                if m and m.group(1) != sn:
                    try:
                        with open(os.path.join(hd, fn), encoding="utf-8") as f:
                            oi = safejson.load(f)
                        others.append(("this package", m.group(1), int(str(oi.get("image_base", "")), 16), None, runs_anywhere(oi)))
                    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                        pass
            mine_s = build["sha256"].get(sh["xex"])
            if run != name:
                mine_s = _module_xex_sha(module_json(hd, sn, prof))[1] or mine_s
            for where, on, ob, osha, oany in others:
                if on.lower() == sn.lower() and ob == sb and osha is not None and osha != mine_s:
                    raise ce.CustomEnemyError("%s's projectiles are also in %s, from a different build (same name and "
                                              "guest address, different code): take that level out first" % (e["name"], where))
                if ob == sb and on.lower() != sn.lower() and not (anywhere or oany):
                    raise ce.CustomEnemyError("%s's projectiles need the guest address 0x%08X, which %s in %s uses: take "
                                              "that level out first" % (e["name"], sb, on, where))
                if on.lower() == sn.lower() and ob != sb:
                    raise ce.CustomEnemyError("%s's projectiles are also in %s, built for another guest address: take "
                                              "that level out first" % (e["name"], where))
    game_name, runs = ce.record_name_for(e["name"], pkg, e["id"], run, lambda: ce.clone_game_name(run, pkg), taken)
    taken[ce.fnv1(game_name)] = game_name
    src = os.path.join(dst, *STAGE_DIR.split("/"), name.lower())
    info = read_store(src)
    if info.get("name") != name or int(str(info.get("image_base")), 16) != ib:
        raise ce.CustomEnemyError("%s: its files in the package are for another name or address" % e["name"])
    os.makedirs(os.path.join(dst, "dll", "enemy"), exist_ok=True)

    def put(a, b):   # (a module's file, as a build under its name here)
        with open(a, "rb") as f:
            data = f.read()
        with open(b, "wb") as f:
            f.write(data if run == name else named_file(data, name, run))
    put(os.path.join(src, info["xex"]), os.path.join(dst, "dll", "enemy", runs.get("runs", game_name) + ".dll"))
    sh = shot_of(info)
    if sh:   # (M5: its shot module; the boot scan registers every package file named dllshot..., ENEMY_AI.md §2.3)
        carried = os.path.join(src, staged_name(sh["xex"]))
        old = os.path.join(src, sh["xex"])
        if os.path.basename(old) in os.listdir(src):   # (staged before staged_name: renamed, or the game crashes at boot)
            if os.path.isfile(carried) and os.path.normcase(carried) != os.path.normcase(old):
                os.remove(old)
            else:
                os.replace(old, carried)
        os.makedirs(os.path.join(dst, "dll", "shot"), exist_ok=True)
        put(carried, os.path.join(dst, "dll", "shot", sn + ".dll"))
    sp = os.path.join(dst, "data", "enemy", run)
    warned = []   # (M4d: redrawn sprites that differ from the author's: installed, with a note)
    drawn = game_art_files(src, info, e["name"], content_dir, warnings=warned, game_data=game_data) \
        if drawn_of(info) else None   # (this PC's game files, or its store of the player's ROM)
    if os.path.isdir(sp):
        shutil.rmtree(sp)
    if drawn:   # (data/enemy/<name>/ and the dictionary are made on install: a .hodchapter never carries them)
        os.makedirs(sp)
        for fn, b in sorted(drawn[0].items()):
            if not re.fullmatch(r"[pfc]_[a-z0-9_]{1,12}\.(opd|csr|col)", fn):
                raise ce.CustomEnemyError("%s: bad sprite file name %r" % (e["name"], fn))
            with open(os.path.join(sp, fn), "wb") as f:
                f.write(b)
    else:
        shutil.copytree(os.path.join(src, "sprites"), sp)
    if run != name:   # (its sprite files: the names its XEX loads now)
        with open(os.path.join(src, info["xex"]), "rb") as f:
            mains = main_opds(f.read(), name)
        for m in mains:
            ce.rename_sprite_set(sp, m + ".opd", sprite_rename(m, run), e["name"], need_palette=False)
    if e.get("sounds"):   # (own sounds: its voice bank in data/sound, both languages, from the WAVs write_recipe packed)
        from .. import enemysounds
        from . import soundlib
        if [s.get("name") for s in e["sounds"]] != list(info.get("sounds") or ()):
            raise ce.CustomEnemyError("%s: its sounds differ from the ones its build was made with: its author must "
                                      "build it again" % e["name"])
        clips = rom_sound_clips(src, info, e)   # (2026-12-05: sounds from the player's ROM, decoded on this PC)
        try:
            for i, s in enumerate(e["sounds"]):
                if i not in clips:
                    clips[i] = enemysounds.read_wav(os.path.join(dst, *ce.SOUNDS_DIR.split("/"), s["file"]))
            files = enemysounds.build_bank(soundlib.own_tag(name).replace(name[4:], run[4:], 1), [clips[i] for i in range(len(e["sounds"]))],
                                           enemysounds.nears(e["sounds"]))
        except (enemysounds.SoundError, soundlib.SoundSpecError, KeyError, TypeError) as ex:
            raise ce.CustomEnemyError("%s: its sounds could not be made into a bank (%s)" % (e["name"], ex))
        os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
        for fn, blob in files.items():
            with open(os.path.join(dst, "data", "sound", fn), "wb") as f:
                f.write(blob)
    gi = ce.record_index(pkg, k)   # (None past the 10th: OpenHoD numbers it itself)
    blob = None
    if drawn and drawn[1] and e.get("bestiary"):   # (its portrait drawn from a game frame)
        blob = drawn[1]
    elif e.get("bestiary") and info.get("portrait") and os.path.exists(os.path.join(src, info["portrait"])):
        with open(os.path.join(src, info["portrait"]), "rb") as f:
            blob = f.read()
    pictured = blob is not None
    if pictured:
        ce._write_portrait(dst, pkg, k, blob)
    r = records.make_record(e, game_name, pkg, k, pictured)
    o = {"id": e["id"], "name": e["name"], "game_name": game_name, "index": gi, "base": OWN_BASE, "clone": False,
         "own": True, **runs, **({"own_name": name, "module": run} if run != name else {})}
    ce._overflow_entry(o, pkg, k)
    if warned:
        o["note"] = "; ".join(warned)
    return r, o
