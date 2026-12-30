"""The code of a level's enemies with code of their own, clones and enemies made from scratch: their host libraries (DLLs)
and, for one made from scratch, the Xbox code (XEX) its library is built from.

No shared file carries one (user 2026-12-22: "no DLLs from shared files"): a .hodchapter, share pack or .hodenemy holds what
an enemy is, and each PC builds its library from that and the player's own game files. An older file's DLLs are ignored,
and a file with a program anywhere else is refused (hidden_programs). A chapter's install takes the libraries from the
module store of this PC (place), and only ones made for the very enemy the chapter brings (misfit).

Nor does one carry an XEX (user 2026-12-22: "Block it"): it is compiled code of whoever sent the file. A clone needs none
(made here from the player's own game files). An enemy made from scratch, with own, game or ROM pictures alike, has only the
one its author's PC built, so it works where the Enemy Maker built it. In a file such an enemy travels as data and script
(hodlib/scriptenemies.py: no code, so it is no item here); a level with one that can't isn't shared (share_refusal). An older
file's XEX is left out (left_out); an install takes the one built here, or refuses (own_code).

An item is {"name": the game name, "label": for people, "kind": "clone" / "own", "e": the recipe's or level's entry, "info":
an own enemy's build record (own.json) that the file brings, None: the store's}.
"""
import os
import struct
import zipfile

from . import customenemies, modulelib, safejson

NOT_SHARED = ("it was made from scratch the old way, and such an enemy can't be used from a shared file: its code was left out, because "
              "it would run on your PC. Ask its author for a new export without it")
NO_BUILDER = ("it is a copy of a DLC enemy, and OpenHoD can't use one from a shared file yet: it needs a library that can't be built on "
              "this PC. Copies of base-game enemies work")
OTHER_BUILD = ("the build of it on this PC is not the one this chapter was made with. If the level is yours, install it again from "
               "the Level Editor. An enemy's code is never taken from a file")
IGNORED = "%d enemy DLL%s in the file %s ignored: enemies are built on your own PC"
PROGRAM_EXTS = (".dll", ".exe", ".so", ".dylib", ".aot", ".o", ".obj", ".sys", ".scr", ".com", ".bat", ".cmd", ".ps1",
                ".vbs", ".js", ".msi", ".lnk", ".xex")


def ignored_note(n):
    return IGNORED % (n, "" if n == 1 else "s", "was" if n == 1 else "were")


def is_xex(head):
    """Whether a file that starts with `head` is Xbox 360 code (any version of the format)."""
    return head[:3] == b"XEX" and head[3:4] in (b"2", b"1", b"0", b"?", b"-", b"%")


def _is_program(z, info):
    """Whether a zip entry is a program: a PE file (Windows: DLL, EXE), an ELF or a Mach-O one, or Xbox code."""
    with z.open(info) as f:
        head = f.read(64)
        if is_xex(head):
            return True
        if head[:4] in (b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe"):
            return True
        if head[:2] != b"MZ" or len(head) < 64:
            return False
        at = struct.unpack_from("<I", head, 60)[0]
        if at > 1 << 20:
            return False
        rest = head + f.read(max(0, at + 4 - len(head)))
        return rest[at:at + 4] == b"PE\0\0"


def hidden_programs(z, known):
    """The entries of a shared file that hold a program (for a PC or an Xbox), or have the name of one, outside the places older
    files kept enemy code in. known(name): whether it is one of those (whoever reads the file must never take it)."""
    out = []
    for i in z.infolist():
        if i.is_dir() or known(i.filename):
            continue
        if i.filename.lower().endswith(PROGRAM_EXTS) or _is_program(z, i):
            out.append(i.filename)
    return out


# ---------------------------------------------------------------- which enemies
def items(enemies, info_of=None):
    """The items of a recipe's or level's enemies, one per game name (one that comes as data and script has no code: none).
    info_of(name): an own enemy's build record."""
    from . import scriptenemies
    out, seen = [], set()
    for e in enemies if isinstance(enemies, list) else []:
        kind = next((k for k in ("own", "clone") if e.get(k) and isinstance(e[k], dict)), None) if isinstance(e, dict) else None
        name = str(e[kind].get("name", "")) if kind else ""
        if not kind or scriptenemies.def_of(e) or not customenemies.CLONE_NAME_RE.match(name) or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"name": name, "label": " ".join(str(e.get("name") or name).split())[:40] or name, "kind": kind, "e": e,
                    "info": info_of(name) if info_of and kind == "own" else None})
    return out


def _own_folder(name):
    from .scratch import ownkind
    return "package/%s/%s/" % (ownkind.STAGE_DIR, name.lower())


def of_zip(z):
    """The items of an open .hodchapter (its recipe and its own enemies' build records); [] without a recipe."""
    names, rec = set(z.namelist()), "package/" + customenemies.RECIPE
    if rec not in names:
        return []
    r = safejson.loads(z.read(rec).decode("utf-8"))

    def info_of(name):
        from .scratch import ownkind
        n = _own_folder(name) + "own.json"
        try:
            info = safejson.loads(z.read(n)) if n in names else None
            if not isinstance(info, dict) or info.get("kind") != "own" or info.get("name") != name:
                return {}
            ownkind.check_info(info, name)
            return info
        except (ValueError, KeyError, TypeError, AttributeError, customenemies.CustomEnemyError):
            return {}   # (damaged: no library is made for it)
    return items(r.get("enemies") if isinstance(r, dict) else None, info_of)


def is_own_code(name):
    """Whether a .hodchapter's entry is where older tools kept the Xbox code of an enemy made from scratch, or an installed
    level's shot module (a level's only one: its clones have none of their own)."""
    from .scratch import ownkind
    n = name.lower()
    return (n.startswith("package/%s/" % ownkind.STAGE_DIR) and n.endswith(".xex")) or \
        (n.startswith("package/dll/shot/") and n.endswith(".dll"))


def own_labels(enemies):
    """The names, for people, of a recipe's or level's enemies made from scratch."""
    return [i["label"] for i in items(enemies) if i["kind"] == "own"]


def of_folder(folder):
    """own_labels of an installed level."""
    try:
        with open(os.path.join(folder, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            r = safejson.load(f)
    except (OSError, ValueError, RecursionError):
        return []
    return own_labels(r.get("enemies") if isinstance(r, dict) else None)


def share_refusal(project):
    """Why a level can't be shared ("" when it can): it places an enemy made from scratch that can't go as data and script. It
    is not just left out: the level would lose a boss, or a fight, that its author meant to be there."""
    from . import scriptenemies
    own = [i for i in _placed(scriptenemies.complete(project)) if i["kind"] == "own"]
    if not own:
        return ""
    return ("this level can't be shared yet, and no file was written. %s. A shared file holds an enemy as its pictures and its script, "
            "never its code. In your own game the level works as it is (Play and Install)" % scriptenemies.why_not(own[0]["e"]))


def clone_note(project):
    """What the author of a level that places copies of DLC enemies should know before sharing it ("" without any)."""
    from . import dlccopies
    clones = [i for i in of_project(project) if i["kind"] == "clone"]
    names = [i["label"] for i in clones]
    if not names:
        return ""
    one = len(names) == 1
    if dlccopies.supported() and all(dlccopies.on_official(i["e"], project.get("custom_enemies")) for i in clones):
        from .gamepaths import OFFICIAL_NAMES
        dlcs = sorted({OFFICIAL_NAMES.get(customenemies.BASES[i["e"]["base"]][0], "?") for i in clones})
        return ("%s: %s. Players need the newest OpenHoD and the official DLC %s: without that DLC the game leaves %s out of the level" % (
            ", ".join(names), "a copy of a DLC enemy" if one else "copies of DLC enemies", " and ".join(dlcs), "it" if one else "them"))
    return ("%s: %s. Shared files never carry the library %s: players press Build enemies on the level's card in the "
            "newest HoD Tools for Windows, which builds it on their PC. OpenHoD players can't play the level without that. Copies of base-game enemies work for everyone"
            % (", ".join(names), "a copy of a DLC enemy" if one else "copies of DLC enemies", "it needs" if one else "each needs"))


def of_pack(path):
    """of_zip of a .hodchapter's path; [] for one that can't be read (chapterpack.read_manifest says why)."""
    from . import ziputil
    try:
        with ziputil.SafeZip(path) as z:
            return of_zip(z)
    except (OSError, ValueError, KeyError, AttributeError, RecursionError, zipfile.BadZipFile):
        return []


def of_project(project):
    """The items of a level's placed enemies: what the game on this PC needs built for it. On one that runs enemies from their
    script, none that has one does."""
    from . import scriptenemies
    if scriptenemies.supported():
        return _placed(scriptenemies.complete(project))
    ces = project.get("custom_enemies")
    return _placed(dict(project, custom_enemies=[dict(e, own={k: v for k, v in e["own"].items() if k != "def"}) if scriptenemies.def_of(e) else e
                                                 for e in ces]) if isinstance(ces, list) else project)


def _placed(project):
    used = customenemies.placed_ids(project)
    return items([e for e in project.get("custom_enemies") or [] if isinstance(e, dict) and e.get("id") in used])


# ---------------------------------------------------------------- the libraries here
def _store_info(name, store=None):
    from .scratch import ownkind
    try:
        return ownkind.read_store(os.path.join(store or customenemies.module_store(), name, "own"))
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, customenemies.CustomEnemyError):
        return None


def _names(item, info=None):
    """The libraries an item needs: its own and, for an own enemy that shoots, its projectiles'."""
    if item["kind"] == "own" and (item["e"]["own"].get("shots") or (info or {}).get("shot")):
        return [item["name"], "dllshot" + item["name"][4:]]
    return [item["name"]]


def own_code(item, store=None):
    """"" when this PC's module store has the Xbox code (XEX, also its projectiles') of an item made from scratch, the very one
    its record names; else why not, for people."""
    from .scratch import ownkind
    here = _store_info(item["name"], store)
    if not here:
        return NOT_SHARED
    want = {fn: sha for fn, sha in (item["info"] if item["info"] is not None else here).get("sha256", {}).items() if fn.endswith(".xex")}
    if item["name"] + ".xex" not in want:
        return "its build record is missing or damaged"
    root = os.path.join(store or customenemies.module_store(), item["name"], "own")
    for fn, sha in want.items():
        try:
            if here["sha256"].get(fn) != sha or ownkind._sha(os.path.join(root, fn)) != sha:
                return OTHER_BUILD
        except OSError:
            return OTHER_BUILD
    return ""


def misfit(item, prof, store=None, exe=None):
    """'' when this PC has the library of `item` for the game `prof`, built here for the very enemy the item is; else why not.
    exe: the game: one it can't load doesn't count (after an update of the game)."""
    from .scratch import ownkind
    name, e = item["name"], item["e"]
    d = customenemies.module_profiles(name, store).get(prof)
    if not d:
        return "not built on this PC yet"
    if item["kind"] == "own" and own_code(item, store):
        return "its code is not on this PC"
    try:
        want = customenemies.clone_base(e[item["kind"]])
        if item["kind"] == "own":
            info = item["info"] if item["info"] is not None else _store_info(name, store)
            if not info:
                return "its build record is missing or damaged"
            if e["own"].get("shots") and not ownkind.shot_of(info):
                return "its build has no projectiles"
            why = ownkind._stale_module(info, ownkind.shot_of(info), want, d, prof)
            if why:
                return why
            return _loads(item, info, d, exe)
        with open(os.path.join(d, "%s.%s.json" % (name, prof)), encoding="utf-8") as f:
            mi = safejson.load(f)
        if int(str(mi.get("image_base", "")), 16) != want:
            return "built for another guest address"
        if mi.get("boss") != e["clone"].get("boss"):
            return "built with another boss setting"
        if float(mi.get("scale") or 1.0) != float((e.get("art") or {}).get("scale") or 1.0):
            return "built for another size"
        if mi.get("base") not in (None, e.get("base")):
            return "built from another enemy"
        return _loads(item, None, d, exe)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, customenemies.CustomEnemyError):
        return "its library can't be read"


def _loads(item, info, d, exe):
    from . import enemyproxy
    return next((why for n in _names(item, info) for why in [enemyproxy.load_problem(exe, os.path.join(d, modulelib.module_file(n)))]
                 if why), "") if exe else ""


OLD_ENGINE = "built by an older or newer HoD Tools, with other rules for its AI"


def old_engine(item, prof, store=None):
    """OLD_ENGINE when the library of a copy of a DLC enemy runs, but was built from another AI engine than these tools' and this PC
    can build it again; else "" (it is used as it is: one that can't be built again still runs, and the notes say it is old)."""
    from . import enemylib, enemymodule
    if item["kind"] != "clone":   # (no AI engine in the others)
        return ""
    d = customenemies.module_profiles(item["name"], store).get(prof)
    was = enemylib._engine_of(d, item["name"], prof) if d else None
    if not was or was == enemylib._engine_now() or cannot(item, prof, store) or enemymodule.available(prof):
        return ""
    return OLD_ENGINE


def newer_here(folder, its, prof, store=None):
    """Whether the installed package `folder` of the items `its` holds a library built from another AI engine than these tools' that
    this PC has built again since: putting the chapter in once more brings the new one. An install may have given a library another
    name (customenemies.local_name): the installed recipe says which, by the enemy's id."""
    from . import enemylib
    d = os.path.join(folder, customenemies.MODULES_DIR, prof)
    if not os.path.isdir(d):
        return False
    try:
        with open(os.path.join(folder, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            r = safejson.load(f)
        named = {str(x.get("id")): str(x["clone"].get("name")) for x in r["enemies"] if isinstance(x, dict) and isinstance(x.get("clone"), dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        named = {}
    now = enemylib._engine_now()
    for item in its:
        here = customenemies.module_profiles(item["name"], store).get(prof) if item["kind"] == "clone" else None
        if not here or not now or enemylib._engine_of(here, item["name"], prof) != now:
            continue   # (an install would bring no newer one)
        if enemylib._engine_of(d, named.get(str(item["e"].get("id")), item["name"]), prof) not in (None, now):
            return True
    return False


def missing(its, prof, store=None, exe=None):
    """[(item, why)] of the items without a usable library for `prof` here, or with one that has to be built again after an update of
    HoD Tools (old_engine). A copy of a DLC enemy needs none in a game that runs it on the official module (hodlib/dlccopies.py)."""
    from . import dlccopies
    its = list(its)
    if dlccopies.supported(exe):
        its = [i for i in its if i["kind"] != "clone" or not dlccopies.on_official(i["e"], [x["e"] for x in its])]
    return [(i, why) for i in its for why in [misfit(i, prof, store, exe) or old_engine(i, prof, store)] if why] if prof else []


AGAIN = "This version of OpenHoD needs them built again once: the update changed the part of the game they plug into."

AGAIN_TOOLS = "This version of HoD Tools builds them again once: the update changed how such enemies run their AI."


def again(miss):
    """AGAIN when an update of the game is why one of missing()'s items has to be built, AGAIN_TOOLS when one of the tools is, else ""."""
    from . import enemyproxy
    whys = {why for _, why in miss}
    return AGAIN if enemyproxy.OTHER_SDK in whys else AGAIN_TOOLS if OLD_ENGINE in whys else ""


def described(its, store=None):
    """{profile: [{file, name, image_base, layout, relocatable?}]} of the libraries an install puts in: what the Mod Loader
    checks a new chapter's addresses with."""
    from . import relocmodule
    out = {}
    for item in its:
        for prof, d in customenemies.module_profiles(item["name"], store).items():
            if misfit(item, prof, store):
                continue
            for n in _names(item, item["info"]):
                try:
                    with open(os.path.join(d, "%s.%s.json" % (n, prof)), encoding="utf-8") as f:
                        mi = safejson.load(f)
                    m = {"file": modulelib.module_file(n), "name": n, "image_base": str(mi.get("image_base", "")),
                         "layout": mi.get("layout") if isinstance(mi.get("layout"), (int, str)) else None}
                    if relocmodule.runs_anywhere(dict(mi, profile=prof)):
                        m["relocatable"] = True
                except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                    continue
                out.setdefault(prof, []).append(m)
    return dict(sorted(out.items()))


def place(dst, store=None):
    """Put the libraries of the package folder `dst`'s enemies in it (hodmods/<profile>/), from this PC's module store, in
    place of whatever is there, and the Xbox code of the ones made from scratch. -> the items' names placed. Raises
    CustomEnemyError for one made from scratch whose code isn't here."""
    import shutil

    from .scratch import ownkind
    path = os.path.join(dst, *customenemies.RECIPE.split("/"))
    shutil.rmtree(os.path.join(dst, customenemies.MODULES_DIR), ignore_errors=True)
    try:
        with open(path, encoding="utf-8") as f:
            r = safejson.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError, RecursionError):
        return []   # (finalize says it is damaged)

    def info_of(name):
        try:
            return ownkind.read_store(os.path.join(dst, *ownkind.STAGE_DIR.split("/"), name.lower()))
        except (OSError, ValueError, TypeError, AttributeError, RecursionError, customenemies.CustomEnemyError):
            return {}
    done = []
    for item in items(r.get("enemies") if isinstance(r, dict) else None, info_of):
        if item["kind"] == "own":   # (the code the game runs: the one its record, and so its library, is of)
            why = own_code(item, store)
            if why:
                raise customenemies.CustomEnemyError("%s: %s" % (item["label"], why))
            for fn in item["info"]["sha256"]:
                if fn.endswith(".xex"):
                    shutil.copyfile(os.path.join(store or customenemies.module_store(), item["name"], "own", fn),
                                    os.path.join(dst, *ownkind.STAGE_DIR.split("/"), item["name"].lower(), ownkind.staged_name(fn)))
        for prof, d in customenemies.module_profiles(item["name"], store).items():
            if misfit(item, prof, store):
                continue
            t = os.path.join(dst, customenemies.MODULES_DIR, prof)
            os.makedirs(t, exist_ok=True)
            for n in _names(item, item["info"]):
                for f in (modulelib.module_file(n), "%s.%s.json" % (n, prof)):
                    shutil.copyfile(os.path.join(d, f), os.path.join(t, f))
            done.append(item["name"])
    return done


# ---------------------------------------------------------------- building
def cannot(item, prof, store=None):
    """Why `item`'s library for `prof` can't be built on this PC ('' when it can)."""
    from . import enemymodule
    from .scratch import ownkind
    part = item["e"][item["kind"]]
    if item["kind"] == "own":
        why = own_code(item, store)
        if why:
            return why
    if prof == "hodfork":   # (built with the compiler HoD Tools brings, or in a checkout: no setup helps)
        why = enemymodule.available(prof)
        if why:
            return NO_BUILDER if prof not in enemymodule.PROFILES else "its library can't be built on this PC (%s)" % why
    anywhere = bool(enemymodule.PROFILES.get(prof, {}).get("relocatable"))
    if not anywhere and not part.get("image_base"):
        return customenemies.NO_ADDRESS
    if item["kind"] == "clone":
        return ""
    if anywhere and not ownkind.has_moves(_store_info(item["name"], store) or {}):
        return "it was built by older tools, without what OpenHoD's build needs: press Build modules in the Enemy Maker"
    return ""


def why_not(miss, prof, store=None):
    """One line on the first of missing()'s items that can't be built here ("" when all can)."""
    return next(("%s: %s" % (i["label"], why) for i, _ in miss for why in [cannot(i, prof, store)] if why), "")


def build(its, prof, content_dir, log=print, exe=None):
    """Build the libraries for `prof` that `its` lack here, one after the other. exe: the game. -> the names built. Raises
    ValueError with the enemy and the reason."""
    from . import enemylib, enemymodule
    from .scratch import ownedit, ownkind
    why = enemymodule.available(prof)
    if why:
        raise ValueError(why)
    done = []
    for item, _ in missing(its, prof, exe=exe):
        name, e = item["name"], item["e"]
        why = cannot(item, prof)
        if why:
            raise ValueError("%s: %s" % (item["label"], why))
        log("%s: building" % item["label"])
        say = lambda m, w=item["label"]: log("%s: %s" % (w, m))   # noqa: E731
        try:
            if item["kind"] == "clone":
                res = enemylib.build_clone(e, content_dir, say, (prof,))
            else:
                ib = customenemies.clone_base(e["own"])
                res = ownedit.build_profiles(name, ib, (prof,), log=say, elsewhere=ownkind.moved(ownkind.store(name)),
                                             addressed=bool(e["own"].get("image_base")))
        except (OSError, zipfile.BadZipFile, customenemies.CustomEnemyError, enemylib.EnemyLibError) as ex:
            raise ValueError("%s: %s" % (item["label"], ex))
        if prof not in res["built"]:
            raise ValueError("%s: %s" % (item["label"], res["skipped"].get(prof) or "it could not be built"))
        why = misfit(item, prof, exe=exe)
        if why:
            raise ValueError("%s: built, but still %s" % (item["label"], why))
        done.append(name)
    return done
