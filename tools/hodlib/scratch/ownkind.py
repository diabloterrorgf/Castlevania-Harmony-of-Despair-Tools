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
import time

from .. import customenemies as ce
from .. import safejson
from . import records

OWN_BASE = ce.OWN_BASE   # "own"
FORMAT = 1
STAGE_DIR = "data/enemy/own"


def store(name, root=None):
    return os.path.join(ce.module_store(root), name, "own")


SHOT_TYPE = 11                 # (M5) the shot registry's category of an own enemy's shot module (CotM's too)
SHOT_ID0 = 0x6000              # its id: 0x6000 + the enemy's guest slot number (slots are unique per install)
SHOT_NAME_RE = re.compile(r"[a-z0-9][a-z0-9 ]{0,14}\Z")


def shot_key(image_base):
    """(M5) The registry key (type, id) of the shot module of the own enemy at image_base."""
    from ..enemyclone import SLOT_FIRST, SLOT_SIZE
    return SHOT_TYPE, SHOT_ID0 + (image_base - SLOT_FIRST) // SLOT_SIZE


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


def own_shots(names, image_base):
    """{name: (type, id)} of an own enemy's shots, in shot-index order (enemyai.compile_script's own_shots)."""
    t, i = shot_key(image_base)
    return {n: (t, i) for n in names or ()}


def clean(label, own):
    """The "own" part of a level's custom enemy, checked -> {"name", "image_base"} (+ "shots": its own projectiles'
    names, M5, when it has any; + "boss": True when it is a boss). Raises CustomEnemyError."""
    from ..enemyclone import SLOT_FIRST, SLOT_LAST, SLOT_SIZE
    if not isinstance(own, dict):
        raise ce.CustomEnemyError("%s: damaged data of an enemy made from scratch" % label)
    name = str(own.get("name", ""))
    ib = own.get("image_base")
    ib = int(ib, 16) if isinstance(ib, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", ib) else ib
    if not ce.clone_letters_ok(name):
        raise ce.CustomEnemyError("%s: bad game name %r for an enemy made from scratch" % (label, name[:20]))
    if not (isinstance(ib, int) and not isinstance(ib, bool) and SLOT_FIRST <= ib <= SLOT_LAST
            and (ib - SLOT_FIRST) % SLOT_SIZE == 0):
        raise ce.CustomEnemyError("%s: bad guest address for its module" % label)
    out = {"name": name, "image_base": ib}
    sh = own.get("shots")
    if sh:   # (names only here: the shots themselves are in the enemy's build)
        names = [s.get("name") if isinstance(s, dict) else s for s in sh] if isinstance(sh, list) else None
        if not names or len(names) > 8 or len(set(names)) != len(names) or \
                not all(isinstance(n, str) and SHOT_NAME_RE.match(n) for n in names):
            raise ce.CustomEnemyError("%s: damaged projectiles of its own" % label)
        out["shots"] = names
    if own.get("boss") is not None and not isinstance(own["boss"], bool):
        raise ce.CustomEnemyError("%s: damaged boss setting" % label)
    if own.get("boss"):
        out["boss"] = True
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


def build_enemy(name, image_base, spec, sprites, portrait=None, ai=None, extra=None, modules=("dojutsu", "wrexxial"),
                log=print, root=None, build_profile=None, shots=None, shot=None, sounds=None):
    """(M3) Build an own enemy whole: its AI (an Enemy Maker AI description: compiled into the XEX, which must be the
    spec's program), the XEX, the store (own.json records the AI and its SHA-256), and its host libraries for each
    profile (each records the XEX it was built from). shot: (M5) None or (shotlib.ShotSpec, its guest address): its
    own shot module, stored and built beside it. -> (store folder, xex, info)."""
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
                sspec.name != shot_module_name(name) or (sspec.type, sspec.id) != shot_key(image_base):
            raise ce.CustomEnemyError("%s: its shots and its shot module disagree" % name)
        try:
            shot_xex = shotlib.build_xex(sspec, sbase)[0]
        except shotlib.ShotError as ex:
            raise ce.CustomEnemyError("%s: %s" % (name, ex))
        more["shot"] = {"name": sspec.name, "image_base": "0x%08X" % sbase, "xex": sspec.name + ".xex",
                        "type": sspec.type, "id": sspec.id}
        more["shot_base"] = "0x%08X" % sbase
    elif spec.shots:
        raise ce.CustomEnemyError("%s: its AI shoots but it has no shot module" % name)
    d = write_store(name, image_base, xex, sprites, portrait, root=root, extra=more, shot_xex=shot_xex)
    for prof in modules:
        t = time.time()
        if build_profile:
            build_profile(prof, log, name, image_base)
        else:
            build_modules(name, image_base, (prof,), root=root, log=log)
        log("%s: built in %.1f s" % (prof, time.time() - t))
    return d, xex, info


def _sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def write_store(name, image_base, xex, sprites, portrait=None, root=None, extra=None, shot_xex=None):
    """Put a built enemy's files in the store. sprites: {file name: bytes}; portrait: DDS bytes or None; shot_xex:
    (M5) its shot module's XEX (extra["shot"] names it). -> the store folder."""
    d = store(name, root)
    if os.path.isdir(d):
        shutil.rmtree(d)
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
    return d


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
        from ..enemyclone import SLOT_FIRST, SLOT_LAST, SLOT_SIZE
        try:
            ok = isinstance(sh, dict) and sh.get("name") == shot_module_name(str(info.get("name"))) and \
                sh.get("xex") == sh["name"] + ".xex" and sh["xex"] in info["sha256"] and \
                SLOT_FIRST <= int(str(sh.get("image_base")), 16) <= SLOT_LAST and \
                (int(str(sh.get("image_base")), 16) - SLOT_FIRST) % SLOT_SIZE == 0 and \
                (sh.get("type"), sh.get("id")) == shot_key(int(str(info.get("image_base")), 16)) and                 int(str(sh.get("image_base")), 16) != int(str(info.get("image_base")), 16)
        except (ValueError, TypeError, KeyError):
            ok = False
        if not ok:
            raise ce.CustomEnemyError("%s: its build record is damaged (shot module)" % label)
    elif any(SHOT_XEX_RE.match(k) for k in sh_keys(info)):
        raise ce.CustomEnemyError("%s: its build record is damaged (a shot module it does not name)" % label)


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
    ROM's files is not ready."""
    from . import ownrom
    if not ownrom.ready(own):
        raise ce.CustomEnemyError(rom_needs_message(label, ownrom.label_of(own["rom"])))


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
    its rebuild record's source/ pictures (the set check_pack_store wants)."""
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


PACK_FILE_RE = re.compile(r"(own\.json|DLL_[A-Za-z0-9]{5}\.xex|dllshot[A-Za-z0-9]{5}\.xex|portrait\.dds|sprites/[pfc]_[a-z0-9_]{1,12}\.(opd|csr|col)|"
                          r"source/(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|/|\Z))[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg))\Z",
                          re.I)   # (Windows' reserved device names refused in source/, M4d)


def check_pack_store(files, name, image_base):
    """A store someone else's share pack brings ({relative path: bytes}), checked before anything is written: own.json
    is this enemy's (name, address), every file it lists is there with its SHA-256 and nothing else is; a game-art build
    brings no sprites and no drawn portrait (they are drawn from this PC's game on install) but its rebuild record and
    author pictures. -> (own.json, XEX SHA-256). Raises ValueError."""
    from . import ownedit
    if "own.json" not in files or any(not PACK_FILE_RE.match(r) for r in files):
        raise ValueError("unexpected files")
    from .. import safejson
    info = safejson.loads(files["own.json"])
    if not isinstance(info, dict) or info.get("kind") != "own" or info.get("format") != FORMAT or info.get("name") != name \
            or int(str(info.get("image_base")), 16) != image_base:
        raise ValueError("not this enemy's build")
    try:
        check_info(info, "its build")
    except ce.CustomEnemyError as ex:
        raise ValueError(str(ex))
    game = drawn_of(info)
    listed = {(fn if fn.endswith(".xex") else "sprites/" + fn): sha for fn, sha in info["sha256"].items()}
    if info.get("portrait"):
        listed["portrait.dds"] = info.get("portrait_sha256")
    want = {name + ".xex", "own.json"}
    if shot_of(info):   # (M5: its shot module's XEX travels in both kinds of build)
        want.add(shot_of(info)["xex"])
    if game:
        r = info.get("rebuild")
        if not isinstance(r, dict) or r.get("portrait") not in ("author", "auto"):
            raise ValueError("a game-art build without its rebuild record")
        try:
            own = ownedit.validate(r.get("own"))
        except ownedit.OwnEditError as ex:
            raise ValueError(str(ex))
        if own["name"] != name or not rebuild_matches(own, info):
            raise ValueError("its rebuild record is not this build's")
        want |= {"source/" + n for n in ownedit.source_pictures(own)}
        if info.get("portrait") and r["portrait"] == "author":
            want.add("portrait.dds")
    else:
        if any(r.startswith("source/") for r in files):
            raise ValueError("unexpected files")
        want |= set(listed)
    if set(files) != want or (name + ".xex") not in listed:
        raise ValueError("files missing or extra" + (" (it must not carry game pictures or ROM pictures)" if game else ""))
    for rel in files:
        sha = listed.get(rel)
        if sha is not None and hashlib.sha256(files[rel]).hexdigest() != sha:
            raise ValueError("a file differs from its record")
    return info, listed[name + ".xex"]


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


def build_modules(name, image_base, profiles=("dojutsu", "wrexxial"), root=None, log=print):
    """Build the host libraries from the stored XEX for each recomp (hodlib/enemymodule.build, base=None: nothing to
    carry over from a DLC module). -> {profile: (module info, seconds)}."""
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
        info = enemymodule.build(prof, xex, name, image_base, os.path.join(ce.module_store(root), name, prof), log=log)
        record_xex(name, prof, _sha(xex), root)
        if sh:   # (M5: its shot module, dll/shot/, in the same folder)
            sx = os.path.join(store(name, root), sh["xex"])
            enemymodule.build(prof, sx, sh["name"], sh["image_base"], os.path.join(ce.module_store(root), name, prof),
                              log=log, guest_dir="dll/shot")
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


def stage(dst, e, modules=None):
    """write_recipe's part for an own enemy: its stored files into the built package (data/enemy/own/<name>/) and
    its host libraries into hodmods/<profile>/. Returns the recipe entry's "own" with the profiles."""
    own = e["own"]
    name = own["name"]
    src = os.path.join(modules or ce.module_store(), name, "own")   # (modules: the module store write_recipe uses)
    if not os.path.isdir(src):
        raise ce.CustomEnemyError("%s has not been built yet (no %s)" % (e["name"], src))
    info = read_store(src)
    want = own["image_base"] if isinstance(own["image_base"], int) else int(str(own["image_base"]), 16)
    if info.get("name") != name or int(str(info.get("image_base")), 16) != want:
        raise ce.CustomEnemyError("%s: its build is for another name or guest address: build it again" % e["name"])
    if ai_sha(e.get("ai")) != info.get("ai_sha256"):   # (M3: its AI is compiled into its XEX)
        raise ce.CustomEnemyError("%s: its AI differs from the one its build was made with: build it again" % e["name"])
    if [s.get("name") for s in e.get("sounds") or ()] != list(info.get("sounds") or ()):   # (own sounds: its XEX's cues)
        raise ce.CustomEnemyError("%s: its sounds differ from the ones its build was made with: build it again" % e["name"])
    if bool(own.get("boss")) != bool(info.get("boss")):   # (the boss setting is in its XEX: guestlib EnemySpec.boss)
        raise ce.CustomEnemyError("%s: its boss setting differs from the one its build was made with: build it again" % e["name"])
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
    for prof, d in built.items():
        with open(os.path.join(d, "%s.%s.json" % (name, prof)), encoding="utf-8") as f:
            mi = safejson.load(f)
        if int(str(mi.get("image_base", "")), 16) != want:
            raise ce.CustomEnemyError("%s: its enemy module for %s was built for another guest address" % (e["name"], prof))
        xs = mi.get("xex_sha256")
        if xs is not None and xs != info["sha256"].get(name + ".xex"):
            raise ce.CustomEnemyError("%s: its enemy module for %s was built from another build of it (a different XEX): "
                                      "build it again" % (e["name"], prof))
        h = os.path.join(dst, ce.MODULES_DIR, prof)
        os.makedirs(h, exist_ok=True)
        for f in ("harmonyrecomp_%s.dll" % name, "%s.%s.json" % (name, prof)):
            shutil.copyfile(os.path.join(d, f), os.path.join(h, f))
        sh = shot_of(info)
        if sh:   # (M5: its shot module's, built from this build's shot XEX)
            try:
                with open(module_json(d, sh["name"], prof), encoding="utf-8") as f:
                    smi = safejson.load(f)
                ok = int(str(smi.get("image_base", "")), 16) == sh["image_base"] and \
                    smi.get("xex_sha256") == info["sha256"].get(sh["xex"]) and \
                    os.path.isfile(os.path.join(d, "harmonyrecomp_%s.dll" % sh["name"]))
            except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                ok = False
            if not ok:
                raise ce.CustomEnemyError("%s: its shot module for %s is missing or from another build: build it again"
                                          % (e["name"], prof))
            for f in ("harmonyrecomp_%s.dll" % sh["name"], "%s.%s.json" % (sh["name"], prof)):
                shutil.copyfile(os.path.join(d, f), os.path.join(h, f))
    out = dict(own, image_base="0x%08X" % want, profiles=sorted(built))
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


def finalize_one(dst, pkg, k, e, taken, content_dir, game_data=None):
    """customenemies._finalize's part for an own enemy (k-th record of package pkg). taken: {fnv1 hash: name} of the
    names already used (updated). -> (record, installed entry)."""
    from .. import enemyproxy
    own = e["own"]
    name, ib = own["name"], own["image_base"]
    game_name = ce.clone_game_name(name, pkg)
    for prof in ("dojutsu", "wrexxial"):   # (its own modules must be built for its address)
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
    for prof in ("dojutsu", "wrexxial"):
        ok, xs = _module_xex_sha(module_json(os.path.join(dst, ce.MODULES_DIR, prof), name, prof))
        if xs is not None and xs != mine:
            raise ce.CustomEnemyError("%s: its enemy module for %s was built from another build of it (a different XEX): "
                                      "its author must build it again" % (e["name"], prof))
    for prof in ("dojutsu", "wrexxial"):   # (another installed level's module at the same address or name)
        for folder, info, _ in enemyproxy.package_modules(content_dir, prof):
            if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(dst)) or enemyproxy.is_play_copy(folder):
                continue
            if info["name"].lower() == name.lower() and info["image_base"] == ib:   # (the same enemy: the same build?)
                theirs = info.get("xex_sha256")
                if theirs is None:   # (a build from before the record: its own installed XEX tells)
                    px = enemyproxy._own_xex_in(folder, name)
                    theirs = _sha(px) if px else None
                if theirs is not None and theirs != mine:
                    raise ce.CustomEnemyError(
                        "%s is also in %s, from a different build (same name and guest address, different code): only "
                        "one module can run for that name, so one level would run the other's code: take that level out "
                        "first, or give this enemy another name" % (e["name"], os.path.basename(folder)))
            if info["image_base"] == ib and info["name"].lower() != name.lower():
                raise ce.CustomEnemyError("%s needs the guest address 0x%08X, which %s in %s uses: take that level out "
                                          "first" % (e["name"], ib, info["name"], os.path.basename(folder)))
            if info["name"].lower() == name.lower() and info["image_base"] != ib:
                raise ce.CustomEnemyError("%s is also in %s, built for another guest address: take that level out "
                                          "first" % (e["name"], os.path.basename(folder)))
    sh = shot_of(read_store(os.path.join(dst, *STAGE_DIR.split("/"), name.lower())))
    if sh:   # (M5: its shot module's address and name against every other module, this package's too)
        sn, sb = sh["name"], sh["image_base"]
        for prof in ("dojutsu", "wrexxial"):
            others = [(os.path.basename(f), i["name"], i["image_base"], i.get("xex_sha256"))
                      for f, i, _ in enemyproxy.package_modules(content_dir, prof)
                      if os.path.normcase(os.path.abspath(f)) != os.path.normcase(os.path.abspath(dst))
                      and not enemyproxy.is_play_copy(f)]
            hd = os.path.join(dst, ce.MODULES_DIR, prof)
            for fn in os.listdir(hd) if os.path.isdir(hd) else []:
                m = re.fullmatch(r"(DLL_[A-Za-z0-9]{5}|dllshot[A-Za-z0-9]{1,13})\.%s\.json" % prof, fn)
                if m and m.group(1) != sn:
                    try:
                        with open(os.path.join(hd, fn), encoding="utf-8") as f:
                            others.append(("this package", m.group(1), int(str(safejson.load(f).get("image_base", "")), 16), None))
                    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                        pass
            mine_s = read_store(os.path.join(dst, *STAGE_DIR.split("/"), name.lower()))["sha256"].get(sh["xex"])
            for where, on, ob, osha in others:
                if on.lower() == sn.lower() and ob == sb and osha is not None and osha != mine_s:
                    raise ce.CustomEnemyError("%s's projectiles are also in %s, from a different build (same name and "
                                              "guest address, different code): take that level out first" % (e["name"], where))
                if ob == sb and on.lower() != sn.lower():
                    raise ce.CustomEnemyError("%s's projectiles need the guest address 0x%08X, which %s in %s uses: take "
                                              "that level out first" % (e["name"], sb, on, where))
                if on.lower() == sn.lower() and ob != sb:
                    raise ce.CustomEnemyError("%s's projectiles are also in %s, built for another guest address: take "
                                              "that level out first" % (e["name"], where))
    if ce.fnv1(game_name) in taken:
        raise ce.CustomEnemyError("%s: its game name %s clashes with %s (pick another package)"
                                  % (e["name"], game_name, taken[ce.fnv1(game_name)]))
    taken[ce.fnv1(game_name)] = game_name
    src = os.path.join(dst, *STAGE_DIR.split("/"), name.lower())
    info = read_store(src)
    if info.get("name") != name or int(str(info.get("image_base")), 16) != ib:
        raise ce.CustomEnemyError("%s: its files in the package are for another name or address" % e["name"])
    os.makedirs(os.path.join(dst, "dll", "enemy"), exist_ok=True)
    shutil.copyfile(os.path.join(src, info["xex"]), os.path.join(dst, "dll", "enemy", game_name + ".dll"))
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
        shutil.copyfile(carried, os.path.join(dst, "dll", "shot", sh["name"] + ".dll"))
    sp = os.path.join(dst, "data", "enemy", name)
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
            files = enemysounds.build_bank(soundlib.own_tag(name), [clips[i] for i in range(len(e["sounds"]))])
        except (enemysounds.SoundError, soundlib.SoundSpecError, KeyError, TypeError) as ex:
            raise ce.CustomEnemyError("%s: its sounds could not be made into a bank (%s)" % (e["name"], ex))
        os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
        for fn, blob in files.items():
            with open(os.path.join(dst, "data", "sound", fn), "wb") as f:
                f.write(blob)
    gi = ce.global_index(pkg, k)
    pictured = False
    if drawn and drawn[1] and e.get("bestiary"):   # (its portrait drawn from a game frame)
        os.makedirs(os.path.join(dst, "data", "enemy", "dictionary"), exist_ok=True)
        with open(os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi), "wb") as f:
            f.write(drawn[1])
        pictured = True
    elif e.get("bestiary") and info.get("portrait") and os.path.exists(os.path.join(src, info["portrait"])):
        os.makedirs(os.path.join(dst, "data", "enemy", "dictionary"), exist_ok=True)
        shutil.copyfile(os.path.join(src, info["portrait"]),
                        os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi))
        pictured = True
    r = records.make_record(e, game_name, pkg, k, pictured)
    o = {"id": e["id"], "name": e["name"], "game_name": game_name, "index": gi, "base": OWN_BASE, "clone": False,
         "own": True}
    if warned:
        o["note"] = "; ".join(warned)
    return r, o
